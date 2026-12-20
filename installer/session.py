"""Start a single experimental client with session-local MCP settings."""

import json
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
import tomllib
from pathlib import Path

from stage_lab import HOSTS, PLUGIN

SERVER = "aura-mind-lab"


def executable(source, name):
    return (
        source / ".venv" / (f"Scripts/{name}.exe" if os.name == "nt" else f"bin/{name}")
    )


def team_args(room):
    if room is None:
        return []
    if not isinstance(room, str) or not re.fullmatch(
        r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,47}", room
    ):
        raise ValueError("Invalid team room")
    return ["--team", room]


def config_file(work):
    return (
        work
        / {
            "codex": ".codex/config.toml",
            "claude-code": ".mcp.json",
            "antigravity": PLUGIN / "mcp_config.json",
        }[work.name]
    )


def config(work):
    try:
        text = config_file(work).read_text(encoding="utf8")
        if work.name == "codex":
            return tomllib.loads(text)["mcp_servers"][SERVER]
        return json.loads(text)["mcpServers"][SERVER]
    except (KeyError, TypeError, ValueError, FileNotFoundError) as exc:
        raise ValueError("Invalid client settings. Run repair.") from exc


def ask(release, agent, prompt, team=None, profile=None):
    if agent not in HOSTS:
        raise ValueError("Unknown client")
    work = release / agent
    settings = config(work)
    server = executable(release / "source", "aura-mcp")
    server_args = team_args(team)
    if profile is not None:
        if not Path(profile).is_absolute() or not Path(profile).is_file():
            raise ValueError("Choose an existing synthetic profile by absolute path")
        server_args += ["--profile", str(profile)]
    if (
        not isinstance(settings, dict)
        or set(settings) - {"command", "args"}
        or not isinstance(settings.get("command"), str)
        or Path(settings["command"]) != server
        or not server.is_file()
        or server.resolve() != server
        or settings.get("args", [])
        not in (server_args, server_args[2:] if team else server_args)
    ):
        raise ValueError(
            "Unexpected server or room. Run repair or select the configured room."
        )
    env = {k: v for k, v in os.environ.items() if not k.startswith("CODEX_")}
    if agent == "antigravity":
        return antigravity(work, server, prompt, env, server_args)
    if agent == "claude-code":
        env.update(
            CLAUDE_CODE_DISABLE_AUTO_MEMORY="1",
            CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1",
        )
        args = [
            "claude.exe" if os.name == "nt" else "claude",
            "-p",
            "--setting-sources",
            "project",
            "--strict-mcp-config",
            "--mcp-config",
            json.dumps(
                {
                    "mcpServers": {
                        SERVER: {"command": server.as_posix(), "args": server_args}
                    }
                }
            ),
            "--no-session-persistence",
            "--permission-mode",
            "dontAsk",
            "--tools",
            "Skill,Read,ToolSearch",
            "--allowedTools",
            "Skill,Read(.claude/skills/**),mcp__aura-mind-lab",
        ]
    else:
        exe = shutil.which("codex.exe" if os.name == "nt" else "codex")
        if os.name == "nt" and os.environ.get("APPDATA"):
            npm = Path(os.environ["APPDATA"]) / "npm/node_modules/@openai/codex"
            exe = next(
                npm.glob("node_modules/@openai/codex-win32-*/vendor/*/bin/codex.exe"),
                exe,
            )
        if not exe:
            raise ValueError("Codex CLI executable not found")
        args = [
            exe,
            "exec",
            "--ignore-user-config",
            "--sandbox",
            "read-only",
            "--ephemeral",
            "--skip-git-repo-check",
            "-c",
            'approval_policy="never"',
            *(["-c", 'windows.sandbox="elevated"'] if os.name == "nt" else []),
            "-c",
            "mcp_servers.aura-mind-lab.args=" + json.dumps(server_args),
            "-c",
            'mcp_servers.aura-mind-lab.default_tools_approval_mode="approve"',
            "-c",
            "mcp_servers.aura-mind-lab.command="
            + json.dumps(server.as_posix(), ensure_ascii=False),
            "-c",
            "mcp_servers.aura-mind-lab.required=true",
            "-c",
            "features.apps=false",
            "-",
        ]
    subprocess.run(
        args, cwd=work, input=prompt.encode(), env=env, timeout=180, check=True
    )


class MissingModel(RuntimeError):
    """The client could not start a model, before any tool was called."""


def antigravity(work, server, prompt, env, server_args=()):
    """Retry a failed model startup once in a new process. Never replay tool calls."""
    try:
        return _acp(work, server, prompt, env, server_args)
    except MissingModel:
        print("Antigravity model unavailable. Retrying once.", file=sys.stderr)
        time.sleep(2)
        return _acp(work, server, prompt, env, server_args)


def _check_answer(text, activity):
    if not text.strip():
        raise RuntimeError("Antigravity returned no answer")
    if (
        "plan model not specified" in text.casefold()
        or "failed to construct executor" in text.casefold()
    ):
        if not activity and "plan model not specified" in text.casefold():
            raise MissingModel("Antigravity has no active model")
        raise RuntimeError("Antigravity executor failed")


def allowed_call(title, team):
    reads = {
        "aura_search",
        "aura_read",
        "aura_health",
        "aura_context",
        "aura_crew_read",
        "aura_expand",
        "aura_status",
        "aura_analyze",
        "read_resource",
        "list_resources",
        "list_resource_templates",
    }
    room = {
        "team_search",
        "team_snapshot",
        "team_assign",
        "team_complete",
        "team_handoff",
        "team_propose",
        "team_check_summary",
    }
    return title.startswith("mcp tool ") and title.removeprefix("mcp tool ") in (
        reads | room if team else reads
    )


def _acp(work, server, prompt, env, server_args):
    """Use ACP for per-session servers without registering a global plugin."""
    process = subprocess.Popen(
        [
            "agy.exe" if os.name == "nt" else "agy",
            "acp",
            "--sandbox",
            "--disable-telemetry",
            "--process-per-session",
            "--include-default-customizations=false",
        ],
        cwd=work,
        env=env,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
    )
    messages = queue.Queue()

    def read():
        try:
            for line in process.stdout:
                messages.put(json.loads(line))
        finally:
            messages.put(None)

    def send(**message):
        process.stdin.write(
            (json.dumps(dict(jsonrpc="2.0", **message)) + "\n").encode()
        )
        process.stdin.flush()

    answers = []
    activity = False

    def request(number, method, **params):
        nonlocal activity
        send(id=number, method=method, params=params)
        deadline = time.monotonic() + 150
        while True:
            try:
                item = messages.get(timeout=max(0, deadline - time.monotonic()))
            except queue.Empty:
                raise TimeoutError("Antigravity timed out") from None
            if item is None:
                raise RuntimeError("Antigravity disconnected")
            if "method" not in item:
                if item.get("id") != number:
                    continue
                if "error" in item:
                    _check_answer(str(item["error"]), activity)
                    raise RuntimeError(str(item["error"]))
                return item["result"]
            if item["method"] == "session/update":
                update = item["params"]["update"]
                if update.get("sessionUpdate") in {"tool_call", "tool_call_update"}:
                    activity = True
                if update.get("sessionUpdate") == "tool_call_update":
                    print("tool status", update.get("status"), file=sys.stderr)
                if update.get("sessionUpdate") == "agent_message_chunk":
                    answers.append(update["content"].get("text", ""))
                elif update.get("sessionUpdate") == "tool_call":
                    print(update.get("title", ""), file=sys.stderr)
            elif item["method"] == "session/request_permission":
                activity = True
                call = item["params"]["toolCall"]
                title = call.get("title", "").lower()

                allowed = allowed_call(title, "--team" in server_args)
                option = next(
                    (
                        x
                        for x in item["params"]["options"]
                        if allowed and x["kind"] == "allow_once"
                    ),
                    None,
                )
                outcome = (
                    {"outcome": "selected", "optionId": option["optionId"]}
                    if option
                    else {"outcome": "cancelled"}
                )
                send(id=item["id"], result={"outcome": outcome})
            elif "id" in item:
                send(id=item["id"], error={"code": -32601, "message": "Unsupported"})

    threading.Thread(target=read, daemon=True).start()
    try:
        request(
            1,
            "initialize",
            protocolVersion=1,
            clientCapabilities={
                "fs": {"readTextFile": False, "writeTextFile": False},
                "terminal": False,
            },
        )
        session = request(
            2,
            "session/new",
            cwd=str(work),
            mcpServers=[
                dict(
                    name=SERVER,
                    env=[],
                    command=server.as_posix(),
                    args=list(server_args),
                )
            ],
        )
        models = session.get("models") or {}
        if "currentModelId" in models and not models["currentModelId"]:
            raise MissingModel("Antigravity has no active model")
        result = request(
            3,
            "session/prompt",
            sessionId=session["sessionId"],
            prompt=[{"type": "text", "text": prompt}],
        )
        if result.get("stopReason") != "end_turn":
            raise RuntimeError(str(result.get("stopReason")))
        _check_answer("".join(answers), activity)
        print("".join(answers))
    finally:
        process.stdin.close()
        try:
            process.wait(6)
        except subprocess.TimeoutExpired:
            process.terminate()
            process.wait()

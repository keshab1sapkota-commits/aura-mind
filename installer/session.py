"""Start a single experimental client with session-local MCP settings."""

import json
import os
import queue
import shutil
import subprocess
import sys
import threading
import time
import tomllib
from pathlib import Path

SERVER = "aura-mind-lab"


def config(work):
    if work.name == "codex":
        data = tomllib.loads((work / ".codex/config.toml").read_text(encoding="utf8"))
        return data["mcp_servers"][SERVER]
    filename = ".mcp.json" if work.name == "claude-code" else "mcp_config.json"
    return json.loads((work / filename).read_text(encoding="utf8"))["mcpServers"][
        SERVER
    ]


def ask(release, agent, prompt):
    work = release / agent
    settings = config(work)
    server = release / "source/.venv/Scripts/aura-mcp.exe"
    if (
        Path(settings["command"]) != server
        or not server.is_file()
        or settings.get("args")
    ):
        raise ValueError("Unexpected server. Run repair.")
    env = {k: v for k, v in os.environ.items() if not k.startswith("CODEX_")}
    if agent == "antigravity":
        return antigravity(work, server, prompt, env)
    if agent == "claude-code":
        env.update(
            CLAUDE_CODE_DISABLE_AUTO_MEMORY="1",
            CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1",
        )
        args = [
            "claude.exe",
            "-p",
            "--setting-sources",
            "project",
            "--strict-mcp-config",
            "--mcp-config",
            str(work / ".mcp.json"),
            "--no-session-persistence",
            "--permission-mode",
            "dontAsk",
            "--tools",
            "Skill,Read,ToolSearch",
            "--allowedTools",
            "Skill,Read(.claude/skills/**),mcp__aura-mind-lab",
        ]
    else:
        npm = Path(os.environ["APPDATA"]) / "npm/node_modules/@openai/codex"
        exe = next(npm.rglob("codex.exe"), None) or shutil.which("codex.exe")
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
            "-c",
            'windows.sandbox="elevated"',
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


def antigravity(work, server, prompt, env):
    """Retry a failed model startup once in a new process. Never replay tool calls."""
    try:
        return _acp(work, server, prompt, env)
    except MissingModel:
        print("Antigravity model unavailable. Retrying once.", file=sys.stderr)
        time.sleep(2)
        return _acp(work, server, prompt, env)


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


def _acp(work, server, prompt, env):
    """Use ACP for per-session servers without registering a global plugin."""
    process = subprocess.Popen(
        [
            "agy.exe",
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

                allowed = title in {
                    "mcp tool aura_search",
                    "mcp tool aura_read",
                    "mcp tool aura_health",
                    "mcp tool aura_context",
                    "mcp tool aura_crew_read",
                    "mcp tool aura_expand",
                    "mcp tool aura_status",
                    "mcp tool aura_analyze",
                }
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
            mcpServers=[dict(name=SERVER, env=[], command=server.as_posix(), args=[])],
        )
        models = session.get("models") or {}
        if "currentModelId" in models and not models["currentModelId"]:
            raise MissingModel("Antigravity has no active model")
        prompt = (
            "Session context: use the aura-mind-lab MCP server via your MCP tool discovery. For Aura lookups inspect the relevant Aura tool schemas and invoke them through MCP. If discovery fails, say so. "
            + prompt
        )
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

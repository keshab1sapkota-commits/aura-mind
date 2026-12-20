"""Manage isolated, recoverable Aura Mind installations for local clients."""

import argparse
import io
import json
import os
import re
import subprocess
import sys
import tomllib
import uuid
import zipfile
from pathlib import Path

from session import config_file, executable, team_args
from stage_lab import HOSTS, ROOT, stage

MARKER = "Aura Mind managed lab v1"
NAME = ".aura-mind"


def owned(base):
    directory = base / NAME
    if directory.resolve() != directory or directory.is_symlink():
        raise ValueError("Refusing redirected lab directory")
    if (directory / "owner").read_text(encoding="utf8") != MARKER:
        raise ValueError("Unrecognized lab")
    return directory


def current(directory):
    events = sorted(directory.glob("active-*.json"))
    if not events:
        return 0, None
    data = json.loads(events[-1].read_text(encoding="utf8"))
    for key in ("commit", "previous"):
        if data[key] is not None and not re.fullmatch("[0-9a-f]{40}", data[key]):
            raise ValueError("Invalid revision")
    if not re.fullmatch("[0-9a-f]{12}", data["id"]):
        raise ValueError("Invalid release")
    return len(events), data


def publish(directory, index, state):
    # Rename only after every check succeeds. On Windows rename refuses a
    # competing publish at the same sequence number.
    pending = directory / state["id"] / "pending.json"
    pending.write_text(json.dumps(state), encoding="utf8")
    pending.rename(directory / f"active-{index + 1:08d}.json")


def commit_for(ref):
    return subprocess.check_output(
        [
            "git",
            "-C",
            ROOT,
            "rev-parse",
            "--verify",
            "--end-of-options",
            ref + "^{commit}",
        ],
        text=True,
    ).strip()


def configure(work, server, team=None, profile=None):
    target = config_file(work)
    target.parent.mkdir(parents=True, exist_ok=True)
    example = (ROOT / "adapters" / work.name / "mcp.example").read_text(encoding="utf8")
    args = team_args(team)
    if profile:
        args += ["--profile", str(profile)]
    if work.name == "codex":
        config = example.replace(
            '"REPLACE_WITH_EXE"', json.dumps(server.as_posix(), ensure_ascii=False)
        )
        config += "\nargs = " + json.dumps(args) + "\n"
        tomllib.loads(config)
    else:
        data = json.loads(example)
        data["mcpServers"]["aura-mind-lab"].update(command=server.as_posix(), args=args)
        config = json.dumps(data, indent=2, ensure_ascii=False)
    with target.open("x", encoding="utf8") as file:
        file.write(config)


def build(directory, commit, team=None, profile=None):
    release = directory / uuid.uuid4().hex[:12]
    release.mkdir()
    source = release / "source"
    archive = subprocess.check_output(
        ["git", "-C", ROOT, "archive", "--format=zip", commit]
    )
    with zipfile.ZipFile(io.BytesIO(archive)) as files:
        files.extractall(source)
    env = {
        **os.environ,
        "UV_PROJECT_ENVIRONMENT": str(source / ".venv"),
        "PYTHONUTF8": "1",
    }
    env.pop("VIRTUAL_ENV", None)
    subprocess.run(
        ["uv", "sync", "--locked", "--inexact", "--link-mode", "copy", "--no-dev"],
        check=True,
        cwd=source,
        env=env,
        stdout=sys.stderr,
    )
    for cmd in ("status", "check", "test"):
        subprocess.run(
            [executable(source, "aura"), cmd],
            cwd=source,
            env=env,
            check=True,
            stdout=subprocess.DEVNULL,
        )
    server = executable(source, "aura-mcp")
    if (
        not server.is_file()
        or len(list((source / "skills").glob("aura-*/SKILL.md"))) != 16
    ):
        raise ValueError("Incomplete MCP or skill installation")
    subprocess.run(
        [executable(source, "python"), ROOT / "installer/probe.py", server],
        check=True,
        cwd=source,
        env=env,
        timeout=45,
        stdout=subprocess.DEVNULL,
    )
    for host in HOSTS:
        work = release / host
        stage(host, work, source)
        configure(work, server, team, profile)
    version = tomllib.loads((source / "pyproject.toml").read_text(encoding="utf8"))[
        "project"
    ]["version"]
    return dict(
        id=release.name, commit=commit, version=version, location=str(directory)
    )


def manage(base, action, ref="HEAD", team=None, profile=None):
    team_args(team)
    if profile is not None and (
        action != "install"
        or not Path(profile).is_absolute()
        or not Path(profile).is_file()
    ):
        raise ValueError(
            "Select an absolute synthetic profile file only during installation"
        )
    if team is not None and action != "install":
        raise ValueError("Select a persistent room only during install")
    base = base.resolve()
    if action == "install":
        commit_for(ref)
        directory = base / NAME
        directory.mkdir(parents=True)
        (directory / "owner").write_text(MARKER, encoding="utf8")
    directory = owned(base)
    index, state = current(directory)
    if action == "uninstall":
        archive = base / ("aura-disabled-" + uuid.uuid4().hex[:12])
        if (
            archive.exists()
            or archive.resolve().parent != base
            or directory.parent != base
        ):
            raise ValueError("Unsafe destination")
        directory.rename(archive)
        return {"archived": str(archive)}
    if not state and action not in ("install", "update"):
        raise ValueError("No active release. Retry with update.")
    if action == "rollback":
        if not state["previous"]:
            raise ValueError("No previous version")
        ref = state["previous"]
    if action in ("install", "update", "rollback", "repair") or state[
        "location"
    ] != str(directory):
        repair = action in ("repair", "status", "ask")
        commit = state["commit"] if repair else commit_for(ref)
        room = state.get("team") if state else team
        profile = state.get("profile") if state else profile
        new = (
            build(directory, commit, room, profile)
            if room or profile
            else build(directory, commit)
        )
        if profile:
            new["profile"] = str(profile)
        if room:
            new["team"] = room
        new["previous"] = None
        if state:
            new["previous"] = (
                state["previous"] if commit == state["commit"] else state["commit"]
            )
        publish(directory, index, new)
        state = new
    release = directory / state["id"]
    return {**state, "release": str(release)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action",
        choices=[
            "install",
            "update",
            "rollback",
            "repair",
            "status",
            "uninstall",
            "ask",
        ],
    )
    parser.add_argument("lab", type=Path)
    parser.add_argument("--ref", help="Trusted local Git revision (default HEAD)")
    parser.add_argument("--agent", choices=HOSTS)
    parser.add_argument("--prompt")
    parser.add_argument(
        "--team", metavar="ROOM", help="Opt into a synthetic room for install or ask"
    )
    parser.add_argument(
        "--profile", help="Absolute path of a synthetic workspace profile for install"
    )
    args = parser.parse_args()
    if args.team is not None and args.action not in ("install", "ask"):
        parser.error("--team is for install or ask")
    if args.ref and args.action not in ("install", "update"):
        parser.error("--ref is for install or update")
    if args.action == "ask" and not (args.agent and args.prompt):
        parser.error("ask needs --agent and --prompt")
    try:
        team_args(args.team)
        result = manage(
            args.lab,
            args.action,
            args.ref or "HEAD",
            args.team if args.action == "install" else None,
            args.profile,
        )
        if args.action == "ask":
            from session import ask

            ask(
                Path(result["release"]),
                args.agent,
                args.prompt,
                args.team or result.get("team"),
                result.get("profile"),
            )
        else:
            print(json.dumps(result, indent=2))
    except (OSError, ValueError, subprocess.SubprocessError, RuntimeError) as exc:
        parser.exit(1, f"Lab operation failed: {exc}\n")


if __name__ == "__main__":
    main()

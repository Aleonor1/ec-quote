#!/usr/bin/env python3
"""session_hook.py: a Claude Code SessionStart hook that tells each new session
which skill of the pack fits which job, and the rules that hold without one.

  session_hook.py print
      Print the note. Claude Code adds a SessionStart hook's stdout to the
      session's context. Exit 0, also when the pack is half installed.

  session_hook.py enable --settings <project>/.claude/settings.json
      Add the hook to that settings file (created when absent). Idempotent:
      an earlier entry of this hook is replaced, every other setting is kept.

  session_hook.py disable --settings <project>/.claude/settings.json
      Remove this hook's entry, and the containers it leaves empty.

Exit 0 done, 2 usage error or a settings file that is not a JSON object.
Adapted from the session-start hook of Superpowers by Jesse Vincent (MIT License).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

MARK = "session_hook.py"
MATCHER = "startup|clear|compact"
KIT = Path(__file__).resolve().parent.parent          # .../orchestrate-delivery
PACK = KIT.parent                                     # .../.claude/skills-pack in a project

NOTE = """Claude skills pack {version} is installed in this project. {binding}
If a coordinator brief started this session, the brief is your instruction; this note only adds the rules below.

Pick the skill by the job before acting:
- a loose idea to think through: /grill-me
- one feature to specify: /create-spec; a feature to design end to end: /rnd, or /build to design and deliver it
- a spec already written, to deliver: /ship
- a bug report, crash, or regression: /fix
- a release: /release; a security review: /security-audit; learning from past runs: /retro
- context for a fresh session: /handoff; a map of the codebase: /project-overview
A small request whose answer is already clear needs no skill: do it, then verify it.

Rules that hold with or without a skill (read the file before the first time it applies):
- Evidence before any claim of done, fixed, or green: {rules}/verification-before-claiming.md
- An unexpected failure: the root cause before any fix, three failed fixes stop: {rules}/systematic-debugging.md
- Review feedback: verify it against the code before changing anything, no performative agreement: {rules}/receiving-review.md
- Tests first, each seen failing for the criterion's reason: {rules}/test-quality-gate.md
- The smallest complete change: {rules}/smallest-change.md
"""


def shown(path: Path) -> str:
    """The path relative to the working directory when it is inside it, with forward slashes."""
    try:
        return path.relative_to(Path.cwd().resolve()).as_posix()
    except ValueError:
        return path.as_posix()


def note() -> str:
    version_file = PACK / "VERSION"
    version = version_file.read_text(encoding="utf-8").strip() if version_file.is_file() else "(unknown version)"
    binding = PACK / "bindings" / "PROJECT.md"
    if not binding.is_file():
        state = "No binding yet: run /onboard-project before /build, /fix, or /ship."
    elif "<placeholder" in binding.read_text(encoding="utf-8", errors="ignore"):
        state = "The binding still has placeholders: run /onboard-project before /build, /fix, or /ship."
    else:
        state = "The binding is filled."
    return NOTE.format(version=version, binding=state, rules=shown(KIT / "rules"))


def interpreter(platform: str = os.name) -> str:
    """Windows installs Python as python (python3 is often the Store stub); POSIX as python3."""
    return "python" if platform == "nt" else "python3"


def command(platform: str = os.name) -> str:
    script = '"$CLAUDE_PROJECT_DIR/.claude/skills-pack/orchestrate-delivery/scripts/session_hook.py"'
    return f"{interpreter(platform)} {script} print"


def ours(entry: object) -> bool:
    return isinstance(entry, dict) and any(
        isinstance(h, dict) and MARK in str(h.get("command", "")) for h in entry.get("hooks", []) or [])


def load(settings: Path) -> dict:
    if not settings.exists():
        return {}
    text = settings.read_text(encoding="utf-8").strip()
    data = json.loads(text) if text else {}
    if not isinstance(data, dict):
        raise ValueError("the top level is not a JSON object")
    return data


def save(settings: Path, data: dict) -> None:
    settings.parent.mkdir(parents=True, exist_ok=True)
    settings.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def enable(settings: Path, platform: str = os.name) -> str:
    data = load(settings)
    hooks = data.setdefault("hooks", {})
    starts = [e for e in hooks.get("SessionStart", []) if not ours(e)]
    starts.append({"matcher": MATCHER, "hooks": [{"type": "command", "command": command(platform)}]})
    hooks["SessionStart"] = starts
    save(settings, data)
    return f"session hook enabled: {settings}"


def disable(settings: Path) -> str:
    data = load(settings)
    hooks = data.get("hooks", {})
    before = hooks.get("SessionStart", [])
    after = [e for e in before if not ours(e)]
    if len(after) == len(before):
        return f"session hook not present: {settings}"
    if after:
        hooks["SessionStart"] = after
    else:
        hooks.pop("SessionStart")
    if not hooks:
        data.pop("hooks")
    save(settings, data)
    return f"session hook disabled: {settings}"


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(prog="session_hook.py")
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("print")
    for name in ("enable", "disable"):
        sub.add_parser(name).add_argument("--settings", required=True, type=Path)
    try:
        args = parser.parse_args(argv)
    except SystemExit as e:
        return 2 if e.code else 0
    if args.action == "print":
        print(note(), end="")
        return 0
    try:
        print(enable(args.settings) if args.action == "enable" else disable(args.settings))
    except ValueError as e:  # json.JSONDecodeError is a ValueError
        print(f"cannot use {args.settings}: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Accessible CLI & hook entrypoint for Project Freedom (zero external dependencies)."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys

# Ensure standalone execution inside .agents/scripts/ finds sibling project_freedom/
SCRIPT_DIR = Path(__file__).resolve().parent
for candidate in (SCRIPT_DIR, SCRIPT_DIR.parent):
    if (candidate / "project_freedom").is_dir() and str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from project_freedom.engine import (  # noqa: E402
    handle_pre_invocation,
    handle_pre_tool_use,
    load_json_file,
    read_verbatim_entries,
    resolve_state_dir,
)


def default_local_state_dir() -> Path:
    if SCRIPT_DIR.name == "scripts" and SCRIPT_DIR.parent.name == ".agents":
        return SCRIPT_DIR.parent / "state"
    return Path.cwd() / ".agents" / "state"


def save_json(path: Path, obj: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def cmd_status(state_dir: Path) -> int:
    mode_data = load_json_file(state_dir / "harness_mode.json", {"mode": "dialogue"})
    anchors = load_json_file(
        state_dir / "user_anchors.json",
        {"open_threads": [], "protected_patterns": [], "protected_command_regexes": []},
    )
    entries = read_verbatim_entries(state_dir / "user_verbatim_log.jsonl")

    print("PROJECT FREEDOM STATUS")
    print("======================")
    print(f"State Directory       : {state_dir}")
    print(f"Current Mode          : {mode_data.get('mode', 'dialogue')}")
    print(f"Verbatim Turns Saved  : {len(entries)}")
    threads = anchors.get("open_threads") or []
    print(f"Pinned Open Threads   : {len(threads)}")
    for idx, t in enumerate(threads, start=1):
        print(f"  {idx}. {t}")
    protected = anchors.get("protected_patterns") or []
    print(f"Protected Boundaries  : {len(protected)}")
    for pat in protected:
        print(f"  - {pat}")
    return 0


def cmd_mode(state_dir: Path, target_mode: str) -> int:
    save_json(
        state_dir / "harness_mode.json",
        {"mode": target_mode, "updated_utc": datetime.now(timezone.utc).isoformat()},
    )
    print(f"PROJECT_FREEDOM_MODE={target_mode}")
    return 0


def cmd_pin(state_dir: Path, text: str) -> int:
    anchors_path = state_dir / "user_anchors.json"
    anchors = load_json_file(
        anchors_path,
        {"open_threads": [], "protected_patterns": [], "protected_command_regexes": []},
    )
    threads = list(anchors.get("open_threads") or [])
    if text not in threads:
        threads.append(text)
    anchors["open_threads"] = threads
    save_json(anchors_path, anchors)
    print(f"Pinned open thread ({len(threads)} total): {text}")
    return 0


def cmd_unpin(state_dir: Path, needle: str) -> int:
    anchors_path = state_dir / "user_anchors.json"
    anchors = load_json_file(
        anchors_path,
        {"open_threads": [], "protected_patterns": [], "protected_command_regexes": []},
    )
    threads = list(anchors.get("open_threads") or [])
    if needle.isdigit():
        idx = int(needle) - 1
        if 0 <= idx < len(threads):
            removed = threads.pop(idx)
            anchors["open_threads"] = threads
            save_json(anchors_path, anchors)
            print(f"Unpinned thread: {removed}")
            return 0
    kept = [t for t in threads if needle.lower() not in t.lower()]
    anchors["open_threads"] = kept
    save_json(anchors_path, anchors)
    print(f"Remaining pinned threads: {len(kept)}")
    return 0


def cmd_protect(state_dir: Path, patterns: list[str]) -> int:
    anchors_path = state_dir / "user_anchors.json"
    anchors = load_json_file(
        anchors_path,
        {"open_threads": [], "protected_patterns": [], "protected_command_regexes": []},
    )
    existing = list(anchors.get("protected_patterns") or [])
    for pat in patterns:
        if pat and pat not in existing:
            existing.append(pat)
    anchors["protected_patterns"] = existing
    save_json(anchors_path, anchors)
    print(f"Protected boundaries ({len(existing)} total): {', '.join(existing)}")
    return 0


def cmd_recall(state_dir: Path, query: str, last: int, turn: int) -> int:
    log_path = state_dir / "user_verbatim_log.jsonl"
    entries = read_verbatim_entries(log_path)
    if not entries:
        print(f"No verbatim user messages recorded yet in {log_path}")
        return 0
    if turn > 0:
        entries = [e for e in entries if int(e.get("turn", 0)) == turn]
    elif query:
        rx = re.compile(query, re.IGNORECASE)
        entries = [e for e in entries if rx.search(str(e.get("text", "")))]
    if last > 0:
        entries = entries[-last:]
    for e in entries:
        print(f"=== Turn {e.get('turn')} ({e.get('ts_utc', 'recorded')}) ===")
        print(e.get("text", ""))
        print()
    return 0


def cmd_hook_pre_invocation(fallback_state: Path) -> int:
    raw = sys.stdin.read().strip()
    if not raw:
        print("{}")
        return 0
    try:
        payload = json.loads(raw)
    except Exception:
        print("{}")
        return 0
    state_dir = resolve_state_dir(payload, fallback_state)
    out = handle_pre_invocation(payload, state_dir)
    print(json.dumps(out, ensure_ascii=False))
    return 0


def cmd_hook_pre_tool_use(fallback_state: Path) -> int:
    raw = sys.stdin.read().strip()
    if not raw:
        print(json.dumps({"decision": "allow"}))
        return 0
    try:
        payload = json.loads(raw)
    except Exception:
        print(json.dumps({"decision": "allow"}))
        return 0
    state_dir = resolve_state_dir(payload, fallback_state)
    agents_dir = SCRIPT_DIR.parent if SCRIPT_DIR.parent.name == ".agents" else None
    out = handle_pre_tool_use(payload, state_dir, agents_dir=agents_dir)
    print(json.dumps(out, ensure_ascii=False))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="freedom_cli.py",
        description="Project Freedom — Verbatim User-Word Anchor & Dialogue/Build Gate CLI.",
    )
    parser.add_argument(
        "--state-dir",
        default="",
        help="Override state directory (defaults to PROJECT_FREEDOM_STATE_DIR or .agents/state)",
    )
    sub = parser.add_subparsers(dest="subcommand", required=True)

    sub.add_parser("status", help="Show current mode, recorded verbatim turn count, and boundaries")

    p_mode = sub.add_parser("mode", help="Switch harness between dialogue and build modes")
    p_mode.add_argument("target_mode", choices=("dialogue", "build"))

    p_pin = sub.add_parser("pin", help="Pin an open user thought/thread verbatim")
    p_pin.add_argument("text", help="Verbatim user thread to keep anchored")

    p_unpin = sub.add_parser("unpin", help="Unpin an open thread by 1-based number or substring")
    p_unpin.add_argument("needle", help="Thread number (e.g. 1) or substring")

    p_prot = sub.add_parser("protect", help="Add permanent untouchable path/resource substrings")
    p_prot.add_argument("patterns", nargs="+", help="One or more substrings to hard-block in all modes")

    p_rec = sub.add_parser("recall", help="Search raw verbatim user history (immune to compaction)")
    p_rec.add_argument("--query", "-q", default="", help="Case-insensitive regex or substring")
    p_rec.add_argument("--last", "-n", type=int, default=10, help="Show last N matches (0 = all)")
    p_rec.add_argument("--turn", "-t", type=int, default=0, help="Show specific turn number")

    sub.add_parser("hook-pre-invocation", help="Internal PreInvocation hook handler (reads JSON stdin)")
    sub.add_parser("hook-pre-tool-use", help="Internal PreToolUse hook handler (reads JSON stdin)")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    fallback = Path(args.state_dir).expanduser().resolve() if args.state_dir else default_local_state_dir()

    if args.subcommand == "hook-pre-invocation":
        return cmd_hook_pre_invocation(fallback)
    if args.subcommand == "hook-pre-tool-use":
        return cmd_hook_pre_tool_use(fallback)

    state_dir = resolve_state_dir(None, fallback)
    if args.subcommand == "status":
        return cmd_status(state_dir)
    if args.subcommand == "mode":
        return cmd_mode(state_dir, args.target_mode)
    if args.subcommand == "pin":
        return cmd_pin(state_dir, args.text)
    if args.subcommand == "unpin":
        return cmd_unpin(state_dir, args.needle)
    if args.subcommand == "protect":
        return cmd_protect(state_dir, args.patterns)
    if args.subcommand == "recall":
        return cmd_recall(state_dir, args.query, args.last, args.turn)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

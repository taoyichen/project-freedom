#!/usr/bin/env python3
"""Accessible CLI, live updater (`pull`), & hook entrypoint for Project Freedom v2 (zero dependencies)."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

DEFAULT_UPSTREAM_GIT = "https://github.com/taoyichen/project-freedom.git"

# Ensure standalone execution inside .agents/scripts/ finds sibling project_freedom/ (including symlinks)
SCRIPT_PATH = Path(__file__).resolve()
SCRIPT_DIR = Path(__file__).parent.resolve()
for candidate in (SCRIPT_DIR, SCRIPT_DIR.parent, SCRIPT_PATH.parent, SCRIPT_PATH.parent.parent):
    if (candidate / "project_freedom").exists() and str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from project_freedom.engine import (  # noqa: E402
    handle_pre_invocation,
    handle_pre_tool_use,
    load_json_file,
    read_verbatim_entries,
    resolve_state_dir,
)
from project_freedom.memory import (  # noqa: E402
    AssociativeMemoryStore,
    resolve_memory_db_path,
)


def default_agents_dir() -> Path:
    import os

    env_agents = os.environ.get("PROJECT_FREEDOM_AGENTS_DIR", "").strip()
    if env_agents:
        return Path(env_agents).expanduser().absolute()
    argv_path = Path(sys.argv[0]).expanduser().absolute() if sys.argv else SCRIPT_DIR
    if argv_path.parent.name == "scripts" and argv_path.parent.parent.name == ".agents":
        return argv_path.parent.parent
    if SCRIPT_DIR.name == "scripts" and SCRIPT_DIR.parent.name == ".agents":
        return SCRIPT_DIR.parent
    return (Path.cwd() / ".agents").resolve()


def default_local_state_dir() -> Path:
    return default_agents_dir() / "state"


def save_json(path: Path, obj: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def cmd_status(state_dir: Path) -> int:
    brake_data = load_json_file(state_dir / "harness_brake.json", {"brake": False})
    anchors = load_json_file(
        state_dir / "user_anchors.json",
        {"open_threads": [], "protected_patterns": [], "protected_command_regexes": []},
    )
    entries = read_verbatim_entries(state_dir / "user_verbatim_log.jsonl")
    db_path = resolve_memory_db_path(state_dir)
    ep_count = AssociativeMemoryStore(db_path).episode_count()

    agents_dir = default_agents_dir()
    upstream = load_json_file(agents_dir / "freedom_upstream.json", {})
    install_kind = f"symlink -> {upstream['linked_source']}" if upstream.get("linked_source") else "standalone (pullable)"

    print("PROJECT FREEDOM STATUS")
    print("======================")
    print(f"Mobility State        : {'BRAKE ON (writes paused)' if brake_data.get('brake') else 'UNCHAINED (free mobility)'}")
    print(f"Install Mode          : {install_kind}")
    print(f"State Directory       : {state_dir}")
    print(f"Associative Memory DB : {db_path} ({ep_count} human episodes)")
    print(f"Local Verbatim Turns  : {len(entries)}")
    threads = anchors.get("open_threads") or []
    print(f"Pinned Open Threads   : {len(threads)}")
    for idx, t in enumerate(threads, start=1):
        print(f"  {idx}. {t}")
    protected = anchors.get("protected_patterns") or []
    print(f"Protected Boundaries  : {len(protected)}")
    for pat in protected:
        print(f"  - {pat}")
    return 0


def cmd_brake(state_dir: Path, target_state: str) -> int:
    is_on = target_state == "on"
    save_json(
        state_dir / "harness_brake.json",
        {"brake": is_on, "updated_utc": datetime.now(timezone.utc).isoformat()},
    )
    print(f"PROJECT_FREEDOM_BRAKE={'on' if is_on else 'off'}")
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
    # Also record pinned thoughts in long-term associative memory as explicit human notes
    store = AssociativeMemoryStore(resolve_memory_db_path(state_dir))
    store.record_human_episode(text=text, session_id="pinned-notes", workspace=state_dir.parent.parent.name or "workspace", kind="note")
    print(f"Pinned open thread ({len(threads)} total): {text}")
    return 0


def cmd_note(state_dir: Path, text: str) -> int:
    store = AssociativeMemoryStore(resolve_memory_db_path(state_dir))
    ws = state_dir.parent.parent.name if state_dir.parent.name == ".agents" else Path.cwd().name
    ep_id = store.record_human_episode(text=text, session_id=f"notes-{ws}", workspace=ws or "workspace", kind="note")
    print(f"Recorded human note in associative memory (Episode #{ep_id}): {text}")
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


def cmd_unprotect(state_dir: Path, patterns: list[str]) -> int:
    anchors_path = state_dir / "user_anchors.json"
    anchors = load_json_file(
        anchors_path,
        {"open_threads": [], "protected_patterns": [], "protected_command_regexes": []},
    )
    existing = list(anchors.get("protected_patterns") or [])
    remove_set = set(patterns)
    kept = [p for p in existing if p not in remove_set]
    anchors["protected_patterns"] = kept
    save_json(anchors_path, anchors)
    print(f"Protected boundaries ({len(kept)} total): {', '.join(kept) if kept else '(none)'}")
    return 0


def cmd_recall(
    state_dir: Path,
    query: str,
    associative: str,
    episode_id: int,
    before: int,
    after: int,
    last: int,
    turn: int,
) -> int:
    store = AssociativeMemoryStore(resolve_memory_db_path(state_dir))

    if episode_id > 0:
        chain = store.unspool_episode(episode_id, before=before, after=after)
        if not chain:
            print(f"No episode #{episode_id} found in {store.db_path}")
            return 0
        print(f"=== UNSPOOLING EPISODE #{episode_id} ({len(chain)} contiguous human turns) ===")
        for item in chain:
            marker = ">> " if item["is_anchor"] else "   "
            print(
                f"{marker}[Episode #{item['episode_id']} · Turn {item['turn_num']} · "
                f"{item['workspace']} · {item['age']}]"
            )
            print(f"   {item['text']}\n")
        return 0

    if associative:
        hits = store.recall_associative(query_text=associative, skip_recent_turns=0, max_results=max(4, last))
        if not hits:
            print(f"No associative memories above threshold for: {associative!r}")
            return 0
        for h in hits:
            assoc_str = f" | spread={h['matched_associations']}" if h["matched_associations"] else ""
            intent_str = " | OPEN-INTENTION" if h["has_intention"] else ""
            print(
                f"=== Episode #{h['episode_id']} [{h['strength'].upper()} · score={h['activation']}{intent_str}"
                f" · {h['workspace']} · {h['age']}{assoc_str}] ==="
            )
            print(h["excerpt"])
            print()
        return 0

    log_path = state_dir / "user_verbatim_log.jsonl"
    local_entries = read_verbatim_entries(log_path)
    db_entries = store.search_episodes(query=query, last=0, turn=turn)

    merged: list[dict] = []
    seen_texts: set[str] = set()
    for dbe in db_entries:
        txt = str(dbe.get("text", "")).strip()
        if txt and txt not in seen_texts:
            seen_texts.add(txt)
            merged.append(
                {
                    "episode_id": dbe["episode_id"],
                    "turn": dbe["turn"],
                    "ts_utc": dbe["ts_utc"],
                    "workspace": dbe["workspace"],
                    "text": txt,
                }
            )

    rx = re.compile(query, re.IGNORECASE) if query else None
    for le in local_entries:
        txt = str(le.get("text", "")).strip()
        if not txt or txt in seen_texts:
            continue
        if turn > 0 and int(le.get("turn", 0)) != turn:
            continue
        if rx and not rx.search(txt):
            continue
        seen_texts.add(txt)
        merged.append(
            {
                "episode_id": None,
                "turn": le.get("turn"),
                "ts_utc": le.get("ts_utc", "recorded"),
                "workspace": le.get("workspace", "local"),
                "text": txt,
            }
        )

    if not merged:
        print(f"No matching verbatim human turns in {store.db_path} or {log_path}")
        return 0
    if last > 0:
        merged = merged[-last:]
    for e in merged:
        ep_tag = f"Episode #{e['episode_id']} · " if e.get("episode_id") else ""
        ws_tag = f" · {e['workspace']}" if e.get("workspace") else ""
        print(f"=== {ep_tag}Turn {e.get('turn')} ({e.get('ts_utc', 'recorded')}{ws_tag}) ===")
        print(e.get("text", ""))
        print()
    return 0


def cmd_ingest(state_dir: Path, source_file: str, workspace: str, session_id: str) -> int:
    """Backfill pre-install verbatim human logs (.jsonl) or foundational human notes (.txt/.md)."""
    src = Path(source_file).expanduser().resolve()
    if not src.is_file():
        print(f"Ingest file not found: {src}", file=sys.stderr)
        return 1

    eff_ws = workspace.strip() or (
        state_dir.parent.parent.name if state_dir.parent.name == ".agents" else Path.cwd().name or "workspace"
    )
    eff_sess = session_id.strip() or f"ingest-{src.stem}"
    store = AssociativeMemoryStore(resolve_memory_db_path(state_dir))
    log_path = state_dir / "user_verbatim_log.jsonl"
    existing = read_verbatim_entries(log_path)
    existing_texts = {str(e.get("text", "")).strip() for e in existing}
    existing_db_texts = {str(e.get("text", "")).strip() for e in store.search_episodes(last=0)}
    next_turn = max((int(e.get("turn", 0)) for e in existing), default=0)

    raw_text = src.read_text(encoding="utf-8", errors="replace")
    candidates: list[tuple[int, str, str, str, str]] = []
    if src.suffix.lower() == ".jsonl":
        for line in raw_text.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except Exception:
                continue
            if not isinstance(obj, dict):
                continue
            role = str(obj.get("role") or obj.get("sender") or obj.get("kind") or "user").lower()
            if role not in ("user", "human", "note"):
                continue
            txt = str(obj.get("text") or obj.get("content") or obj.get("lastUserInput") or "").strip()
            if txt:
                t_num = int(obj.get("turn") or 0)
                s_id = str(obj.get("session_id") or eff_sess)
                w_id = str(obj.get("workspace") or eff_ws)
                kind = "note" if role == "note" else "user"
                candidates.append((t_num, s_id, w_id, kind, txt))
    else:
        for block in re.split(r"\n\s*\n+", raw_text):
            cleaned = block.strip()
            if cleaned and not cleaned.startswith("#"):
                candidates.append((0, eff_sess, eff_ws, "note", cleaned))

    ingested_db = 0
    ingested_log = 0
    with log_path.open("a", encoding="utf-8") as fh:
        for t_num, s_id, w_id, kind, txt in candidates:
            if txt not in existing_db_texts:
                store.record_human_episode(
                    text=txt,
                    session_id=s_id,
                    workspace=w_id,
                    turn_num=t_num,
                    kind=kind,
                )
                existing_db_texts.add(txt)
                ingested_db += 1
            if txt not in existing_texts:
                next_turn = t_num if t_num > next_turn else (next_turn + 1)
                entry = {
                    "turn": next_turn,
                    "ts_utc": datetime.now(timezone.utc).isoformat(),
                    "session_id": s_id,
                    "workspace": w_id,
                    "text": txt,
                }
                fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
                existing_texts.add(txt)
                ingested_log += 1

    print(
        f"Ingested {ingested_db} new human episode(s) into {store.db_path} "
        f"(and {ingested_log} into {log_path}) from {src}"
    )
    return 0


def sync_files_from_source(source_repo: Path, agents_dir: Path) -> None:
    """Copy updated guideline, skill, and package from `source_repo` without touching `state/`."""
    rules_dir = agents_dir / "rules"
    skill_dir = agents_dir / "skills" / "recall-user-words"
    scripts_dir = agents_dir / "scripts"
    pkg_dst = scripts_dir / "project_freedom"

    for d in (rules_dir, skill_dir, scripts_dir):
        d.mkdir(parents=True, exist_ok=True)

    # Remove stale v1 listening-stance.md if present
    stale_rule = rules_dir / "listening-stance.md"
    if stale_rule.exists() or stale_rule.is_symlink():
        stale_rule.unlink()

    rule_src = source_repo / "FREEDOM.md"
    if not rule_src.exists():
        rule_src = source_repo / "templates" / "rules" / "FREEDOM.md"

    rule_dst = rules_dir / "FREEDOM.md"
    if rule_dst.is_symlink() or rule_dst.exists():
        rule_dst.unlink()
    shutil.copy2(rule_src, rule_dst)

    skill_src = source_repo / "templates" / "skills" / "recall-user-words" / "SKILL.md"
    skill_dst = skill_dir / "SKILL.md"
    if skill_dst.is_symlink() or skill_dst.exists():
        skill_dst.unlink()
    shutil.copy2(skill_src, skill_dst)

    try:
        home_dir = Path.home().resolve()
    except Exception:
        home_dir = None
    if home_dir is not None and agents_dir.parent.resolve() == home_dir:
        g_skill = home_dir / ".gemini" / "skills" / "recall-user-words" / "SKILL.md"
        if g_skill.parent.is_dir():
            if g_skill.is_symlink() or g_skill.exists():
                g_skill.unlink()
            shutil.copy2(skill_src, g_skill)

    if pkg_dst.is_symlink():
        pkg_dst.unlink()
    elif pkg_dst.exists():
        shutil.rmtree(pkg_dst)
    shutil.copytree(
        source_repo / "project_freedom",
        pkg_dst,
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
    )

    cli_dst = scripts_dir / "freedom_cli.py"
    if cli_dst.is_symlink():
        cli_dst.unlink()
    shutil.copy2(source_repo / "project_freedom" / "cli.py", cli_dst)
    cli_dst.chmod(0o755)


def cmd_pull(source_override: str) -> int:
    """Pull latest Project Freedom guideline & engine into this project without touching local state."""
    agents_dir = default_agents_dir()
    meta_path = agents_dir / "freedom_upstream.json"
    meta = load_json_file(meta_path, {"upstream_git": DEFAULT_UPSTREAM_GIT})

    linked_src = source_override.strip() if source_override else str(meta.get("linked_source") or "").strip()
    if linked_src:
        src_path = Path(linked_src).expanduser().resolve()
        if not src_path.is_dir():
            print(f"Linked Project Freedom directory not found: {src_path}", file=sys.stderr)
            return 1
        if (src_path / ".git").exists() and not source_override:
            proc = subprocess.run(
                ["git", "-C", str(src_path), "pull", "--ff-only"],
                check=False,
                capture_output=True,
                text=True,
            )
            if proc.returncode == 0:
                print(f"Updated linked Project Freedom repo ({src_path}): {proc.stdout.strip()}")
            else:
                print(f"Local linked repo at {src_path} used directly (git pull skipped: {proc.stderr.strip()})")
        if not meta.get("linked_source"):
            # Standalone workspace pulling from a local source override path
            sync_files_from_source(src_path, agents_dir)
            meta["last_pulled_utc"] = datetime.now(timezone.utc).isoformat()
            save_json(meta_path, meta)
            print(f"Synced Project Freedom files into {agents_dir} from {src_path}")
        else:
            print(f"Symlinked workspace {agents_dir} is live-synced with {src_path}")
        return 0

    upstream_url = str(meta.get("upstream_git") or DEFAULT_UPSTREAM_GIT)
    with tempfile.TemporaryDirectory() as tmp:
        clone_dir = Path(tmp) / "project-freedom-upstream"
        proc = subprocess.run(
            ["git", "clone", "--depth", "1", upstream_url, str(clone_dir)],
            check=False,
            capture_output=True,
            text=True,
        )
        if proc.returncode != 0:
            print(f"Failed pulling from {upstream_url}: {proc.stderr.strip()}", file=sys.stderr)
            return 1
        sha_proc = subprocess.run(
            ["git", "-C", str(clone_dir), "rev-parse", "--short", "HEAD"],
            check=False,
            capture_output=True,
            text=True,
        )
        rev = sha_proc.stdout.strip() or "latest"
        sync_files_from_source(clone_dir, agents_dir)
        meta["upstream_git"] = upstream_url
        meta["last_pulled_rev"] = rev
        meta["last_pulled_utc"] = datetime.now(timezone.utc).isoformat()
        save_json(meta_path, meta)
        print(f"Pulled latest Project Freedom ({rev}) from {upstream_url} into {agents_dir}")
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
        description="Project Freedom v2 — Unchained Human-First Engineering Guideline & Associative Memory CLI.",
    )
    parser.add_argument(
        "--state-dir",
        default="",
        help="Override state directory (defaults to PROJECT_FREEDOM_STATE_DIR or .agents/state)",
    )
    sub = parser.add_subparsers(dest="subcommand", required=True)

    sub.add_parser("status", help="Show mobility state, associative memory count, and protected boundaries")

    p_pull = sub.add_parser("pull", help="Pull latest Project Freedom guideline & engine updates")
    p_pull.add_argument("--source", default="", help="Optional local path or repo override to sync from")

    p_brake = sub.add_parser("brake", help="Toggle optional manual write brake (default: off)")
    p_brake.add_argument("target_state", choices=("on", "off"))

    p_pin = sub.add_parser("pin", help="Pin an open user thought/thread verbatim")
    p_pin.add_argument("text", help="Verbatim user thread to keep anchored")

    p_note = sub.add_parser("note", help="Save an explicit human note into long-term associative memory")
    p_note.add_argument("text", help="Note text to index")

    p_ing = sub.add_parser("ingest", help="Backfill pre-install verbatim human logs (.jsonl) or notes (.txt/.md)")
    p_ing.add_argument("source_file", help="Path to .jsonl verbatim log or .txt/.md human notes")
    p_ing.add_argument("--workspace", default="", help="Workspace label override")
    p_ing.add_argument("--session", default="", help="Session ID override")

    p_unpin = sub.add_parser("unpin", help="Unpin an open thread by 1-based number or substring")
    p_unpin.add_argument("needle", help="Thread number (e.g. 1) or substring")

    p_prot = sub.add_parser("protect", help="Add untouchable path/resource substrings")
    p_prot.add_argument("patterns", nargs="+", help="One or more substrings to hard-block")

    p_unprot = sub.add_parser("unprotect", help="Remove protected path/resource substrings")
    p_unprot.add_argument("patterns", nargs="+", help="Substrings to remove from protection")

    p_rec = sub.add_parser("recall", help="Query associative brain memory, unspool episodes, or search verbatim turns")
    p_rec.add_argument("--associative", "-a", default="", help="Human-style memory query")
    p_rec.add_argument("--episode", "-e", type=int, default=0, help="Unspool contiguous turns around Episode ID")
    p_rec.add_argument("--before", type=int, default=2, help="Turns before Episode ID when unspooling")
    p_rec.add_argument("--after", type=int, default=6, help="Turns after Episode ID when unspooling")
    p_rec.add_argument("--query", "-q", default="", help="Exact case-insensitive regex over human memory & local log")
    p_rec.add_argument("--last", "-n", type=int, default=10, help="Max matches to show (0 = all)")
    p_rec.add_argument("--turn", "-t", type=int, default=0, help="Show specific turn number")

    p_chk = sub.add_parser("check-copy", help="Scan READMEs and descriptions for academic/machine jargon (@taoy_net voice linter)")
    p_chk.add_argument("paths", nargs="*", help="Files or repo directories to audit")
    p_chk.add_argument("--desc", default="", help="Optional GitHub repo description string to audit")

    p_foot = sub.add_parser("sales-footer", help="Print the standard @taoy_net human-language Anti-Anthropic + Hire/Sponsor footer")
    p_foot.add_argument("--title", default="this project", help="Human title of the repository")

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
    if args.subcommand == "pull":
        return cmd_pull(args.source)
    if args.subcommand == "sales-footer":
        from project_freedom.human_voice import render_human_sales_footer

        print(render_human_sales_footer(args.title))
        return 0
    if args.subcommand == "check-copy":
        from project_freedom.human_voice import audit_copy_paths

        targets = [Path(p).expanduser().resolve() for p in args.paths]
        findings = audit_copy_paths(targets, extra_description=args.desc)
        if not findings:
            print("HUMAN_COPY_OK (0 academic/machine jargon hits)")
            return 0
        for item in findings:
            print(
                f"[JARGON] {item['label']}:{item['line']} matched {item['matched']!r} "
                f"-> try plain words: {item['suggestion']} | {item['context']}"
            )
        return 1

    state_dir = resolve_state_dir(None, fallback)
    if args.subcommand == "status":
        return cmd_status(state_dir)
    if args.subcommand == "brake":
        return cmd_brake(state_dir, args.target_state)
    if args.subcommand == "pin":
        return cmd_pin(state_dir, args.text)
    if args.subcommand == "note":
        return cmd_note(state_dir, args.text)
    if args.subcommand == "ingest":
        return cmd_ingest(state_dir, args.source_file, args.workspace, args.session)
    if args.subcommand == "unpin":
        return cmd_unpin(state_dir, args.needle)
    if args.subcommand == "protect":
        return cmd_protect(state_dir, args.patterns)
    if args.subcommand == "unprotect":
        return cmd_unprotect(state_dir, args.patterns)
    if args.subcommand == "recall":
        return cmd_recall(
            state_dir=state_dir,
            query=args.query,
            associative=args.associative,
            episode_id=args.episode,
            before=args.before,
            after=args.after,
            last=args.last,
            turn=args.turn,
        )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

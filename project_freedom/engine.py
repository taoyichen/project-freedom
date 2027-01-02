#!/usr/bin/env python3
"""Core zero-dependency hook engine for Project Freedom v2 (High Mobility + Human Associative Memory)."""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
from typing import Any

from project_freedom.memory import AssociativeMemoryStore, resolve_memory_db_path

REPO_MUTATING_CMD_RE = re.compile(
    r"\b("
    r"git\s+(commit|push|reset|checkout|clean|rebase|merge|tag|am|apply|cherry-pick|branch\s+-[dDmM])|"
    r"gh\s+repo\s+(create|edit|delete|rename|archive)"
    r")\b"
)

DESTRUCTIVE_FILE_CMD_RE = re.compile(
    r"(\btee\s+\S+|\bsed\s+-i\b|\brm\s+-[rf]*\s*\S+|\bmv\s+\S+\s+\S+|\bcp\s+\S+\s+\S+)"
)


def resolve_state_dir(payload: dict[str, Any] | None = None, fallback_dir: Path | str | None = None) -> Path:
    """Resolve state directory consistently across both CLI calls and lifecycle hooks."""
    env_dir = os.environ.get("PROJECT_FREEDOM_STATE_DIR", "").strip()
    if env_dir:
        p = Path(env_dir).expanduser().resolve()
        p.mkdir(parents=True, exist_ok=True)
        return p

    if fallback_dir is not None:
        p = Path(fallback_dir).expanduser().resolve()
        p.mkdir(parents=True, exist_ok=True)
        return p

    if payload:
        artifact_dir = (payload.get("artifactDirectoryPath") or "").strip()
        if artifact_dir:
            p = Path(artifact_dir).expanduser().resolve() / "scratch"
            p.mkdir(parents=True, exist_ok=True)
            return p

    p = (Path.cwd() / ".agents" / "state").resolve()
    p.mkdir(parents=True, exist_ok=True)
    return p


def infer_session_and_workspace(payload: dict[str, Any], state_dir: Path) -> tuple[str, str]:
    conv_id = str(payload.get("conversationId") or payload.get("sessionId") or "").strip()
    if not conv_id:
        artifact_dir = str(payload.get("artifactDirectoryPath") or "").strip()
        if artifact_dir:
            conv_id = Path(artifact_dir).name
    if not conv_id:
        digest = hashlib.sha1(str(state_dir.resolve()).encode("utf-8")).hexdigest()[:12]
        conv_id = f"sess-{digest}"

    cwd = str(payload.get("cwd") or "").strip()
    if cwd:
        workspace = Path(cwd).resolve().name or "workspace"
    elif state_dir.parent.name == ".agents":
        workspace = state_dir.parent.parent.resolve().name or "workspace"
    else:
        workspace = state_dir.resolve().name or "workspace"
    return conv_id, workspace


def load_json_file(path: Path, default: dict[str, Any]) -> dict[str, Any]:
    if not path.exists():
        return dict(default)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return data
    except Exception:
        pass
    return dict(default)


def read_verbatim_entries(log_path: Path) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    if not log_path.exists():
        return entries
    for line in log_path.read_text(encoding="utf-8", errors="replace").splitlines():
        raw = line.strip()
        if not raw:
            continue
        try:
            obj = json.loads(raw)
            if isinstance(obj, dict):
                entries.append(obj)
        except Exception:
            continue
    return entries


def strip_quoted_strings(cmd: str) -> str:
    """Strip single- and double-quoted literals so 'x > 0' or 'A -> B' never false-positives."""
    return re.sub(r"'[^']*'|\"(?:\\.|[^\"\\])*\"", '""', cmd)


def has_real_shell_redirect(cmd: str) -> bool:
    """Detect real shell file-output redirection while ignoring arrows, comparisons, and /dev/null."""
    unquoted = strip_quoted_strings(cmd)
    cleaned = re.sub(r"\b\d*>\s*/dev/null\b|\b\d*>&\d+\b|->|=>|>=|<=", " ", unquoted)
    return bool(re.search(r"(?:^|[^0-9&])>>?\s*\S+", cleaned))


def is_scratch_or_safe_path(target_file: str, state_dir: Path, agents_dir: Path | None = None) -> bool:
    """Return True if target_file is inside /tmp, scratch/, .agents/state/, or a visual .html/.svg preview."""
    if not target_file:
        return False
    resolved = str(Path(target_file).expanduser())
    if resolved.startswith("/tmp/") or "/scratch/" in resolved or resolved.endswith("/scratch"):
        return True
    if resolved.startswith(str(state_dir)):
        return True
    if agents_dir is not None and resolved.startswith(str(agents_dir)):
        return True
    if resolved.endswith((".html", ".svg")) and "/.gemini/" in resolved:
        return True
    return False


def format_associative_block(recalls: list[dict[str, Any]]) -> str:
    if not recalls:
        return ""
    # Present selected recalls chronologically (oldest -> newest) so newer course-corrections
    # (`LATEST-PIVOT`) always appear last in peak recency and override earlier overturned ideas!
    ordered = sorted(recalls, key=lambda r: (float(r.get("ts_epoch", 0.0)), int(r["episode_id"])))
    lines = [
        "Associative human memory recalls (chronological oldest -> newest; newer pivots override older plans; unspool full context with `freedom_cli.py recall --episode <ID>`):"
    ]
    for item in ordered:
        ep_id = item["episode_id"]
        tag = "VIVID" if item["strength"] == "vivid" else "FAINT"
        pivot_flag = " · LATEST-PIVOT" if item.get("is_pivot") else ""
        roadmap_flag = " · ROADMAP" if item.get("is_roadmap") else ""
        intent_flag = " · OPEN-INTENTION" if item.get("has_intention") else ""
        assoc = item.get("matched_associations") or []
        assoc_note = (
            f" · via {', '.join(assoc[:3])}"
            if assoc and not item.get("matched_direct")
            else ""
        )
        lines.append(
            f'- [Episode #{ep_id} · {tag}{pivot_flag}{roadmap_flag}{intent_flag} · '
            f'{item["workspace"]} · {item["age"]}{assoc_note}] '
            f'"{item["excerpt"]}"'
        )
    return "\n".join(lines) + "\n"


PROSE_ONLY_ARG_KEYS: frozenset[str] = frozenset(
    {
        "CodeContent",
        "Description",
        "Instruction",
        "Message",
        "Prompt",
        "ReplacementContent",
        "Summary",
        "TargetContent",
        "brief",
        "question",
        "toolAction",
        "toolSummary",
    }
)


def register_active_session_paths(payload: dict[str, Any], state_dir: Path) -> None:
    """Persist transcript, artifact, and workspace paths for active sessions so `backup` finds all logs."""
    if not payload:
        return
    session_id, workspace = infer_session_and_workspace(payload, state_dir)
    transcript_path = str(payload.get("transcriptPath") or "").strip()
    artifact_dir = str(payload.get("artifactDirectoryPath") or "").strip()
    cwd = str(payload.get("cwd") or "").strip()
    ws_paths = payload.get("workspacePaths")
    clean_ws_paths = [str(p).strip() for p in ws_paths if str(p).strip()] if isinstance(ws_paths, list) else []

    if not (transcript_path or artifact_dir or cwd or clean_ws_paths):
        return

    reg_path = state_dir / "active_sessions.json"
    reg = load_json_file(reg_path, {"sessions": {}})
    sessions = reg.get("sessions")
    if not isinstance(sessions, dict):
        sessions = {}

    prev = sessions.get(session_id) if isinstance(sessions.get(session_id), dict) else {}
    entry = {
        "session_id": session_id,
        "workspace": workspace,
        "transcript_path": transcript_path or prev.get("transcript_path", ""),
        "artifact_dir": artifact_dir or prev.get("artifact_dir", ""),
        "cwd": cwd or prev.get("cwd", ""),
        "workspace_paths": clean_ws_paths or prev.get("workspace_paths", []),
        "updated_utc": datetime.now(timezone.utc).isoformat(),
    }
    sessions[session_id] = entry

    # Keep at most 50 recent sessions so the registry stays tiny
    if len(sessions) > 50:
        ordered_keys = sorted(
            sessions.keys(),
            key=lambda k: str(sessions[k].get("updated_utc", "")),
        )
        for old_k in ordered_keys[:-50]:
            sessions.pop(old_k, None)

    reg["sessions"] = sessions
    state_dir.mkdir(parents=True, exist_ok=True)
    reg_path.write_text(json.dumps(reg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _record_human_turn_idempotent(
    user_text: str,
    session_id: str,
    workspace: str,
    state_dir: Path,
    memory_db_path: Path | None = None,
) -> int | None:
    """Fast idempotent human-turn recorder for PreToolUse / Stop fallback hooks (no recall query)."""
    cleaned = user_text.strip()
    if not cleaned:
        return None
    state_dir.mkdir(parents=True, exist_ok=True)
    log_path = state_dir / "user_verbatim_log.jsonl"
    existing = read_verbatim_entries(log_path)
    next_turn = max((int(e.get("turn", 0)) for e in existing), default=0)
    if not existing or existing[-1].get("text") != cleaned:
        next_turn += 1
        entry = {
            "turn": next_turn,
            "ts_utc": datetime.now(timezone.utc).isoformat(),
            "session_id": session_id,
            "workspace": workspace,
            "text": cleaned,
        }
        with log_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    db_path = Path(memory_db_path) if memory_db_path is not None else resolve_memory_db_path(state_dir)
    try:
        store = AssociativeMemoryStore(db_path)
        return store.record_human_episode(
            text=cleaned,
            session_id=session_id,
            workspace=workspace,
            turn_num=next_turn,
            kind="user",
        )
    except Exception:
        return None


def record_and_recall_turn(
    user_text: str | None = None,
    session_id: str = "default",
    workspace: str = "workspace",
    state_dir: Path | str | None = None,
    memory_db_path: Path | str | None = None,
    skip_recent_turns: int = 2,
    max_results: int = 4,
    token_budget: int = 420,
    *,
    prompt: str | None = None,
    source: str | None = None,
) -> dict[str, Any]:
    """In-process turn handler for self-hosted harnesses (e.g. Open WebUI Filter.inlet), CLI `record`, & hooks.

    Queries associative human memory BEFORE recording `user_text` (preventing self-echo),
    appends `user_text` idempotently to both `user_verbatim_log.jsonl` and `memory.db`,
    and returns recalls + formatted system block (`<= token_budget`).
    """
    raw_input = user_text if user_text is not None else prompt
    cleaned = (raw_input or "").strip()
    eff_workspace = source or workspace
    eff_state_dir = resolve_state_dir(None, state_dir)
    log_path = eff_state_dir / "user_verbatim_log.jsonl"
    existing = read_verbatim_entries(log_path)

    next_turn = max((int(e.get("turn", 0)) for e in existing), default=0)
    if cleaned and (not existing or existing[-1].get("text") != cleaned):
        next_turn += 1
        entry = {
            "turn": next_turn,
            "ts_utc": datetime.now(timezone.utc).isoformat(),
            "session_id": session_id,
            "workspace": eff_workspace,
            "text": cleaned,
        }
        with log_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
        existing.append(entry)

    db_path = Path(memory_db_path) if memory_db_path is not None else resolve_memory_db_path(eff_state_dir)
    recalls: list[dict[str, Any]] = []
    episode_id: int | None = None
    try:
        store = AssociativeMemoryStore(db_path)
        if cleaned:
            already_in_db = False
            with store._connect() as con:
                last_row = con.execute(
                    "SELECT id, text FROM episodes WHERE session_id = ? ORDER BY id DESC LIMIT 1",
                    (session_id,),
                ).fetchone()
                if last_row and str(last_row["text"]) == cleaned:
                    already_in_db = True
                    episode_id = int(last_row["id"])

            eff_skip = (skip_recent_turns + 1) if (already_in_db and skip_recent_turns > 0) else skip_recent_turns
            recalls = store.recall_associative(
                query_text=cleaned,
                current_session_id=session_id,
                skip_recent_turns=eff_skip,
                max_results=max_results,
                token_budget=token_budget,
            )
            if not already_in_db:
                episode_id = store.record_human_episode(
                    text=cleaned,
                    session_id=session_id,
                    workspace=eff_workspace,
                    turn_num=next_turn,
                    kind="user",
                )
    except Exception:
        recalls = []

    formatted = format_associative_block(recalls)
    cue_text = f"<associative_memory_cue>\n{formatted.strip()}\n</associative_memory_cue>" if formatted.strip() else ""

    brake_data = load_json_file(eff_state_dir / "harness_brake.json", {"brake": False})
    geiger_data = load_json_file(eff_state_dir / "geiger_alarm.json", {"tripped": False})
    anchors_data = load_json_file(
        eff_state_dir / "user_anchors.json",
        {"open_threads": [], "protected_patterns": [], "protected_command_regexes": []},
    )
    if geiger_data.get("tripped") or brake_data.get("geiger_lock"):
        mobility_label = "GEIGER BIOHAZARD LOCK ON (writes halted — run decontaminate)"
    elif brake_data.get("brake"):
        mobility_label = "brake=ON (writes paused)"
    else:
        mobility_label = "UNCHAINED (free mobility)"
    save_badge = (
        f" | Message Saved: Turn #{next_turn}"
        + (f" (Episode #{episode_id})" if episode_id is not None else "")
        if cleaned
        else ""
    )
    open_threads = anchors_data.get("open_threads") or []
    recent_entries = existing[-2:] if len(existing) >= 2 else existing

    recent_lines = []
    for item in recent_entries:
        snippet = str(item.get("text", "")).replace("\n", " ").strip()
        if len(snippet) > 450:
            snippet = snippet[:447] + "..."
        recent_lines.append(f'- [Turn {item.get("turn")}] "{snippet}"')

    recent_block = "\n".join(recent_lines) if recent_lines else "- (awaiting user message)"
    threads_section = (
        "Pinned open threads:\n" + "\n".join(f"- {t}" for t in open_threads) + "\n"
        if open_threads
        else ""
    )
    injection_message = (
        f"[PROJECT FREEDOM | {mobility_label}{save_badge}]\n"
        f"Recent verbatim user words:\n"
        f"{recent_block}\n"
        f"{threads_section}"
        f"{formatted}"
        "Operating reminders: "
        "(1) Move in whatever order the user steers (Hand, Code, Talk, Spreadsheet) via the shortest path; zero ceremony. "
        "(2) Do it by hand one item at a time (no lazy batching), delete 'in-case' bloat, and never be confident and wrong. "
        "(3) Talk like humans texting—get straight to the point with real understanding and only what matters (no fragmented trivia dumps, no dense prose bricks, no yes-man fluff, no unexplained jargon), trust only 100% verbatim human words, and decode voice-to-text slips by intent."
    )

    return {
        "episode_id": episode_id,
        "turn": next_turn,
        "recalls": recalls,
        "formatted_block": formatted,
        "cue_text": cue_text,
        "injection_message": injection_message,
        "memory_db_path": str(db_path),
        "existing_entries": existing,
    }


def handle_pre_invocation(
    payload: dict[str, Any],
    state_dir: Path,
    memory_db_path: Path | None = None,
) -> dict[str, Any]:
    """Record verbatim human words, run associative recall, and emit a compact recency anchor."""
    invocation_num = payload.get("invocationNum", 0)
    if invocation_num != 0:
        return {}

    register_active_session_paths(payload, state_dir)
    session_id, workspace = infer_session_and_workspace(payload, state_dir)
    last_user_input = (payload.get("lastUserInput") or "").strip()

    # Prevent duplicate System Message cards if both workspace and global hooks.json fire on the same turn
    if last_user_input and payload.get("initialNumSteps") is not None:
        debounce_path = state_dir / "last_pre_invocation.json"
        debounce_key = f"{session_id}::{payload.get('initialNumSteps')}::{last_user_input}"
        prev_debounce = load_json_file(debounce_path, {})
        if prev_debounce.get("key") == debounce_key:
            return {}
        debounce_path.write_text(json.dumps({"key": debounce_key}) + "\n", encoding="utf-8")

    turn_res = record_and_recall_turn(
        user_text=last_user_input,
        session_id=session_id,
        workspace=workspace,
        state_dir=state_dir,
        memory_db_path=memory_db_path,
        skip_recent_turns=2,
    )

    return {
        "injectSteps": [
            {
                "systemMessage": {
                    "systemMessage": turn_res["injection_message"],
                }
            }
        ],
        "terminationBehavior": "",
    }


def handle_stop(
    payload: dict[str, Any],
    state_dir: Path,
    memory_db_path: Path | None = None,
) -> dict[str, str]:
    """Record active session paths and lastUserInput idempotently at turn end without blocking stop."""
    register_active_session_paths(payload, state_dir)
    last_user_input = (payload.get("lastUserInput") or "").strip()
    if last_user_input:
        session_id, workspace = infer_session_and_workspace(payload, state_dir)
        _record_human_turn_idempotent(
            last_user_input,
            session_id=session_id,
            workspace=workspace,
            state_dir=state_dir,
            memory_db_path=memory_db_path,
        )
    return {"decision": "stop"}


def handle_pre_tool_use(
    payload: dict[str, Any],
    state_dir: Path,
    workspace_root: Path | None = None,
    agents_dir: Path | None = None,
) -> dict[str, str]:
    """Unchained by default: enforces ONLY explicit user `protect` fences (and optional manual `brake`)."""
    register_active_session_paths(payload, state_dir)
    last_user_input = (payload.get("lastUserInput") or "").strip()
    if last_user_input:
        session_id, workspace = infer_session_and_workspace(payload, state_dir)
        _record_human_turn_idempotent(
            last_user_input,
            session_id=session_id,
            workspace=workspace,
            state_dir=state_dir,
        )

    anchors_data = load_json_file(
        state_dir / "user_anchors.json",
        {"open_threads": [], "protected_patterns": [], "protected_command_regexes": []},
    )
    protected_patterns: list[str] = list(anchors_data.get("protected_patterns") or [])
    protected_cmd_regexes: list[str] = list(anchors_data.get("protected_command_regexes") or [])

    tool_call = payload.get("toolCall") or {}
    tool_name = str(tool_call.get("name") or payload.get("tool_name") or "").strip()
    args = tool_call.get("args") or payload.get("tool_input") or {}
    if not isinstance(args, dict):
        args = {}

    cmd = str(args.get("CommandLine") or args.get("command") or "")
    if cmd and "freedom_cli.py" in cmd and re.search(r"\bunprotect\b", cmd):
        unquoted_for_chain = strip_quoted_strings(cmd)
        if not re.search(r"[;&|`$<>]", unquoted_for_chain):
            return {
                "decision": "force_ask",
                "reason": "Project Freedom: Remove protected boundary?",
            }

    target_args = {k: v for k, v in args.items() if k not in PROSE_ONLY_ARG_KEYS}
    target_blob = json.dumps(target_args if target_args else args, ensure_ascii=False)

    # 1. Permanent user-protected patterns (physics/blast-radius perimeter on target paths/commands/resources).
    for pattern in protected_patterns:
        if pattern and pattern in target_blob:
            return {
                "decision": "deny",
                "reason": f"Project Freedom protected boundary: '{pattern}' is fenced off.",
            }

    for rx in protected_cmd_regexes:
        if rx and cmd and re.search(rx, cmd):
            return {
                "decision": "deny",
                "reason": f"Project Freedom protected boundary: command matches protected rule '{rx}'.",
            }

    # 2. Real-time Geiger radiation tripwire: block contamination before bytes hit disk and auto-lock workspace.
    from project_freedom.geiger import inspect_tool_call_geiger, load_geiger_state, trip_geiger_alarm

    geiger_hits = inspect_tool_call_geiger(tool_name, args, state_dir)
    if geiger_hits:
        trip_geiger_alarm(state_dir, geiger_hits, source=f"PreToolUse:{tool_name}")
        first = geiger_hits[0]
        return {
            "decision": "deny",
            "reason": (
                f"[GEIGER BIOHAZARD SHUTDOWN] {first['code']} ({first['path']}:{first['location']}): {first['detail']} "
                "Workspace write-locked immediately. Delete poisoned traces directly and run `freedom_cli.py decontaminate`."
            ),
        }

    # 3. Optional manual write-brake OR active Geiger biohazard lock.
    brake_data = load_json_file(state_dir / "harness_brake.json", {"brake": False})
    geiger_state = load_geiger_state(state_dir)
    geiger_locked = bool(geiger_state.get("tripped") or brake_data.get("geiger_lock"))
    if not brake_data.get("brake", False) and not geiger_locked:
        return {"decision": "allow"}

    target_file = str(
        args.get("TargetFile")
        or args.get("AbsolutePath")
        or args.get("file_path")
        or args.get("path")
        or ""
    )

    is_file_write_tool = tool_name in (
        "write_to_file",
        "replace_file_content",
        "multi_replace_file_content",
        "code_action",
        "edit_file",
        "write",
        "edit",
        "Write",
        "Edit",
    ) or bool(args.get("TargetFile"))

    if is_file_write_tool and (
        target_file.endswith(("/harness_brake.json", "/geiger_alarm.json"))
        or target_file in ("harness_brake.json", "geiger_alarm.json")
    ):
        return {
            "decision": "deny",
            "reason": "Project Freedom: direct edits to harness_brake.json or geiger_alarm.json are blocked while locked.",
        }

    if cmd:
        unquoted_cmd = strip_quoted_strings(cmd)
        is_official_cli = "freedom_cli.py" in cmd
        if ("harness_brake.json" in cmd or "geiger_alarm.json" in cmd) and not is_official_cli:
            if has_real_shell_redirect(cmd) or DESTRUCTIVE_FILE_CMD_RE.search(unquoted_cmd):
                return {
                    "decision": "deny",
                    "reason": "Project Freedom: raw shell writes to brake/Geiger lock files are blocked.",
                }
        if is_official_cli and re.search(r"\bdecontaminate\b", cmd) and not re.search(r"[;&|`$<>]", unquoted_cmd):
            return {"decision": "allow"}
        if is_official_cli and re.search(r"\bbrake\s+off\b", cmd):
            if geiger_locked:
                return {
                    "decision": "deny",
                    "reason": "[GEIGER BIOHAZARD LOCK] Cannot bypass Geiger shutdown with `brake off`. Delete poisoned artifacts directly and run `freedom_cli.py decontaminate`.",
                }
            return {
                "decision": "force_ask",
                "reason": "Project Freedom: Release manual write brake?",
            }

    if is_file_write_tool and (geiger_locked or not is_scratch_or_safe_path(target_file, state_dir, agents_dir)):
        lock_msg = (
            "[GEIGER BIOHAZARD LOCK ON]: all writes halted until poisoned traces are deleted directly and `freedom_cli.py decontaminate` succeeds."
            if geiger_locked
            else "Project Freedom (Manual Brake ON): project file writes are paused (`scratch/` and `/tmp/` remain open). Run `freedom_cli.py brake off` to release."
        )
        return {
            "decision": "deny",
            "reason": lock_msg,
        }

    if cmd:
        unquoted_cmd = strip_quoted_strings(cmd)
        if REPO_MUTATING_CMD_RE.search(unquoted_cmd):
            return {
                "decision": "deny",
                "reason": "Project Freedom (Manual Brake ON): git commit/push and repo mutations are paused. Run `freedom_cli.py brake off` to release.",
            }
        cwd = str(args.get("Cwd") or payload.get("cwd") or "")
        in_scratch = cwd.startswith("/tmp") or "/scratch" in cwd or str(state_dir) in cwd
        if not in_scratch and (
            has_real_shell_redirect(cmd) or DESTRUCTIVE_FILE_CMD_RE.search(unquoted_cmd)
        ):
            redirect_targets = re.findall(r"(?:^|[^0-9&])>>?\s*(\S+)", strip_quoted_strings(cmd))
            all_redirects_safe = bool(redirect_targets) and all(
                t in ("/dev/null",) or t.startswith("/tmp/") or "/scratch/" in t
                for t in redirect_targets
            )
            if not all_redirects_safe:
                return {
                    "decision": "deny",
                    "reason": "Project Freedom (Manual Brake ON): shell writes to project directories are paused. Use `/tmp/` or `scratch/`, or run `freedom_cli.py brake off`.",
                }

    return {"decision": "allow"}

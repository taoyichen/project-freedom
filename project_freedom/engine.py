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
    """In-process turn handler for self-hosted harnesses (e.g. Open WebUI Filter.inlet) & hooks.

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
            recalls = store.recall_associative(
                query_text=cleaned,
                current_session_id=session_id,
                skip_recent_turns=skip_recent_turns,
                max_results=max_results,
                token_budget=token_budget,
            )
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
    return {
        "episode_id": episode_id,
        "turn": next_turn,
        "recalls": recalls,
        "formatted_block": formatted,
        "cue_text": cue_text,
        "memory_db_path": str(db_path),
        "existing_entries": existing,
    }


def handle_pre_invocation(
    payload: dict[str, Any],
    state_dir: Path,
    memory_db_path: Path | None = None,
) -> dict[str, Any]:
    """Record verbatim human words, run ACT-R associative recall, and emit a compact recency anchor."""
    invocation_num = payload.get("invocationNum", 0)
    if invocation_num != 0:
        return {}

    brake_data = load_json_file(state_dir / "harness_brake.json", {"brake": False})
    anchors_data = load_json_file(
        state_dir / "user_anchors.json",
        {"open_threads": [], "protected_patterns": [], "protected_command_regexes": []},
    )

    session_id, workspace = infer_session_and_workspace(payload, state_dir)
    last_user_input = (payload.get("lastUserInput") or "").strip()
    turn_res = record_and_recall_turn(
        user_text=last_user_input,
        session_id=session_id,
        workspace=workspace,
        state_dir=state_dir,
        memory_db_path=memory_db_path,
        skip_recent_turns=2,
    )
    existing = turn_res["existing_entries"]
    recalls = turn_res["recalls"]

    mobility_label = "brake=ON (writes paused)" if brake_data.get("brake") else "UNCHAINED (free mobility)"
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
    associative_section = format_associative_block(recalls)

    msg = (
        f"[PROJECT FREEDOM | {mobility_label}]\n"
        f"Recent verbatim user words:\n"
        f"{recent_block}\n"
        f"{threads_section}"
        f"{associative_section}"
        "Operating reminders: "
        "(1) Move in whatever order the user steers (Hand, Code, Talk, Spreadsheet) via the shortest path; zero ceremony. "
        "(2) Touch live reality raw before automating, delete 'in-case' bloat, and never be confident and wrong. "
        "(3) Zero 0-bit sycophancy, zero jargon dark corners, and decode voice-to-text slips by intent."
    )

    return {
        "injectSteps": [
            {
                "systemMessage": {
                    "systemMessage": msg,
                }
            }
        ],
        "terminationBehavior": "",
    }


def handle_pre_tool_use(
    payload: dict[str, Any],
    state_dir: Path,
    workspace_root: Path | None = None,
    agents_dir: Path | None = None,
) -> dict[str, str]:
    """Unchained by default: enforces ONLY explicit user `protect` fences (and optional manual `brake`)."""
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
    args_blob = json.dumps(args, ensure_ascii=False)

    # 1. Permanent user-protected patterns (physics/blast-radius perimeter).
    for pattern in protected_patterns:
        if pattern and pattern in args_blob:
            return {
                "decision": "deny",
                "reason": f"Project Freedom protected boundary: '{pattern}' is fenced off.",
            }

    cmd = str(args.get("CommandLine") or args.get("command") or "")
    for rx in protected_cmd_regexes:
        if rx and cmd and re.search(rx, cmd):
            return {
                "decision": "deny",
                "reason": f"Project Freedom protected boundary: command matches protected rule '{rx}'.",
            }

    # 2. Optional manual write-brake (OFF by default — zero blocks during normal fluid work!).
    brake_data = load_json_file(state_dir / "harness_brake.json", {"brake": False})
    if not brake_data.get("brake", False):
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
        target_file.endswith("/harness_brake.json") or target_file == "harness_brake.json"
    ):
        return {
            "decision": "deny",
            "reason": "Project Freedom: direct edits to harness_brake.json are blocked while brake is active. Run `freedom_cli.py brake off`.",
        }

    if cmd:
        unquoted_cmd = strip_quoted_strings(cmd)
        is_official_cli = "freedom_cli.py" in cmd
        if "harness_brake.json" in cmd and not is_official_cli:
            if has_real_shell_redirect(cmd) or DESTRUCTIVE_FILE_CMD_RE.search(unquoted_cmd):
                return {
                    "decision": "deny",
                    "reason": "Project Freedom: raw shell writes to harness_brake.json are blocked. Use `freedom_cli.py brake off`.",
                }
        if is_official_cli and re.search(r"\bbrake\s+off\b", cmd):
            return {
                "decision": "force_ask",
                "reason": "Project Freedom: Release manual write brake?",
            }

    if is_file_write_tool and not is_scratch_or_safe_path(target_file, state_dir, agents_dir):
        return {
            "decision": "deny",
            "reason": "Project Freedom (Manual Brake ON): project file writes are paused (`scratch/` and `/tmp/` remain open). Run `freedom_cli.py brake off` to release.",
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

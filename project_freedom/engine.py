#!/usr/bin/env python3
"""Core zero-dependency hook engine for Project Freedom."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
from typing import Any

DEFAULT_BLOCKED_SPEC_DUMPS: tuple[str, ...] = (
    "implementation_plan.md",
    "learning_proposal.md",
)

REPO_MUTATING_CMD_RE = re.compile(
    r"\b("
    r"git\s+(commit|push|reset|checkout|clean|rebase|merge|tag|am|apply|cherry-pick|branch\s+-[dDmM])|"
    r"gh\s+repo\s+(create|edit|delete|rename|archive)"
    r")\b"
)

DESTRUCTIVE_FILE_CMD_RE = re.compile(
    r"(\btee\s+\S+|\bsed\s+-i\b|\brm\s+-[rf]*\s*\S+|\bmv\s+\S+\s+\S+|\bcp\s+\S+\s+\S+)"
)


def resolve_state_dir(payload: dict[str, Any] | None = None, fallback_dir: Path | None = None) -> Path:
    """Resolve state directory without hardcoded machine paths."""
    env_dir = os.environ.get("PROJECT_FREEDOM_STATE_DIR", "").strip()
    if env_dir:
        p = Path(env_dir).expanduser().resolve()
        p.mkdir(parents=True, exist_ok=True)
        return p

    if payload:
        artifact_dir = (payload.get("artifactDirectoryPath") or "").strip()
        if artifact_dir:
            p = Path(artifact_dir).expanduser().resolve() / "scratch"
            p.mkdir(parents=True, exist_ok=True)
            return p

    if fallback_dir is not None:
        p = fallback_dir.expanduser().resolve()
        p.mkdir(parents=True, exist_ok=True)
        return p

    p = (Path.cwd() / ".agents" / "state").resolve()
    p.mkdir(parents=True, exist_ok=True)
    return p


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


def handle_pre_invocation(payload: dict[str, Any], state_dir: Path) -> dict[str, Any]:
    """Record verbatim user words and emit a compact recency-slot attention anchor once per turn."""
    invocation_num = payload.get("invocationNum", 0)
    if invocation_num != 0:
        return {}

    log_path = state_dir / "user_verbatim_log.jsonl"
    mode_data = load_json_file(state_dir / "harness_mode.json", {"mode": "dialogue"})
    anchors_data = load_json_file(
        state_dir / "user_anchors.json",
        {"open_threads": [], "protected_patterns": [], "protected_command_regexes": []},
    )

    last_user_input = (payload.get("lastUserInput") or "").strip()
    existing = read_verbatim_entries(log_path)

    if last_user_input and (not existing or existing[-1].get("text") != last_user_input):
        next_turn = max((int(e.get("turn", 0)) for e in existing), default=0) + 1
        entry = {
            "turn": next_turn,
            "ts_utc": datetime.now(timezone.utc).isoformat(),
            "text": last_user_input,
        }
        with log_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
        existing.append(entry)

    mode = mode_data.get("mode", "dialogue")
    open_threads = anchors_data.get("open_threads") or []
    recent_entries = existing[-2:] if len(existing) >= 2 else existing

    recent_lines = []
    for item in recent_entries:
        snippet = str(item.get("text", "")).replace("\n", " ").strip()
        if len(snippet) > 450:
            snippet = snippet[:447] + "..."
        recent_lines.append(f'- [Turn {item.get("turn")}] "{snippet}"')

    recent_block = "\n".join(recent_lines) if recent_lines else "- (awaiting user message)"
    threads_block = "\n".join(f"- {t}" for t in open_threads) if open_threads else "- (none pinned)"

    msg = (
        f"[PROJECT FREEDOM ANCHOR | mode={mode}]\n"
        f"Recent verbatim user words (archived in {log_path}):\n"
        f"{recent_block}\n"
        f"Pinned open threads still in progress:\n"
        f"{threads_block}\n"
        "Checks before replying: "
        "(1) Decode voice-to-text phonetic slips by intent in context; never parrot typos literally. "
        "(2) Zero Dark Corners (Rocket Rule): wherever a request is broad or touches unfamiliar internals, "
        "explain the moving parts and real trade-offs in plain intuition first instead of silently shipping "
        "boilerplate or hiding behind jargon. "
        "(3) Ground strictly in the user's verbatim words above; discard conflicting older summaries."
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
    """Enforce permanent boundaries and the zero-false-positive Dialogue <-> Build switch."""
    try:
        (state_dir / "hook_live_check.json").write_text(
            json.dumps(
                {
                    "last_step": payload.get("stepIdx"),
                    "tool": (payload.get("toolCall") or {}).get("name") or payload.get("tool_name"),
                }
            ),
            encoding="utf-8",
        )
    except Exception:
        pass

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

    # 1. Permanent user-protected patterns (enforced in BOTH dialogue and build modes).
    for pattern in protected_patterns:
        if pattern and pattern in args_blob:
            return {
                "decision": "deny",
                "reason": f"Project Freedom hard boundary: '{pattern}' is permanently protected.",
            }

    cmd = str(args.get("CommandLine") or args.get("command") or "")
    for rx in protected_cmd_regexes:
        if rx and cmd and re.search(rx, cmd):
            return {
                "decision": "deny",
                "reason": f"Project Freedom hard boundary: command matches protected rule '{rx}'.",
            }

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

    # 2. Prevent silent model self-unlocking of harness_mode.json!
    if is_file_write_tool and (
        target_file.endswith("/harness_mode.json") or target_file == "harness_mode.json"
    ):
        return {
            "decision": "deny",
            "reason": "Project Freedom: direct edits to harness_mode.json are blocked. Run `freedom_cli.py mode build` to request 1-click user unlock.",
        }

    if cmd:
        unquoted_cmd = strip_quoted_strings(cmd)
        is_official_switcher = "freedom_cli.py" in cmd or "set_harness_mode.py" in cmd
        if "harness_mode.json" in cmd and not is_official_switcher:
            if has_real_shell_redirect(cmd) or DESTRUCTIVE_FILE_CMD_RE.search(unquoted_cmd):
                return {
                    "decision": "deny",
                    "reason": "Project Freedom: raw shell writes to harness_mode.json are blocked. Use `freedom_cli.py mode build`.",
                }
        if is_official_switcher:
            if re.search(r"\b(mode|set_harness_mode\.py)\s+build\b", cmd):
                return {
                    "decision": "force_ask",
                    "reason": "Project Freedom: Switch from DIALOGUE mode to BUILD mode (unlocking repository writes & commits)?",
                }
            return {"decision": "allow"}

    # 3. Check current mode: in BUILD mode, 100% of normal development tools run with ZERO accidental blocks!
    mode_data = load_json_file(state_dir / "harness_mode.json", {"mode": "dialogue"})
    mode = mode_data.get("mode", "dialogue")
    if mode == "build":
        return {"decision": "allow"}

    # 4. In DIALOGUE mode:
    #    - Scratch verifications (scratch/, /tmp/, .agents/state/, visual .html/.svg) & read-only tools -> ALLOW
    #    - Workspace project file edits, git commits/pushes, & long spec essay dumps -> DENY
    if is_file_write_tool:
        for spec_name in DEFAULT_BLOCKED_SPEC_DUMPS:
            if target_file.endswith("/" + spec_name) or target_file == spec_name:
                return {
                    "decision": "deny",
                    "reason": f"Project Freedom (Dialogue Mode): premature spec dump '{spec_name}' blocked while talking through intuitions.",
                }
        if not is_scratch_or_safe_path(target_file, state_dir, agents_dir):
            return {
                "decision": "deny",
                "reason": (
                    "Project Freedom (Dialogue Mode): project files are read-only while talking through intuitions. "
                    "Use scratch/ or /tmp/ for quick verifications, or run `freedom_cli.py mode build` after user approval."
                ),
            }

    if tool_name in (
        "create_github_repository",
        "fork_github_repository",
        "detach_github_repository",
    ):
        return {
            "decision": "deny",
            "reason": "Project Freedom (Dialogue Mode): repository mutations require switching to build mode (`freedom_cli.py mode build`).",
        }

    if cmd:
        unquoted_cmd = strip_quoted_strings(cmd)
        if REPO_MUTATING_CMD_RE.search(unquoted_cmd):
            return {
                "decision": "deny",
                "reason": (
                    "Project Freedom (Dialogue Mode): git commit/push and repo mutations are locked while talking. "
                    "Run `freedom_cli.py mode build` once the user approves building."
                ),
            }
        cwd = str(args.get("Cwd") or payload.get("cwd") or "")
        in_scratch = cwd.startswith("/tmp") or "/scratch" in cwd or str(state_dir) in cwd
        if not in_scratch and (
            has_real_shell_redirect(cmd) or DESTRUCTIVE_FILE_CMD_RE.search(unquoted_cmd)
        ):
            # Allow redirections explicitly aimed into /tmp/ or scratch/
            redirect_targets = re.findall(r"(?:^|[^0-9&])>>?\s*(\S+)", strip_quoted_strings(cmd))
            all_redirects_safe = bool(redirect_targets) and all(
                t in ("/dev/null",) or t.startswith("/tmp/") or "/scratch/" in t
                for t in redirect_targets
            )
            if not all_redirects_safe:
                return {
                    "decision": "deny",
                    "reason": (
                        "Project Freedom (Dialogue Mode): shell writes to project directories are locked. "
                        "Write quick verification scripts in /tmp/ or scratch/, or switch to build mode."
                    ),
                }

    return {"decision": "allow"}

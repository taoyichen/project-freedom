#!/usr/bin/env python3
"""Zero-dependency, secret-scrubbing full environment & transcript backup for Project Freedom.

Captures:
  1. Full transcripts (both human words AND full assistant/tool/step logs, transcript*.jsonl,
     Open WebUI chat tables, subagent logs, and unified session JSONL).
  2. Atomic SQLite database snapshots (`memory.db`, workspace/scratch/Open WebUI `.db`/`.sqlite`).
  3. Documents, reports, HTML explorers, and workspace artifacts.
  4. Scratch scripts, JSON ledgers, primary texts, and temporary `/tmp` work files.

Safety invariants:
  - Scrubs OAuth tokens, API keys, PATs, PEM blocks, and live secret env-var values from text files.
  - Runs `gitleaks` on the staged snapshot whenever `gitleaks` is installed.
  - Hard-refuses to upload or push to any PUBLIC GitHub repository or shared Google Drive folder.
"""

from __future__ import annotations

from datetime import datetime, timezone
import getpass
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import tarfile
import tempfile
from typing import Any
import urllib.error
import urllib.parse
import urllib.request

CHUNK_BYTES = 32 * 1024 * 1024  # 32 MiB resumable Drive upload chunks

SKIP_DIR_NAMES = {
    ".git",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    "node_modules",
    ".venv",
    "venv",
    "node-compile-cache",
    "_build",
    "deps",
    "target",
    "dist",
}

SKIP_DIR_PREFIXES = (
    "chrome-devtools-mcp-",
    "com.google.Chrome.",
    "pulse-",
    "dsh-spill-",
    "initgoogle_syslog_dir.",
    "open-webui-",
    "plug-",
    "systemd-private-",
    "tmux-",
    "torchinductor_",
    "node-addon-native-",
    "agy-browser-companion-",
    "pytest-of-",
    "freedom_stage_",
)

SKIP_FILE_EXTENSIONS = {
    ".pyc",
    ".pyo",
    ".beam",
    ".o",
    ".a",
    ".so",
    ".dylib",
    ".dll",
    ".gguf",
    ".safetensors",
    ".bin",
    ".pt",
    ".pth",
    ".onnx",
    ".whl",
    ".tar.gz",
    ".tar.zst",
    ".tgz",
    ".zip",
    ".lock",
}

SECRET_FILENAME_PATTERNS = (
    re.compile(r"^\.env(\..+)?$", re.IGNORECASE),
    re.compile(r"^\.drive_access_token$", re.IGNORECASE),
    re.compile(r"^\.webui_secret_key$", re.IGNORECASE),
    re.compile(r"client_secret.*\.json$", re.IGNORECASE),
    re.compile(r"oauth.*token.*\.json$", re.IGNORECASE),
    re.compile(r"^id_(rsa|ed25519|ecdsa)(\.pub)?$", re.IGNORECASE),
    re.compile(r"\.(pem|key|p12|pfx)$", re.IGNORECASE),
)

TOKEN_REGEXES: list[tuple[re.Pattern[str], str]] = [
    (
        re.compile(
            r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z0-9 ]*PRIVATE KEY-----"
        ),
        "[REDACTED_PRIVATE_KEY]",
    ),
    (re.compile(r"\bya29\.[A-Za-z0-9._\-]{16,}"), "[REDACTED_GOOGLE_ACCESS_TOKEN]"),
    (re.compile(r"\b1//[A-Za-z0-9._\-]{20,}"), "[REDACTED_GOOGLE_REFRESH_TOKEN]"),
    (re.compile(r"\bGOCSPX-[A-Za-z0-9._\-]{16,}"), "[REDACTED_GOOGLE_CLIENT_SECRET]"),
    (re.compile(r"\bgh[pousr]_[A-Za-z0-9_]{20,}"), "[REDACTED_GITHUB_TOKEN]"),
    (re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}"), "[REDACTED_GITHUB_PAT]"),
    (re.compile(r"\bhf_[A-Za-z0-9]{20,}"), "[REDACTED_HF_TOKEN]"),
    (re.compile(r"\brpa_[A-Za-z0-9_\-]{20,}"), "[REDACTED_RUNPOD_KEY]"),
    (re.compile(r"\bxai-[A-Za-z0-9_\-]{20,}"), "[REDACTED_XAI_KEY]"),
    (re.compile(r"\bsk-[A-Za-z0-9_\-]{20,}"), "[REDACTED_SK_KEY]"),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "[REDACTED_AWS_KEY]"),
    (
        re.compile(r"(Authorization\s*:\s*Bearer\s+)[A-Za-z0-9._\-+/=]{16,}", re.IGNORECASE),
        r"\1[REDACTED_BEARER_TOKEN]",
    ),
]

SECRET_ENV_NAME_RE = re.compile(r"(TOKEN|SECRET|PRIVATE_KEY|PASSWORD|API_KEY|CREDENTIAL)", re.IGNORECASE)

TEXT_EXTENSIONS = {
    ".md",
    ".txt",
    ".json",
    ".jsonl",
    ".py",
    ".sh",
    ".js",
    ".ts",
    ".html",
    ".css",
    ".svg",
    ".yml",
    ".yaml",
    ".toml",
    ".cfg",
    ".ini",
    ".log",
    ".smt2",
    ".jinja",
    ".sql",
    ".erl",
    ".ex",
    ".exs",
    ".hrl",
    ".rs",
    ".go",
    ".c",
    ".h",
    ".cpp",
}


def _collect_env_secret_values(environ: dict[str, str] | None = None) -> list[str]:
    env_map = environ if environ is not None else dict(os.environ)
    vals: list[str] = []
    for k, v in env_map.items():
        if SECRET_ENV_NAME_RE.search(k):
            sv = v.strip()
            if len(sv) >= 10 and sv not in ("true", "false"):
                vals.append(sv)
    return sorted(set(vals), key=len, reverse=True)


def scrub_text_secrets(text: str, extra_secrets: list[str] | None = None) -> str:
    """Redact credentials, bearer tokens, private keys, and active secret env-var values."""
    out = text
    for rx, repl in TOKEN_REGEXES:
        out = rx.sub(repl, out)
    for sv in extra_secrets or _collect_env_secret_values():
        if sv and sv in out:
            out = out.replace(sv, "[REDACTED_ENV_SECRET]")
    return out


def is_secret_filename(name: str) -> bool:
    return any(rx.search(name) for rx in SECRET_FILENAME_PATTERNS)


def should_skip_dir(dir_name: str) -> bool:
    if dir_name in SKIP_DIR_NAMES:
        return True
    low = dir_name.lower()
    if low.endswith(("-venv", "_venv", ".venv", "-wheel", "_wheel", "wheel-inspect")):
        return True
    return any(dir_name.startswith(pref) for pref in SKIP_DIR_PREFIXES)


def _is_compiled_executable(path: Path) -> bool:
    """Detect ELF / Mach-O / PE native binaries generically by magic header bytes."""
    if not os.access(path, os.X_OK):
        return False
    try:
        with path.open("rb") as fh:
            head = fh.read(4)
    except OSError:
        return False
    return head.startswith(b"\x7fELF") or head in (
        b"\xcf\xfa\xed\xfe",
        b"\xfe\xed\xfa\xcf",
        b"\xca\xfe\xba\xbe",
    )


def should_skip_file(path: Path, max_file_bytes: int) -> tuple[bool, str]:
    import stat as stat_mod

    name = path.name
    if is_secret_filename(name):
        return True, "secret_filename"
    low = name.lower()
    for ext in SKIP_FILE_EXTENSIONS:
        if low.endswith(ext):
            return True, f"binary_ext:{ext}"
    try:
        lst = path.lstat()
    except OSError:
        return True, "unreadable"
    if not stat_mod.S_ISREG(lst.st_mode):
        return True, "not_regular_file"
    if _is_compiled_executable(path):
        return True, "compiled_binary"
    if lst.st_size > max_file_bytes:
        return True, f"exceeds_max_bytes:{lst.st_size}"
    return False, ""


def copy_or_scrub_file(src: Path, dst: Path, env_secrets: list[str]) -> dict[str, Any]:
    dst.parent.mkdir(parents=True, exist_ok=True)
    ext = src.suffix.lower()
    is_text = ext in TEXT_EXTENSIONS
    raw = src.read_bytes()
    if not is_text and b"\x00" not in raw[:4096]:
        is_text = True
    scrubbed = False
    if is_text:
        decoded = raw.decode("utf-8", errors="replace")
        cleaned = scrub_text_secrets(decoded, env_secrets)
        scrubbed = cleaned != decoded
        out_bytes = cleaned.encode("utf-8")
        dst.write_bytes(out_bytes)
    else:
        out_bytes = raw
        dst.write_bytes(out_bytes)
    sha256 = hashlib.sha256(out_bytes).hexdigest()
    return {"bytes": len(out_bytes), "sha256": sha256, "scrubbed": scrubbed}


def atomic_sqlite_snapshot(src_db: Path, dst_db: Path) -> bool:
    """Create a crash-consistent online SQLite snapshot and scrub auth/secret tables in the copy."""
    if not src_db.is_file():
        return False
    dst_db.parent.mkdir(parents=True, exist_ok=True)
    if dst_db.exists():
        dst_db.unlink()
    src_conn = sqlite3.connect(f"file:{src_db}?mode=ro", uri=True, timeout=15.0)
    dst_conn = sqlite3.connect(str(dst_db), timeout=15.0)
    try:
        src_conn.backup(dst_conn)
        tables = {r[0] for r in dst_conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        sensitive_tables = ("oauth_session", "auth_session", "api_key", "auth", "vault_encrypted_credentials")
        wiped = False
        for tbl in sensitive_tables:
            if tbl in tables:
                dst_conn.execute(f'DELETE FROM "{tbl}"')
                wiped = True
        if wiped:
            dst_conn.commit()
            dst_conn.isolation_level = None
            dst_conn.execute("VACUUM")
    finally:
        dst_conn.close()
        src_conn.close()
    return True


def export_open_webui_full_chats(src_db: Path, dst_jsonl: Path, env_secrets: list[str]) -> int:
    """If an Open WebUI `webui.db` has a `chat` table, export full user+assistant transcripts."""
    if not src_db.is_file():
        return 0
    conn = sqlite3.connect(f"file:{src_db}?mode=ro", uri=True, timeout=10.0)
    count = 0
    try:
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if "chat" not in tables:
            return 0
        cols = [r[1] for r in conn.execute("PRAGMA table_info(chat)")]
        if "chat" not in cols:
            return 0
        id_col = "id" if "id" in cols else cols[0]
        title_col = "title" if "title" in cols else id_col
        rows = conn.execute(f"SELECT {id_col}, {title_col}, chat FROM chat").fetchall()
        if not rows:
            return 0
        dst_jsonl.parent.mkdir(parents=True, exist_ok=True)
        with dst_jsonl.open("w", encoding="utf-8") as fh:
            for cid, title, chat_blob in rows:
                raw_str = chat_blob if isinstance(chat_blob, str) else json.dumps(chat_blob, ensure_ascii=False)
                cleaned = scrub_text_secrets(raw_str, env_secrets)
                rec = {"chat_id": cid, "title": scrub_text_secrets(str(title), env_secrets), "chat_json": cleaned}
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
                count += 1
    except sqlite3.Error:
        return 0
    finally:
        conn.close()
    return count


def harvest_tree(
    root: Path,
    dst_root: Path,
    max_file_bytes: int,
    env_secrets: list[str],
    skipped: list[dict[str, Any]],
    copied: list[dict[str, Any]],
    sqlite_dbs: list[Path],
    owner_uid: int | None = None,
) -> None:
    if not root.exists():
        return
    for cur_dir, dirnames, filenames in os.walk(root):
        cur_p = Path(cur_dir)
        if owner_uid is not None:
            try:
                if cur_p.stat().st_uid != owner_uid:
                    dirnames[:] = []
                    continue
            except OSError:
                dirnames[:] = []
                continue
        dirnames[:] = sorted(d for d in dirnames if not should_skip_dir(d))
        for fn in sorted(filenames):
            fp = cur_p / fn
            if owner_uid is not None:
                try:
                    if fp.stat().st_uid != owner_uid:
                        continue
                except OSError:
                    continue
            if fn.endswith(("-wal", "-shm", "-journal")):
                continue
            if fp.suffix.lower() in (".db", ".sqlite", ".sqlite3"):
                sqlite_dbs.append(fp)
                continue
            skip, reason = should_skip_file(fp, max_file_bytes)
            rel = fp.relative_to(root)
            if skip:
                skipped.append({"path": str(fp), "reason": reason})
                continue
            meta = copy_or_scrub_file(fp, dst_root / rel, env_secrets)
            copied.append({"rel_path": str((dst_root / rel)), "bytes": meta["bytes"], "scrubbed": meta["scrubbed"]})


def build_full_backup_staging(
    staging_dir: Path,
    *,
    state_dir: Path,
    memory_db_path: Path,
    extra_roots: list[Path] | None = None,
    include_gemini_brain: bool = True,
    include_tmp: bool = True,
    max_file_mb: int = 35,
) -> dict[str, Any]:
    """Assemble full transcripts, DB snapshots, artifacts, scratch, and /tmp work into `staging_dir`."""
    staging_dir.mkdir(parents=True, exist_ok=True)
    max_bytes = max(1, max_file_mb) * 1024 * 1024
    env_secrets = _collect_env_secret_values()
    copied: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    discovered_dbs: list[Path] = []

    home = Path.home().resolve()
    uid = os.getuid() if hasattr(os, "getuid") else None

    # 1. Agent state & verbatim logs
    if state_dir.is_dir():
        harvest_tree(state_dir, staging_dir / "agent_state", max_bytes, env_secrets, skipped, copied, discovered_dbs)

    # 2. Brain / Artifacts / Full Step & Task Logs / Scratch / Subagents / Registered Session Transcripts
    registered_workspaces: list[Path] = [Path.cwd().resolve()]
    reg_file = state_dir / "active_sessions.json"
    if reg_file.is_file():
        try:
            reg_obj = json.loads(reg_file.read_text(encoding="utf-8"))
            sessions_map = reg_obj.get("sessions") if isinstance(reg_obj, dict) else {}
        except Exception:
            sessions_map = {}
        if isinstance(sessions_map, dict):
            for sid, sdata in sorted(sessions_map.items()):
                if not isinstance(sdata, dict):
                    continue
                safe_sid = re.sub(r"[^A-Za-z0-9._-]", "_", str(sid))[-48:] or "session"
                t_raw = str(sdata.get("transcript_path") or "").strip()
                if t_raw:
                    tp = Path(t_raw).expanduser()
                    candidates = [tp]
                    if tp.name != "transcript_full.jsonl":
                        candidates.append(tp.parent / "transcript_full.jsonl")
                    for cand in candidates:
                        if cand.is_file():
                            skip, reason = should_skip_file(cand, max_bytes)
                            if not skip:
                                meta = copy_or_scrub_file(
                                    cand,
                                    staging_dir / "transcripts" / "registered_sessions" / f"{safe_sid}_{cand.name}",
                                    env_secrets,
                                )
                                copied.append(
                                    {
                                        "rel_path": f"transcripts/registered_sessions/{safe_sid}_{cand.name}",
                                        "bytes": meta["bytes"],
                                        "scrubbed": meta["scrubbed"],
                                    }
                                )
                            else:
                                skipped.append({"path": str(cand), "reason": reason})
                a_raw = str(sdata.get("artifact_dir") or "").strip()
                if a_raw and include_gemini_brain:
                    ap = Path(a_raw).expanduser()
                    jetski_root = home / ".gemini" / "jetski" / "brain"
                    try:
                        under_jetski = ap.resolve().is_relative_to(jetski_root.resolve()) if jetski_root.exists() else False
                    except Exception:
                        under_jetski = False
                    if ap.is_dir() and not under_jetski:
                        harvest_tree(
                            ap,
                            staging_dir / "registered_artifacts" / safe_sid,
                            max_bytes,
                            env_secrets,
                            skipped,
                            copied,
                            discovered_dbs,
                        )
                c_raw = str(sdata.get("cwd") or "").strip()
                if c_raw:
                    registered_workspaces.append(Path(c_raw).expanduser().resolve())
                for wp in sdata.get("workspace_paths") or []:
                    if str(wp).strip():
                        registered_workspaces.append(Path(str(wp).strip()).expanduser().resolve())

    if include_gemini_brain:
        jetski_brain = home / ".gemini" / "jetski" / "brain"
        if jetski_brain.is_dir():
            harvest_tree(
                jetski_brain,
                staging_dir / "brain_and_transcripts",
                max_bytes,
                env_secrets,
                skipped,
                copied,
                discovered_dbs,
            )
        # Also check any ~/.gemini/antigravity* product directories (antigravity, antigravity-cli, antigravity-ide)
        gemini_root = home / ".gemini"
        if gemini_root.is_dir():
            for agy_dir in sorted(gemini_root.glob("antigravity*")):
                if agy_dir.is_dir():
                    for tf in sorted(agy_dir.rglob("*transcript*.jsonl")):
                        skip, reason = should_skip_file(tf, max_bytes)
                        if skip:
                            skipped.append({"path": str(tf), "reason": reason})
                            continue
                        rel = tf.relative_to(agy_dir)
                        meta = copy_or_scrub_file(
                            tf,
                            staging_dir / "transcripts" / agy_dir.name / rel,
                            env_secrets,
                        )
                        copied.append(
                            {
                                "rel_path": str(Path("transcripts") / agy_dir.name / rel),
                                "bytes": meta["bytes"],
                                "scrubbed": meta["scrubbed"],
                            }
                        )

    # 3. User-uploaded reference notes, generic dot-state folders, & standalone non-git home folders
    for aux_name in ("upload", ".open-webui"):
        aux_p = home / aux_name
        if aux_p.is_dir():
            harvest_tree(
                aux_p,
                staging_dir / "workspace_aux" / aux_name.lstrip("."),
                max_bytes,
                env_secrets,
                skipped,
                copied,
                discovered_dbs,
            )
    for h_item in sorted(home.iterdir()):
        if h_item.name in ("upload", ".open-webui") or should_skip_dir(h_item.name):
            continue
        if h_item.name.startswith(".") and not h_item.name.endswith("_state"):
            continue
        if not h_item.is_dir() or h_item.is_symlink():
            continue
        if (h_item / ".git").exists():
            registered_workspaces.append(h_item.resolve())
            continue
        # Skip multi-repo parent container folders (while queueing their immediate git clones for uncommitted diff check!)
        git_children = [sub for sub in sorted(h_item.iterdir()) if sub.is_dir() and (sub / ".git").exists()]
        if git_children:
            for gc in git_children:
                registered_workspaces.append(gc.resolve())
            continue
        harvest_tree(
            h_item,
            staging_dir / "workspace_aux" / h_item.name.lstrip("."),
            max_bytes,
            env_secrets,
            skipped,
            copied,
            discovered_dbs,
        )

    # 3b. Capture uncommitted git status + git diff HEAD patches across active git workspaces
    seen_git_roots: set[Path] = set()
    uncommitted_repos: list[str] = []
    for ws_cand in registered_workspaces:
        if not ws_cand.is_dir():
            continue
        top_proc = subprocess.run(
            ["git", "-C", str(ws_cand), "rev-parse", "--show-toplevel"],
            check=False,
            capture_output=True,
            text=True,
        )
        if top_proc.returncode != 0 or not top_proc.stdout.strip():
            continue
        git_root = Path(top_proc.stdout.strip()).resolve()
        if git_root in seen_git_roots:
            continue
        seen_git_roots.add(git_root)
        st_proc = subprocess.run(
            ["git", "-C", str(git_root), "status", "--porcelain"],
            check=False,
            capture_output=True,
            text=True,
        )
        if st_proc.returncode != 0 or not st_proc.stdout.strip():
            continue
        diff_proc = subprocess.run(
            ["git", "-C", str(git_root), "diff", "HEAD"],
            check=False,
            capture_output=True,
            text=True,
        )
        repo_label = "_".join(git_root.parts[-2:]).lstrip("_")
        patch_dir = staging_dir / "active_workspace_uncommitted" / repo_label
        patch_dir.mkdir(parents=True, exist_ok=True)
        (patch_dir / "git_status.txt").write_text(
            scrub_text_secrets(st_proc.stdout, env_secrets),
            encoding="utf-8",
        )
        if diff_proc.returncode == 0 and diff_proc.stdout:
            diff_txt = scrub_text_secrets(diff_proc.stdout, env_secrets)
            if len(diff_txt.encode("utf-8")) <= max_bytes:
                (patch_dir / "git_diff_HEAD.patch").write_text(diff_txt, encoding="utf-8")
        uncommitted_repos.append(repo_label)

    # 4. Temporary work files in /tmp owned by current user (never recurse into staging_dir itself!)
    staging_real = staging_dir.resolve()
    if include_tmp and Path("/tmp").is_dir():
        tmp_root = Path("/tmp")
        for item in sorted(tmp_root.iterdir()):
            if should_skip_dir(item.name):
                continue
            try:
                item_real = item.resolve()
                if item_real == staging_real or staging_real.is_relative_to(item_real):
                    continue
                if uid is not None and item.lstat().st_uid != uid:
                    continue
            except OSError:
                continue
            if item.is_dir():
                harvest_tree(
                    item,
                    staging_dir / "tmp_work" / item.name,
                    max_bytes,
                    env_secrets,
                    skipped,
                    copied,
                    discovered_dbs,
                    owner_uid=uid,
                )
            elif item.is_file():
                if item.suffix.lower() in (".db", ".sqlite", ".sqlite3"):
                    discovered_dbs.append(item)
                else:
                    skip, reason = should_skip_file(item, max_bytes)
                    if skip:
                        skipped.append({"path": str(item), "reason": reason})
                    else:
                        meta = copy_or_scrub_file(item, staging_dir / "tmp_work" / item.name, env_secrets)
                        copied.append(
                            {
                                "rel_path": str(staging_dir / "tmp_work" / item.name),
                                "bytes": meta["bytes"],
                                "scrubbed": meta["scrubbed"],
                            }
                        )

    # 5. Extra explicit directories passed by caller
    for idx, er in enumerate(extra_roots or []):
        er_p = er.expanduser().resolve()
        if er_p.is_dir():
            harvest_tree(
                er_p,
                staging_dir / "extra_roots" / f"{idx:02d}_{er_p.name}",
                max_bytes,
                env_secrets,
                skipped,
                copied,
                discovered_dbs,
            )
        elif er_p.is_file():
            copy_or_scrub_file(er_p, staging_dir / "extra_roots" / er_p.name, env_secrets)

    # 6. Atomic SQLite snapshots (including memory.db + any discovered .db/.sqlite)
    if memory_db_path.is_file() and memory_db_path not in discovered_dbs:
        discovered_dbs.insert(0, memory_db_path)

    snapshotted_dbs: list[str] = []
    owui_chat_exports = 0
    seen_real_dbs: set[Path] = set()
    for db_file in discovered_dbs:
        real_db = db_file.resolve()
        if real_db in seen_real_dbs:
            continue
        seen_real_dbs.add(real_db)
        safe_label = "_".join(real_db.parts[-3:]).lstrip("_")
        dst_snap = staging_dir / "databases" / safe_label
        try:
            if atomic_sqlite_snapshot(real_db, dst_snap):
                snapshotted_dbs.append(safe_label)
                if "webui" in real_db.name.lower():
                    owui_chat_exports += export_open_webui_full_chats(
                        real_db,
                        staging_dir / "transcripts" / f"{safe_label}_full_chats.jsonl",
                        env_secrets,
                    )
        except sqlite3.Error as exc:
            skipped.append({"path": str(real_db), "reason": f"sqlite_error:{exc}"})

    # 7. Build unified full-session transcript bundle (human episodes + assistant reports + step/task outputs)
    unified_path = staging_dir / "transcripts" / "unified_full_transcript_and_logs.jsonl"
    unified_path.parent.mkdir(parents=True, exist_ok=True)
    unified_records = 0
    with unified_path.open("w", encoding="utf-8") as ufh:
        # 7a. Human episodes from memory.db
        if memory_db_path.is_file():
            try:
                conn = sqlite3.connect(f"file:{memory_db_path}?mode=ro", uri=True)
                for row in conn.execute(
                    "SELECT id, session_id, workspace, turn_num, ts_utc, kind, text FROM episodes ORDER BY id ASC"
                ):
                    rec = {
                        "stream": "human_memory_db",
                        "episode_id": row[0],
                        "session_id": row[1],
                        "workspace": row[2],
                        "turn": row[3],
                        "ts_utc": row[4],
                        "role": row[5],
                        "content": scrub_text_secrets(str(row[6]), env_secrets),
                    }
                    ufh.write(json.dumps(rec, ensure_ascii=False) + "\n")
                    unified_records += 1
                conn.close()
            except sqlite3.Error:
                pass

        # 7b. All native transcript*.jsonl files captured across brain, registered sessions, and antigravity*
        transcript_sources: list[Path] = []
        for t_root in (staging_dir / "brain_and_transcripts", staging_dir / "transcripts"):
            if t_root.exists():
                for tj in sorted(t_root.rglob("*transcript*.jsonl")):
                    if tj != unified_path:
                        transcript_sources.append(tj)
        for tj in transcript_sources:
            for ln in tj.read_text(encoding="utf-8", errors="replace").splitlines():
                if ln.strip():
                    ufh.write(
                        json.dumps(
                            {
                                "stream": "native_transcript_jsonl",
                                "source": str(tj.relative_to(staging_dir)),
                                "raw": ln,
                            },
                            ensure_ascii=False,
                        )
                        + "\n"
                    )
                    unified_records += 1

        # 7c. Assistant deliverables/reports & full tool/task/step execution transcripts
        for art_root in (staging_dir / "brain_and_transcripts", staging_dir / "registered_artifacts"):
            if not art_root.exists():
                continue
            for md_f in sorted(art_root.rglob("*.md")):
                if "/mcp/" in str(md_f):
                    continue
                ufh.write(
                    json.dumps(
                        {
                            "stream": "assistant_artifact_md",
                            "file": str(md_f.relative_to(staging_dir)),
                            "content": md_f.read_text(encoding="utf-8", errors="replace"),
                        },
                        ensure_ascii=False,
                    )
                    + "\n"
                )
                unified_records += 1
            for log_f in sorted(art_root.rglob("*.log")) + sorted(art_root.rglob("output.txt")):
                ufh.write(
                    json.dumps(
                        {
                            "stream": "tool_execution_transcript",
                            "file": str(log_f.relative_to(staging_dir)),
                            "content": log_f.read_text(encoding="utf-8", errors="replace"),
                        },
                        ensure_ascii=False,
                    )
                    + "\n"
                )
                unified_records += 1

    manifest = {
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "user": getpass.getuser(),
        "copied_files_count": len(copied),
        "scrubbed_files_count": sum(1 for c in copied if c["scrubbed"]),
        "snapshotted_sqlite_databases": snapshotted_dbs,
        "uncommitted_git_workspaces_captured": uncommitted_repos,
        "exported_open_webui_chats": owui_chat_exports,
        "unified_transcript_records": unified_records,
        "skipped_items_count": len(skipped),
        "skipped_sample": skipped[:40],
    }
    (staging_dir / "backup_manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    redacted_gl = sanitize_staging_with_gitleaks(staging_dir)
    manifest["gitleaks_auto_redacted_hits"] = redacted_gl
    (staging_dir / "backup_manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return manifest


def _find_gitleaks_bin() -> str | None:
    gl_bin = shutil.which("gitleaks")
    if not gl_bin:
        cand = Path.home() / ".local" / "bin" / "gitleaks"
        if cand.is_file() and os.access(cand, os.X_OK):
            gl_bin = str(cand)
    return gl_bin


def sanitize_staging_with_gitleaks(target_dir: Path) -> int:
    """Use gitleaks JSON report inside a private temp dir to redact any residual secret patterns."""
    gl_bin = _find_gitleaks_bin()
    if not gl_bin:
        return 0
    total_redacted = 0
    for _pass in range(2):
        with tempfile.TemporaryDirectory(prefix="freedom_stage_gl_") as td:
            rep_path = Path(td) / "report.json"
            proc = subprocess.run(
                [
                    gl_bin,
                    "dir",
                    str(target_dir),
                    "--report-format",
                    "json",
                    "--report-path",
                    str(rep_path),
                    "--no-banner",
                ],
                check=False,
                capture_output=True,
                text=True,
            )
            if proc.returncode == 0 or not rep_path.is_file():
                break
            try:
                findings = json.loads(rep_path.read_text(encoding="utf-8"))
            except Exception:
                break
            if not findings:
                break
            by_file: dict[Path, list[tuple[str, str]]] = {}
            for item in findings:
                fpath = Path(str(item.get("File") or ""))
                sec = str(item.get("Secret") or "")
                rule = str(item.get("RuleID") or "secret")
                if fpath.is_file() and len(sec) >= 6:
                    by_file.setdefault(fpath, []).append((sec, rule))
            if not by_file:
                break
            for fpath, pairs in by_file.items():
                txt = fpath.read_text(encoding="utf-8", errors="replace")
                new_txt = txt
                for sec, rule in sorted(pairs, key=lambda r: len(r[0]), reverse=True):
                    tag = f"[REDACTED_GITLEAKS:{rule}]"
                    if sec in new_txt:
                        new_txt = new_txt.replace(sec, tag)
                        total_redacted += 1
                    esc_sec = json.dumps(sec, ensure_ascii=False)[1:-1]
                    if esc_sec and esc_sec != sec and esc_sec in new_txt:
                        new_txt = new_txt.replace(esc_sec, tag)
                        total_redacted += 1
                if new_txt != txt:
                    fpath.write_text(new_txt, encoding="utf-8")
    return total_redacted


def run_gitleaks_gate(target_dir: Path) -> None:
    """Run gitleaks secret scanner if installed; raise RuntimeError on any leak."""
    gl_bin = _find_gitleaks_bin()
    if not gl_bin:
        return
    proc = subprocess.run(
        [gl_bin, "dir", str(target_dir), "--redact", "--no-banner"],
        check=False,
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"Secret scan blocked backup (gitleaks rc={proc.returncode}):\n{proc.stdout}\n{proc.stderr}"
        )


def verify_github_repo_is_private(repo_slug: str) -> None:
    """Hard-abort if target GitHub repository is not verified 100% PRIVATE."""
    proc = subprocess.run(
        ["gh", "repo", "view", repo_slug, "--json", "nameWithOwner,isPrivate,visibility"],
        check=False,
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"Could not verify privacy of GitHub repo '{repo_slug}': {proc.stderr.strip()}")
    info = json.loads(proc.stdout)
    if info.get("isPrivate") is not True or str(info.get("visibility", "")).upper() != "PRIVATE":
        raise RuntimeError(
            f"REFUSED: GitHub repository '{repo_slug}' is NOT private ({info}). "
            "Project Freedom never backs up transcripts or data to public repositories."
        )


def push_staging_to_private_github(
    staging_dir: Path,
    repo_slug: str,
    local_clone_dir: Path | None = None,
    subdir: str = "environment_backups/latest",
) -> str:
    """Verify repo is PRIVATE, run gitleaks, sync staged backup into `subdir`, commit, and push."""
    verify_github_repo_is_private(repo_slug)
    run_gitleaks_gate(staging_dir)

    with tempfile.TemporaryDirectory() as tmp:
        if local_clone_dir is not None and (local_clone_dir / ".git").exists():
            work_repo = local_clone_dir
        else:
            work_repo = Path(tmp) / "private_backup_repo"
            subprocess.run(
                ["git", "clone", "--depth", "1", f"https://github.com/{repo_slug}.git", str(work_repo)],
                check=True,
                capture_output=True,
                text=True,
            )

        dst_sub = work_repo / subdir
        if dst_sub.exists():
            shutil.rmtree(dst_sub)
        shutil.copytree(staging_dir, dst_sub)

        run_gitleaks_gate(work_repo)
        subprocess.run(["git", "-C", str(work_repo), "add", subdir], check=True, capture_output=True, text=True)
        st = subprocess.run(
            ["git", "-C", str(work_repo), "status", "--porcelain", subdir],
            check=True,
            capture_output=True,
            text=True,
        )
        if not st.stdout.strip():
            sha = subprocess.run(
                ["git", "-C", str(work_repo), "rev-parse", "--short", "HEAD"],
                check=True,
                capture_output=True,
                text=True,
            ).stdout.strip()
            return f"unchanged@{sha}"

        ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        subprocess.run(
            [
                "git",
                "-C",
                str(work_repo),
                "commit",
                "-m",
                f"Project Freedom private snapshot ({ts})",
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        subprocess.run(["git", "-C", str(work_repo), "push", "origin", "HEAD"], check=True, capture_output=True, text=True)
        sha = subprocess.run(
            ["git", "-C", str(work_repo), "rev-parse", "--short", "HEAD"],
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
        return sha


_CACHED_WORKING_QUOTA_PROJECT: str | None = None


def _escape_drive_query_literal(value: str) -> str:
    return value.replace("\\", "\\\\").replace("'", "\\'")


def _discover_quota_project_candidates(explicit_qp: str = "") -> list[str]:
    """Build ordered quota-project candidates without ever hardcoding personal GCP project IDs."""
    candidates: list[str] = []
    first = explicit_qp.strip() or os.environ.get("GOOGLE_CLOUD_QUOTA_PROJECT", "").strip()
    if first:
        candidates.append(first)
    if _CACHED_WORKING_QUOTA_PROJECT is not None and _CACHED_WORKING_QUOTA_PROJECT not in candidates:
        candidates.append(_CACHED_WORKING_QUOTA_PROJECT)
    if "" not in candidates:
        candidates.append("")

    if shutil.which("gcloud"):
        cfg_proc = subprocess.run(
            ["gcloud", "config", "get-value", "project", "--quiet"],
            check=False,
            capture_output=True,
            text=True,
            timeout=10,
        )
        cfg_proj = cfg_proc.stdout.strip()
        if cfg_proc.returncode == 0 and cfg_proj and cfg_proj != "(unset)" and cfg_proj not in candidates:
            candidates.append(cfg_proj)

        list_proc = subprocess.run(
            [
                "gcloud",
                "projects",
                "list",
                "--filter=lifecycleState:ACTIVE",
                "--limit=8",
                "--format=value(projectId)",
                "--quiet",
            ],
            check=False,
            capture_output=True,
            text=True,
            timeout=15,
        )
        if list_proc.returncode == 0:
            for ln in list_proc.stdout.splitlines():
                pid = ln.strip()
                if pid and pid != "(unset)" and pid not in candidates:
                    candidates.append(pid)
    return candidates


def _refresh_authorized_user_json(info: dict[str, Any]) -> str:
    """Refresh an OAuth2 authorized_user JSON dict using 100% Python stdlib urllib."""
    refresh_tok = str(info.get("refresh_token") or "").strip()
    client_id = str(info.get("client_id") or "").strip()
    client_secret = str(info.get("client_secret") or "").strip()
    token_uri = str(info.get("token_uri") or "https://oauth2.googleapis.com/token").strip()
    if refresh_tok and client_id and client_secret:
        form = urllib.parse.urlencode(
            {
                "client_id": client_id,
                "client_secret": client_secret,
                "refresh_token": refresh_tok,
                "grant_type": "refresh_token",
            }
        ).encode("utf-8")
        req = urllib.request.Request(
            token_uri,
            data=form,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
            acc = str(payload.get("access_token") or "").strip()
            if acc:
                return acc
    direct_tok = str(info.get("token") or info.get("access_token") or "").strip()
    return direct_tok


def resolve_drive_access_token() -> str:
    """Resolve Google Drive OAuth bearer token from env, OAuth JSON file, keyring, or ADC without printing secrets."""
    env_tok = os.environ.get("DRIVE_ACCESS_TOKEN", "").strip()
    if env_tok:
        return env_tok

    cred_paths: list[Path] = []
    env_json = os.environ.get("GOOGLE_OAUTH_CREDENTIALS_JSON", "").strip()
    if env_json:
        cred_paths.append(Path(env_json).expanduser())
    cred_paths.append(Path.home() / ".config" / "project-freedom" / "gdrive_token.json")
    for cp in cred_paths:
        if cp.is_file():
            try:
                info = json.loads(cp.read_text(encoding="utf-8"))
                if isinstance(info, dict):
                    tok = _refresh_authorized_user_json(info)
                    if tok:
                        return tok
            except Exception:
                pass

    prev_kr = os.environ.get("PYTHON_KEYRING_BACKEND")
    os.environ["PYTHON_KEYRING_BACKEND"] = "keyrings.alt.file.PlaintextKeyring"
    try:
        import colab_cli.auth as colab_auth  # type: ignore

        raw_tok = colab_auth._get_token_from_keyring()
        if raw_tok:
            info = json.loads(raw_tok)
            if isinstance(info, dict):
                tok = _refresh_authorized_user_json(info)
                if tok:
                    info["token"] = tok
                    try:
                        colab_auth._save_token_to_keyring(json.dumps(info))
                    except Exception:
                        pass
                    return tok
    except Exception:
        pass
    finally:
        if prev_kr is None:
            os.environ.pop("PYTHON_KEYRING_BACKEND", None)
        else:
            os.environ["PYTHON_KEYRING_BACKEND"] = prev_kr

    if shutil.which("gcloud") and os.environ.get("GOOGLE_APPLICATION_CREDENTIALS", "").strip():
        adc_proc = subprocess.run(
            ["gcloud", "auth", "application-default", "print-access-token", "--quiet"],
            check=False,
            capture_output=True,
            text=True,
            timeout=10,
        )
        if adc_proc.returncode == 0 and adc_proc.stdout.strip():
            return adc_proc.stdout.strip()

    raise RuntimeError(
        "No Google Drive credentials available (set DRIVE_ACCESS_TOKEN, provide "
        "~/.config/project-freedom/gdrive_token.json, connect the gdrive CLI, or authenticate google-colab-cli)."
    )


def _drive_json(
    token: str,
    url: str,
    *,
    method: str = "GET",
    payload: dict[str, Any] | None = None,
    extra_headers: dict[str, str] | None = None,
    quota_project: str = "",
) -> tuple[dict[str, Any], dict[str, str]]:
    global _CACHED_WORKING_QUOTA_PROJECT

    candidates = _discover_quota_project_candidates(quota_project)
    last_exc: Exception | None = None

    for qp in candidates:
        headers: dict[str, str] = {"Authorization": f"Bearer {token}"}
        if qp:
            headers["X-Goog-User-Project"] = qp
        data = None
        if payload is not None:
            data = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json; charset=utf-8"
        if extra_headers:
            headers.update(extra_headers)
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                raw = resp.read()
                hdrs = {k.lower(): v for k, v in resp.headers.items()}
                _CACHED_WORKING_QUOTA_PROJECT = qp
                return (json.loads(raw.decode("utf-8")) if raw else {}), hdrs
        except urllib.error.HTTPError as exc:
            last_exc = exc
            if exc.code == 403 and len(candidates) > 1:
                continue
            raise

    if last_exc is not None:
        raise last_exc
    raise RuntimeError("Google Drive API request failed across all quota-project candidates.")


def verify_drive_item_owner_only(token: str, item_id: str, quota_project: str = "") -> dict[str, Any]:
    meta, _ = _drive_json(
        token,
        f"https://www.googleapis.com/drive/v3/files/{item_id}?fields=id,name,shared,permissions(role,type)",
        quota_project=quota_project,
    )
    if meta.get("shared") is not False:
        raise RuntimeError(f"REFUSED: Google Drive target '{meta.get('name')}' ({item_id}) has shared={meta.get('shared')}!")
    perms = meta.get("permissions") or []
    if any(p.get("role") != "owner" for p in perms):
        raise RuntimeError(f"REFUSED: Google Drive target '{meta.get('name')}' has non-owner permissions: {perms}")
    return meta


def _drive_ensure_subfolder(token: str, name: str, parent_id: str, quota_project: str = "") -> str:
    esc_name = _escape_drive_query_literal(name)
    esc_parent = _escape_drive_query_literal(parent_id)
    q = urllib.parse.urlencode(
        {
            "q": (
                f"name = '{esc_name}' and mimeType = 'application/vnd.google-apps.folder' "
                f"and '{esc_parent}' in parents and trashed = false"
            ),
            "fields": "files(id,name)",
        }
    )
    body, _ = _drive_json(token, f"https://www.googleapis.com/drive/v3/files?{q}", quota_project=quota_project)
    files = body.get("files") or []
    if files:
        fid = str(files[0]["id"])
        verify_drive_item_owner_only(token, fid, quota_project=quota_project)
        return fid
    created, _ = _drive_json(
        token,
        "https://www.googleapis.com/drive/v3/files",
        method="POST",
        payload={"name": name, "mimeType": "application/vnd.google-apps.folder", "parents": [parent_id]},
        quota_project=quota_project,
    )
    fid = str(created["id"])
    verify_drive_item_owner_only(token, fid, quota_project=quota_project)
    return fid


def _drive_upload_resumable(
    token: str,
    local_file: Path,
    parent_id: str,
    remote_name: str,
    quota_project: str = "",
) -> str:
    esc_name = _escape_drive_query_literal(remote_name)
    esc_parent = _escape_drive_query_literal(parent_id)
    q = urllib.parse.urlencode(
        {
            "q": f"name = '{esc_name}' and '{esc_parent}' in parents and trashed = false",
            "fields": "files(id,name)",
        }
    )
    existing = (
        _drive_json(token, f"https://www.googleapis.com/drive/v3/files?{q}", quota_project=quota_project)[0].get(
            "files"
        )
    ) or []
    total_size = local_file.stat().st_size
    if existing:
        init_url = f"https://www.googleapis.com/upload/drive/v3/files/{existing[0]['id']}?uploadType=resumable"
        method = "PATCH"
        meta: dict[str, Any] = {"name": remote_name}
    else:
        init_url = "https://www.googleapis.com/upload/drive/v3/files?uploadType=resumable"
        method = "POST"
        meta = {"name": remote_name, "parents": [parent_id]}

    _, hdrs = _drive_json(
        token,
        init_url,
        method=method,
        payload=meta,
        extra_headers={
            "X-Upload-Content-Type": "application/octet-stream",
            "X-Upload-Content-Length": str(total_size),
        },
        quota_project=quota_project,
    )
    session_uri = hdrs["location"]
    result_obj: dict[str, Any] = {}
    offset = 0
    with local_file.open("rb") as fh:
        while offset < total_size:
            chunk = fh.read(CHUNK_BYTES)
            end = offset + len(chunk) - 1
            req = urllib.request.Request(
                session_uri,
                data=chunk,
                headers={
                    "Content-Length": str(len(chunk)),
                    "Content-Type": "application/octet-stream",
                    "Content-Range": f"bytes {offset}-{end}/{total_size}",
                },
                method="PUT",
            )
            try:
                with urllib.request.urlopen(req, timeout=300) as resp:
                    raw = resp.read()
                    if raw:
                        result_obj = json.loads(raw.decode("utf-8"))
            except urllib.error.HTTPError as exc:
                if exc.code != 308:
                    raise
            offset += len(chunk)
    fid = str(result_obj.get("id") or (existing[0]["id"] if existing else ""))
    verify_drive_item_owner_only(token, fid, quota_project=quota_project)
    return fid


def _gdrive_cli_run(args: list[str], quota_project: str = "") -> Any:
    """Execute official `gdrive` CLI with automatic quota-project negotiation on HTTP 403."""
    global _CACHED_WORKING_QUOTA_PROJECT

    gdrive_bin = shutil.which("gdrive")
    if not gdrive_bin:
        raise RuntimeError("gdrive CLI is not installed on PATH.")
    candidates = _discover_quota_project_candidates(quota_project)
    last_err = ""
    for qp in candidates:
        cmd = [gdrive_bin]
        if qp:
            cmd.extend(["--quota_project_id", qp])
        cmd.extend(args)
        cmd.append("--json")
        proc = subprocess.run(cmd, check=False, capture_output=True, text=True, timeout=300)
        if proc.returncode == 0:
            _CACHED_WORKING_QUOTA_PROJECT = qp
            out = proc.stdout.strip()
            return json.loads(out) if out else {}
        last_err = (proc.stderr or proc.stdout).strip()
        if "403" in last_err and len(candidates) > 1:
            continue
        break
    raise RuntimeError(f"gdrive CLI command failed: {last_err}")


def _gdrive_cli_verify_owner_only(item_id: str, quota_project: str = "") -> None:
    info = _gdrive_cli_run(["readonly", "info", item_id], quota_project=quota_project)
    if isinstance(info, dict) and info.get("shared") is True:
        raise RuntimeError(f"REFUSED: Google Drive target '{info.get('name')}' ({item_id}) is shared!")
    perms = _gdrive_cli_run(["readonly", "permissions", item_id], quota_project=quota_project)
    if not isinstance(perms, list) or not perms or any(p.get("role") != "owner" for p in perms if isinstance(p, dict)):
        raise RuntimeError(f"REFUSED: Google Drive target ({item_id}) has non-owner permissions: {perms}")


def _upload_via_gdrive_cli(
    staging_dir: Path,
    tar_path: Path,
    tar_sha: str,
    ts: str,
    root_folder_id: str,
    quota_project: str = "",
) -> dict[str, Any]:
    """Fallback uploader using pre-authenticated `gdrive` CLI when no raw bearer token is configured."""
    _gdrive_cli_verify_owner_only(root_folder_id, quota_project=quota_project)
    root_children = _gdrive_cli_run(["readonly", "ls", root_folder_id, "--max", "0"], quota_project=quota_project)
    backups_fid = ""
    if isinstance(root_children, list):
        for item in root_children:
            if (
                isinstance(item, dict)
                and item.get("name") == "project_freedom_backups"
                and item.get("mimeType") == "application/vnd.google-apps.folder"
            ):
                backups_fid = str(item.get("id") or "")
                break
    if not backups_fid:
        created = _gdrive_cli_run(
            ["mutate", "mkdir", "project_freedom_backups", "--parent", root_folder_id],
            quota_project=quota_project,
        )
        backups_fid = str(created["id"])
    _gdrive_cli_verify_owner_only(backups_fid, quota_project=quota_project)

    existing_children = _gdrive_cli_run(["readonly", "ls", backups_fid, "--max", "0"], quota_project=quota_project)
    existing_by_name: dict[str, str] = {}
    if isinstance(existing_children, list):
        for item in existing_children:
            if isinstance(item, dict) and item.get("name") and item.get("id"):
                existing_by_name[str(item["name"])] = str(item["id"])

    def _put_file(local_p: Path, remote_name: str) -> str:
        tmp_named = local_p
        with tempfile.TemporaryDirectory() as ren_dir:
            if local_p.name != remote_name:
                tmp_named = Path(ren_dir) / remote_name
                shutil.copy2(local_p, tmp_named)
            if remote_name in existing_by_name:
                fid = existing_by_name[remote_name]
                _gdrive_cli_run(["mutate", "update", fid, str(tmp_named)], quota_project=quota_project)
            else:
                res = _gdrive_cli_run(
                    ["mutate", "upload", str(tmp_named), "--parent", backups_fid],
                    quota_project=quota_project,
                )
                fid = str(res["id"])
        _gdrive_cli_verify_owner_only(fid, quota_project=quota_project)
        return fid

    ts_id = _put_file(tar_path, f"freedom_full_backup_{ts}.tar.gz")
    latest_id = _put_file(tar_path, "freedom_full_backup_latest.tar.gz")
    manifest_id = _put_file(staging_dir / "backup_manifest.json", "backup_manifest_latest.json")
    return {
        "backups_folder_id": backups_fid,
        "timestamped_tar_id": ts_id,
        "latest_tar_id": latest_id,
        "manifest_id": manifest_id,
        "tar_bytes": tar_path.stat().st_size,
        "tar_sha256": tar_sha,
    }


def upload_staging_to_private_gdrive(
    staging_dir: Path,
    root_folder_id: str,
    quota_project: str = "",
) -> dict[str, Any]:
    """Verify Google Drive vault is owner-only private, tar.gz the scrubbed staging dir, and upload."""
    run_gitleaks_gate(staging_dir)
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    with tempfile.TemporaryDirectory() as tmp:
        tar_path = Path(tmp) / f"freedom_full_backup_{ts}.tar.gz"
        with tarfile.open(tar_path, "w:gz") as tf:
            tf.add(staging_dir, arcname="freedom_backup")
        tar_sha = hashlib.sha256(tar_path.read_bytes()).hexdigest()

        try:
            token = resolve_drive_access_token()
        except RuntimeError:
            if shutil.which("gdrive"):
                return _upload_via_gdrive_cli(
                    staging_dir,
                    tar_path=tar_path,
                    tar_sha=tar_sha,
                    ts=ts,
                    root_folder_id=root_folder_id,
                    quota_project=quota_project,
                )
            raise

        verify_drive_item_owner_only(token, root_folder_id, quota_project=quota_project)
        backups_fid = _drive_ensure_subfolder(
            token,
            "project_freedom_backups",
            root_folder_id,
            quota_project=quota_project,
        )
        ts_id = _drive_upload_resumable(
            token,
            tar_path,
            backups_fid,
            f"freedom_full_backup_{ts}.tar.gz",
            quota_project=quota_project,
        )
        latest_id = _drive_upload_resumable(
            token,
            tar_path,
            backups_fid,
            "freedom_full_backup_latest.tar.gz",
            quota_project=quota_project,
        )
        manifest_id = _drive_upload_resumable(
            token,
            staging_dir / "backup_manifest.json",
            backups_fid,
            "backup_manifest_latest.json",
            quota_project=quota_project,
        )
        return {
            "backups_folder_id": backups_fid,
            "timestamped_tar_id": ts_id,
            "latest_tar_id": latest_id,
            "manifest_id": manifest_id,
            "tar_bytes": tar_path.stat().st_size,
            "tar_sha256": tar_sha,
        }

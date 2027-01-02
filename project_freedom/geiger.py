"""Real-Time Geiger Shutdown Alarm & Context-Repopulation Decontamination Engine (zero dependencies).

Stops research/engineering contamination the instant it occurs (in `PreToolUse` before bytes hit disk,
or via `freedom_cli.py geiger`), engages an immediate biohazard write-lock (`geiger_alarm.json` +
`harness_brake.json`), bans "quarantine" folders in favor of direct deletion, and repopulates the agent's
live context window with clean pre-contamination verbatim human words (`memory.db`) + clean files upon
verified decontamination (`freedom_cli.py decontaminate`).
"""

from __future__ import annotations

import ast
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import shutil
from typing import Any

from project_freedom.memory import AssociativeMemoryStore, resolve_memory_db_path

SKIP_DIRS = {".git", "__pycache__", ".pytest_cache", "node_modules", ".venv", "venv", "environment_backups"}
ML_IMPORTS = {"torch", "transformers"}
NON_LEDGER_JSON_NAMES = {
    "drive_vault_manifest.json",
    "drive_vault_ids.json",
    ".created_resources.json",
    "active_pod.json",
    "last_completed_pod.json",
    "backup_manifest.json",
    "freedom_upstream.json",
    "harness_brake.json",
    "geiger_alarm.json",
    "geiger_config.json",
    "active_sessions.json",
    "last_pre_invocation.json",
    "user_anchors.json",
    "hooks.json",
    "skills.json",
    "package.json",
    "tsconfig.json",
}
NON_WEIGHT_SUFFIXES = ("Tokenizer", "TokenizerFast", "Config", "Processor", "ImageProcessor", "FeatureExtractor")
TOKEN_CAP_ARGS = {"max_new_tokens", "max_toks", "max_gen_tokens"}
FORBIDDEN_QUARANTINE_NAME_RE = re.compile(
    r"(?:^|[_/.-])(?:quarantin(?:e|ed)|data_validity_audit|quarantine_reason)(?:$|[_/.-])",
    re.IGNORECASE,
)
UNFIT_RUNTIME_CMD_RE = re.compile(
    r"(?:\bgoogle-colab-cli\b|\bcolab-cli\b|\bcolab_cli\b|colab\.research\.google\.com)",
    re.IGNORECASE,
)
PROXY_CONTRACTS: tuple[tuple[str, tuple[str, ...], str], ...] = (
    ("RUNPOD_API_KEY", ("api.runpod.io", "rest.runpod.io"), "mcp.runpod.io"),
)
MODEL_SCALE_RE = re.compile(r"\b(?P<fam>gemma|mistral|olmo|llama|qwen)[-_a-z0-9]*?(?P<size>\d+(?:\.\d+)?)\s*b\b", re.I)
GENERIC_SCALE_RE = re.compile(r"(?:^|[_/-])(?P<size>\d+(?:\.\d+)?)b(?:$|[_/-])", re.I)


def _finding(code: str, path: Path | str, loc: str | int, detail: str) -> dict[str, str]:
    return {"code": code, "path": str(path), "location": str(loc), "detail": detail}


def _expr_name(node: ast.AST) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        left = _expr_name(node.value)
        return f"{left}.{node.attr}" if left else node.attr
    return ""


def _is_test_path(path: Path) -> bool:
    name = path.name.lower()
    if name.startswith("test_") or name.endswith("_test.py"):
        return True
    return any(part in {"tests", "test", ".agents"} for part in path.parts)


def _infer_lab_root(target: Path) -> Path | None:
    if target.is_dir() and (target / "ledgers").is_dir():
        return target
    for anc in (target.parent, target.parent.parent):
        if anc.is_dir() and (anc / "ledgers").is_dir() and (anc / "scripts").is_dir():
            return anc
    return None


def _count_verified_ledgers(lab_root: Path | None) -> int:
    if lab_root is None or not (lab_root / "ledgers").is_dir():
        return 1
    return sum(
        1
        for jf in (lab_root / "ledgers").glob("*.json")
        if jf.name not in NON_LEDGER_JSON_NAMES and not jf.name.startswith(".")
    )


def audit_python_source(src: str, path: Path, lab_root: Path | None = None) -> list[dict[str, str]]:
    findings: list[dict[str, str]] = []
    if FORBIDDEN_QUARANTINE_NAME_RE.search(str(path)):
        findings.append(
            _finding(
                "QUARANTINE_FORBIDDEN",
                path,
                1,
                "Quarantine files/folders are banned—delete poisoned runs directly so zero traces contaminate context.",
            )
        )
    if _is_test_path(path):
        return findings

    try:
        tree = ast.parse(src, filename=str(path))
    except Exception:
        return findings

    imports_ml = has_http_server = flash_off = mem_eff_off = tf32_off = mutates_data = False
    weight_loaders: list[tuple[int, str, ast.Call]] = []
    hook_lines: list[int] = []
    token_gags: list[tuple[int, str]] = []
    env_reads: set[str] = set()
    url_literals: list[tuple[int, str]] = []
    loops = gen_calls = stmts = 0

    for node in ast.walk(tree):
        if isinstance(node, ast.stmt):
            stmts += 1
        if isinstance(node, ast.Import):
            for al in node.names:
                top = al.name.split(".")[0]
                if top == "colab_cli":
                    findings.append(_finding("UNFIT_RUNTIME_TARGET", path, node.lineno, "Importing `colab_cli` is blocked; run non-quantized BF16 models on dedicated HBM GPU pods."))
                imports_ml = imports_ml or (top in ML_IMPORTS)
                has_http_server = has_http_server or (al.name == "http.server")
        elif isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            top = mod.split(".")[0]
            if top == "colab_cli":
                findings.append(_finding("UNFIT_RUNTIME_TARGET", path, node.lineno, "Importing `colab_cli` is blocked; run non-quantized BF16 models on dedicated HBM GPU pods."))
            imports_ml = imports_ml or (top in ML_IMPORTS)
            has_http_server = has_http_server or (mod == "http.server")
        elif isinstance(node, (ast.For, ast.While)):
            loops += 1
        elif isinstance(node, ast.Subscript):
            if _expr_name(node.value).endswith("environ") and isinstance(node.slice, ast.Constant) and isinstance(node.slice.value, str):
                env_reads.add(node.slice.value)
        elif isinstance(node, ast.Assign):
            for tgt in node.targets:
                if _expr_name(tgt).endswith("allow_tf32") and isinstance(node.value, ast.Constant) and node.value.value is False:
                    tf32_off = True
                if isinstance(tgt, ast.Attribute) and tgt.attr == "data":
                    mutates_data = True
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            defs = list(zip(node.args.args[-len(node.args.defaults) :], node.args.defaults)) if node.args.defaults else []
            defs += [(a, d) for a, d in zip(node.args.kwonlyargs, node.args.kw_defaults) if d is not None]
            for a, d in defs:
                if a.arg in TOKEN_CAP_ARGS and isinstance(d, ast.Constant) and isinstance(d.value, int) and 4 <= d.value < 64:
                    token_gags.append((node.lineno, f"Default `{a.arg}={d.value}` in `{node.name}()` starves multi-word generation into mid-sentence cutoffs (use >= 64, or 1..3 for 1-token checks)."))
        elif isinstance(node, ast.Call):
            fn = _expr_name(node.func)
            leaf = fn.split(".")[-1]
            if (fn.endswith(("environ.get", "os.getenv")) or leaf == "getenv") and node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
                env_reads.add(node.args[0].value)
            if leaf == "enable_flash_sdp" and node.args and isinstance(node.args[0], ast.Constant) and node.args[0].value is False:
                flash_off = True
            elif leaf == "enable_mem_efficient_sdp" and node.args and isinstance(node.args[0], ast.Constant) and node.args[0].value is False:
                mem_eff_off = True
            elif leaf in {"register_forward_pre_hook", "register_forward_hook"}:
                hook_lines.append(node.lineno)
            elif leaf in {"generate", "kv_generate_batch"} or leaf.startswith("gen_"):
                gen_calls += 1
            for kw in node.keywords:
                if kw.arg in TOKEN_CAP_ARGS and isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, int) and 4 <= kw.value.value < 64:
                    token_gags.append((node.lineno, f"Call passes `{kw.arg}={kw.value.value}`, truncating prose/code mid-sentence (use >= 64, or 1..3 for 1-token checks)."))
            if isinstance(node.func, ast.Attribute) and node.func.attr in {"from_pretrained", "from_config"}:
                recv_leaf = _expr_name(node.func.value).split(".")[-1]
                if not any(recv_leaf.endswith(s) for s in NON_WEIGHT_SUFFIXES):
                    weight_loaders.append((node.lineno, node.func.attr, node))
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            s = node.value
            if "://" in s:
                url_literals.append((node.lineno, s))
                if "colab.research.google.com" in s:
                    findings.append(_finding("UNFIT_RUNTIME_TARGET", path, node.lineno, "Direct `colab.research.google.com` runtime URL blocked; use dedicated HBM GPU pods."))
            if len(s) >= 30:
                ml = re.search(r"(?:<=\s*|at\s+most\s+|max(?:imum)?\s+)(\d+)\s+lines\b", s, re.I)
                if ml and int(ml.group(1)) <= 25 and re.search(r"\b(?:zero|no|without|ban)\b[^\n]{0,25}\bcomments\b", s, re.I):
                    token_gags.append((node.lineno, f"Prompt enforces `<={ml.group(1)} lines` + zero-comments gag that induces artificial SyntaxErrors."))

    for env_var, bad_hosts, good_host in PROXY_CONTRACTS:
        if env_var in env_reads:
            for lineno, u in url_literals:
                for bh in bad_hosts:
                    if bh in u:
                        findings.append(_finding("PROXY_CREDENTIAL_HOST_MISMATCH", path, lineno, f"{env_var} is proxy-swapped only on {good_host!r}; direct requests to {bh!r} fail with HTTP 401."))

    if not imports_ml:
        return findings

    for lineno, msg in token_gags:
        findings.append(_finding("TOKEN_STARVATION_GAG", path, lineno, msg))

    if weight_loaders:
        for lineno, mname, cnode in weight_loaders:
            kw_map = {kw.arg: kw.value for kw in cnode.keywords if kw.arg}
            for qk in ("load_in_4bit", "load_in_8bit", "quantization_config"):
                if qk in kw_map and not (isinstance(kw_map[qk], ast.Constant) and kw_map[qk].value in (False, None)):
                    findings.append(_finding("KERNEL_PRECISION_DRIFT", path, lineno, f"Loader passes `{qk}` quantization; ground truth requires non-quantized `torch.bfloat16`."))
            dt_node = kw_map.get("dtype") or kw_map.get("torch_dtype")
            is_bf16 = dt_node is not None and (_expr_name(dt_node).endswith("bfloat16") or (isinstance(dt_node, ast.Constant) and str(dt_node.value).lower() == "bfloat16"))
            if not is_bf16:
                findings.append(_finding("KERNEL_PRECISION_DRIFT", path, lineno, f"`{mname}()` must pass `dtype=torch.bfloat16` (or `torch_dtype=torch.bfloat16`)."))
            at_node = kw_map.get("attn_implementation")
            if at_node is None or not (isinstance(at_node, ast.Constant) and at_node.value == "eager"):
                findings.append(_finding("KERNEL_PRECISION_DRIFT", path, lineno, f"`{mname}()` omits `attn_implementation='eager'` (SDPA/FlashAttention drift rank & activation geometry)."))
        missing = [g for ok, g in ((flash_off, "enable_flash_sdp(False)"), (mem_eff_off, "enable_mem_efficient_sdp(False)"), (tf32_off, "allow_tf32 = False")) if not ok]
        if missing:
            findings.append(_finding("KERNEL_PRECISION_DRIFT", path, weight_loaders[0][0], f"Model loader file does not disable approximate CUDA kernels: missing {', '.join(missing)}."))

    if hook_lines and mutates_data:
        findings.append(_finding("LAYER_STREAMING_HOOK", path, hook_lines[0], "Forward hook swaps `.data` mid-forward (layer-streaming shim); hold full BF16 weights natively in GPU HBM."))

    if not has_http_server and lab_root is not None and _count_verified_ledgers(lab_root) == 0:
        if stmts >= 140 and loops >= 4 and gen_calls >= 2:
            findings.append(_finding("PREMATURE_BATCH_ENGINE", path, 1, f"Script has {stmts} AST statements and {loops} loops running batch generation while `{lab_root / 'ledgers'}` has 0 verified manual probe ledgers."))

    return findings


def _is_prose_output_key(key: str, parent_key: str) -> bool:
    kl, pl = key.lower(), parent_key.lower()
    if any(b in kl for b in ("stdout", "stderr", "traceback", "err", "id", "path", "folder", "name", "status", "mode", "class", "dtype", "device", "repo")):
        return False
    return kl.endswith(("_preview", "_reply", "_output", "_response", "_completion")) or pl in {"outputs", "previews", "generations", "replies", "responses"}


def _check_truncation(text: str) -> str:
    s = text.strip()
    if len(s) < 55 or s.count(" ") < 7:
        return ""
    if re.search(r"[.!?]thought\n", s):
        return "leaked raw `thought\\n` repetition loop mid-generation"
    if s.count("```") % 2 == 1:
        return "unclosed Markdown code fence (```)"
    last_ln = s.splitlines()[-1].strip()
    if re.fullmatch(r"#{1,6}\s*", last_ln):
        return f"cut off on empty Markdown heading ({last_ln!r})"
    if s.count("(") > s.count(")") and "(" in last_ln and ")" not in last_ln:
        return f"cut off inside unclosed parenthesis ({last_ln[-40:]!r})"
    if s[-1].isalnum():
        return f"ends mid-clause without terminal punctuation (...{s[-45:]!r})"
    return ""


def audit_json_content(
    raw_text: str,
    path: Path,
    expect_models: list[str] | None = None,
) -> list[dict[str, str]]:
    findings: list[dict[str, str]] = []
    if FORBIDDEN_QUARANTINE_NAME_RE.search(str(path)):
        findings.append(
            _finding(
                "QUARANTINE_FORBIDDEN",
                path,
                "<file>",
                "Quarantine / validity-disclaimer files are banned—delete poisoned data directly instead of quarantining it.",
            )
        )
        return findings

    if path.name in NON_LEDGER_JSON_NAMES or path.name.startswith(".") or _is_test_path(path):
        return findings

    try:
        data = json.loads(raw_text)
    except Exception:
        return findings

    scales: list[tuple[str, float]] = []

    def _rec_scale(txt: str) -> None:
        hits = list(MODEL_SCALE_RE.finditer(txt))
        if hits:
            scales.extend((m.group("fam").lower(), float(m.group("size"))) for m in hits)
        else:
            scales.extend(("", float(m.group("size"))) for m in GENERIC_SCALE_RE.finditer(txt))

    _rec_scale(path.stem)

    def _walk(obj: Any, dotted: str, pkey: str) -> None:
        if isinstance(obj, dict):
            st = str(obj.get("status", "")).upper()
            invalid = obj.get("valid_repair") is False or obj.get("valid") is False or st.startswith(("INVALID", "FAILED", "ERROR"))
            if not invalid:
                if isinstance(obj.get("touched_matrices"), list) and len(obj["touched_matrices"]) == 0 and (obj.get("valid_repair") is True or obj.get("valid") is True):
                    findings.append(_finding("ZERO_EDIT_MUTATION", path, dotted or "<root>", "`touched_matrices` is empty (0 weight edits) yet marked valid."))
                if "grafted_tensors" in obj and obj.get("grafted_tensors") == 0:
                    findings.append(_finding("ZERO_EDIT_MUTATION", path, dotted or "<root>", "`grafted_tensors == 0` (silent zero-op graft matched 0 tensors)."))
                if obj.get("valid_repair") is True and "pre_score" in obj and "post_score" in obj and obj["pre_score"] == obj["post_score"]:
                    findings.append(_finding("ZERO_EDIT_MUTATION", path, dotted or "<root>", f"`pre_score == post_score == {obj['pre_score']!r}` yet marked `valid_repair=True`."))
            for k, v in obj.items():
                ks = str(k)
                _rec_scale(ks)
                cd = f"{dotted}.{ks}" if dotted else ks
                if isinstance(v, str):
                    if ks.lower() in {"model", "repo_id", "model_id", "checkpoint", "folder_name", "base_model", "post_model"}:
                        _rec_scale(v)
                    if _is_prose_output_key(ks, pkey):
                        why = _check_truncation(v)
                        if why:
                            findings.append(_finding("TRUNCATED_OUTPUT_ARTIFACT", path, cd, f"Saved generation appears truncated ({why})."))
                else:
                    _walk(v, cd, ks)
        elif isinstance(obj, list):
            for idx, item in enumerate(obj):
                _walk(item, f"{dotted}[{idx}]", pkey)

    _walk(data, "", "")

    exp: list[tuple[str, float]] = []
    for raw in expect_models or []:
        m = MODEL_SCALE_RE.search(raw)
        if m:
            exp.append((m.group("fam").lower(), float(m.group("size"))))
        elif gm := re.search(r"(\d+(?:\.\d+)?)\s*b\b", raw, re.I):
            exp.append(("", float(gm.group(1))))

    if exp and scales:
        min_exp = min(sz for _, sz in exp)
        by_fam = {f: sz for f, sz in exp if f}
        has_target = any(sz >= by_fam.get(f, min_exp) for f, sz in scales)
        down = sorted({f"{f}-{sz:g}B" if f else f"{sz:g}B" for f, sz in scales if sz < by_fam.get(f, min_exp)})
        if down and not has_target:
            findings.append(_finding("PROXY_MODEL_DOWNSHIFT", path, "<model_scale>", f"Ledger only ran smaller proxy scale {down} while expected {expect_models} (>= {min_exp:g}B)."))

    return findings


def audit_lab_paths(
    paths: list[Path],
    expect_models: list[str] | None = None,
) -> list[dict[str, str]]:
    """Scan files and directories on disk for structural contamination or forbidden quarantine folders."""
    findings: list[dict[str, str]] = []
    resolved = [Path(p).expanduser().resolve() for p in paths if Path(p).expanduser().exists()]

    files: list[Path] = []
    for root in resolved:
        if FORBIDDEN_QUARANTINE_NAME_RE.search(root.name):
            findings.append(_finding("QUARANTINE_FORBIDDEN", root, "<dir>", "Quarantine directory detected—delete poisoned artifacts directly instead of quarantining them."))
        if root.is_file():
            files.append(root)
        elif root.is_dir():
            for p in sorted(root.rglob("*")):
                rel_parts = p.relative_to(root).parts
                if any(pt in SKIP_DIRS for pt in rel_parts):
                    continue
                if any(FORBIDDEN_QUARANTINE_NAME_RE.search(pt) for pt in rel_parts):
                    findings.append(_finding("QUARANTINE_FORBIDDEN", p, "<path>", "Quarantine path detected—delete poisoned artifacts directly instead of quarantining them."))
                    continue
                if p.is_file():
                    files.append(p)

    seen: set[Path] = set()
    for fp in files:
        if fp in seen:
            continue
        seen.add(fp)
        suf = fp.suffix.lower()
        try:
            raw = fp.read_text(encoding="utf-8", errors="replace")
        except Exception:
            continue
        if suf == ".py":
            findings.extend(audit_python_source(raw, fp, lab_root=_infer_lab_root(fp)))
        elif suf == ".json":
            findings.extend(audit_json_content(raw, fp, expect_models=expect_models))
    return findings


def load_geiger_state(state_dir: Path) -> dict[str, Any]:
    alarm_path = state_dir / "geiger_alarm.json"
    if not alarm_path.is_file():
        return {"tripped": False, "violations": []}
    try:
        data = json.loads(alarm_path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return data
    except Exception:
        pass
    return {"tripped": False, "violations": []}


def load_expected_models_config(state_dir: Path) -> list[str]:
    cfg_path = state_dir / "geiger_config.json"
    if not cfg_path.is_file():
        return []
    try:
        data = json.loads(cfg_path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("expect_models"), list):
            return [str(x).strip() for x in data["expect_models"] if str(x).strip()]
    except Exception:
        pass
    return []


def trip_geiger_alarm(state_dir: Path, violations: list[dict[str, str]], source: str) -> dict[str, Any]:
    """Immediately lock workspace writes (`geiger_alarm.json` + `harness_brake.json`) upon contamination."""
    state_dir.mkdir(parents=True, exist_ok=True)
    now_iso = datetime.now(timezone.utc).isoformat()
    alarm = {
        "tripped": True,
        "tripped_utc": now_iso,
        "source": source,
        "violations": violations[:20],
    }
    (state_dir / "geiger_alarm.json").write_text(json.dumps(alarm, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (state_dir / "harness_brake.json").write_text(
        json.dumps({"brake": True, "geiger_lock": True, "reason": "GEIGER_BIOHAZARD_LOCK", "updated_utc": now_iso}, indent=2) + "\n",
        encoding="utf-8",
    )
    return alarm


def inspect_tool_call_geiger(
    tool_name: str,
    args: dict[str, Any],
    state_dir: Path,
) -> list[dict[str, str]]:
    """Inspect a `PreToolUse` tool call BEFORE execution; return violations if contaminated."""
    exp_models = load_expected_models_config(state_dir)
    target_str = str(args.get("TargetFile") or args.get("file_path") or args.get("path") or "").strip()

    if target_str:
        tp = Path(target_str).expanduser()
        if FORBIDDEN_QUARANTINE_NAME_RE.search(target_str) and not _is_test_path(tp):
            return [_finding("QUARANTINE_FORBIDDEN", tp, "<target>", "Creating quarantine files/folders is banned—delete poisoned runs directly.")]

        if tool_name in {"write_to_file", "write", "Write"} and "CodeContent" in args:
            content = str(args.get("CodeContent") or "")
            if tp.suffix.lower() == ".py":
                return audit_python_source(content, tp, lab_root=_infer_lab_root(tp))
            if tp.suffix.lower() == ".json":
                return audit_json_content(content, tp, expect_models=exp_models)

        if tool_name in {"replace_file_content", "edit_file", "edit", "Edit"} and tp.is_file() and not _is_test_path(tp):
            old_t = str(args.get("TargetContent") or "")
            new_t = str(args.get("ReplacementContent") or "")
            if old_t and tp.suffix.lower() in {".py", ".json"}:
                try:
                    cur = tp.read_text(encoding="utf-8")
                    if old_t in cur:
                        sim = cur.replace(old_t, new_t, 1)
                        if tp.suffix.lower() == ".py":
                            return audit_python_source(sim, tp, lab_root=_infer_lab_root(tp))
                        return audit_json_content(sim, tp, expect_models=exp_models)
                except Exception:
                    pass

    cmd = str(args.get("CommandLine") or args.get("command") or "").strip()
    if cmd and "freedom_cli.py" not in cmd:
        if UNFIT_RUNTIME_CMD_RE.search(cmd) and not re.search(r"\bpip\s+uninstall\b|\brm\s+-rf\b", cmd):
            return [_finding("UNFIT_RUNTIME_TARGET", "<command>", 1, "Invoking Colab runtime CLI/API is blocked by Geiger guard; use dedicated HBM GPU pods.")]
        if "RUNPOD_API_KEY" in cmd and ("api.runpod.io" in cmd or "rest.runpod.io" in cmd):
            return [_finding("PROXY_CREDENTIAL_HOST_MISMATCH", "<command>", 1, "Sending RUNPOD_API_KEY to unbound `api.runpod.io`/`rest.runpod.io` fails with HTTP 401; use `https://mcp.runpod.io/`.")]
        if re.search(r"\bmkdir\b[^\n]*_quarantin", cmd, re.IGNORECASE):
            return [_finding("QUARANTINE_FORBIDDEN", "<command>", 1, "Creating `_quarantined` folders is banned—delete poisoned data directly.")]

    return []


def decontaminate_and_repopulate_context(
    state_dir: Path,
    clean_roots: list[Path],
    purge_paths: list[Path] | None = None,
    before_episode: int = 0,
    expect_models: list[str] | None = None,
    context_tokens: int = 2400,
) -> dict[str, Any]:
    """Direct-delete poisoned targets, verify zero Geiger violations remain, unlock brake, and build clean context payload."""
    deleted: list[str] = []
    for pp in purge_paths or []:
        cand = Path(pp).expanduser().resolve()
        if cand == Path(cand.anchor) or cand == Path.home().resolve():
            raise ValueError(f"Refusing unsafe --purge root: {cand}")
        if cand.is_symlink() or cand.is_file():
            cand.unlink()
            deleted.append(str(cand))
        elif cand.is_dir():
            shutil.rmtree(cand)
            deleted.append(str(cand))

    eff_models = expect_models if expect_models else load_expected_models_config(state_dir)
    if expect_models:
        state_dir.mkdir(parents=True, exist_ok=True)
        (state_dir / "geiger_config.json").write_text(
            json.dumps({"expect_models": eff_models, "updated_utc": datetime.now(timezone.utc).isoformat()}, indent=2) + "\n",
            encoding="utf-8",
        )

    roots = [Path(r).expanduser().resolve() for r in (clean_roots or [Path.cwd()])]
    remaining = audit_lab_paths(roots, expect_models=eff_models)
    if remaining:
        trip_geiger_alarm(state_dir, remaining, source="decontaminate_verification_failed")
        return {
            "ok": False,
            "deleted": deleted,
            "remaining_violations": remaining,
            "repopulation_payload": "",
        }

    now_iso = datetime.now(timezone.utc).isoformat()
    state_dir.mkdir(parents=True, exist_ok=True)
    (state_dir / "geiger_alarm.json").write_text(
        json.dumps({"tripped": False, "cleared_utc": now_iso, "violations": []}, indent=2) + "\n",
        encoding="utf-8",
    )
    (state_dir / "harness_brake.json").write_text(
        json.dumps({"brake": False, "geiger_lock": False, "updated_utc": now_iso}, indent=2) + "\n",
        encoding="utf-8",
    )

    # Build rich Clean Context Repopulation Payload from verbatim pre-contamination human episodes + clean anchor files
    char_budget = max(1200, int(context_tokens * 4))
    sections: list[str] = [
        "=== PROJECT FREEDOM DECONTAMINATION COMPLETE & CLEAN CONTEXT REPOPULATION ===",
        f"Geiger Biohazard Lock : CLEARED ({now_iso})",
        f"Direct-Deleted Paths  : {len(deleted)}",
        f"Verified Clean Roots  : {', '.join(str(r) for r in roots)} (0 Geiger violations)",
    ]

    anchors_path = state_dir / "user_anchors.json"
    if anchors_path.is_file():
        try:
            threads = (json.loads(anchors_path.read_text(encoding="utf-8")) or {}).get("open_threads") or []
            if threads:
                sections.append("\n--- Clean Pinned Open Threads ---")
                for idx, t in enumerate(threads, 1):
                    sections.append(f"{idx}. {t}")
        except Exception:
            pass

    db_path = resolve_memory_db_path(state_dir)
    episodes_loaded = 0
    if db_path.is_file():
        store = AssociativeMemoryStore(db_path)
        with store._connect() as con:
            if before_episode > 0:
                rows = con.execute(
                    "SELECT id, turn_num, workspace, text FROM episodes WHERE id <= ? ORDER BY id DESC LIMIT 18",
                    (before_episode,),
                ).fetchall()
            else:
                rows = con.execute(
                    "SELECT id, turn_num, workspace, text FROM episodes ORDER BY id DESC LIMIT 14"
                ).fetchall()
        ep_blocks: list[str] = []
        used_chars = sum(len(s) for s in sections)
        ep_cap = int(char_budget * 0.72)
        for r in rows:
            txt = str(r["text"]).strip()
            blk = f"[Episode #{r['id']} · Turn {r['turn_num']} · {r['workspace']}]\n{txt}"
            if used_chars + len(blk) > ep_cap and ep_blocks:
                break
            ep_blocks.append(blk)
            used_chars += len(blk)
        ep_blocks.reverse()
        episodes_loaded = len(ep_blocks)
        if ep_blocks:
            bound_label = f"<= Episode #{before_episode}" if before_episode > 0 else "latest verified"
            sections.append(f"\n--- Clean Pre-Contamination Verbatim Human Ground Truth ({bound_label}, {episodes_loaded} episodes) ---")
            sections.extend(ep_blocks)

    anchor_snippets: list[str] = []
    used_chars = sum(len(s) for s in sections)
    for r in roots:
        if not r.is_dir():
            continue
        candidates: list[Path] = []
        if (r / "README.md").is_file():
            candidates.append(r / "README.md")
        for sub in ("queries", "primary_canon", "scripts"):
            sd = r / sub
            if sd.is_dir():
                candidates.extend(sorted(p for p in sd.iterdir() if p.is_file() and p.suffix in {".py", ".txt", ".md"})[:2])
        for cp in candidates:
            if used_chars >= char_budget:
                break
            try:
                head_txt = "\n".join(cp.read_text(encoding="utf-8", errors="replace").splitlines()[:24]).strip()
            except Exception:
                continue
            if head_txt:
                snip = f"[{cp.relative_to(r) if cp.is_relative_to(r) else cp.name}]\n{head_txt}"
                anchor_snippets.append(snip)
                used_chars += len(snip)

    if anchor_snippets:
        sections.append("\n--- Clean Verified Workspace Anchors & Primary Sources ---")
        sections.extend(anchor_snippets)

    payload = "\n\n".join(sections)
    return {
        "ok": True,
        "deleted": deleted,
        "episodes_repopulated": episodes_loaded,
        "remaining_violations": [],
        "repopulation_payload": payload,
    }

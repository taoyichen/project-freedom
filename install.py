#!/usr/bin/env python3
"""60-second zero-dependency installer for Project Freedom."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil

REPO_ROOT = Path(__file__).resolve().parent


def install_to_target(target_workspace: Path, initial_mode: str = "dialogue") -> Path:
    target_workspace = target_workspace.expanduser().resolve()
    agents_dir = target_workspace / ".agents"
    scripts_dir = agents_dir / "scripts"
    pkg_dst = scripts_dir / "project_freedom"
    rules_dir = agents_dir / "rules"
    skill_dir = agents_dir / "skills" / "recall-user-words"
    state_dir = agents_dir / "state"

    for d in (scripts_dir, rules_dir, skill_dir, state_dir):
        d.mkdir(parents=True, exist_ok=True)

    if pkg_dst.exists():
        shutil.rmtree(pkg_dst)
    shutil.copytree(
        REPO_ROOT / "project_freedom",
        pkg_dst,
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
    )
    shutil.copy2(REPO_ROOT / "project_freedom" / "cli.py", scripts_dir / "freedom_cli.py")
    (scripts_dir / "freedom_cli.py").chmod(0o755)

    shutil.copy2(REPO_ROOT / "templates" / "rules" / "listening-stance.md", rules_dir / "listening-stance.md")
    shutil.copy2(
        REPO_ROOT / "templates" / "skills" / "recall-user-words" / "SKILL.md",
        skill_dir / "SKILL.md",
    )

    hooks_cfg = {
        "project-freedom-user-anchor": {
            "PreInvocation": [
                {
                    "type": "command",
                    "command": "python3 ./scripts/freedom_cli.py hook-pre-invocation",
                    "timeout": 5,
                }
            ]
        },
        "project-freedom-dialogue-gate": {
            "PreToolUse": [
                {
                    "matcher": "",
                    "hooks": [
                        {
                            "type": "command",
                            "command": "python3 ./scripts/freedom_cli.py hook-pre-tool-use",
                            "timeout": 5,
                        }
                    ],
                }
            ]
        },
    }
    (agents_dir / "hooks.json").write_text(json.dumps(hooks_cfg, indent=2) + "\n", encoding="utf-8")

    # Ensure private verbatim conversation logs inside .agents/state/ are ignored by git
    (agents_dir / ".gitignore").write_text("state/\n__pycache__/\n*.pyc\n", encoding="utf-8")

    mode_file = state_dir / "harness_mode.json"
    if not mode_file.exists():
        mode_file.write_text(
            json.dumps(
                {"mode": initial_mode, "updated_utc": datetime.now(timezone.utc).isoformat()},
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )

    anchors_file = state_dir / "user_anchors.json"
    if not anchors_file.exists():
        anchors_file.write_text(
            json.dumps(
                {
                    "open_threads": [],
                    "protected_patterns": [],
                    "protected_command_regexes": [],
                },
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )

    return agents_dir


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Install Project Freedom into any workspace in under 60 seconds (zero dependencies)."
    )
    parser.add_argument(
        "--target",
        default=".",
        help="Target workspace directory (creates or updates <target>/.agents/)",
    )
    parser.add_argument(
        "--mode",
        choices=("dialogue", "build"),
        default="dialogue",
        help="Initial harness mode (default: dialogue)",
    )
    args = parser.parse_args()
    agents_dir = install_to_target(Path(args.target), initial_mode=args.mode)
    cli_rel = agents_dir / "scripts" / "freedom_cli.py"
    print(f"Project Freedom installed into: {agents_dir}")
    print(f"  Check status : python3 {cli_rel} status")
    print(f"  Pin a thread : python3 {cli_rel} pin \"My core architectural question\"")
    print(f"  Recall words : python3 {cli_rel} recall --last 10")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

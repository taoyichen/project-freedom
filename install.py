#!/usr/bin/env python3
"""60-second zero-dependency installer for Project Freedom v2 (`--link` symlink or pullable standalone)."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil

REPO_ROOT = Path(__file__).resolve().parent
DEFAULT_UPSTREAM_GIT = "https://github.com/taoyichen/project-freedom.git"


def _remove_existing(path: Path) -> None:
    if path.is_symlink() or path.is_file():
        path.unlink()
    elif path.is_dir():
        shutil.rmtree(path)


def install_to_target(
    target_workspace: Path,
    link: bool = False,
    upstream_git: str = DEFAULT_UPSTREAM_GIT,
) -> Path:
    target_workspace = target_workspace.expanduser().resolve()
    agents_dir = target_workspace / ".agents"
    scripts_dir = agents_dir / "scripts"
    pkg_dst = scripts_dir / "project_freedom"
    rules_dir = agents_dir / "rules"
    skills_root_dst = agents_dir / "skills"
    state_dir = agents_dir / "state"

    for d in (scripts_dir, rules_dir, skills_root_dst, state_dir):
        d.mkdir(parents=True, exist_ok=True)

    # Remove stale v1 listening-stance.md rule so guidelines never duplicate on upgrade
    _remove_existing(rules_dir / "listening-stance.md")

    rule_src = REPO_ROOT / "FREEDOM.md"
    skills_tpl_root = REPO_ROOT / "templates" / "skills"
    skill_sources = sorted(
        p / "SKILL.md" for p in skills_tpl_root.iterdir() if p.is_dir() and (p / "SKILL.md").is_file()
    )
    pkg_src = REPO_ROOT / "project_freedom"
    cli_src = pkg_src / "cli.py"

    _remove_existing(rules_dir / "FREEDOM.md")
    _remove_existing(pkg_dst)
    _remove_existing(scripts_dir / "freedom_cli.py")

    if link:
        (rules_dir / "FREEDOM.md").symlink_to(rule_src)
        for sk_src in skill_sources:
            sk_dst_dir = skills_root_dst / sk_src.parent.name
            sk_dst_dir.mkdir(parents=True, exist_ok=True)
            _remove_existing(sk_dst_dir / "SKILL.md")
            (sk_dst_dir / "SKILL.md").symlink_to(sk_src)
        pkg_dst.symlink_to(pkg_src, target_is_directory=True)
        # Write a thin wrapper script for freedom_cli.py so SCRIPT_DIR resolves inside <target>/.agents/scripts/
        wrapper = (
            "#!/usr/bin/env python3\n"
            "import os\n"
            "from pathlib import Path\n"
            "import sys\n"
            "SCRIPT_DIR = Path(__file__).expanduser().absolute().parent\n"
            "os.environ.setdefault('PROJECT_FREEDOM_AGENTS_DIR', str(SCRIPT_DIR.parent))\n"
            "if str(SCRIPT_DIR) not in sys.path:\n"
            "    sys.path.insert(0, str(SCRIPT_DIR))\n"
            "from project_freedom.cli import main\n"
            "if __name__ == '__main__':\n"
            "    raise SystemExit(main())\n"
        )
        (scripts_dir / "freedom_cli.py").write_text(wrapper, encoding="utf-8")
        (scripts_dir / "freedom_cli.py").chmod(0o755)
    else:
        shutil.copy2(rule_src, rules_dir / "FREEDOM.md")
        for sk_src in skill_sources:
            sk_dst_dir = skills_root_dst / sk_src.parent.name
            sk_dst_dir.mkdir(parents=True, exist_ok=True)
            _remove_existing(sk_dst_dir / "SKILL.md")
            shutil.copy2(sk_src, sk_dst_dir / "SKILL.md")
        shutil.copytree(
            pkg_src,
            pkg_dst,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
        )
        shutil.copy2(cli_src, scripts_dir / "freedom_cli.py")
        (scripts_dir / "freedom_cli.py").chmod(0o755)

    cli_script = agents_dir / "scripts" / "freedom_cli.py"
    hooks_cfg = {
        "project-freedom-memory-anchor": {
            "PreInvocation": [
                {
                    "type": "command",
                    "command": f'python3 "{cli_script}" hook-pre-invocation',
                    "timeout": 5,
                }
            ],
            "Stop": [
                {
                    "type": "command",
                    "command": f'python3 "{cli_script}" hook-stop',
                    "timeout": 5,
                }
            ],
        },
        "project-freedom-perimeter": {
            "PreToolUse": [
                {
                    "matcher": "",
                    "hooks": [
                        {
                            "type": "command",
                            "command": f'python3 "{cli_script}" hook-pre-tool-use',
                            "timeout": 5,
                        }
                    ],
                }
            ]
        },
    }
    (agents_dir / "hooks.json").write_text(json.dumps(hooks_cfg, indent=2) + "\n", encoding="utf-8")

    # When installing into user's home directory, also sync global ~/.gemini/config & ~/.gemini/skills
    # so stale v1 skill files never shadow v2 and sub-repository CWD shifts keep global hooks active.
    try:
        home_dir = Path.home().resolve()
    except Exception:
        home_dir = None
    if home_dir is None or target_workspace != home_dir:
        skills_manifest = {"entries": [{"path": ".agents/skills"}]}
        (agents_dir / "skills.json").write_text(json.dumps(skills_manifest, indent=2) + "\n", encoding="utf-8")
    else:
        gemini_dir = home_dir / ".gemini"
        if (gemini_dir / "skills").is_dir():
            for sk_src in skill_sources:
                g_skill_dir = gemini_dir / "skills" / sk_src.parent.name
                g_skill_dir.mkdir(parents=True, exist_ok=True)
                _remove_existing(g_skill_dir / "SKILL.md")
                if link:
                    (g_skill_dir / "SKILL.md").symlink_to(sk_src)
                else:
                    shutil.copy2(sk_src, g_skill_dir / "SKILL.md")
        if (gemini_dir / "config").is_dir():
            g_cfg = gemini_dir / "config"
            g_hooks_path = g_cfg / "hooks.json"
            merged_hooks: dict = {}
            if g_hooks_path.is_file():
                try:
                    loaded = json.loads(g_hooks_path.read_text(encoding="utf-8"))
                    if isinstance(loaded, dict):
                        merged_hooks = loaded
                except Exception:
                    merged_hooks = {}
            merged_hooks.update(hooks_cfg)
            g_hooks_path.write_text(json.dumps(merged_hooks, indent=2) + "\n", encoding="utf-8")
            _remove_existing(g_cfg / "GEMINI.md")
            if link:
                (g_cfg / "GEMINI.md").symlink_to(rule_src)
            else:
                shutil.copy2(rule_src, g_cfg / "GEMINI.md")

    # Never let private verbatim logs or associative SQLite databases leak into Git
    (agents_dir / ".gitignore").write_text("state/\n*.db\n*.db-wal\n*.db-shm\n__pycache__/\n*.pyc\n", encoding="utf-8")

    upstream_meta = {
        "upstream_git": upstream_git,
        "linked_source": str(REPO_ROOT) if link else "",
        "installed_utc": datetime.now(timezone.utc).isoformat(),
    }
    (agents_dir / "freedom_upstream.json").write_text(
        json.dumps(upstream_meta, indent=2) + "\n",
        encoding="utf-8",
    )

    brake_file = state_dir / "harness_brake.json"
    if not brake_file.exists():
        brake_file.write_text(
            json.dumps(
                {"brake": False, "updated_utc": datetime.now(timezone.utc).isoformat()},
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
        description="Install Project Freedom v2 into any workspace in under 60 seconds (zero dependencies)."
    )
    parser.add_argument(
        "--target",
        default=".",
        help="Target workspace directory (creates or updates <target>/.agents/)",
    )
    parser.add_argument(
        "--link",
        action="store_true",
        help="Symlink FREEDOM.md and project_freedom/ to this repo clone so one `git pull` updates all linked projects",
    )
    parser.add_argument(
        "--upstream",
        default=DEFAULT_UPSTREAM_GIT,
        help="Upstream Git URL used by `freedom_cli.py pull` in standalone installs",
    )
    args = parser.parse_args()
    agents_dir = install_to_target(Path(args.target), link=args.link, upstream_git=args.upstream)
    cli_rel = agents_dir / "scripts" / "freedom_cli.py"
    mode_desc = "symlinked (live-updating)" if args.link else "standalone (run `pull` anytime to update)"
    print(f"Project Freedom v2 installed ({mode_desc}) into: {agents_dir}")
    print(f"  Check status     : python3 {cli_rel} status")
    print(f"  Pull updates     : python3 {cli_rel} pull")
    print(f"  Associative find : python3 {cli_rel} recall --associative \"my topic\"")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

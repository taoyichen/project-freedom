#!/usr/bin/env python3
"""Comprehensive zero-dependency test suite for Project Freedom."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from install import install_to_target  # noqa: E402
from project_freedom.engine import (  # noqa: E402
    handle_pre_invocation,
    handle_pre_tool_use,
    read_verbatim_entries,
)


class ProjectFreedomTests(unittest.TestCase):
    def test_60_second_installer_and_cli_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            workspace = Path(tmp) / "demo_workspace"
            workspace.mkdir()
            agents_dir = install_to_target(workspace)

            self.assertTrue((agents_dir / "hooks.json").is_file())
            self.assertTrue((agents_dir / "rules" / "listening-stance.md").is_file())
            self.assertTrue((agents_dir / "skills" / "recall-user-words" / "SKILL.md").is_file())
            cli_path = agents_dir / "scripts" / "freedom_cli.py"
            self.assertTrue(cli_path.is_file())

            # Verify hooks.json uses valid empty-string regex catch-all (not invalid '*')
            hooks_cfg = json.loads((agents_dir / "hooks.json").read_text(encoding="utf-8"))
            matcher = hooks_cfg["project-freedom-dialogue-gate"]["PreToolUse"][0]["matcher"]
            self.assertEqual(matcher, "")

            # Pin a thread, protect a secret path, and check status output
            subprocess.run(
                [sys.executable, str(cli_path), "pin", "Pure recursive deals without entities"],
                check=True,
                capture_output=True,
                text=True,
            )
            subprocess.run(
                [sys.executable, str(cli_path), "protect", "prod-secrets/"],
                check=True,
                capture_output=True,
                text=True,
            )
            status_proc = subprocess.run(
                [sys.executable, str(cli_path), "status"],
                check=True,
                capture_output=True,
                text=True,
            )
            self.assertIn("Current Mode          : dialogue", status_proc.stdout)
            self.assertIn("Pure recursive deals without entities", status_proc.stdout)
            self.assertIn("prod-secrets/", status_proc.stdout)

    def test_pre_invocation_verbatim_recording_and_debouncing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            state_dir = Path(tmp)
            out0 = handle_pre_invocation(
                {"invocationNum": 0, "lastUserInput": "First exact user thought"},
                state_dir,
            )
            self.assertIn("injectSteps", out0)
            msg0 = out0["injectSteps"][0]["systemMessage"]["systemMessage"]
            self.assertIn("First exact user thought", msg0)
            self.assertIn("Zero Dark Corners (Rocket Rule)", msg0)

            # invocationNum > 0 inside a tool loop must return {} (no spam!)
            out1 = handle_pre_invocation(
                {"invocationNum": 1, "lastUserInput": "First exact user thought"},
                state_dir,
            )
            self.assertEqual(out1, {})

            # Second distinct user turn advances turn counter monotonically
            handle_pre_invocation(
                {"invocationNum": 0, "lastUserInput": "Second exact user steering"},
                state_dir,
            )
            entries = read_verbatim_entries(state_dir / "user_verbatim_log.jsonl")
            self.assertEqual([e["turn"] for e in entries], [1, 2])
            self.assertEqual(entries[1]["text"], "Second exact user steering")

    def test_dialogue_mode_allows_scratch_and_quoted_arrows_without_false_positives(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            state_dir = Path(tmp) / "state"
            state_dir.mkdir()
            (state_dir / "harness_mode.json").write_text('{"mode": "dialogue"}\n', encoding="utf-8")

            # 1. Scratch verification file write -> ALLOW
            res_scratch = handle_pre_tool_use(
                {
                    "toolCall": {
                        "name": "write_to_file",
                        "args": {"TargetFile": "/tmp/quick_z3_proof.py"},
                    }
                },
                state_dir,
            )
            self.assertEqual(res_scratch["decision"], "allow")

            # 2. Read-only python check with '>' and '->' inside project Cwd -> ALLOW (zero false positives!)
            res_arrow = handle_pre_tool_use(
                {
                    "toolCall": {
                        "name": "run_command",
                        "args": {
                            "CommandLine": "python3 -c 'xs=[1,2,3]; print([x for x in xs if x > 1], \"A -> B\")'",
                            "Cwd": "/workspace/my_project",
                        },
                    }
                },
                state_dir,
            )
            self.assertEqual(res_arrow["decision"], "allow")

            # 3. Running pytest with 2>&1 in project Cwd -> ALLOW
            res_pytest = handle_pre_tool_use(
                {
                    "toolCall": {
                        "name": "run_command",
                        "args": {"CommandLine": "pytest -q 2>&1", "Cwd": "/workspace/my_project"},
                    }
                },
                state_dir,
            )
            self.assertEqual(res_pytest["decision"], "allow")

            # 4. Premature edit to real project file in dialogue mode -> DENY
            res_repo_write = handle_pre_tool_use(
                {
                    "toolCall": {
                        "name": "write_to_file",
                        "args": {"TargetFile": "/workspace/my_project/src/app.py"},
                    }
                },
                state_dir,
            )
            self.assertEqual(res_repo_write["decision"], "deny")

            # 5. Real shell file overwrite into project directory -> DENY
            res_shell_write = handle_pre_tool_use(
                {
                    "toolCall": {
                        "name": "run_command",
                        "args": {
                            "CommandLine": "echo 'overwrite' > /workspace/my_project/src/app.py",
                            "Cwd": "/workspace/my_project",
                        },
                    }
                },
                state_dir,
            )
            self.assertEqual(res_shell_write["decision"], "deny")

    def test_tamper_proof_mode_switch_and_zero_accidental_denials_in_build_mode(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            state_dir = Path(tmp) / "state"
            state_dir.mkdir()
            (state_dir / "harness_mode.json").write_text('{"mode": "dialogue"}\n', encoding="utf-8")
            (state_dir / "user_anchors.json").write_text(
                json.dumps({"protected_patterns": ["vault/master.key"]}),
                encoding="utf-8",
            )

            # Agent cannot silently overwrite harness_mode.json via file write or shell redirect
            tamper_file = handle_pre_tool_use(
                {
                    "toolCall": {
                        "name": "write_to_file",
                        "args": {"TargetFile": str(state_dir / "harness_mode.json")},
                    }
                },
                state_dir,
            )
            self.assertEqual(tamper_file["decision"], "deny")

            tamper_shell = handle_pre_tool_use(
                {
                    "toolCall": {
                        "name": "run_command",
                        "args": {"CommandLine": f"echo '{{\"mode\":\"build\"}}' > {state_dir}/harness_mode.json"},
                    }
                },
                state_dir,
            )
            self.assertEqual(tamper_shell["decision"], "deny")

            # Official switcher triggers 1-click force_ask for build unlock
            unlock_ask = handle_pre_tool_use(
                {
                    "toolCall": {
                        "name": "run_command",
                        "args": {"CommandLine": "python3 ./.agents/scripts/freedom_cli.py mode build"},
                    }
                },
                state_dir,
            )
            self.assertEqual(unlock_ask["decision"], "force_ask")

            # Once unlocked to build mode, normal edits and git commits/pushes run freely
            (state_dir / "harness_mode.json").write_text('{"mode": "build"}\n', encoding="utf-8")
            build_edit = handle_pre_tool_use(
                {
                    "toolCall": {
                        "name": "write_to_file",
                        "args": {"TargetFile": "/workspace/my_project/src/app.py"},
                    }
                },
                state_dir,
            )
            self.assertEqual(build_edit["decision"], "allow")

            build_git = handle_pre_tool_use(
                {
                    "toolCall": {
                        "name": "run_command",
                        "args": {"CommandLine": "git commit -m 'ship feature' && git push"},
                    }
                },
                state_dir,
            )
            self.assertEqual(build_git["decision"], "allow")

            # Permanent protected patterns remain denied even in build mode!
            protected_hit = handle_pre_tool_use(
                {
                    "toolCall": {
                        "name": "view_file",
                        "args": {"AbsolutePath": "/workspace/vault/master.key"},
                    }
                },
                state_dir,
            )
            self.assertEqual(protected_hit["decision"], "deny")

    def test_zero_personal_paths_or_secrets_in_tracked_files(self) -> None:
        forbidden_leaks = (
            "/home/antigravity",
            "jetski_remote_agents",
            "midyear-mason",
            "gen-lang-client",
            "35.232.254.16",
            "screeps-gemma-autoresearch",
        )
        for path in REPO_ROOT.rglob("*"):
            if ".git" in path.parts or "__pycache__" in path.parts or path.name == "test_project_freedom.py":
                continue
            if path.is_file():
                content = path.read_text(encoding="utf-8", errors="replace")
                for leak in forbidden_leaks:
                    self.assertNotIn(leak, content, f"Found environment leak '{leak}' in {path}")


if __name__ == "__main__":
    unittest.main()

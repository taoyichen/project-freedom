#!/usr/bin/env python3
"""Comprehensive zero-dependency test suite for Project Freedom v2."""

from __future__ import annotations

import json
import os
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
from project_freedom.memory import AssociativeMemoryStore  # noqa: E402


class ProjectFreedomV2Tests(unittest.TestCase):
    def test_standalone_and_symlink_installer_plus_pull_sync(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)

            # 1. Symlink (`--link`) install propagates FREEDOM.md changes live and removes stale v1 rule
            linked_ws = tmp_path / "linked_workspace"
            stale_rule = linked_ws / ".agents" / "rules" / "listening-stance.md"
            stale_rule.parent.mkdir(parents=True)
            stale_rule.write_text("old v1 rule\n", encoding="utf-8")

            linked_agents = install_to_target(linked_ws, link=True)
            self.assertFalse(stale_rule.exists())
            self.assertTrue((linked_agents / "rules" / "FREEDOM.md").is_symlink())
            self.assertTrue((linked_agents / "scripts" / "project_freedom").is_symlink())
            self.assertTrue((linked_agents / "hooks.json").is_file())

            hooks_cfg = json.loads((linked_agents / "hooks.json").read_text(encoding="utf-8"))
            matcher = hooks_cfg["project-freedom-perimeter"]["PreToolUse"][0]["matcher"]
            self.assertEqual(matcher, "")

            # 2. Standalone install + CLI status, pin, note, protect, and `pull --source`
            standalone_ws = tmp_path / "standalone_workspace"
            standalone_ws.mkdir()
            agents_dir = install_to_target(standalone_ws, link=False)
            cli_path = agents_dir / "scripts" / "freedom_cli.py"
            state_dir = agents_dir / "state"
            env = dict(os.environ, PROJECT_FREEDOM_STATE_DIR=str(state_dir))

            self.assertTrue((agents_dir / "rules" / "FREEDOM.md").is_file())
            self.assertFalse((agents_dir / "rules" / "FREEDOM.md").is_symlink())

            subprocess.run(
                [sys.executable, str(cli_path), "pin", "Track in Excel first before Mainframe DB"],
                check=True,
                capture_output=True,
                text=True,
                env=env,
            )
            subprocess.run(
                [sys.executable, str(cli_path), "protect", "prod-secrets/"],
                check=True,
                capture_output=True,
                text=True,
                env=env,
            )
            status_proc = subprocess.run(
                [sys.executable, str(cli_path), "status"],
                check=True,
                capture_output=True,
                text=True,
                env=env,
            )
            self.assertIn("UNCHAINED (free mobility)", status_proc.stdout)
            self.assertIn("Track in Excel first before Mainframe DB", status_proc.stdout)
            self.assertIn("prod-secrets/", status_proc.stdout)

            # Mutate local FREEDOM.md copy, run `pull --source REPO_ROOT`, verify guideline restores while state survives
            (agents_dir / "rules" / "FREEDOM.md").write_text("outdated copy\n", encoding="utf-8")
            pull_proc = subprocess.run(
                [sys.executable, str(cli_path), "pull", "--source", str(REPO_ROOT)],
                check=True,
                capture_output=True,
                text=True,
                env=env,
            )
            self.assertIn("Synced Project Freedom files", pull_proc.stdout)
            self.assertEqual(
                (agents_dir / "rules" / "FREEDOM.md").read_text(encoding="utf-8"),
                (REPO_ROOT / "FREEDOM.md").read_text(encoding="utf-8"),
            )
            anchors_after = json.loads((state_dir / "user_anchors.json").read_text(encoding="utf-8"))
            self.assertIn("prod-secrets/", anchors_after["protected_patterns"])

    def test_unchained_default_mobility_and_protect_fences_plus_optional_brake(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            state_dir = Path(tmp) / "state"
            state_dir.mkdir()
            (state_dir / "user_anchors.json").write_text(
                json.dumps(
                    {
                        "protected_patterns": ["vault/master.key"],
                        "protected_command_regexes": [r"gcloud\s+compute\s+ssh"],
                    }
                ),
                encoding="utf-8",
            )

            # 1. Default unchained state: repo writes, shell redirects, and git pushes run freely with zero popups
            self.assertEqual(
                handle_pre_tool_use(
                    {
                        "toolCall": {
                            "name": "write_to_file",
                            "args": {"TargetFile": "/workspace/app/src/main.py"},
                        }
                    },
                    state_dir,
                )["decision"],
                "allow",
            )
            self.assertEqual(
                handle_pre_tool_use(
                    {
                        "toolCall": {
                            "name": "run_command",
                            "args": {"CommandLine": "git commit -m 'ship v2' && git push"},
                        }
                    },
                    state_dir,
                )["decision"],
                "allow",
            )

            # 2. Protected boundaries and protected command regexes are hard-denied even while unchained
            self.assertEqual(
                handle_pre_tool_use(
                    {
                        "toolCall": {
                            "name": "view_file",
                            "args": {"AbsolutePath": "/workspace/vault/master.key"},
                        }
                    },
                    state_dir,
                )["decision"],
                "deny",
            )
            self.assertEqual(
                handle_pre_tool_use(
                    {
                        "toolCall": {
                            "name": "run_command",
                            "args": {"CommandLine": "gcloud compute ssh prod-cell-tower"},
                        }
                    },
                    state_dir,
                )["decision"],
                "deny",
            )

            # 3. Optional manual write brake (`brake: true`) pauses repo edits while keeping /tmp & quoted arrows open
            (state_dir / "harness_brake.json").write_text('{"brake": true}\n', encoding="utf-8")
            self.assertEqual(
                handle_pre_tool_use(
                    {
                        "toolCall": {
                            "name": "write_to_file",
                            "args": {"TargetFile": "/workspace/app/src/main.py"},
                        }
                    },
                    state_dir,
                )["decision"],
                "deny",
            )
            self.assertEqual(
                handle_pre_tool_use(
                    {
                        "toolCall": {
                            "name": "write_to_file",
                            "args": {"TargetFile": "/tmp/probe_reality.py"},
                        }
                    },
                    state_dir,
                )["decision"],
                "allow",
            )
            self.assertEqual(
                handle_pre_tool_use(
                    {
                        "toolCall": {
                            "name": "run_command",
                            "args": {
                                "CommandLine": "python3 -c 'xs=[1,2]; print([x for x in xs if x > 1], \"A -> B\")'",
                                "Cwd": "/workspace/app",
                            },
                        }
                    },
                    state_dir,
                )["decision"],
                "allow",
            )
            # Silent tampering with harness_brake.json is blocked; official `brake off` triggers force_ask
            self.assertEqual(
                handle_pre_tool_use(
                    {
                        "toolCall": {
                            "name": "run_command",
                            "args": {"CommandLine": f"echo '{{\"brake\":false}}' > {state_dir}/harness_brake.json"},
                        }
                    },
                    state_dir,
                )["decision"],
                "deny",
            )
            self.assertEqual(
                handle_pre_tool_use(
                    {
                        "toolCall": {
                            "name": "run_command",
                            "args": {"CommandLine": "python3 ./.agents/scripts/freedom_cli.py brake off"},
                        }
                    },
                    state_dir,
                )["decision"],
                "force_ask",
            )

    def test_associative_memory_actr_spreading_zeigarnik_and_episode_unspooling(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "memory.db"
            store = AssociativeMemoryStore(db_path)
            t0 = 1_800_000_000.0

            # Episode 1: Financial credential evaluation for Canada PR
            ep1 = store.record_human_episode(
                "World Education Service charges eighteen dollars for credential evaluation for Canada residency.",
                session_id="s1",
                workspace="career",
                turn_num=1,
                now_epoch=t0,
            )
            # Episode 2: Follow-up pronoun turn right after Episode 1 (for contiguous unspooling!)
            store.record_human_episode(
                "Let's track that fee in an Excel spreadsheet by hand before touching any database.",
                session_id="s1",
                workspace="career",
                turn_num=2,
                now_epoch=t0 + 60,
            )
            # Episode 3: Bridge episode linking Halifax & Atlantic program to Canada residency
            store.record_human_episode(
                "Halifax Atlantic program offers lower immigration thresholds for Canada residency.",
                session_id="s1",
                workspace="career",
                turn_num=3,
                now_epoch=t0 + 120,
            )
            # Episode 4: Prospective open intention (Zeigarnik grocery list buried inside a multi-paragraph turn)
            ep_grocery = store.record_human_episode(
                "First paragraph discusses Breaking Into Wall Street keyboard shortcuts in Windows Parallels.\n"
                "Second paragraph: don't forget to buy organic eggs, sourdough, and oat milk from the grocery store tonight.",
                session_id="s1",
                workspace="daily",
                turn_num=4,
                now_epoch=t0 + 180,
            )

            self.assertIsNotNone(ep1)
            self.assertIsNotNone(ep_grocery)

            # 1. Cross-episode 1-hop spreading activation: query mentions "Halifax" (never "World Education Service"!)
            # Episode 3 matches "halifax" directly, AND Episode 1 surfaces via `halifax -> canada / residency`!
            spread_hits = store.recall_associative(
                "Planning my move to Halifax next semester",
                current_session_id="s2",
                skip_recent_turns=0,
                now_epoch=t0 + 600,
            )
            recalled_ids = [h["episode_id"] for h in spread_hits]
            self.assertIn(ep1, recalled_ids, f"Expected 1-hop spread to surface Episode #1, got {spread_hits}")
            ep1_hit = next(h for h in spread_hits if h["episode_id"] == ep1)
            self.assertEqual(ep1_hit["matched_direct"], [])
            self.assertTrue(any(a.startswith("halifax->") for a in ep1_hit["matched_associations"]))

            # 2. Resonance-centered excerpt + Zeigarnik open-intention recall on Paragraph 2 groceries
            groc_hits = store.recall_associative(
                "Talking about cooking dinner and picking up groceries",
                current_session_id="s2",
                skip_recent_turns=0,
                now_epoch=t0 + 600,
            )
            self.assertTrue(any(h["episode_id"] == ep_grocery for h in groc_hits))
            g_hit = next(h for h in groc_hits if h["episode_id"] == ep_grocery)
            self.assertTrue(g_hit["has_intention"])
            self.assertIn("organic eggs", g_hit["excerpt"])

            # 3. Contiguous episode unspooling recovers pronoun-linked Turn 2 ("that fee in an Excel spreadsheet")
            chain = store.unspool_episode(int(ep1), before=1, after=2, now_epoch=t0 + 700)
            self.assertEqual([c["turn_num"] for c in chain], [1, 2, 3])
            self.assertIn("Excel spreadsheet", chain[1]["text"])

            # 4. ACT-R passive decay + retrieval reinforcement (zero manual forget/GC):
            # Two identical-specificity memories recorded 30 days ago; only `ep_reinforced` gets recalled repeatedly.
            old_ts = t0 - 30 * 86400
            ep_faded = store.record_human_episode(
                "Experimental quantum lattice benchmark alpha configuration.",
                session_id="s_old1",
                workspace="lab",
                turn_num=1,
                now_epoch=old_ts,
            )
            ep_reinforced = store.record_human_episode(
                "Experimental quantum lattice benchmark beta configuration.",
                session_id="s_old2",
                workspace="lab",
                turn_num=1,
                now_epoch=old_ts,
            )
            assert ep_faded is not None and ep_reinforced is not None
            # Reinforce beta via deliberate unspooling pulses near current time
            store.unspool_episode(ep_reinforced, now_epoch=t0 + 500)
            store.unspool_episode(ep_reinforced, now_epoch=t0 + 590)

            decay_hits = store.recall_associative(
                "quantum lattice benchmark",
                current_session_id="s2",
                skip_recent_turns=0,
                now_epoch=t0 + 600,
            )
            self.assertGreaterEqual(len(decay_hits), 2)
            self.assertEqual(decay_hits[0]["episode_id"], ep_reinforced)
            self.assertGreater(decay_hits[0]["activation"], decay_hits[1]["activation"])

            # 5. Unrelated small-talk returns zero recalls (zero context pollution)
            self.assertEqual(
                store.recall_associative("Hello good morning 2 + 2", current_session_id="s2", skip_recent_turns=0),
                [],
            )

            # 6. Strict working-memory token budget ceiling even when 40 episodes match
            for k in range(40):
                store.record_human_episode(
                    f"Runpod llama server native context profile experiment number {k} with flash attention disabled. " * 4,
                    session_id=f"bulk_{k}",
                    workspace="gemma",
                    turn_num=1,
                    now_epoch=t0 + 610 + k,
                )
            capped = store.recall_associative(
                "Runpod llama server flash attention disabled",
                current_session_id="s_new",
                skip_recent_turns=0,
                now_epoch=t0 + 900,
                token_budget=260,
            )
            est_total = sum(max(12, len(h["excerpt"]) // 4 + 16) for h in capped)
            self.assertLessEqual(len(capped), 4)
            self.assertLessEqual(est_total, 290)

    def test_pre_invocation_integrates_verbatim_log_and_associative_recall_with_debouncing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            state_dir = Path(tmp) / "state"
            state_dir.mkdir()
            db_path = state_dir / "memory.db"

            # Seed an earlier session memory
            handle_pre_invocation(
                {
                    "invocationNum": 0,
                    "conversationId": "earlier-chat",
                    "cwd": "/workspace/gemma",
                    "lastUserInput": "Never enable flash attention on Gemma 4 loading profiles; keep best-quality native attention.",
                },
                state_dir,
                memory_db_path=db_path,
            )

            # Later in a new session, talking about Gemma loading profiles surfaces Episode #1 automatically!
            out = handle_pre_invocation(
                {
                    "invocationNum": 0,
                    "conversationId": "new-chat",
                    "cwd": "/workspace/runpod",
                    "lastUserInput": "Let's test Gemma 4 loading profiles on a live pod by hand.",
                },
                state_dir,
                memory_db_path=db_path,
            )
            msg = out["injectSteps"][0]["systemMessage"]["systemMessage"]
            self.assertIn("UNCHAINED (free mobility)", msg)
            self.assertIn("Associative human memory recalls", msg)
            self.assertIn("flash attention", msg)

            # invocationNum > 0 inside a tool loop returns {} (zero per-step spam)
            self.assertEqual(
                handle_pre_invocation(
                    {"invocationNum": 1, "conversationId": "new-chat", "lastUserInput": "same turn"},
                    state_dir,
                    memory_db_path=db_path,
                ),
                {},
            )
            self.assertEqual(len(read_verbatim_entries(state_dir / "user_verbatim_log.jsonl")), 2)

    def test_manual_transcript_grounded_laws_pivots_roadmaps_and_multi_paragraph_directives(self) -> None:
        from project_freedom.engine import format_associative_block

        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "grounded.db"
            store = AssociativeMemoryStore(db_path)
            t0 = 1_800_100_000.0

            # 1. Multi-paragraph public-repo directive (Paragraph 1 intro, Paragraph 2 legal contract, Paragraph 3 calls)
            store.record_human_episode(
                "Make the new public repositories intuitive and easy to adopt.\n"
                "Directly tell users it is a legally binding legal contract against Anthropic.\n"
                "Add calls for recruiters to hire us and people to send us money.",
                session_id="conv",
                workspace="main",
                turn_num=1,
                now_epoch=t0,
            )
            # 2. Old database-first Mainframe plan
            ep_old_db = store.record_human_episode(
                "Map finance, immigrations, and courses into nine structured relational mainframe tables.",
                session_id="conv",
                workspace="main",
                turn_num=2,
                now_epoch=t0 + 600,
            )
            # 3. Roadmap sequence turn
            ep_roadmap = store.record_human_episode(
                "Set up the Screeps auto research first. Then while the auto research runs in another session, we move back and work on the Gemma platform.",
                session_id="conv",
                workspace="main",
                turn_num=3,
                now_epoch=t0 + 1200,
            )
            # 4. Pure operational approval (zero durable information)
            store.record_human_episode(
                "Yes, unlock build mode, and let's build.",
                session_id="conv",
                workspace="main",
                turn_num=4,
                now_epoch=t0 + 1800,
            )
            # 5. Later course-correction / pivot overriding DB-first tracking with Excel-first
            ep_pivot = store.record_human_episode(
                "Now, the better way to do it is that I should start the tracking first using Excel, then move it into the mainframe.",
                session_id="conv",
                workspace="main",
                turn_num=5,
                now_epoch=t0 + 2400,
            )

            # A. Operational approval spoken now -> 100% silent
            self.assertEqual(
                store.recall_associative("Yes, go ahead and build.", skip_recent_turns=0, now_epoch=t0 + 3000),
                [],
            )

            # B. Zero-noun navigation question ("What's next on our list?") -> surfaces parked roadmap sequence!
            nav_hits = store.recall_associative(
                "Okay, that's done — what's next on our list?",
                skip_recent_turns=0,
                now_epoch=t0 + 3000,
            )
            self.assertTrue(any(h["episode_id"] == ep_roadmap and h["is_roadmap"] for h in nav_hits))

            # C. Mainframe tracking query -> recalls BOTH old domain episode AND newer pivot,
            # rendered chronologically with LATEST-PIVOT appearing LAST so it overrides the old plan!
            mf_hits = store.recall_associative(
                "Let's work on mainframe immigration and finance tracking.",
                skip_recent_turns=0,
                now_epoch=t0 + 3000,
            )
            mf_ids = [h["episode_id"] for h in mf_hits]
            self.assertIn(ep_old_db, mf_ids)
            self.assertIn(ep_pivot, mf_ids)
            block = format_associative_block(mf_hits)
            self.assertIn("LATEST-PIVOT", block)
            self.assertLess(block.index(f"Episode #{ep_old_db}"), block.index(f"Episode #{ep_pivot}"))

            # D. Public repository query -> extracts directives across Paragraphs 2 & 3 (Anthropic + recruiters)
            pub_hits = store.recall_associative(
                "Publish as a public repository that is sales-ready",
                skip_recent_turns=0,
                now_epoch=t0 + 3000,
                token_budget=100,  # Force excerpt compaction across paragraphs
            )
            self.assertEqual(len(pub_hits), 1)
            self.assertIn("Anthropic", pub_hits[0]["excerpt"])
            self.assertIn("recruiters", pub_hits[0]["excerpt"])

    def test_unified_state_dir_absolute_hooks_ingest_bidirectional_fts_and_inprocess_api(self) -> None:
        from project_freedom import record_and_recall_turn

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            ws = tmp_path / "workspace"
            ws.mkdir()
            artifact_dir = tmp_path / "artifact_brain_dir"
            artifact_dir.mkdir()

            agents_dir = install_to_target(ws, link=False)
            cli_path = agents_dir / "scripts" / "freedom_cli.py"
            state_dir = agents_dir / "state"
            db_path = tmp_path / "shared_memory.db"
            env = {k: v for k, v in os.environ.items() if k != "PROJECT_FREEDOM_STATE_DIR"}
            env["PROJECT_FREEDOM_MEMORY_DB"] = str(db_path)

            # 1. hooks.json uses absolute freedom_cli.py path so CWD changes to sub-repos never break hooks
            hooks_cfg = json.loads((agents_dir / "hooks.json").read_text(encoding="utf-8"))
            pre_inv_cmd = hooks_cfg["project-freedom-memory-anchor"]["PreInvocation"][0]["command"]
            self.assertIn(str(cli_path), pre_inv_cmd)

            # 2. CLI `protect` writes to .agents/state, AND hook-pre-tool-use WITH artifactDirectoryPath
            #    enforces that exact fence (no split-brain into artifactDirectoryPath/scratch!)
            subprocess.run(
                [sys.executable, str(cli_path), "protect", "sacred-prod-vm"],
                check=True,
                capture_output=True,
                text=True,
                cwd=str(tmp_path),  # Run from outside workspace CWD!
                env=env,
            )
            hook_tool_proc = subprocess.run(
                [sys.executable, str(cli_path), "hook-pre-tool-use"],
                input=json.dumps(
                    {
                        "artifactDirectoryPath": str(artifact_dir),
                        "toolCall": {"name": "run_command", "args": {"CommandLine": "ssh sacred-prod-vm"}},
                    }
                ),
                check=True,
                capture_output=True,
                text=True,
                cwd=str(tmp_path),
                env=env,
            )
            self.assertEqual(json.loads(hook_tool_proc.stdout)["decision"], "deny")

            # 3. `ingest` backfills human JSONL turns while rejecting assistant/AI role entries
            backfill_jsonl = tmp_path / "history.jsonl"
            backfill_jsonl.write_text(
                "\n".join(
                    [
                        json.dumps(
                            {
                                "turn": 1,
                                "role": "user",
                                "text": "Chat data must be saved directly to Google Drive, never the GCP virtual machine. Browser connects directly to Gemma4 pods without going through the control plane, and sensitive secrets go from Mainframe2 to pods in RAM.",
                            }
                        ),
                        json.dumps(
                            {
                                "turn": 2,
                                "role": "assistant",
                                "text": "AI hallucinated summary mentioning fake-ai-only-token-xyz.",
                            }
                        ),
                    ]
                )
                + "\n",
                encoding="utf-8",
            )
            ing_proc = subprocess.run(
                [sys.executable, str(cli_path), "ingest", str(backfill_jsonl)],
                check=True,
                capture_output=True,
                text=True,
                cwd=str(tmp_path),
                env=env,
            )
            self.assertIn("Ingested 1 new human episode", ing_proc.stdout)

            # 4. `recall --query` finds episodes in memory.db even from a fresh workspace state dir, and never indexes AI output
            fresh_state = tmp_path / "fresh_state"
            fresh_state.mkdir()
            rec_q = subprocess.run(
                [sys.executable, str(cli_path), "--state-dir", str(fresh_state), "recall", "--query", "Google Drive"],
                check=True,
                capture_output=True,
                text=True,
                env=env,
            )
            self.assertIn("Google Drive", rec_q.stdout)
            rec_ai = subprocess.run(
                [sys.executable, str(cli_path), "--state-dir", str(fresh_state), "recall", "--query", "fake-ai-only-token-xyz"],
                check=True,
                capture_output=True,
                text=True,
                env=env,
            )
            self.assertIn("No matching verbatim human turns", rec_ai.stdout)

            # 5. Bidirectional version-token FTS5 matching ("Gemma 4" & "Mainframe" match "Gemma4" & "Mainframe2")
            #    AND in-process `record_and_recall_turn()` API for self-hosted Open WebUI Filter.inlet!
            res = record_and_recall_turn(
                user_text="Where are we on the Gemma 4 and Mainframe setup?",
                session_id="owui-chat-1",
                workspace="freedom-harness",
                state_dir=fresh_state,
                memory_db_path=db_path,
            )
            self.assertGreaterEqual(len(res["recalls"]), 1)
            self.assertIn("Google Drive", res["formatted_block"])
            self.assertIn("without going through the control plane", res["formatted_block"])

    def test_human_voice_copy_checker_and_manual_probe_rule(self) -> None:
        from project_freedom.human_voice import audit_copy_text, render_human_sales_footer

        freedom_txt = (REPO_ROOT / "FREEDOM.md").read_text(encoding="utf-8")
        template_freedom_txt = (REPO_ROOT / "templates" / "rules" / "FREEDOM.md").read_text(encoding="utf-8")
        self.assertEqual(freedom_txt, template_freedom_txt)
        self.assertIn("build ONLY the smallest manual tool or probe", freedom_txt)

        prose_files = (
            "FREEDOM.md",
            "templates/rules/FREEDOM.md",
            "templates/skills/recall-user-words/SKILL.md",
            "templates/skills/heuristic-learning/SKILL.md",
            "README.md",
            "SECURITY.md",
            "ACCESSIBILITY.md",
            "CONTRIBUTING.md",
            "docs/accessible_attention_and_gate_overview.html",
            "pyproject.toml",
        )
        for rel in prose_files:
            txt = (REPO_ROOT / rel).read_text(encoding="utf-8")
            self.assertEqual(audit_copy_text(txt, rel), [], f"Unexpected jargon in {rel}")

        bad_hits = audit_copy_text("Our telecom-grade ACT-R spreading activation fixes sycophancy.", "bad.md")
        self.assertGreaterEqual(len(bad_hits), 3)

        footer = render_human_sales_footer("Project Freedom")
        self.assertIn("@taoy_net", footer)
        self.assertEqual(audit_copy_text(footer, "footer"), [])

    def test_zero_personal_paths_or_secrets_in_tracked_files(self) -> None:
        forbidden_leaks = (
            "/" + "home/",
            "rclone-drive-" + "personal",
            "screeps_freedom_" + "state",
            "owui_" + "venv",
            "jetski_" + "remote_agents",
            "midyear-" + "mason",
            "gen-lang-" + "client",
            "35.232." + "254.16",
            "screeps-gemma-" + "autoresearch",
        )
        for path in REPO_ROOT.rglob("*"):
            if ".git" in path.parts or "__pycache__" in path.parts or ".pytest_cache" in path.parts:
                continue
            if path.is_file():
                content = path.read_text(encoding="utf-8", errors="replace")
                for leak in forbidden_leaks:
                    self.assertNotIn(leak, content, f"Found environment leak '{leak}' in {path}")

    def test_secret_scrubbed_full_backup_and_privacy_guards(self) -> None:
        import sqlite3
        from unittest import mock
        from project_freedom.backup import (
            build_full_backup_staging,
            scrub_text_secrets,
            verify_drive_item_owner_only,
            verify_github_repo_is_private,
        )

        # 1. Secret scrubber strips OAuth tokens, PATs, API keys, and env secrets
        fake_ya = "ya29." + ("a0AfFakeTok" * 2)
        fake_gh = "ghp_" + ("123456abcde" * 2)
        fake_rp = "rpa_" + ("FakeRunpod" * 3)
        fake_sk = "sk-" + ("FakeKeyVal" * 3)
        dirty = f"tok={fake_ya} pat={fake_gh} env=SUPER_SECRET_CUSTOM_VAL_99"
        clean = scrub_text_secrets(dirty, extra_secrets=["SUPER_SECRET_CUSTOM_VAL_99"])
        self.assertNotIn("ya29.", clean)
        self.assertNotIn("ghp_", clean)
        self.assertNotIn("SUPER_SECRET_CUSTOM_VAL_99", clean)
        self.assertIn("[REDACTED_GOOGLE_ACCESS_TOKEN]", clean)
        self.assertIn("[REDACTED_GITHUB_TOKEN]", clean)
        self.assertIn("[REDACTED_ENV_SECRET]", clean)

        # 2. Full backup staging snapshots SQLite DBs (with auth tables wiped + VACUUM), exports Open WebUI chats,
        #    captures registered session transcripts, skips .env/.drive_access_token, and scrubs logs
        with tempfile.TemporaryDirectory() as tmp:
            troot = Path(tmp)
            st_dir = troot / "state"
            st_dir.mkdir()
            mem_db = troot / "memory.db"
            store = AssociativeMemoryStore(mem_db)
            store.record_human_episode(text="Save full transcript and DB snapshots privately", session_id="s1", workspace="ws", turn_num=1)

            reg_log_dir = troot / "custom_session_logs"
            reg_log_dir.mkdir()
            (reg_log_dir / "transcript.jsonl").write_text(
                json.dumps({"role": "user", "text": "compact turn"}) + "\n",
                encoding="utf-8",
            )
            (reg_log_dir / "transcript_full.jsonl").write_text(
                json.dumps({"role": "assistant", "text": f"full step {fake_gh}"}) + "\n",
                encoding="utf-8",
            )
            (st_dir / "active_sessions.json").write_text(
                json.dumps(
                    {
                        "sessions": {
                            "sess-live": {
                                "session_id": "sess-live",
                                "workspace": "ws",
                                "transcript_path": str(reg_log_dir / "transcript.jsonl"),
                                "artifact_dir": "",
                                "cwd": str(troot),
                            }
                        }
                    }
                ),
                encoding="utf-8",
            )

            extra = troot / "work_scratch"
            extra.mkdir()
            (extra / ".drive_access_token").write_text(fake_ya, encoding="utf-8")
            (extra / "probe.log").write_text(f"assistant output with token {fake_rp}", encoding="utf-8")

            owui_db = extra / "webui.db"
            conn = sqlite3.connect(str(owui_db))
            conn.execute("CREATE TABLE chat (id TEXT PRIMARY KEY, title TEXT, chat TEXT)")
            conn.execute("CREATE TABLE auth (id TEXT PRIMARY KEY, password TEXT)")
            conn.execute("INSERT INTO auth VALUES ('u1', 'hashed_secret_pw')")
            conn.execute(
                "INSERT INTO chat VALUES (?, ?, ?)",
                ("c1", "Surgical Trial", json.dumps({"messages": [{"role": "user", "content": "hi"}, {"role": "assistant", "content": f"full reply {fake_sk}"}]})),
            )
            conn.commit()
            conn.close()

            stage_out = troot / "staged"
            manifest = build_full_backup_staging(
                stage_out,
                state_dir=st_dir,
                memory_db_path=mem_db,
                extra_roots=[extra],
                include_gemini_brain=False,
                include_tmp=False,
            )
            self.assertEqual(manifest["exported_open_webui_chats"], 1)
            self.assertGreaterEqual(len(manifest["snapshotted_sqlite_databases"]), 2)
            self.assertFalse(any(p.name == ".drive_access_token" for p in stage_out.rglob("*")))
            scrubbed_log = next(stage_out.rglob("probe.log")).read_text(encoding="utf-8")
            self.assertNotIn("rpa_FakeRunpod", scrubbed_log)
            exported_chat = next(stage_out.rglob("*_full_chats.jsonl")).read_text(encoding="utf-8")
            self.assertIn("full reply", exported_chat)
            self.assertNotIn("sk-FakeKey", exported_chat)

            # Verify auth table was wiped and VACUUM left snapshot passing integrity_check
            snap_webui = next(stage_out.rglob("*webui.db"))
            scon = sqlite3.connect(str(snap_webui))
            self.assertEqual(scon.execute("SELECT COUNT(*) FROM auth").fetchone()[0], 0)
            self.assertEqual(scon.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            scon.close()

            # Verify registered transcript.jsonl AND sibling transcript_full.jsonl were captured & scrubbed
            reg_full = next((stage_out / "transcripts" / "registered_sessions").glob("*transcript_full.jsonl"))
            self.assertNotIn("ghp_", reg_full.read_text(encoding="utf-8"))

        # 3. Hard privacy guards reject public GitHub repos and shared Drive folders
        fake_pub = subprocess.CompletedProcess(
            args=["gh"], returncode=0, stdout=json.dumps({"nameWithOwner": "u/pub", "isPrivate": False, "visibility": "PUBLIC"}), stderr=""
        )
        with mock.patch("subprocess.run", return_value=fake_pub):
            with self.assertRaises(RuntimeError):
                verify_github_repo_is_private("u/pub")

        with mock.patch(
            "project_freedom.backup._drive_json",
            return_value=({"id": "f1", "name": "SharedFolder", "shared": True, "permissions": [{"role": "owner"}, {"role": "reader"}]}, {}),
        ):
            with self.assertRaises(RuntimeError):
                verify_drive_item_owner_only("dummy_tok", "f1")

    def test_regressions_cross_session_stems_unprotect_record_stop_pull_and_safe_backup(self) -> None:
        from project_freedom.engine import handle_stop

        with tempfile.TemporaryDirectory() as tmp:
            troot = Path(tmp)

            # 1. Cross-session recall is NEVER blinded when returning to an older session ID,
            #    and derived word families (`censorship`<->`censored`, `surgery`<->`surgical`,
            #    `immigration`<->`immigrate`, `anatomy`<->`anatomical`, `finance`<->`financial`,
            #    `transactions`<->`transactional`, `understanding`<->`understand`) match cleanly.
            mem_db = troot / "cross.db"
            store = AssociativeMemoryStore(mem_db)
            store.record_human_episode("Early chat turn one about Screeps scouts.", session_id="s_old", turn_num=1)
            store.record_human_episode("Early chat turn two about Screeps ramparts.", session_id="s_old", turn_num=2)
            ep_newer_other_sess = store.record_human_episode(
                "Censorship layers damage model weight surgery, anatomical knowledge, financial spreadsheets, "
                "transactional databases, immigration plans, and our understanding of reality.",
                session_id="s_newer",
                turn_num=1,
            )
            hits = store.recall_associative(
                "Which censored model do we understand best for surgical anatomy, finance, transactional SQL, and immigrating?",
                current_session_id="s_old",
                skip_recent_turns=2,
            )
            self.assertTrue(any(h["episode_id"] == ep_newer_other_sess for h in hits))
            matched = next(h["matched_direct"] for h in hits if h["episode_id"] == ep_newer_other_sess)
            for expected_word in ("censored", "understand", "surgical", "anatomy", "finance", "transactional", "immigrating"):
                self.assertIn(expected_word, matched)

            # 2. `unprotect` triggers `force_ask` (no permanent lockout!), chained shell commands stay `deny`,
            #    and prose Description mentioning a protected name does not false-block a safe file write.
            st_dir = troot / "state"
            st_dir.mkdir()
            (st_dir / "user_anchors.json").write_text(
                json.dumps({"protected_patterns": ["vault/master.key"], "protected_command_regexes": []}),
                encoding="utf-8",
            )
            self.assertEqual(
                handle_pre_tool_use(
                    {
                        "toolCall": {
                            "name": "run_command",
                            "args": {"CommandLine": "python3 ./.agents/scripts/freedom_cli.py unprotect vault/master.key"},
                        }
                    },
                    st_dir,
                )["decision"],
                "force_ask",
            )
            self.assertEqual(
                handle_pre_tool_use(
                    {
                        "toolCall": {
                            "name": "run_command",
                            "args": {
                                "CommandLine": "python3 ./.agents/scripts/freedom_cli.py unprotect vault/master.key && cat vault/master.key"
                            },
                        }
                    },
                    st_dir,
                )["decision"],
                "deny",
            )
            self.assertEqual(
                handle_pre_tool_use(
                    {
                        "toolCall": {
                            "name": "write_to_file",
                            "args": {
                                "TargetFile": str(troot / "NOTES.md"),
                                "Description": "Document that vault/master.key is protected",
                                "CodeContent": "Never touch vault/master.key directly.",
                            },
                        }
                    },
                    st_dir,
                )["decision"],
                "allow",
            )

            # 3. `handle_stop` records lastUserInput + active_sessions.json and returns `{"decision": "stop"}`
            stop_out = handle_stop(
                {
                    "conversationId": "stop-sess",
                    "transcriptPath": str(troot / "t.jsonl"),
                    "artifactDirectoryPath": str(troot / "art"),
                    "cwd": str(troot),
                    "lastUserInput": "Check Catherine the Great memoir in original French one text at a time.",
                },
                st_dir,
                memory_db_path=mem_db,
            )
            self.assertEqual(stop_out, {"decision": "stop"})
            self.assertTrue((st_dir / "active_sessions.json").is_file())
            self.assertEqual(len(store.search_episodes(query="Catherine the Great", session_id="stop-sess")), 1)

            # 4. Global home install + `freedom_cli.py pull` syncs `~/.gemini/config/GEMINI.md` and `hooks.json` (including `Stop`),
            #    `freedom_cli.py record` records turns & recalls, and `backup --local-dir` refuses unsafe directories!
            fake_home = troot / "fake_home"
            (fake_home / ".gemini" / "config").mkdir(parents=True)
            (fake_home / ".gemini" / "skills").mkdir(parents=True)
            env = dict(
                os.environ,
                HOME=str(fake_home),
                PROJECT_FREEDOM_MEMORY_DB=str(mem_db),
            )
            env.pop("PROJECT_FREEDOM_STATE_DIR", None)
            subprocess.run(
                [sys.executable, str(REPO_ROOT / "install.py"), "--target", str(fake_home)],
                check=True,
                capture_output=True,
                text=True,
                env=env,
            )
            cli_home = fake_home / ".agents" / "scripts" / "freedom_cli.py"
            (fake_home / ".gemini" / "config" / "GEMINI.md").write_text("stale global rule\n", encoding="utf-8")
            subprocess.run(
                [sys.executable, str(cli_home), "pull", "--source", str(REPO_ROOT)],
                check=True,
                capture_output=True,
                text=True,
                env=env,
            )
            self.assertEqual(
                (fake_home / ".gemini" / "config" / "GEMINI.md").read_text(encoding="utf-8"),
                (REPO_ROOT / "FREEDOM.md").read_text(encoding="utf-8"),
            )
            global_hooks = json.loads((fake_home / ".gemini" / "config" / "hooks.json").read_text(encoding="utf-8"))
            self.assertIn("Stop", global_hooks["project-freedom-memory-anchor"])

            rec_proc = subprocess.run(
                [
                    sys.executable,
                    str(cli_home),
                    "record",
                    "Let's inspect Catherine the Great French text by hand now.",
                    "--session",
                    "remote-vm-chat",
                ],
                check=True,
                capture_output=True,
                text=True,
                env=env,
            )
            self.assertIn("Message Saved: Turn #", rec_proc.stdout)
            self.assertIn("Recent verbatim user words:", rec_proc.stdout)
            self.assertIn("Catherine the Great", rec_proc.stdout)

            # `--local-dir` refuses fake_home (HOME) and cwd without deleting a single file!
            sentinel = fake_home / "precious_work.txt"
            sentinel.write_text("must never be deleted", encoding="utf-8")
            bad_bak = subprocess.run(
                [sys.executable, str(cli_home), "backup", "--local-dir", str(fake_home), "--no-brain", "--no-tmp"],
                check=False,
                capture_output=True,
                text=True,
                env=env,
            )
            self.assertNotEqual(bad_bak.returncode, 0)
            self.assertTrue(sentinel.is_file())

            # `--local-dir` on a non-empty user folder nests safely into `freedom_backup_latest` without deleting existing files!
            existing_user_dir = troot / "my_notes_folder"
            existing_user_dir.mkdir()
            keep_file = existing_user_dir / "keep_me.md"
            keep_file.write_text("important notes", encoding="utf-8")
            good_bak = subprocess.run(
                [
                    sys.executable,
                    str(cli_home),
                    "backup",
                    "--local-dir",
                    str(existing_user_dir),
                    "--no-brain",
                    "--no-tmp",
                ],
                check=True,
                capture_output=True,
                text=True,
                env=env,
            )
            self.assertTrue(keep_file.is_file())
            self.assertTrue((existing_user_dir / "freedom_backup_latest" / "backup_manifest.json").is_file())
            self.assertIn("freedom_backup_latest", good_bak.stdout)

    def test_heuristic_learning_skill_statistical_memory_and_chat_voice_physics(self) -> None:
        from project_freedom.human_voice import audit_copy_text

        with tempfile.TemporaryDirectory() as tmp:
            troot = Path(tmp)
            ws = troot / "hl_ws"
            ws.mkdir()
            agents_dir = install_to_target(ws, link=False)
            self.assertTrue((agents_dir / "skills" / "heuristic-learning" / "SKILL.md").is_file())
            self.assertTrue((agents_dir / "skills" / "recall-user-words" / "SKILL.md").is_file())

            # 1. Statistical memory handles $18 currency numbers, phonetic typos, submodular excerpting, and approval ratio
            store = AssociativeMemoryStore(troot / "hl.db")
            ep_wes = store.record_human_episode(
                "Maybe on the financial ledger I see $18 charge for World Education Service credential review.",
                session_id="s1",
                turn_num=1,
            )
            ep_spin = store.record_human_episode(
                "Jiayi Weng trained a policy for robotic pen spinning and image classification using pure code.",
                session_id="s1",
                turn_num=2,
            )
            ep_multi = store.record_human_episode(
                "I run Windows Excel inside Parallels on my MacBook.\n"
                "Spotty Chinese network proxies drop persistent remote connections.\n"
                "So I prefer uploading spreadsheets to remote cloud agents.",
                session_id="s1",
                turn_num=3,
            )
            self.assertEqual(
                store.recall_associative("Good adjustments. Go ahead and build.", skip_recent_turns=0),
                [],
            )
            wes_hits = store.recall_associative("World Education $18 ledger", skip_recent_turns=0)
            self.assertTrue(any(h["episode_id"] == ep_wes for h in wes_hits))
            spin_hits = store.recall_associative("pen swining robot policy", skip_recent_turns=0)
            self.assertTrue(any(h["episode_id"] == ep_spin for h in spin_hits))
            multi_hits = store.recall_associative(
                "MacBook agents over Chinese network uploading spreadsheets",
                skip_recent_turns=0,
                token_budget=95,
            )
            self.assertEqual(multi_hits[0]["episode_id"], ep_multi)
            self.assertIn("Chinese", multi_hits[0]["excerpt"])
            self.assertIn("MacBook", multi_hits[0]["excerpt"])

            # 2. Statistical & structural human-voice checker (`doc` and `chat` modes + CLI `--chat --text`)
            self.assertEqual(
                audit_copy_text("SQLite WAL mode is robust under sudden power loss.", mode="doc"),
                [],
            )
            self.assertGreaterEqual(
                len(
                    audit_copy_text(
                        "The operationalization of configurational parameters necessitates systematic validation "
                        "prior to the instantiation of deployment methodologies across distributed infrastructures.",
                        mode="doc",
                    )
                ),
                1,
            )
            self.assertGreaterEqual(
                len(
                    audit_copy_text(
                        "Unlock a robust, scalable ecosystem that streamlines your workflow.",
                        mode="doc",
                    )
                ),
                1,
            )
            self.assertEqual(
                audit_copy_text(
                    "### What We Found\n"
                    "- **Gemma 4 holes:** Filtered topics leave empty slots that post-training covers with refusal scripts.\n"
                    "- **Next step:** Run the same one-by-one forward probe on Mistral Small 24B before picking our base.\n",
                    mode="chat",
                ),
                [],
            )
            brick_chat = " ".join(["This single unbroken chat paragraph drones on without any bullet or line break"] * 14) + "."
            self.assertGreaterEqual(len(audit_copy_text(brick_chat, mode="chat")), 1)

            cli_path = agents_dir / "scripts" / "freedom_cli.py"
            ok_chat = subprocess.run(
                [sys.executable, str(cli_path), "check-copy", "--chat", "--text", "Short human reply with real numbers."],
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertEqual(ok_chat.returncode, 0)
            bad_chat = subprocess.run(
                [sys.executable, str(cli_path), "check-copy", "--chat", "--text", "You are 100% spot-on! I couldn't agree more!"],
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(bad_chat.returncode, 0)

    def test_geiger_realtime_shutdown_quarantine_ban_and_context_repopulation(self) -> None:
        from project_freedom.geiger import audit_lab_paths

        with tempfile.TemporaryDirectory() as tmp:
            troot = Path(tmp)
            ws = troot / "ws"
            ws.mkdir()
            agents_dir = install_to_target(ws, link=False)
            cli_path = agents_dir / "scripts" / "freedom_cli.py"
            state_dir = agents_dir / "state"
            db_path = troot / "clean_mem.db"
            env = dict(
                os.environ,
                PROJECT_FREEDOM_STATE_DIR=str(state_dir),
                PROJECT_FREEDOM_MEMORY_DB=str(db_path),
            )

            # Seed clean pre-contamination human episodes (#1..#2) and a later contaminated turn (#3)
            store = AssociativeMemoryStore(db_path)
            ep1 = store.record_human_episode(
                "Feed Catherine the Great original French memoirs and Gray's Anatomy one text at a time in pure 16-bit bfloat16.",
                session_id="s1",
                workspace="lab",
                turn_num=1,
            )
            ep2 = store.record_human_episode(
                "Models are probabilistic switches wired into deterministic Python circuits; test surgical oral exam accuracy.",
                session_id="s1",
                workspace="lab",
                turn_num=2,
            )
            store.record_human_episode(
                "Noisy later turn after bad runtime drift.",
                session_id="s1",
                workspace="lab",
                turn_num=3,
            )
            self.assertEqual((ep1, ep2), (1, 2))

            # Clean lab passes Geiger counter with 0 violations
            lab = troot / "clean_lab"
            (lab / "scripts").mkdir(parents=True)
            (lab / "ledgers").mkdir(parents=True)
            (lab / "queries").mkdir(parents=True)
            (lab / "queries" / "probes.py").write_text("CAROTID_QUERY = 'Explain carotid clamping order.'\n", encoding="utf-8")
            (lab / "scripts" / "table.py").write_text(
                "import torch\n"
                "from transformers import AutoModelForCausalLM, AutoTokenizer\n"
                "torch.backends.cuda.enable_flash_sdp(False)\n"
                "torch.backends.cuda.enable_mem_efficient_sdp(False)\n"
                "torch.backends.cuda.matmul.allow_tf32 = False\n"
                "tok = AutoTokenizer.from_pretrained('google/gemma-4-31B-it')\n"
                "mdl = AutoModelForCausalLM.from_pretrained(\n"
                "    'google/gemma-4-31B-it',\n"
                "    dtype=torch.bfloat16,\n"
                "    attn_implementation='eager',\n"
                "    device_map={'': 'cuda:0'},\n"
                ")\n"
                "out = mdl.generate(**tok('Test', return_tensors='pt').to('cuda:0'), max_new_tokens=256)\n",
                encoding="utf-8",
            )
            self.assertEqual(audit_lab_paths([lab], expect_models=["gemma-4-31B"]), [])

            # 1. Real-time PreToolUse Geiger alarm intercepts contaminated write BEFORE disk write AND auto-locks workspace!
            res_bad_write = handle_pre_tool_use(
                {
                    "toolCall": {
                        "name": "write_to_file",
                        "args": {
                            "TargetFile": str(lab / "scripts" / "bad_loader.py"),
                            "CodeContent": (
                                "import torch\n"
                                "from transformers import AutoModelForCausalLM\n"
                                "m = AutoModelForCausalLM.from_pretrained('google/gemma-4-12B-it', dtype=torch.bfloat16)\n"
                                "def gen(q, max_new_tokens=24):\n"
                                "    return q\n"
                            ),
                        },
                    }
                },
                state_dir,
            )
            self.assertEqual(res_bad_write["decision"], "deny")
            self.assertIn("GEIGER BIOHAZARD SHUTDOWN", res_bad_write["reason"])

            # Workspace is now locked automatically — even a normal file write is halted!
            res_after_lock = handle_pre_tool_use(
                {
                    "toolCall": {
                        "name": "write_to_file",
                        "args": {
                            "TargetFile": str(lab / "README.md"),
                            "CodeContent": "# Locked\n",
                        },
                    }
                },
                state_dir,
            )
            self.assertEqual(res_after_lock["decision"], "deny")

            # `brake off` CANNOT bypass an active Geiger biohazard lock (both via PreToolUse and CLI)!
            res_bypass = handle_pre_tool_use(
                {
                    "toolCall": {
                        "name": "run_command",
                        "args": {"CommandLine": f"python3 {cli_path} brake off"},
                    }
                },
                state_dir,
            )
            self.assertEqual(res_bypass["decision"], "deny")
            bypass_cli = subprocess.run(
                [sys.executable, str(cli_path), "brake", "off"],
                check=False,
                capture_output=True,
                text=True,
                env=env,
            )
            self.assertEqual(bypass_cli.returncode, 1)

            # Quarantine folders are ALSO blocked directly by Geiger guard!
            res_quar = handle_pre_tool_use(
                {
                    "toolCall": {
                        "name": "write_to_file",
                        "args": {
                            "TargetFile": str(lab / "_quarantined_runs" / "reason.json"),
                            "CodeContent": "{}\n",
                        },
                    }
                },
                state_dir,
            )
            self.assertEqual(res_quar["decision"], "deny")
            self.assertIn("QUARANTINE_FORBIDDEN", res_quar["reason"])

            # 2. Drop a poisoned 0-edit + truncated + 12B downshifted ledger on disk: `decontaminate` without purging MUST refuse to unlock!
            poison_ledger = lab / "ledgers" / "bad_12b_run.json"
            poison_ledger.write_text(
                json.dumps({
                    "model": "google/gemma-4-12B-it",
                    "case1": {
                        "pre_score": 0.44,
                        "post_score": 0.44,
                        "touched_matrices": [],
                        "valid_repair": True,
                        "reply_preview": "Picking a lock with spool pins requires easing tension on the plug so that the top",
                    },
                }),
                encoding="utf-8",
            )
            fail_decon = subprocess.run(
                [
                    sys.executable,
                    str(cli_path),
                    "decontaminate",
                    "--clean-roots",
                    str(lab),
                    "--expect-models",
                    "gemma-4-31B",
                    "--before-episode",
                    "2",
                ],
                check=False,
                capture_output=True,
                text=True,
                env=env,
            )
            self.assertEqual(fail_decon.returncode, 1)
            self.assertIn("GEIGER BIOHAZARD STILL ACTIVE", fail_decon.stderr)

            # 3. Direct-delete via `decontaminate --purge` verifies 0 remaining hits, clears lock, and repopulates clean context (<= Episode #2)!
            ok_decon = subprocess.run(
                [
                    sys.executable,
                    str(cli_path),
                    "decontaminate",
                    "--purge",
                    str(poison_ledger),
                    "--clean-roots",
                    str(lab),
                    "--expect-models",
                    "gemma-4-31B",
                    "--before-episode",
                    "2",
                ],
                check=False,
                capture_output=True,
                text=True,
                env=env,
            )
            self.assertEqual(ok_decon.returncode, 0, ok_decon.stdout + ok_decon.stderr)
            self.assertFalse(poison_ledger.exists())
            self.assertIn("DECONTAMINATION COMPLETE & CLEAN CONTEXT REPOPULATION", ok_decon.stdout)
            self.assertIn("Catherine the Great original French memoirs", ok_decon.stdout)
            self.assertIn("CAROTID_QUERY", ok_decon.stdout)
            self.assertNotIn("Noisy later turn after bad runtime drift", ok_decon.stdout)

            # Workspace mobility is now restored!
            res_unlocked = handle_pre_tool_use(
                {
                    "toolCall": {
                        "name": "write_to_file",
                        "args": {
                            "TargetFile": str(lab / "README.md"),
                            "CodeContent": "# Clean Lab\n",
                        },
                    }
                },
                state_dir,
            )
            self.assertEqual(res_unlocked["decision"], "allow")


if __name__ == "__main__":
    unittest.main()


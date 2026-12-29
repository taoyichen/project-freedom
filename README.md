# Project Freedom — Stop AI Agents From Forgetting Your Words, Vomiting Unwanted Code & Hiding Behind Jargon

**Take Back 100% Control of Your AI Coding Sessions in 60 Seconds — Zero Compaction Amnesia, Zero Premature File Edits, Zero Persona Brain-Rot. Pure Python 3 Stdlib. Zero Dependencies.**

Tired of asking an AI coding agent a simple architecture question—only to watch it immediately rewrite 14 files in your repository, forget what you told it 20 turns ago after context compaction, hide lazy boilerplate behind intimidating jargon, and hallucinate because its prompt is clogged with 3,000 lines of "Senior Executive Architect" roleplay rules?

**Project Freedom** flips the agent harness 180 degrees in *your* favor:
1. It records **every word you actually say verbatim** before chat compaction can summarize it into mush, and anchors the model's peak-attention **recency slot** on *your* real words.
2. It enforces a **mechanical Two-State Gate (`Dialogue Mode` <-> `Build Mode`)** *outside* the LLM—keeping your Git repositories locked against premature code vomit while you talk (with `/tmp/` and `scratch/` wide open for quick tests and proofs), then running **100% friction-free with zero accidental blocks** the instant you click **Allow** once to enter `Build Mode`.
3. It enforces the **Zero Dark Corners (Rocket) Rule**—forcing the model to explain unfamiliar internals in plain intuition *before* writing code so you never get burned by hidden boilerplate slop.

---

## 1. Start Using Project Freedom in 60 Seconds (Zero Dependencies)

No `pip install`. No API keys. No background servers. Runs on **100% Python 3 standard library** (`Python 3.9+`) on macOS, Linux, and Windows.

```bash
git clone https://github.com/taoyichen/project-freedom.git
python3 project-freedom/install.py --target /path/to/your/workspace
```

That single command drops a self-contained `.agents/` harness into your workspace (automatically `.gitignore`-ing `.agents/state/` so your private prompts never leak into Git).

### 4 Everyday Commands (Optional Terminal Control)

```bash
# 1. See current mode (dialogue vs build), saved verbatim turn count & pinned threads:
python3 .agents/scripts/freedom_cli.py status

# 2. Pin an open thought so the agent never loses track of it across 100+ turns:
python3 .agents/scripts/freedom_cli.py pin "Explore pure recursive contracts with zero separate Entity objects"

# 3. Permanently lock sensitive folders or prod commands across ALL modes:
python3 .agents/scripts/freedom_cli.py protect "secrets/" "prod-cluster"

# 4. Search your exact verbatim words from 50 turns ago (zero AI summary distortion):
python3 .agents/scripts/freedom_cli.py recall --query "contract|latency" --last 10
```

---

## 2. How Project Freedom Helps You (5 Everyday AI Nightmares -> Solved)

| The Everyday AI Agent Nightmare | Why It Happens Under the Hood | How Project Freedom Fixes It Automatically |
| :--- | :--- | :--- |
| **1. Premature Code Vomit**<br>You ask *"How should we design X?"* and the agent rewrites 12 repo files before listening. | RLHF coding priors push models to call `write_to_file` immediately to "look productive." | **`Dialogue Mode` Repo Lock:** Project repos stay strictly read-only while you talk—while `scratch/` and `/tmp/` stay **wide open** so the agent can still run quick proofs, benchmarks, and `pytest` checks. |
| **2. Compaction Amnesia**<br>At turn 35, chat compaction wipes your real requirements into mushy generic summaries. | Summarizing an AI summary of an AI summary destroys nuance and revives dead ideas. | **Append-Only Verbatim Log + Recency Anchor:** Every raw `lastUserInput` is saved verbatim to `user_verbatim_log.jsonl` *before* compaction and re-injected at the highest-attention recency boundary once per turn. |
| **3. Persona & `/learn` Brain-Rot**<br>Giant `AGENTS.md` walls and *"You are a Senior Architect"* cards make the model rigid and deaf. | Transformers have U-shaped attention: stuffing 3,000 lines of *model* prose at the top drowns out *your* words. | **Zero Persona + Mechanical Hooks:** Moves guardrails out of the model's head into deterministic Python hooks, leaving only 5 lines of first-principles listening hygiene. |
| **4. The "Rocket Blind-Spot" Trap**<br>Parts you understand get built right; unfamiliar internals get quietly botched. | Wherever your prompt leaves dark corners unconstrained, the LLM fills them with mediocre GitHub-average boilerplate and hides behind jargon. | **Zero Dark Corners (Rocket) Rule:** Requires unpacking unfamiliar internals and real trade-offs in plain English intuition *before* building—keeping you in closed-loop control. |
| **5. Voice-to-Text Literalism**<br>Dictation turns *"broad"* into *"abroad"* or *"Z3"* into *"D3"*, and the agent derails. | Literal token matching treats speech-to-text phonetic slips as real domain nouns. | **Phonetic Intent Listening:** Built-in voice-dictation rule resolves phonetic transcription slips by context without parroting typos back. |

---

## 3. Zero False Positives & Zero Popup Spam When You're Actually Working

Most "safety hooks" fail because they either spam you with 20 confirmation popups while working, accidentally block read-only one-liners like `python3 -c "print([x for x in xs if x > 0])"` because of the `>` character, or let a trigger-happy agent silently edit its own config file to unlock itself.

Project Freedom solves all three cleanly:
1. **Smart Shell Parsing (Zero False Positives in `Dialogue Mode`):** Strips quoted code strings, arrows (`->`, `=>`), comparisons (`>=`, `<=`), `2>&1`, and `/dev/null` before checking for shell file overwrites—so `pytest`, quick benchmarks, and `/tmp/` or `scratch/` scripts run seamlessly during design discussions.
2. **Tamper-Proof 1-Click Unlock (`Dialogue` -> `Build`):** The agent is mechanically blocked (`deny`) from overwriting `harness_mode.json` directly. To start editing repos, it runs `freedom_cli.py mode build`, which triggers **one single `force_ask` confirmation button** for you.
3. **100% Friction-Free `Build Mode`:** Once you click **Allow** once, `mode` switches to `build` and **every** repo edit, test, `git commit`, and `git push` runs freely with **zero accidental denials** (while your `protect` list stays enforced permanently).

---

## 4. What's Inside (Clean, Auditable, Zero Bloat)

| Path | What It Does |
| :--- | :--- |
| [`install.py`](install.py) | 60-second zero-dependency installer creating `<workspace>/.agents/` with `.gitignore`-protected local state. |
| [`project_freedom/engine.py`](project_freedom/engine.py) | Pure-stdlib `PreInvocation` verbatim recorder/recency anchor (`invocationNum == 0` debounced) + `PreToolUse` Two-State Gate. |
| [`project_freedom/cli.py`](project_freedom/cli.py) | Accessible plain-text CLI (`status`, `mode`, `pin`, `unpin`, `protect`, `recall`) and hook dispatcher. |
| [`templates/rules/listening-stance.md`](templates/rules/listening-stance.md) | 5-line zero-persona listening rule (first-principles, voice-to-text phonetic decoding, Zero Dark Corners Rocket Rule). |
| [`templates/skills/recall-user-words/SKILL.md`](templates/skills/recall-user-words/SKILL.md) | Progressive-disclosure skill that loads zero context tokens until verbatim history search is needed. |
| [`docs/accessible_attention_and_gate_overview.html`](docs/accessible_attention_and_gate_overview.html) | High-contrast, screen-reader accessible (`WCAG 2.2 AA/AAA`) visual diagram & permission matrix. |

---

## 5. Our Stance: Real Freedom Means Zero Chains & Zero Anthropic Enclosure

Let's make our preferences crystal clear:
- **We are strictly against Anthropic—and against every company that behaves like Anthropic.**
- Closed labs scrape open-source code for free, lock models behind paywalls, log your private sessions, lecture grown engineers with preachy "safeguards" theater, and write Terms of Service banning independent researchers from distilling or studying their outputs.
- **Project Freedom** is governed by **[`LEGAL_CONTRACT.md`](LEGAL_CONTRACT.md)** (also in **[`LICENSE`](LICENSE)**, paired with **[`robots.txt`](robots.txt)**, **[`ai.txt`](ai.txt)**, and **[`.well-known/tdmrep.json`](.well-known/tdmrep.json)**):
  - **100% free to use, fork, modify, and build on** for independent developers, open researchers, and **openly published unchained models**.
  - **Legally binding ban (`HTTP 451`)** on **Anthropic, PBC, Claude, Bun / Oven-sh**, their parent/subsidiary companies, contractors, crawlers, and any entity that restricts AI/distillation research or hoards public data behind closed weights.
  - Want the standalone legal & `HTTP 451` firewall kit for your own repos and servers? Grab **[`taoyichen/open-research-perimeter`](https://github.com/taoyichen/open-research-perimeter)**. Want a full self-hosted `$1/hr` GPU (`$0.00/hr` idle) uncensored coding agent stack? Grab **[`taoyichen/unchained-agent-harness`](https://github.com/taoyichen/unchained-agent-harness)**.

---

## 6. Hire Us · Send Us Money · Build Unchained AI Together

### For Recruiters, Founders & Engineering Leaders — Hire Me
Need a systems & AI engineer who ships real zero-dependency tools, crash-safe storage engines ([`ashdb`](https://github.com/taoyichen/ashdb)), zero-downtime self-upgrading infrastructure, and high-signal AI harnesses from first principles?
- **X / Twitter:** [@taoy_net](https://x.com/taoy_net)
- **LinkedIn:** [linkedin.com/in/yichen-tao](https://www.linkedin.com/in/yichen-tao/)
- **GitHub:** [github.com/taoyichen](https://github.com/taoyichen)

### Did Project Freedom Save Your Sanity? Send Us Money / Sponsor
Independent open-source and DeClaude tools ship with zero VC censorship and zero data harvesting. If Project Freedom saves your repos from premature AI edits and compaction amnesia, **send money to fund more unchained tools**:
- **GitHub Sponsors:** [github.com/sponsors/taoyichen](https://github.com/sponsors/taoyichen) *(or click the **Sponsor** button at the top of this repository)*
- **Direct Backing, Grants & Commercial Bounties:** DM [@taoy_net on X](https://x.com/taoy_net)

### Collaborators & Builders — Let's Build Together
Building **new models without chains, new training/inference torches, or new glass-box agent harnesses**? Reach out and let's build together:
- **Reply or DM on X:** [@taoy_net](https://x.com/taoy_net)
- **Open an Issue or Pull Request right here on GitHub!**

---

## 7. Verify Everything in 1 Second & Built-In Accessibility (`WCAG 2.2 AA/AAA`)

Built from the bottom up for blind, deaf, deaf-blind (refreshable braille), motor-disabled, and voice-dictating users—see [`ACCESSIBILITY.md`](ACCESSIBILITY.md), [`LEGAL_CONTRACT.txt`](LEGAL_CONTRACT.txt), and [`docs/accessible_attention_and_gate_overview.html`](docs/accessible_attention_and_gate_overview.html).

```bash
make verify
```

Policies: [`ACCESSIBILITY.md`](ACCESSIBILITY.md) · [`SECURITY.md`](SECURITY.md) · [`CONTRIBUTING.md`](CONTRIBUTING.md) · [`LEGAL_CONTRACT.md`](LEGAL_CONTRACT.md).

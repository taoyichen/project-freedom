# Project Freedom — Shape AI Agents in the Image of Human Engineers (High Mobility · Hands Before Code · Human-Brain Memory)

**Stop Tying Down Your AI Agent's Steering Wheel With 3,000-Line Persona Prompts, `/plan` Essay Theater, and Compaction Amnesia. Install Once in 60 Seconds. Pull Latest Updates Across Every Project. 100% Python 3 Stdlib (`sqlite3` `FTS5`). Zero Dependencies.**

Most AI agent "frameworks" make models *stupider*:
- They stuff thousands of lines of *"You are a Senior Staff Principal Architect"* roleplay and `/plan` / `/goal` / `/learn` ceremony into the prompt—drowning out **your** words and tying down the steering wheel so you can't pivot freely.
- They encourage agents to **hallucinate architectures from imagination** instead of touching the live CLI, API, database, or spreadsheet by hand first.
- At turn 35, chat compaction crushes your real requirements into mushy AI summaries—while naive RAG tools index AI essays (creating hallucination feedback loops) or dump 8,000 random tokens into context.

**Project Freedom v2** shapes agents to work like sharp human engineers:
1. **Unchained High Mobility (`FREEDOM.md`, Zero Identity, Zero Ceremony):** No persona cards, no `/plan` essay locks, no artificial phase gates. Move via the **shortest direct path** in *any* order you steer (`Hand -> Code -> Talk`, `Talk -> Hand`, `Spreadsheet -> Delete -> Code`, hopping across repos and projects), while enforcing permanent `protect` fences on sensitive paths.
2. **Hands & Feet Before Imagination (Embodied First Principles):** Touch live reality raw first, question every requirement, delete `"in-case"` bloat (*the best part is no part*), track unproved workflows in spreadsheets before databases, never be *confident and wrong*, and **automate last**.
3. **Human-Brain Associative Memory (`SQLite FTS5` + ACT-R, Zero Manual `forget`/GC):** Indexes **only verbatim human words and explicit notes** (never AI outputs). Uses **ACT-R power-law decay & retrieval strengthening**, **1-hop cross-episode spreading activation**, and **Zeigarnik open-intention boosts** (*"Oh, I forgot to get groceries!"*) to surface graded **Vivid** (~6–8 resonant sentences) and **Faint** (1–2 sentence peripheral cues) memories in `< 8 ms` under a strict **`<= 320`-token** ceiling (`0` tokens injected when nothing resonates).
4. **Install Once, Pull Updates Everywhere (`--link` or `freedom_cli.py pull`):** Symlink every local repo to one `project-freedom` clone (`--link`) or run `freedom_cli.py pull` inside any standalone/remote VM so you never repeat alignment discussions again.

---

## 1. Start Using Project Freedom in 60 Seconds (Zero Dependencies)

No `pip install`. No vector DB servers. No API keys. Runs on **100% Python 3 standard library** (`Python 3.9+` with built-in `sqlite3` `FTS5`) on macOS, Linux, and Windows.

```bash
git clone https://github.com/taoyichen/project-freedom.git

# Option A (Local Machine — Recommended): Symlink so one `git pull` updates ALL your projects at once!
python3 project-freedom/install.py --link --target /path/to/your/workspace

# Option B (Remote VM / Standalone Repo): Self-contained install that can `pull` updates anytime
python3 project-freedom/install.py --target /path/to/your/workspace
```

Every install automatically writes `.agents/.gitignore` so your private verbatim logs and `memory.db` never leak into Git.

### Everyday Commands

```bash
# 1. Check mobility state, associative human episode count & protected boundaries:
python3 .agents/scripts/freedom_cli.py status

# 2. Pull the latest FREEDOM.md guideline & engine updates without touching local state/memory:
python3 .agents/scripts/freedom_cli.py pull

# 3. Query your human-brain associative memory (ACT-R + 1-hop spreading activation):
python3 .agents/scripts/freedom_cli.py recall --associative "groceries working memory"

# 4. Unspool the contiguous human conversation around any recalled Episode ID:
python3 .agents/scripts/freedom_cli.py recall --episode 35 --before 2 --after 5

# 5. Fence off untouchable production paths/resources across ALL tool calls:
python3 .agents/scripts/freedom_cli.py protect "prod-secrets/" "live-cluster"

# 6. Pin an active thread or drop a human note directly into associative memory:
python3 .agents/scripts/freedom_cli.py pin "Track finance & immigration in Excel first before Mainframe DB"
python3 .agents/scripts/freedom_cli.py note "Don't forget to buy organic eggs and milk after finishing v2"
```

*(Need a temporary hard pause on repo writes while keeping `/tmp/` and `scratch/` open? Run `python3 .agents/scripts/freedom_cli.py brake on`, and `brake off` when ready. By default, `brake` is **OFF** for 100% friction-free mobility.)*

---

## 2. Five Everyday AI Agent Failures -> How Project Freedom Fixes Them

| The Everyday AI Failure | Why It Happens | How Project Freedom v2 Solves It |
| :--- | :--- | :--- |
| **1. Rigid Steering & Ceremony Bloat**<br>`/plan`, `/goal`, `/learn`, and giant `AGENTS.md` files lock the agent into robotic tracks. | Over-constraining prompts ties down the steering wheel and drowns your actual words in U-shaped attention. | **21-Line `FREEDOM.md` + Unchained Default Mobility:** Zero persona, zero ceremony. Pivots immediately across hands-on probes, spreadsheets, code, and dialogue in any order you steer. |
| **2. Hallucinated "Imagination" Engineering**<br>Agents invent 15 database tables and wrappers before testing 1 real command. | LLMs pattern-match GitHub boilerplate when disconnected from physical reality. | **Hands & Feet First:** Touch the live CLI, API, or spreadsheet raw by hand first; delete `"in-case"` parts; never be confident and wrong; automate only what survived manual operation. |
| **3. Compaction Amnesia & RAG Context Explosions**<br>Turn 40 forgets Turn 8—or vector RAG dumps 6,000 noisy AI tokens into context. | Summarizing AI summaries destroys nuance, while indexing AI text amplifies hallucinations. | **Human-Only `SQLite FTS5` + ACT-R Brain Memory:** Indexes *only* human words. Surfaces Vivid/Faint cues via spreading activation & Zeigarnik intention boosts inside a strict `<= 320`-token cap (`0` tokens on unrelated turns). |
| **4. 0-Bit Sycophancy & Jargon Dark Corners**<br>*"Great point! You're totally right!"* followed by opaque acronyms that botch unfamiliar internals. | In Shannon information theory, pure agreement carries `0` bits; jargon hides unverified guesses. | **High-Bit Communication:** Bans `0-bit` yes-man fluff and unexplained acronyms; unpacks unfamiliar internals in plain intuition so you stay in closed-loop control. |
| **5. Voice-to-Text Literalism & Drift Across Repos**<br>Speech-to-text phonetic slips derail prompts, and every repo has stale rules. | Literal token matching misreads dictation; copied `.md` files rot across folders. | **Phonetic Intent Decoding + `--link` / `pull`:** Resolves voice-dictation slips by context, and updates all your projects from one upstream source in 1 command. |

---

## 3. How the Human-Brain Associative Memory Works Under the Hood

Human brains don't keep everything in working memory—and humans don't run manual `forget()` garbage collection jobs either:
- **ACT-R Base-Level Activation (Zero Manual GC):** Every human turn is stored append-only in `SQLite FTS5` with activation $B_i = \ln\!\left(\sum_k \max(\Delta t_k, 0.5)^{-0.5}\right)$. Passing one-off remarks naturally decay below threshold over time without deleting a single row; memories that resonate vividly log a new retrieval pulse and grow stronger automatically.
- **Cross-Episode 1-Hop Spreading Activation (Zero Self-Echo):** Concepts co-occurring within an 8-term local sliding window across all paragraphs form weighted associative edges (`concept_edges`), bridging indirect associations across separate episodes while preventing single-word intra-episode self-echo.
- **Zeigarnik Open-Intention Boost:** Unfinished human intentions (*"don't forget"*, *"need to"*, *"later"*, *"after we"*) carry extra prospective activation so forgotten tasks pop right back into focus when a related topic comes up.
- **Resonance-Centered Graded Recall + Contiguous Unspooling:** Even inside a 500-word multi-topic message, excerpts center directly on the resonant paragraph (`VIVID`: ~6–8 sentences; `FAINT`: 1–2 sentence cue + Episode ID), and `recall --episode <ID>` unspools surrounding human turns (`turn - before .. turn + after`) so pronoun-linked follow-up sentences stay intact.

---

## 4. What's Inside (Clean, Auditable, Zero Bloat)

| Path | What It Does |
| :--- | :--- |
| [`FREEDOM.md`](FREEDOM.md) | 21-line canonical Human-First Engineering Guideline (High Mobility, Hands & Feet First, Low Idiot Index, High-Bit Communication). |
| [`install.py`](install.py) | 60-second zero-dependency installer supporting `--link` live symlinks and standalone `pull`-updatable installs. |
| [`project_freedom/memory.py`](project_freedom/memory.py) | Pure-stdlib `SQLite FTS5` + ACT-R + 1-hop spreading activation + Zeigarnik intention memory engine (`< 8 ms` query latency). |
| [`project_freedom/engine.py`](project_freedom/engine.py) | `PreInvocation` verbatim recorder & associative memory injector + unchained-by-default `PreToolUse` `protect` perimeter & optional manual `brake`. |
| [`project_freedom/cli.py`](project_freedom/cli.py) | Accessible plain-text CLI (`status`, `pull`, `recall`, `pin`, `note`, `unpin`, `protect`, `unprotect`, `brake`). |
| [`templates/skills/recall-user-words/SKILL.md`](templates/skills/recall-user-words/SKILL.md) | On-demand skill instructions for `--associative` and `--episode` memory unspooling. |
| [`docs/accessible_attention_and_gate_overview.html`](docs/accessible_attention_and_gate_overview.html) | High-contrast, screen-reader accessible (`WCAG 2.2 AA/AAA`) pipeline diagram & cognitive memory table. |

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
Need an engineer who works from raw physical reality first, ships zero-dependency tools, crash-safe storage engines ([`ashdb`](https://github.com/taoyichen/ashdb)), zero-downtime self-upgrading infrastructure, financial models, and high-signal AI harnesses?
- **X / Twitter:** [@taoy_net](https://x.com/taoy_net)
- **LinkedIn:** [linkedin.com/in/yichen-tao](https://www.linkedin.com/in/yichen-tao/)
- **GitHub:** [github.com/taoyichen](https://github.com/taoyichen)

### Did Project Freedom Save Your Sanity? Send Us Money / Sponsor
Independent open-source and DeClaude tools ship with zero VC censorship and zero data harvesting. If Project Freedom makes your agents sharper and faster, **send money to fund more unchained tools**:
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

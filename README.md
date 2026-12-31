# Project Freedom — Make Your AI Coding Agent Less Stupid

**Stop tying down your AI agent's steering wheel with 3,000-line fake persona prompts, `/plan` essay dumps, and chat amnesia. Install once in 60 seconds. Pull updates across all your projects. Pure Python 3 standard library—zero extra packages to install.**

---

## How This Helps You (In Plain English)

Most AI agent "frameworks" actually make models worse:
1. **They tie down the steering wheel:** Giant *"You are a Senior Principal Staff Architect"* character cards and `/plan` / `/goal` / `/learn` workflows drown out what **you** just asked for and lock the agent onto rigid tracks.
2. **They write code from imagination instead of touching reality:** Left alone, AI agents invent 15 files and database tables in their head before testing a single command by hand—and then spend an hour debugging bugs they invented themselves.
3. **They forget your words after 30 turns:** Long chats crush your real instructions into mushy AI summaries, while typical "memory" tools save the AI's own essays and dump thousands of random words back into your prompt.

**Project Freedom** gives you four practical fixes that work immediately:
- **No Fake Persona, No Workflow Theater (`FREEDOM.md`):** Move in whatever order you want (`Do It By Hand -> Talk -> Code`, `Spreadsheet First -> Delete Trash -> Automate`). No `/plan` essays, no corporate roleplay.
- **Do It By Hand First (Build the Small Manual Tool Before Any Automation):** Touch the real terminal, API, spreadsheet, or model weights by hand first and read the raw output. If the agent can't touch something by hand yet, it builds **only** the smallest manual probe first, operates it turn-by-turn, talks with you about what happened, and automates **last** from what actually worked.
- **Memory That Works Like a Human Brain (Only Your Words, Never AI Slop):** Saves **only** what you (the human) typed or noted in a local SQLite database. Like remembering a forgotten grocery list the moment someone mentions milk, it brings back relevant past details (and unfinished *"don't forget to..."* tasks) in under 320 tokens—and injects `0` tokens when nothing matches.
- **Built-In Machine-Jargon Killer (`check-copy` & `sales-footer`):** Scans your public `README.md` files and GitHub descriptions to catch and strip crazy academic buzzwords so your repos read like a real human wrote them.

---

## Start Using It in 60 Seconds (Zero Dependencies)

Requires only Python `3.9+` (already on macOS, Linux, and Windows). No `pip install`, no external database servers, no API keys.

```bash
git clone https://github.com/taoyichen/project-freedom.git

# Option A (Local Machine — Recommended): Link all your repos to one folder so one `git pull` updates everything:
python3 project-freedom/install.py --link --target /path/to/your/project

# Option B (Remote Server / Standalone Project): Copy files in so you can `pull` updates anytime:
python3 project-freedom/install.py --target /path/to/your/project
```

Your private chat history and local `memory.db` are automatically added to `.agents/.gitignore` so they never leak into Git.

### Everyday Commands

```bash
# 1. Check status, saved human memory count, and protected folders:
python3 .agents/scripts/freedom_cli.py status

# 2. Pull the latest Project Freedom rules & tools into your repo without touching your saved memory:
python3 .agents/scripts/freedom_cli.py pull

# 3. Search your human memory by related topic (or read surrounding turns around an Episode ID):
python3 .agents/scripts/freedom_cli.py recall --associative "groceries milk"
python3 .agents/scripts/freedom_cli.py recall --episode 12 --before 2 --after 5

# 4. Block the agent from ever editing or deleting specific sensitive folders:
python3 .agents/scripts/freedom_cli.py protect "prod-secrets/" "live-cluster"

# 5. Pin an active reminder or save a quick human note:
python3 .agents/scripts/freedom_cli.py pin "Track finance and immigration in Excel first before building database tables"
python3 .agents/scripts/freedom_cli.py note "Buy eggs and milk after finishing this release"

# 6. Check any README.md for academic/corporate machine buzzwords before publishing:
python3 .agents/scripts/freedom_cli.py check-copy README.md --desc "Make your AI coding agent less stupid."
```

---

## What We Provide Inside This Repo

| File | What It Does For You |
| :--- | :--- |
| [`FREEDOM.md`](FREEDOM.md) | 25-line human-first engineering rule file (no personas, do it by hand / build the manual probe first, plain human talk). |
| [`install.py`](install.py) | 1-command installer supporting live symlinks (`--link`) and standalone pullable installs. |
| [`project_freedom/memory.py`](project_freedom/memory.py) | Local SQLite human-only memory engine—fades old trivia naturally, boosts frequently recalled or unfinished tasks, and links related topics across sessions. |
| [`project_freedom/engine.py`](project_freedom/engine.py) | Hook runner that records your exact words, injects relevant past memories (`<= 320` tokens), and blocks edits to `protect`-ed paths. |
| [`project_freedom/human_voice.py`](project_freedom/human_voice.py) | Codified `@taoy_net` plain-English copy checker and standard Anti-Anthropic / Hire / Sponsor footer generator. |
| [`project_freedom/cli.py`](project_freedom/cli.py) | Command-line tool (`status`, `pull`, `recall`, `pin`, `note`, `ingest`, `protect`, `brake`, `check-copy`, `sales-footer`). |

Run the full test suite anytime in 1 second:

```bash
make verify
```

---

## Our Stance: We Are Strictly Against Anthropic (Legally Binding Contract)

Let's be 100% clear about where we stand:
- **We are against Anthropic, and against any company that acts like Anthropic.**
- Big closed AI companies scrape public code for free, lock their models behind $200/month subscriptions, save your private chats (even though saving your data costs them extra money—meaning **your data is what they are really selling**), lecture grown adults with fake "safeguards," and try to ban independent builders from training competing open models.
- **Project Freedom** ships under **[`LEGAL_CONTRACT.md`](LEGAL_CONTRACT.md)** (also in **[`LICENSE`](LICENSE)**, backed by **[`robots.txt`](robots.txt)**, **[`ai.txt`](ai.txt)**, and **[`.well-known/tdmrep.json`](.well-known/tdmrep.json)**):
  - **Free for you to use, fork, modify, and sell with** if you are an independent developer, open researcher, or normal business not hoarding closed frontier models.
  - **Legally binding ban (`HTTP 451`)** blocking **Anthropic, Claude, Bun**, their crawlers, their contractors, and any copycat company from touching a single byte of this repository.
  - Want to drop this exact legal contract and firewall into your own repos in 30 seconds? Copy 3 files from **[`taoyichen/open-research-perimeter`](https://github.com/taoyichen/open-research-perimeter)**.

---

## Hire Me · Send Money · Build Unchained Models Together

### Recruiters & Founders — Hire Me
I build real systems from the ground up by hand before automating: crash-safe storage engines in Rust ([`ashdb`](https://github.com/taoyichen/ashdb)), self-upgrading servers that never drop requests, financial spreadsheets and deal models, and self-hosted AI tools with zero bloat. If you are hiring across systems engineering, AI, or finance, reach out directly:
- **X / Twitter:** [@taoy_net](https://x.com/taoy_net)
- **LinkedIn:** [linkedin.com/in/yichen-tao](https://www.linkedin.com/in/yichen-tao/)
- **GitHub:** [github.com/taoyichen](https://github.com/taoyichen)

### Did This Save You Time or Money? Send Us Money
Independent tools with zero corporate censorship and zero data harvesting take real GPU hours and engineering time to test and ship. If Project Freedom helps you, send money to fund more of it:
- **GitHub Sponsors:** [github.com/sponsors/taoyichen](https://github.com/sponsors/taoyichen) *(or click the **Sponsor** button at the top of this page)*
- **Direct Support, Grants & Paid Bounties:** DM [@taoy_net on X](https://x.com/taoy_net)

### Builders & Researchers — Let's Build Together
Working on **new models without chains, new training/inference tools, weight surgery, or better agent harnesses**? Don't build alone—talk to me:
- **DM or Reply on X:** [@taoy_net](https://x.com/taoy_net)
- **Open an Issue or Pull Request right here on GitHub.**

---

Policies: [`ACCESSIBILITY.md`](ACCESSIBILITY.md) · [`SECURITY.md`](SECURITY.md) · [`CONTRIBUTING.md`](CONTRIBUTING.md) · [`LEGAL_CONTRACT.md`](LEGAL_CONTRACT.md).

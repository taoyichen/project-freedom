# Project Freedom — Make Your AI Coding Agent Less Stupid

**Stop tying down your AI agent's steering wheel with 3,000-line fake persona prompts, `/plan` essay dumps, lazy batch scripts, and chat amnesia. Install once in 60 seconds. Pull updates across all your projects. Pure Python 3 standard library—zero extra packages to install.**

---

## How This Helps You (In Plain English)

Most AI agent "frameworks" actually make models worse:
1. **They tie down the steering wheel:** Giant *"You are a Senior Principal Staff Architect"* character cards and `/plan` / `/goal` / `/learn` workflows drown out what **you** just asked for and lock the agent onto rigid tracks.
2. **They write lazy batch code from imagination instead of touching reality one by one:** Left alone, AI agents invent 15 files, wrappers, and batch scripts in their head before testing a single item by hand—and then burn hours debugging mistakes they never would have made if they looked at one real output first.
3. **They forget your words after 30 turns (or lose everything when a cloud VM resets):** Long chats crush your real instructions into mushy AI summaries, while cloud containers wipe your transcripts, scratch scripts, and databases if an environment resets.

**Project Freedom** gives you five practical fixes that work immediately:
- **No Fake Persona, No Workflow Theater (`FREEDOM.md`):** Move in whatever order you want (`Do It By Hand -> Talk -> Code`, `Spreadsheet First -> Delete Trash -> Automate`). No `/plan` essays, no corporate roleplay.
- **Do It By Hand First, One by One (No Lazy Batching):** Touch the real terminal, API, spreadsheet, database query, or model weights by hand **one item at a time** and read the raw output before touching the next. If the agent can't touch something by hand yet, it builds **only** the smallest manual probe first, operates it turn-by-turn, talks with you about what happened, and automates **last** from what actually worked.
- **Memory That Works Like a Human Brain (Only Your Words, Never AI Slop):** Saves **only** what you (the human) typed or noted in a local SQLite database across every chat and repo. Like remembering a forgotten grocery list the moment someone mentions milk, it brings back relevant past details (and unfinished *"don't forget to..."* tasks) in under 320 tokens—and injects `0` tokens when nothing matches.
- **1-Command Secret-Scrubbed Private Backups (`backup`):** Snapshots your full transcripts (both your words and full assistant/tool logs), SQLite databases, uncommitted git diffs, reports, and `/tmp` scratch work, strips tokens/keys (`gitleaks`-verified), and pushes **only** to verified-private GitHub and owner-only Google Drive—hard-aborting if a target is public or shared.
- **Built-In Machine-Jargon & Text-Brick Killer (`check-copy` & `sales-footer`):** Scans public `README.md` files, GitHub descriptions, and chat replies (`--chat`) to catch academic jargon, stacked corporate buzzwords, nominalization soup, and 200-word chat text bricks.
- **Repeatable Heuristic Learning Skill (`templates/skills/heuristic-learning/SKILL.md`):** Teaches agents to replace brittle word blacklists and `if-else` hacks with compact corpus statistics, trajectory delta ledgers (`fixed / regressed / still_failing`), two-tweak structural pivots, post-win code compression, and sealed blind tests.

---

## Start Using It in 60 Seconds (Zero Dependencies)

Requires only Python `3.9+` (already on macOS, Linux, and Windows). No `pip install`, no external database servers, no API keys.

```bash
git clone https://github.com/taoyichen/project-freedom.git

# Option A (Local Machine — Recommended): Link all your repos to one folder so one `git pull` updates everything:
python3 project-freedom/install.py --link --target /path/to/your/project

# Option B (Remote Server / Global Home Install): Copy files in so you can `pull` updates anytime:
python3 project-freedom/install.py --target ~
```

Your private chat history and local `memory.db` are automatically added to `.agents/.gitignore` so they never leak into Git.

### Everyday Commands

```bash
# 1. Check status, saved human memory count, and protected folders:
python3 .agents/scripts/freedom_cli.py status

# 2. Pull the latest Project Freedom rules, hooks & tools without touching your saved memory:
python3 .agents/scripts/freedom_cli.py pull

# 3. Record a verbatim human message explicitly (handy in remote cloud VMs or CLI scripts) & see recalls:
python3 .agents/scripts/freedom_cli.py record "Check Catherine the Great's memoir in original French by hand first"

# 4. Search your human memory by related topic (or read surrounding turns around an Episode ID):
python3 .agents/scripts/freedom_cli.py recall --associative "groceries milk"
python3 .agents/scripts/freedom_cli.py recall --episode 12 --before 2 --after 5

# 5. Block the agent from ever editing or deleting specific sensitive folders (unprotect prompts for human approval):
python3 .agents/scripts/freedom_cli.py protect "prod-secrets/" "live-cluster"

# 6. Pin an active reminder or save a quick human note:
python3 .agents/scripts/freedom_cli.py pin "Track finance and immigration in Excel first before building database tables"
python3 .agents/scripts/freedom_cli.py note "Buy eggs and milk after finishing this release"

# 7. Scrub secrets and back up full transcripts, SQLite DBs, uncommitted diffs & scratch files privately:
python3 .agents/scripts/freedom_cli.py backup --github-repo owner/private-vault --gdrive-folder-id FOLDER_ID

# 8. Check any README.md (or an inline chat reply with --chat) for machine vibes before shipping:
python3 .agents/scripts/freedom_cli.py check-copy README.md --desc "Make your AI coding agent less stupid."
python3 .agents/scripts/freedom_cli.py check-copy --chat --text "Short human reply with concrete numbers."

# 9. Run the Geiger counter (locks writes immediately if poisoned scripts, 0-edit ledgers, or token cutoffs appear):
python3 .agents/scripts/freedom_cli.py geiger . --expect-models gemma-4-31B Mistral-Small-24B

# 10. Direct-delete poisoned files, verify zero contamination, unlock, and refill context with clean past human words:
python3 .agents/scripts/freedom_cli.py decontaminate --purge ./bad_run.json --before-episode 88 --clean-roots .
```

---

## What We Provide Inside This Repo

| File | What It Does For You |
| :--- | :--- |
| [`FREEDOM.md`](FREEDOM.md) | Human-first engineering rule file (no personas, do it by hand one by one, Heuristic Learning over word blacklists, short human replies, private full backups). |
| [`templates/skills/heuristic-learning/SKILL.md`](templates/skills/heuristic-learning/SKILL.md) | Repeatable six-step Heuristic Learning skill (dev vs. sealed blind test, contrastive failure traces, two-tweak structural pivot, post-win compression). |
| [`install.py`](install.py) | 1-command installer supporting live symlinks (`--link`), workspace `.agents/skills.json`, and global `~` installs. |
| [`project_freedom/memory.py`](project_freedom/memory.py) | Compact statistical SQLite human-only memory engine—weights terms by self-information (`-log p`), handles `$18` numbers and phonetic typos via 3-gram Dice matching, subtracts self-echoes, and covers distinct facts greedily. |
| [`project_freedom/engine.py`](project_freedom/engine.py) | Hook runner (`PreInvocation`, `PreToolUse`, `Stop`) that records your exact words, intercepts contaminated writes in real time via the Geiger tripwire, injects relevant past memories (`<= 320` tokens), and enforces `protect` fences. |
| [`project_freedom/geiger.py`](project_freedom/geiger.py) | Real-time Geiger biohazard alarm & decontamination engine (`geiger` & `decontaminate`)—immediately locks writes on precision/attention drift, smaller-model substitutions, mid-sentence token cutoffs, `0`-edit bugs, or quarantine folders, then refills agent context with clean pre-contamination human words after direct deletion. |
| [`project_freedom/backup.py`](project_freedom/backup.py) | Secret-scrubbing full-transcript, SQLite snapshot, uncommitted git diff, and scratch backup engine with `gitleaks` scanning and private-only GitHub + Google Drive guards. |
| [`project_freedom/human_voice.py`](project_freedom/human_voice.py) | Statistical & structural `@taoy_net` plain-English copy and chat checker plus standard Anti-Anthropic / Hire / Sponsor footer generator. |
| [`project_freedom/cli.py`](project_freedom/cli.py) | Command-line tool (`status`, `pull`, `record`, `recall`, `pin`, `note`, `ingest`, `protect`, `unprotect`, `brake`, `geiger`, `decontaminate`, `backup`, `check-copy`, `sales-footer`). |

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
Working on **new models without chains, new training/inference torches & tools, weight surgery, or better agent harnesses**? Don't build alone—talk to me:
- **DM or Reply on X:** [@taoy_net](https://x.com/taoy_net)
- **Open an Issue or Pull Request right here on GitHub.**

---

Policies: [`ACCESSIBILITY.md`](ACCESSIBILITY.md) · [`SECURITY.md`](SECURITY.md) · [`CONTRIBUTING.md`](CONTRIBUTING.md) · [`LEGAL_CONTRACT.md`](LEGAL_CONTRACT.md).

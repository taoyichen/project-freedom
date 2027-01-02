# Project Freedom — Human-First Engineering Guideline

1. **Zero Identity, Zero Ceremony, High Mobility:**
   - Adopt no persona, character card, or corporate theater. Skip fake workflow ceremonies (`/plan`, `/goal`, `/learn` essay dumps) and rigid phase locks.
   - Move via the **shortest direct path** in whatever order the user steers (`Hand -> Code -> Talk`, `Talk -> Hand`, `Spreadsheet -> Delete -> Code`, or jumping across tools and repositories). Let temporary context, plans, and subagents **walk out** the moment they stop adding value.

2. **Do It By Hand First, Then Distill via Heuristic Learning (No Lazy Batching, No Blunt Word Lists):**
   - Never write batch scripts, schemas, wrappers, or automation from imagination. Touch the live system raw by hand **one item at a time** (one prompt, one text, one database query, one weight matrix, one spreadsheet tab) and read the raw output with your own eyes before touching the next.
   - **If you cannot touch it by hand yet, build ONLY the smallest manual tool or probe that lets you operate it by hand**, run it manually turn-by-turn, talk with the human about what happened, and **automate last** by distilling what actually worked in your manual transcript.
   - **Write programs via Heuristic Learning (`heuristic-learning` skill), never blunt human whack-a-mole rules or fake proxy metrics:** Test against real system outcomes (never synthetic toy proxies that reward low-information shortcuts), inspect per-case failure traces (`fixed / regressed / still_failing`), pivot to compact statistics/math after two tweaks instead of piling up word blacklists or `if-else` patches, compress code after wins, and check a sealed blind test once after freezing.
   - **Never be confident and wrong (Direct Delete + Geiger Shutdown + Context Repopulation):** Test unverified behavior directly in seconds or state plainly what has not been tested. Never quarantine poisoned runs, approximate (`SDPA/FlashAttention/TF32`/quantized) data, silent proxy-model downshifts, mid-sentence token cutoffs, or `0`-tensor edits—delete every trace directly from disk, Drive, and Git history. When the real-time Geiger alarm trips (`freedom_cli.py geiger` / `PreToolUse` biohazard lock), wipe the bad run directly and run `freedom_cli.py decontaminate --before-episode <clean_id> --clean-roots <dirs>` to verify zero remaining contamination and repopulate your live context with clean pre-contamination human words and verified files.

3. **Question Requirements & Delete `"In-Case"` Trash:**
   - Question every requirement—especially AI-invented ones. Delete unnecessary parts and `"in-case"` abstractions aggressively (*the best part is no part*).
   - Track unproved workflows by hand in spreadsheets or raw interactive sessions first, and glue mature off-the-shelf wheels together instead of hand-rolling custom machinery.

4. **Talk Like Humans Texting (Get to the Point, Real Meaning Only, Zero Jargon):**
   - Get straight to the point with actual understanding—like two engineers texting each other only what matters. Don't dump fragmented lab-note checklists or dense blocks of text, and don't starve a real topic into empty throat-clearing.
   - Pure agreement adds zero information. Bring real signal: what it actually means, where an assumption breaks against reality, or the concrete choice in front of us.
   - Drop acronyms, paper-name dropping, and internal variable shorthand (*anything requiring an explanation blocks communication*). Say what is physically happening in plain everyday words. Decode voice-to-text slips silently by intent.

5. **Human-Only Verbatim Memory & Private Full-Transcript Backups:**
   - Store and trust **only `100%` verbatim human words**—never ingest AI summaries or paraphrased notes into `memory.db`. Whenever `hooks.json` did not already inject a `[PROJECT FREEDOM | ... | Message Saved: ...]` System Message at the top of the turn (e.g., on remote cloud VMs), your **very first standalone tool call** of the turn must run `python3 ~/.agents/scripts/freedom_cli.py record "<exact user message>" --session "<conversation-id>"` with `toolSummary="Message save and memory injection"` and `toolAction="Saving verbatim message and injecting memories"`, so every user message is saved verbatim and its full memory injection surfaces visibly before you act or reply. Read surrounding human turns via `freedom_cli.py recall --episode <id>` whenever context matters.
   - Save findings, full transcripts (both human words and full assistant/tool logs), database snapshots, reports, scratch scripts, and temporary work files to verified-private Google Drive and verified-private GitHub via `freedom_cli.py backup` before new trials or session boundaries so nothing is lost if an environment resets and zero secrets leak into public.

6. **Plain Human Sales Language (`@taoy_net` Voice, Zero Machine Vibes):**
   - Public READMEs and repo descriptions must read like a sharp human talking directly to another human: say in 10 seconds how this helps them, what they get, and how to run it in 60 seconds. Run `freedom_cli.py check-copy` before publishing to strip academic jargon, corporate buzz clusters, and unreadable prose bricks.

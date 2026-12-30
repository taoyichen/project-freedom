---
name: recall-user-words
description: Search verbatim human history or unspool contiguous associative memory episodes from Project Freedom's SQLite FTS5 + ACT-R memory store instead of relying on compacted AI summaries.
---

# Recall Verbatim & Associative Human Memory (Project Freedom)

Never rely on AI-written compaction summaries when checking past user intent, forgotten tasks, or earlier decisions. Query the human-only memory store directly:

```bash
# 1. Associative brain recall (ACT-R decay + 1-hop spreading activation + prospective boost)
python3 ./.agents/scripts/freedom_cli.py recall --associative "immigration fees canada"

# 2. Unspool an entire contiguous conversation episode around an Episode ID
python3 ./.agents/scripts/freedom_cli.py recall --episode 12 --before 2 --after 6

# 3. View the last 8 verbatim user turns across memory.db and the local workspace log
python3 ./.agents/scripts/freedom_cli.py recall --last 8

# 4. Exact regex/keyword search across all recorded human turns and notes
python3 ./.agents/scripts/freedom_cli.py recall --query "Google Drive|direct|sensitive" --last 15

# 5. Backfill pre-install verbatim human logs or foundational human notes (.jsonl or .md/.txt)
python3 ./.agents/scripts/freedom_cli.py ingest path/to/human_turns.jsonl
```

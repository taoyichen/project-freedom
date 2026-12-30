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

# 3. View the last 8 verbatim user turns in the current workspace
python3 ./.agents/scripts/freedom_cli.py recall --last 8

# 4. Exact regex/keyword search across verbatim user turns
python3 ./.agents/scripts/freedom_cli.py recall --query "spreadsheet|formula" --last 15
```

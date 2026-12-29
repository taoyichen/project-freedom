---
name: recall-user-words
description: Search or inspect the user's exact verbatim historical messages from user_verbatim_log.jsonl instead of relying on compacted AI summaries. Use whenever checking past user requirements, nuances, open threads, or after context compaction.
---

# Recall Verbatim User Words (Project Freedom)

Never rely on AI-written compaction summaries when verifying what the user actually asked or meant. Query the append-only verbatim log directly:

```bash
# View the last 8 verbatim user turns
python3 ./.agents/scripts/freedom_cli.py recall --last 8

# Search all verbatim user messages by regex or keyword
python3 ./.agents/scripts/freedom_cli.py recall --query "architecture|contract|budget" --last 15

# Inspect a specific turn number verbatim
python3 ./.agents/scripts/freedom_cli.py recall --turn 12
```

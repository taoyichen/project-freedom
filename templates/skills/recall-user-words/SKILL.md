---
name: recall-user-words
description: Record verbatim human messages, search human-only SQLite memory by related ideas, unspool surrounding conversation turns, or run secret-scrubbed private backups instead of trusting AI summaries.
---

# Recall Verbatim Human Memory & Private Backups (Project Freedom)

Never rely on AI-written compaction summaries when checking past user intent, forgotten tasks, or earlier decisions. Query and update the human-only SQLite memory store directly:

```bash
# 1. Record a new verbatim human message and print any triggered past recalls (for remote/CLI sessions):
python3 ~/.agents/scripts/freedom_cli.py record "Exact user words here" --session "chat-id"

# 2. Search human memory by related topic (fades old trivia, boosts unfinished tasks and linked ideas):
python3 ~/.agents/scripts/freedom_cli.py recall --associative "immigration fees canada"

# 3. Read the surrounding human turns before and after an Episode ID:
python3 ~/.agents/scripts/freedom_cli.py recall --episode 12 --before 2 --after 6

# 4. View the last 8 verbatim user turns across memory.db and the local workspace log:
python3 ~/.agents/scripts/freedom_cli.py recall --last 8

# 5. Exact regex/keyword search across all recorded human turns and notes:
python3 ~/.agents/scripts/freedom_cli.py recall --query "Google Drive|direct|sensitive" --last 15

# 6. Backfill pre-install verbatim human logs or foundational human notes (.jsonl or .md/.txt):
python3 ~/.agents/scripts/freedom_cli.py ingest path/to/human_turns.jsonl

# 7. Scrub secrets and back up full transcripts, SQLite snapshots, artifacts & scratch files privately:
python3 ~/.agents/scripts/freedom_cli.py backup --github-repo owner/private-vault --gdrive-folder-id FOLDER_ID
```

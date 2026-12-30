# Security Policy

## Local-Only Zero-Exfiltration Design
- **Zero Telemetry & Zero Third-Party Dependencies:** Project Freedom uses **100% Python 3 standard library** (`sqlite3` with `FTS5`, `json`, `pathlib`, `re`, `argparse`, `datetime`). Runtime hooks never make network calls, never install third-party packages, and store your verbatim logs and associative memory SQLite database strictly locally (automatically `.gitignore`d inside `.agents/` so private prompts never leak into Git). Only an explicit manual `freedom_cli.py pull` fetches upstream guideline updates via `git`.
- **Hard Perimeter Fences & Tamper-Protected Optional Brake:** Sensitive paths and commands registered via `freedom_cli.py protect` are deterministically blocked (`deny`) across all tool calls. When the optional manual write brake is engaged (`freedom_cli.py brake on`), agents cannot silently overwrite `harness_brake.json`; releasing the brake via `freedom_cli.py brake off` triggers an explicit `force_ask` human confirmation prompt.

## Reporting Vulnerabilities
Report security issues privately via X DM to [@taoy_net](https://x.com/taoy_net) or via GitHub Security Advisories on [`taoyichen/project-freedom`](https://github.com/taoyichen/project-freedom).

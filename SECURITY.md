# Security Policy

## Local-Only Zero-Exfiltration Design
- **Zero Network Calls & Zero Third-Party Dependencies:** Project Freedom uses **100% Python 3 standard library** (`json`, `pathlib`, `re`, `argparse`, `datetime`). It never phones home, never installs third-party packages, and stores your verbatim conversation history strictly locally inside `.agents/state/` (automatically `.gitignore`d so private prompts are never committed to Git).
- **Tamper-Resistant Mode Lock:** Agents in `dialogue` mode cannot directly overwrite `harness_mode.json` via file-edit tools or raw shell redirections; transitioning from `dialogue` to `build` triggers an explicit `force_ask` human confirmation prompt.

## Reporting Vulnerabilities
Report security issues privately via X DM to [@taoy_net](https://x.com/taoy_net) or via GitHub Security Advisories on [`taoyichen/project-freedom`](https://github.com/taoyichen/project-freedom).

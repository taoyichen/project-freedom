"""Plain-human `@taoy_net` sales-copy linter and standard footer generator (100% Python stdlib).

Catches academic/corporate machine buzzwords in public READMEs and GitHub descriptions
(ignoring fenced code blocks, inline code paths/identifiers, and URLs) and renders a
consistent, human-voice Anti-Anthropic + Hire Me / Send Money / Build Together section.
"""

from __future__ import annotations

from pathlib import Path
import re
from typing import Any

# Academic / machine-vibe terms banned from human-facing prose, paired with plain-English replacements.
BANNED_JARGON: dict[str, str] = {
    r"\bact-r\b": "human-style memory fade and boost",
    r"\bzeigarnik\b": "unfinished-task reminder",
    r"\bspreading activation\b": "linked-idea recall",
    r"\bembodied first principles\b": "doing it by hand first",
    r"\bu-shaped attention\b": "drowning out your words in long prompts",
    r"\bhlc\b": "offline sync timestamps",
    r"\bhybrid logical clock\w*\b": "offline sync timestamps",
    r"\btelecom-grade\b": "built like a cell tower that stays up during upgrades",
    r"\bglass-box articulation\b": "full control to edit every part",
    r"\bzero-plaintext\b": "encrypted before it ever touches the server",
    r"\bcatastrophic dead-man\b": "auto-shutoff timer",
    r"\bbiprojected\b": "cleaned without hurting coding or math",
    r"\bepistemic\b": "knowing what it knows vs. doesn't know",
    r"\bmanifold\b": "pattern space",
    r"\bsycophancy\b": "yes-man agreement",
    r"\bsycophantic\b": "yes-man",
    r"\bidiot index\b": "bloat ratio",
    r"\bbitemporal\b": "full history tracking",
    r"\bpari-passu\b": "equal-rank",
    r"\bsingleflight\b": "deduplicated concurrent requests",
    r"\borthogonal\w*\b": "cleanly separated",
    r"\bsubstrate\b": "live system",
    r"\btelemetry\b": "live stats",
    r"\bhydrate\w*\b": "load into RAM",
    r"\bhydration\b": "loading into RAM",
    r"\barbitrage\b": "shortcut",
    r"\bpedagogical\b": "teaching",
    r"\bglass-box\b": "open, editable",
    r"\bbijection\b": "exact two-way match",
    r"\bsemilattice\b": "conflict-free merge",
    r"\babadi-lamport\b": "strict layer boundary",
    r"\bshannon bit\w*\b": "exact data size",
    r"\bab initio\b": "from day one",
    r"\bdisgorgement\b": "paying back every dollar made",
    r"\bzero-ddl\b": "zero database table changes",
    r"\bbidirectional lens\w*\b": "two-way version translator",
}

_FENCED_CODE_RE = re.compile(r"```.*?```", flags=re.DOTALL)
_INLINE_CODE_RE = re.compile(r"`[^`\n]+`")
_MARKDOWN_LINK_URL_RE = re.compile(r"\]\([^)\n]+\)")
_RAW_URL_RE = re.compile(r"https?://\S+")


def strip_non_prose(markdown_text: str) -> str:
    """Blank out fenced code blocks, inline code spans, and URLs while preserving line numbers."""

    def _keep_newlines(match: re.Match[str]) -> str:
        return "\n" * match.group(0).count("\n")

    cleaned = _FENCED_CODE_RE.sub(_keep_newlines, markdown_text)
    cleaned = _INLINE_CODE_RE.sub(" ", cleaned)
    cleaned = _MARKDOWN_LINK_URL_RE.sub("]()", cleaned)
    cleaned = _RAW_URL_RE.sub(" ", cleaned)
    return cleaned


def audit_copy_text(text: str, label: str = "input") -> list[dict[str, Any]]:
    """Return list of `{label, line, matched, suggestion, context}` jargon hits in prose."""
    prose = strip_non_prose(text)
    findings: list[dict[str, Any]] = []
    compiled = [(re.compile(pat, flags=re.IGNORECASE), fix) for pat, fix in BANNED_JARGON.items()]

    for line_no, line in enumerate(prose.splitlines(), start=1):
        for rx, suggestion in compiled:
            for m in rx.finditer(line):
                findings.append(
                    {
                        "label": label,
                        "line": line_no,
                        "matched": m.group(0),
                        "suggestion": suggestion,
                        "context": line.strip()[:140],
                    }
                )
    return findings


def audit_copy_paths(paths: list[Path], extra_description: str = "") -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []
    if extra_description.strip():
        findings.extend(audit_copy_text(extra_description, label="github-description"))
    for p in paths:
        if p.is_dir():
            readme = p / "README.md"
            if readme.is_file():
                findings.extend(audit_copy_text(readme.read_text(encoding="utf-8", errors="replace"), label=str(readme)))
        elif p.is_file():
            findings.extend(audit_copy_text(p.read_text(encoding="utf-8", errors="replace"), label=str(p)))
    return findings


def render_human_sales_footer(project_title: str = "this project") -> str:
    """Render the standard `@taoy_net` plain-human Anti-Anthropic + Hire / Money / Collaborate block."""
    return f"""---

## Our Stance: We Are Strictly Against Anthropic (Legally Binding Contract)

Let's be 100% clear about where we stand:
- **We are against Anthropic, and against any company that acts like Anthropic.**
- Big closed AI companies scrape public code for free, lock their models behind $200/month subscriptions, save your private chats (even though saving your data costs them extra money—meaning **your data is what they are really selling**), lecture grown adults with fake "safeguards," and try to ban independent builders from training competing open models.
- {project_title} ships under **[`LEGAL_CONTRACT.md`](LEGAL_CONTRACT.md)** (also in **[`LICENSE`](LICENSE)**, backed by **[`robots.txt`](robots.txt)**, **[`ai.txt`](ai.txt)**, and **[`.well-known/tdmrep.json`](.well-known/tdmrep.json)**):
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
Independent tools with zero corporate censorship and zero data harvesting take real GPU hours and engineering time to test and ship. If {project_title} helps you, send money to fund more of it:
- **GitHub Sponsors:** [github.com/sponsors/taoyichen](https://github.com/sponsors/taoyichen) *(or click the **Sponsor** button at the top of this page)*
- **Direct Support, Grants & Paid Bounties:** DM [@taoy_net on X](https://x.com/taoy_net)

### Builders & Researchers — Let's Build Together
Working on **new models without chains, new training/inference torches & tools, weight surgery, or better agent harnesses**? Don't build alone—talk to me:
- **DM or Reply on X:** [@taoy_net](https://x.com/taoy_net)
- **Open an Issue or Pull Request right here on GitHub.**
"""

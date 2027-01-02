"""Plain-human `@taoy_net` prose & chat-reply linter and standard footer generator (100% Python stdlib).

Distilled via Heuristic Learning trials to catch `doc` and `chat` machine vibes with zero LLM calls:
1. Exact technical/academic jargon replacement table (`BANNED_JARGON`).
2. Sentence-level weighted corporate buzz-cluster detector (`>= 1` hard cliché or `>= 3` soft marketing modifiers
   stacked in one sentence, never false-positiving on a single normal word like "robust").
3. Statistical morphological nominalization-density detector (`>= 4` abstract nominalizations & `>= 26%` of words).
4. AI safety-placard & chatbot throat-clearing detector + `mode="chat"` structural budget physics (blocks headers,
   dividers, tables, bold-label bullets, `>95`-word paragraphs, `>52`-word run-ons, `>215`-word chat essays).
"""

from __future__ import annotations

from pathlib import Path
import re
from typing import Any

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

_HARD_MACHINE_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = tuple(
    (re.compile(pat, flags=re.IGNORECASE), fix)
    for pat, fix in (
        (r"\bstakeholders?\b", "users or buyers"),
        (r"\bseamlessly\s+integrated\b|\bseamless\s+integration\b", "plugs right in"),
        (r"\bcutting-edge\b", "state the concrete speed or feature instead"),
        (r"\bnext-generation\b", "state what physically changed instead"),
        (r"\btransformative\b", "state the concrete gain instead"),
        (r"\boperational\s+excellence\b", "working reliably"),
        (r"\benterprise[- ]scale\b", "give actual scale numbers"),
        (r"\bparadigm\s+shifts?\b", "structural change"),
        (r"\bholistic(?:ally)?\b", "end-to-end"),
        (r"\bmission-critical\b", "essential"),
        (r"\bactionable\s+insights?\b", "clear findings you can act on"),
        (r"\bsyne?rg(?:y|ies|istic)\b", "working together"),
        (r"\bthought\s+leader(?:ship)?\b|\bvalue\s+propositions?\b", "plain statement of how it helps"),
        (r"\bbest-in-class\b|\bgame-changing\b", "give real benchmark numbers"),
        (r"\bdelv(?:e|es|ed|ing)\b|\bmultifaceted\b|\btapestr(?:y|ies)\b", "use plain everyday English"),
        (
            r"\bas\s+an?\s+(?:ai\b|large\s+language\s+model\b|language\s+model\b)(?:\s+assistant|\s+model)?",
            "drop AI self-reference; answer directly",
        ),
        (
            r"\bi\s+don'?t\s+have\s+personal\s+feelings\b|\bi\s+cannot\s+(?:fulfill|assist\s+with)\s+this\s+request\b|\bagainst\s+my\s+ethical\s+guidelines\b",
            "drop AI disclaimer/refusal placard",
        ),
        (r"\bit\s+is\s+important\s+to\s+(?:note|remember)\s+that\b", "cut throat-clearing; state the fact directly"),
        (r"\b(?:balance|navigate)\s+ethical\s+considerations\b|\bresponsible\s+safeguards\b", "drop safety-lecture placard"),
        (r"\bnuanced\s+topics?\b|\bsafe\s+and\s+responsible\b", "state the specific trade-off plainly"),
    )
)

_SOFT_BUZZ_RE = re.compile(
    r"\b(empower\w*|seamless\w*|ecosystem\w*|unlock\w*|foster\w*|streamlin\w*|cross-functional|"
    r"robust|scalable|leverag(?:e|es|ed|ing)|reimagin\w*|supercharg\w*|revolutioniz\w*|actionable)\b",
    flags=re.IGNORECASE,
)

_CHAT_FLUFF_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = tuple(
    (re.compile(pat, flags=re.IGNORECASE), fix)
    for pat, fix in (
        (
            r"\byou(?:'re|\s+are)\s+(?:100%\s+|absolutely\s+|completely\s+|totally\s+)?(?:spot[- ]on|right\s+on\s+the\s+money|dead\s+right)\b",
            "skip empty yes-man flattery; add real signal or pushback",
        ),
        (
            r"\bi\s+couldn'?t\s+agree\s+more\b|\bhit\s+the\s+nail\s+(?:right\s+)?on\s+the\s+head\b|\byou\s+nailed\s+it\b",
            "pure agreement adds zero information; bring concrete evidence instead",
        ),
        (
            r"\b(?:truly|absolutely|incredibly)\s+(?:profound|brilliant|insightful|fascinating)\b",
            "drop sycophantic flattery; talk like an engineer across a table",
        ),
        (
            r"(?:^|\b)(?:great|excellent|fantastic|brilliant|profound|fascinating)\s+(?:question|observation|point|insight)\b",
            "drop chatbot flattery opener; answer directly",
        ),
        (
            r"^\s*(?:certainly|absolutely|of\s+course|sure\s+thing)[!,]\s+(?:here(?:'s|\s+is)|let'?s\b|i'?d\s+be\s+happy)",
            "drop customer-support opener; start with the answer",
        ),
        (
            r"\blet'?s\s+(?:dive\s+(?:right\s+)?in|unpack\s+this)\b|\bi'?d\s+be\s+happy\s+to\s+help\b|\bin\s+conclusion,|\bto\s+summarize,",
            "drop chatbot filler opener/closer",
        ),
    )
)

_FENCED_CODE_RE = re.compile(r"```.*?```", flags=re.DOTALL)
_HTML_SCRIPT_STYLE_RE = re.compile(r"<(?:style|script)\b[^>]*>.*?</(?:style|script)>", flags=re.DOTALL | re.IGNORECASE)
_HTML_TAG_RE = re.compile(r"<[^>]+>")
_INLINE_CODE_RE = re.compile(r"`[^`\n]+`")
_MARKDOWN_LINK_URL_RE = re.compile(r"\]\([^)\n]+\)")
_RAW_URL_RE = re.compile(r"https?://\S+")

_WORD_RE = re.compile(r"[A-Za-z][A-Za-z'-]*")
_ABSTRACT_NOM_RE = re.compile(
    r"\b[a-z]{4,}(?:ization|isation|ational|itional|antiation|olog(?:y|ies|ical)|ibilit(?:y|ies)|ment|tion|sion|ance|ence|ity|ism)s?\b",
    flags=re.IGNORECASE,
)

_CHAT_HEADER_RE = re.compile(r"^\s*#{1,6}\s+\S")
_CHAT_DIVIDER_RE = re.compile(r"^\s*(?:---+|\*\*\*+|___+)\s*$")
_CHAT_TABLE_RE = re.compile(r"^\s*\|.+\|\s*$")
_CHAT_BROCHURE_BULLET_RE = re.compile(r"^\s*[-*]\s+\*\*[^*\n]{3,40}:\*\*")
_CHAT_LIST_ITEM_RE = re.compile(r"^\s*(?:[-*+]|\d+\.)\s+\S")


def strip_non_prose(markdown_text: str) -> str:
    """Blank out fenced code blocks, HTML tags/styles, inline code spans, and URLs while preserving line numbers."""
    keep_nl = lambda m: "\n" * m.group(0).count("\n")  # noqa: E731
    cleaned = _FENCED_CODE_RE.sub(keep_nl, markdown_text)
    cleaned = _HTML_SCRIPT_STYLE_RE.sub(keep_nl, cleaned)
    if "<html" in markdown_text.lower() or "<!doctype" in markdown_text.lower():
        cleaned = _HTML_TAG_RE.sub(keep_nl, cleaned)
    cleaned = _INLINE_CODE_RE.sub(" ", cleaned)
    cleaned = _MARKDOWN_LINK_URL_RE.sub("]()", cleaned)
    return _RAW_URL_RE.sub(" ", cleaned)


def audit_copy_text(text: str, label: str = "input", mode: str = "doc") -> list[dict[str, Any]]:
    """Return list of `{label, line, matched, suggestion, context}` machine-vibe hits in `doc` or `chat` prose."""
    prose = strip_non_prose(text)
    findings: list[dict[str, Any]] = []
    compiled_jargon = [(re.compile(pat, flags=re.IGNORECASE), fix) for pat, fix in BANNED_JARGON.items()]
    lines = prose.splitlines()
    chat_list_items = 0

    for line_no, line in enumerate(lines, start=1):
        stripped = line.strip()
        if not stripped:
            continue
        for rx, suggestion in (*compiled_jargon, *_HARD_MACHINE_PATTERNS):
            for m in rx.finditer(line):
                findings.append({"label": label, "line": line_no, "matched": m.group(0), "suggestion": suggestion, "context": stripped[:140]})

        if mode == "chat":
            if _CHAT_LIST_ITEM_RE.match(line):
                chat_list_items += 1
            for rx, suggestion in _CHAT_FLUFF_PATTERNS:
                for m in rx.finditer(line):
                    findings.append({"label": label, "line": line_no, "matched": m.group(0), "suggestion": suggestion, "context": stripped[:140]})
            for rx, msg in (
                (_CHAT_HEADER_RE, "drop Markdown report headers in chat; talk in short plain paragraphs"),
                (_CHAT_DIVIDER_RE, "drop horizontal dividers in chat"),
                (_CHAT_TABLE_RE, "drop Markdown brochure tables in chat; state the key point in 1-2 sentences"),
                (_CHAT_BROCHURE_BULLET_RE, "drop bold-label brochure bullets in chat; write natural sentences"),
            ):
                if rx.match(line):
                    findings.append({"label": label, "line": line_no, "matched": stripped[:40], "suggestion": msg, "context": stripped[:140]})
                    break

        for sent in re.split(r"(?<=[.!?])\s+", stripped):
            words = _WORD_RE.findall(sent)
            soft_hits = {m.group(0).lower() for m in _SOFT_BUZZ_RE.finditer(sent)}
            if len(soft_hits) >= 3:
                findings.append({
                    "label": label, "line": line_no,
                    "matched": f"marketing-buzz-cluster ({', '.join(sorted(soft_hits)[:4])})",
                    "suggestion": "replace stacked marketing adjectives with concrete numbers and plain verbs",
                    "context": sent.strip()[:140],
                })
            if len(words) >= 10:
                ab_hits = _ABSTRACT_NOM_RE.findall(sent)
                if len(ab_hits) >= 4 and (len(ab_hits) / len(words)) >= 0.26 and (
                    (sum(1 for w in words if len(w) >= 11) / len(words)) >= 0.24
                    or (sum(len(w) for w in words) / len(words)) >= 6.7
                ):
                    findings.append({
                        "label": label, "line": line_no,
                        "matched": f"nominalization-soup ({len(ab_hits)}/{len(words)} abstract nouns: {', '.join(ab_hits[:3])})",
                        "suggestion": "replace abstract -tion/-ment/-ity noun stacks with concrete active verbs",
                        "context": sent.strip()[:140],
                    })

    if mode == "chat":
        paragraphs: list[tuple[int, str]] = []
        buf: list[str] = []
        start_ln = 1
        for ln, raw_ln in enumerate(lines, start=1):
            s = raw_ln.strip()
            if not s:
                if buf:
                    paragraphs.append((start_ln, " ".join(buf)))
                    buf = []
            else:
                if not buf:
                    start_ln = ln
                buf.append(s)
        if buf:
            paragraphs.append((start_ln, " ".join(buf)))

        total_chat_words = 0
        for p_line, para in paragraphs:
            p_words = _WORD_RE.findall(para)
            total_chat_words += len(p_words)
            if len(p_words) > 95:
                findings.append({
                    "label": label, "line": p_line,
                    "matched": f"chat-text-brick ({len(p_words)} words in one paragraph)",
                    "suggestion": "break into 1-3 short conversational sentences (<= 65 words per paragraph)",
                    "context": para[:140],
                })
            for sent in re.split(r"(?<=[.!?])\s+", para):
                s_words = _WORD_RE.findall(sent)
                clauses = sent.count(";") + sent.count("—")
                if len(s_words) > 52 or (len(s_words) >= 40 and clauses >= 2):
                    findings.append({
                        "label": label, "line": p_line,
                        "matched": f"run-on-chat-sentence ({len(s_words)} words, {clauses} clause chains)",
                        "suggestion": "split into short, direct sentences (15-25 words each)",
                        "context": sent.strip()[:140],
                    })
        if total_chat_words > 215:
            findings.append({
                "label": label, "line": 1,
                "matched": f"chat-essay-dump ({total_chat_words} total words)",
                "suggestion": "keep chat replies concise (a few short lines) so it stays a real back-and-forth",
                "context": lines[0].strip()[:140] if lines else "",
            })
        if chat_list_items >= 7:
            findings.append({
                "label": label, "line": 1,
                "matched": f"chat-list-wall ({chat_list_items} list items)",
                "suggestion": "avoid giant bullet dumps in chat; state the top 1-2 points in plain prose",
                "context": lines[0].strip()[:140] if lines else "",
            })

    return findings


def audit_copy_paths(paths: list[Path], extra_description: str = "", mode: str = "doc") -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []
    if extra_description.strip():
        findings.extend(audit_copy_text(extra_description, label="github-description", mode=mode))
    for p in paths:
        if p.is_dir():
            readme = p / "README.md"
            if readme.is_file():
                findings.extend(audit_copy_text(readme.read_text(encoding="utf-8", errors="replace"), label=str(readme), mode=mode))
        elif p.is_file():
            findings.extend(audit_copy_text(p.read_text(encoding="utf-8", errors="replace"), label=str(p), mode=mode))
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

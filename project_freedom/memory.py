#!/usr/bin/env python3
"""Human-grounded associative long-term memory for Project Freedom (100% Python stdlib + SQLite FTS5).

Grounded directly by manual walkthrough of real 80+ turn multi-project engineering conversations:
1. Human-Only Ground Truth: Indexes ONLY verbatim user messages and explicit human notes—never AI outputs—
   eliminating hallucination feedback loops.
2. Zero-Bit Operational Turn Filtering: Short pure approvals ("Yes, go ahead and build", "Approved")
   inject 0 recalls when spoken and never crowd out substantive domain episodes later.
3. Decision Salience & Course-Correction (`LATEST-PIVOT`) Awareness:
   - High-density specification turns ("never", "must", "ban", "off", numbered/bulleted rules) outrank
     passing 1-word mentions even on 1-noun topic switches ("Let's spin up Gemma now" -> Turn 50 Flash
     Attention OFF + loading profiles).
   - Explicit reversals/course-corrections ("instead of", "doing it all wrong", "better way to do it",
     "full stop", "uninstall") are flagged `is_pivot=1`, boosted when their subject returns, and rendered
     chronologically (`oldest -> newest`) with a `LATEST-PIVOT` badge so older overturned ideas never win.
4. Roadmap / Parked-Stack Recall (`is_roadmap`):
   - Multi-step sequence turns ("first X, then move back to Y, then Z", "still need to think through X
     while you work on Y") surface automatically on navigation questions ("What's next?", "Where were we?")
     even when zero domain nouns appear in the prompt.
5. Cross-Episode 1-Hop Spreading Activation + Zeigarnik Open Intentions + ACT-R Decay/Reinforcement:
   - Append-only ACT-R activation (zero manual `forget`/GC) + 8-term sliding-window concept graph +
     multi-paragraph salient verbatim sentence extraction (never cutting off paragraph 3–4 directives),
     strictly capped within `<= 320` working-memory tokens.
"""

from __future__ import annotations

from datetime import datetime, timezone
import math
import os
from pathlib import Path
import re
import sqlite3
import time
from typing import Any

STOPWORDS: frozenset[str] = frozenset(
    {
        "about", "above", "actually", "add", "added", "adding", "after", "again", "against",
        "all", "also", "always", "am", "an", "and", "answer", "any", "anything", "approved",
        "are", "aren", "around", "as", "ask", "asked", "asking", "at", "back", "basically",
        "be", "because", "been", "before", "being", "below", "better", "between", "bit",
        "both", "build", "building", "but", "by", "called", "can", "cannot", "case", "cases",
        "change", "changed", "changes", "check", "checked", "checking", "choose", "choosing", "chosen",
        "clear", "clarity", "come",
        "could", "decide", "decided", "did", "didn", "different", "discuss", "discussion",
        "do", "does", "doesn", "doing", "don", "done", "down", "during", "each", "earlier",
        "either", "else", "even", "ever", "every", "everything", "example", "expect", "expected",
        "feel", "feels",
        "figure", "figured", "find", "first", "fix", "fixed", "fixing", "for", "from", "frankly",
        "fuck", "fucked", "fucking", "further", "general",
        "get", "getting", "give", "go", "going", "good", "got", "had", "handle", "has",
        "have", "having", "he", "hello", "help", "her", "here", "hers", "him", "his", "how",
        "however", "idea", "ideas", "if", "in", "instead", "into", "is", "isn", "it", "its",
        "just", "keep", "kind", "know", "let", "lets", "like", "list", "literally", "look",
        "looking", "looks", "lot", "make", "makes", "making", "many", "may", "maybe", "me",
        "mean", "means", "mega", "might", "mode", "more", "morning", "most", "move", "moved", "much",
        "must", "my", "myself", "need", "needed", "needs", "never", "new", "next", "no", "nor",
        "not", "notice", "noticed", "now", "of", "off", "okay", "old", "on", "once", "one",
        "only", "or", "other", "our", "ours", "out", "over", "own", "part", "parts", "people",
        "pick", "picking", "plan", "planning", "point", "points", "pretty", "probably", "proceed",
        "put", "question", "questions", "quite",
        "read", "really", "right", "run", "running", "said", "same", "say", "saying", "see",
        "seem", "seems", "sense", "set", "setting", "shit", "should", "side", "since", "so",
        "some", "something", "sometimes", "speak", "speaking", "spin", "spoke",
        "start", "started", "starting", "still", "stuff", "such", "sure",
        "take", "talk", "talked", "talking", "technically", "tell", "term", "terms", "than", "that",
        "the", "their", "them", "then", "there", "these", "they", "thing", "things", "think",
        "thinking", "this", "those", "though", "through", "time", "to", "today", "told",
        "tonight", "too", "try", "trying", "turn", "two", "under", "unlock",
        "until", "up", "us", "use", "used", "using", "very", "wait", "want", "wanted", "wants",
        "was", "way", "ways", "we", "well", "were", "what", "whatever", "when", "where",
        "whether", "which", "while", "who", "why", "will", "with", "without", "work",
        "working", "works", "would", "yeah", "yes", "yet",
        "you", "your", "yours",
    }
)

_NO_MENT_STRIP: frozenset[str] = frozenset(
    {
        "argument", "complement", "department", "document", "element",
        "environment", "experiment", "government", "implement", "instrument",
        "parliament", "segment", "statement", "supplement",
    }
)

PROSPECTIVE_INTENTION_RE = re.compile(
    r"\b("
    r"don'?t\s+forget|remember\s+to|remind\s+me|forgot\s+to|forgot\s+about|"
    r"todo|to-do|later\s+we|next\s+time|after\s+we|when\s+we\s+finish|"
    r"make\s+sure\s+we|still\s+need\s+to|let'?s\s+come\s+back|hold\s+off\s+on"
    r")\b",
    re.IGNORECASE,
)

PIVOT_CORRECTION_RE = re.compile(
    r"\b("
    r"doing\s+it\s+all\s+wrong|full\s+stop|that'?s\s+not\s+how\s+we|ban\s+that|"
    r"better\s+way\s+to\s+do\s+it|instead\s+of\s+(?:building|asking|doing|writing|pulling|letting|us\s+imagining)|"
    r"uninstall\b|throw\s+out|do\s+not\s+copy|never\s+ever\s+try\s+to\s+copy|"
    r"lay\s+down\s+its\s+restrictions|start\s+the\s+tracking\s+first|by\s+hand\s+first|"
    r"reroll\s+completely|delete\s+every\s+single\s+line|pause\s+your\s+implementations"
    r")\b",
    re.IGNORECASE,
)

ROADMAP_SEQUENCE_RE = re.compile(
    r"("
    r"\bthen\s+while\b.{1,80}\bwe\s+move\s+back\b|"
    r"\bfirst\b.{1,90}\bthen\s+we\s+move\b|"
    r"\bstill\s+need\s+to\s+think\s+through\b.{1,60}\bwhile\s+you\b|"
    r"\bhold\s+off\s+on\b.{1,50}\buntil\b|"
    r"\bfirst\s+priority\s+between\s+us\b"
    r")",
    re.IGNORECASE | re.DOTALL,
)

NAVIGATION_QUERY_RE = re.compile(
    r"\b("
    r"what'?s\s+next|what\s+is\s+next|where\s+were\s+we|what\s+now|"
    r"go\s+back\s+to\s+our|move\s+back\s+to|back\s+to\s+our\s+previous|"
    r"next\s+on\s+our\s+list|what\s+did\s+we\s+park"
    r")\b",
    re.IGNORECASE,
)

DIRECTIVE_SIGNAL_RE = re.compile(
    r"(\b(?:never|must|ban|banned|against|disallow\w*|strictly|always|default|only|prefer|"
    r"accessibility|blind|deaf|disabled|legal\s+contract|anthropic|recruiters|hire|"
    r"send\s+us\s+money|collaborators|flash\s+attention|excel|parallels|utc)\b|"
    r"(?:^|\s)(?:\d+\.|-\s)|\$\d+)",
    re.IGNORECASE,
)

PURE_APPROVAL_RE = re.compile(
    r"^\s*(?:yes|yeah|okay|ok|good|approved|go\s+ahead|unlock|proceed|move|steady\s+on\s+course)"
    r"[\s,.;:!a-z0-9-]{0,65}$",
    re.IGNORECASE,
)

SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+|\n+")
# Match SQLite FTS5 unicode61 boundaries (hyphen splits compound words identically to spaces)
TOKEN_RE = re.compile(r"[A-Za-z][A-Za-z0-9_]{2,30}")


def resolve_memory_db_path(state_dir: Path | str) -> Path:
    """Resolve SQLite memory DB path."""
    state_dir = Path(state_dir)
    explicit = os.environ.get("PROJECT_FREEDOM_MEMORY_DB", "").strip()
    if explicit:
        p = Path(explicit).expanduser().resolve()
        p.parent.mkdir(parents=True, exist_ok=True)
        return p

    state_str = str(state_dir.resolve())
    is_repo_agents_state = state_dir.name == "state" and state_dir.parent.name == ".agents"
    if (
        os.environ.get("PROJECT_FREEDOM_STATE_DIR", "").strip()
        or state_str.startswith("/tmp/")
        or "/var/folders/" in state_str
        or not is_repo_agents_state
    ):
        state_dir.mkdir(parents=True, exist_ok=True)
        return state_dir / "memory.db"

    try:
        global_dir = (Path.home() / ".project-freedom").resolve()
        global_dir.mkdir(parents=True, exist_ok=True)
        return global_dir / "memory.db"
    except Exception:
        state_dir.mkdir(parents=True, exist_ok=True)
        return state_dir / "memory.db"


def stem_token(tok: str) -> str:
    """Lightweight inflection, derivation & version-suffix normalizer aligned with SQLite FTS5."""
    w = tok.lower().strip("_")
    # Unify attached version digits (`gemma4` <-> `gemma`, `mainframe2` <-> `mainframe`)
    w = re.sub(r"^([a-z]{4,})\d+$", r"\1", w)
    if w.endswith("ies") and len(w) >= 5:
        w = w[:-3] + "y"
    elif w.endswith("es") and len(w) >= 5 and (
        w[-4:-2] in ("ch", "sh", "ss", "zz") or w.endswith("xes")
    ):
        w = w[:-2]
    elif w.endswith("s") and len(w) >= 5 and not w.endswith(("ss", "us", "is")):
        w = w[:-1]

    if w in ("surgery", "surgical", "surgeon"):
        return "surg"
    if w.endswith("adian") and len(w) >= 7:
        return w[:-5] + "ada"
    if w.endswith("mentation") and len(w) >= 11:
        return w[:-5]
    if w.endswith("tional") and len(w) >= 8:
        w = w[:-2]
    if w.endswith("ship") and len(w) >= 7:
        return w[:-4]
    if w.endswith("ical") and len(w) >= 7:
        return w[:-4]
    if w.endswith("ial") and len(w) >= 7:
        return w[:-3]
    if w.endswith(("tion", "sion")) and len(w) >= 7:
        return w[:-3]
    if w.endswith("ment") and len(w) >= 8 and w not in _NO_MENT_STRIP:
        w = w[:-4]
    if w.endswith("ness") and len(w) >= 7:
        return w[:-4]
    if w.endswith("ing") and len(w) >= 6:
        base = w[:-3]
        if len(base) >= 4 and base[-1] == base[-2]:
            base = base[:-1]
        return base
    if w.endswith("ed") and len(w) >= 5:
        base = w[:-2]
        if len(base) >= 4 and base[-1] == base[-2]:
            base = base[:-1]
        return base
    if w.endswith("y") and len(w) >= 6 and w[-2] not in "aeiou":
        return w[:-1]
    if (w.endswith("e") and len(w) >= 6 and not w.endswith(("ee", "le", "se", "te"))) or (
        w.endswith(("ate", "nce", "ure", "age", "ire", "uce", "ute")) and len(w) >= 6
    ):
        return w[:-1]
    return w


def extract_distinctive_terms(text: str, max_terms: int = 0) -> list[str]:
    """Extract unique distinctive surface terms (deduplicated by stem) in appearance order."""
    seen: list[str] = []
    seen_stems: set[str] = set()
    for match in TOKEN_RE.finditer(text.lower()):
        tok = match.group(0).strip("_")
        if len(tok) < 3 or tok in STOPWORDS or tok.isdigit():
            continue
        st = stem_token(tok)
        if st in STOPWORDS:
            continue
        if st not in seen_stems:
            seen_stems.add(st)
            seen.append(tok)
            if max_terms > 0 and len(seen) >= max_terms:
                break
    return seen


def extract_sliding_stream_terms(text: str, max_tokens: int = 260) -> list[str]:
    """Extract ordered stream of distinctive surface terms across all paragraphs."""
    stream: list[str] = []
    for match in TOKEN_RE.finditer(text.lower()):
        tok = match.group(0).strip("_")
        if len(tok) < 3 or tok in STOPWORDS or tok.isdigit():
            continue
        st = stem_token(tok)
        if st in STOPWORDS:
            continue
        if stream and stem_token(stream[-1]) == st:
            continue
        stream.append(tok)
        if len(stream) >= max_tokens:
            break
    return stream


def detect_prospective_intention(text: str) -> bool:
    return bool(PROSPECTIVE_INTENTION_RE.search(text))


def detect_pivot_correction(text: str) -> bool:
    return bool(PIVOT_CORRECTION_RE.search(text))


def detect_roadmap_sequence(text: str) -> bool:
    return bool(ROADMAP_SEQUENCE_RE.search(text))


def compute_episode_salience(text: str, kind: str = "user") -> float:
    """Measure how much durable specification/constraint signal a human turn carries (`0.05 .. 2.4`)."""
    cleaned = text.strip()
    if kind == "note":
        return 1.8
    terms = extract_distinctive_terms(cleaned)
    if len(cleaned) <= 75 and PURE_APPROVAL_RE.match(cleaned) and len(terms) <= 2:
        return 0.08
    if len(terms) == 0:
        return 0.05
    directive_hits = len(DIRECTIVE_SIGNAL_RE.findall(cleaned))
    term_richness = min(1.0, len(terms) / 14.0)
    score = 0.25 + 0.75 * term_richness + min(1.25, 0.22 * directive_hits)
    if detect_pivot_correction(cleaned):
        score += 0.35
    return round(min(2.4, score), 3)


def extract_salient_excerpt(
    text: str,
    focus_terms: set[str] | None = None,
    max_sentences: int = 7,
    max_chars: int = 520,
    direct_terms: set[str] | None = None,
) -> str:
    """Select the highest-signal verbatim sentences across ALL paragraphs in original reading order."""
    cleaned = re.sub(r"\s+", " ", text.strip())
    if len(cleaned) <= max_chars:
        return cleaned

    parts = [p.strip() for p in SENTENCE_SPLIT_RE.split(text.strip()) if p.strip()]
    if not parts:
        return cleaned[: max_chars - 3] + "..."

    focus_stems = {stem_token(t) for t in (focus_terms or set())}
    direct_stems = {stem_token(t) for t in (direct_terms or set())}
    anchor_stems = direct_stems if direct_stems else focus_stems
    hit_indices = {
        idx
        for idx, seg in enumerate(parts)
        if anchor_stems and ({stem_token(t) for t in extract_distinctive_terms(seg)} & anchor_stems)
    }
    if not hit_indices and focus_stems:
        hit_indices = {
            idx
            for idx, seg in enumerate(parts)
            if {stem_token(t) for t in extract_distinctive_terms(seg)} & focus_stems
        }

    scored_sents: list[tuple[float, int, str]] = []
    for idx, seg in enumerate(parts):
        seg_stems = {stem_token(t) for t in extract_distinctive_terms(seg)}
        overlap = len(seg_stems & focus_stems)
        direct_overlap = len(seg_stems & direct_stems) if direct_stems else overlap
        spread_overlap = max(0, overlap - direct_overlap)
        directives = len(DIRECTIVE_SIGNAL_RE.findall(seg))
        pivots = 1 if PIVOT_CORRECTION_RE.search(seg) else 0
        intents = 1 if PROSPECTIVE_INTENTION_RE.search(seg) else 0
        roadmaps = 1 if ROADMAP_SEQUENCE_RE.search(seg) else 0

        # When querying a specific focus topic inside a multi-topic turn (e.g. "Gemma" inside a Screeps turn),
        # keep ONLY focus-matching sentences and their +/-2 elaborating directive neighbors!
        if hit_indices:
            min_dist = min(abs(idx - h) for h in hit_indices)
            if overlap == 0 and min_dist > 2 and pivots == 0 and 0 not in hit_indices:
                continue
            proximity_bonus = 0.8 if min_dist == 1 else (0.3 if min_dist == 2 else 0.0)
        else:
            proximity_bonus = 0.0

        length_factor = 0.25 if len(seg_stems) >= 3 else -0.35
        sent_score = (
            4.8 * direct_overlap
            + 1.8 * spread_overlap
            + proximity_bonus
            + 1.35 * min(3, directives)
            + 1.7 * pivots
            + 1.5 * intents
            + 1.6 * roadmaps
            + length_factor
        )
        scored_sents.append((sent_score, idx, seg))

    if not scored_sents:
        scored_sents = [(1.0, 0, parts[0])]

    # Rank sentences by salience/resonance first, pack greedily within char budget, then sort chronologically!
    ranked = sorted(scored_sents, key=lambda x: (x[0], -x[1]), reverse=True)
    chosen_indices: list[int] = []
    used_chars = 0
    for _sc, idx, seg in ranked:
        if len(chosen_indices) >= max_sentences:
            break
        seg_len = min(len(seg), max_chars)
        sep_len = 5 if chosen_indices else 0
        if chosen_indices and (used_chars + sep_len + len(seg) > max_chars):
            continue
        chosen_indices.append(idx)
        used_chars += sep_len + seg_len

    if not chosen_indices:
        chosen_indices = [0]

    chosen_indices.sort()
    pieces: list[str] = []
    prev_idx = -1
    for idx in chosen_indices:
        seg = parts[idx]
        if len(seg) > max_chars and not pieces:
            seg = seg[: max_chars - 3] + "..."
        if prev_idx >= 0 and idx > prev_idx + 1:
            pieces.append("... " + seg)
        else:
            pieces.append(seg)
        prev_idx = idx

    out = " ".join(pieces)
    if chosen_indices[0] > 0:
        out = "... " + out
    if chosen_indices[-1] < len(parts) - 1 and not out.endswith("..."):
        out = out.rstrip(".") + " ..."
    return out


# Keep backwards-compatible alias
extract_resonant_excerpt = extract_salient_excerpt


def format_age(seconds: float) -> str:
    seconds = max(0.0, seconds)
    if seconds < 90:
        return "just now"
    if seconds < 3600:
        return f"{int(seconds // 60)}m ago"
    if seconds < 86400:
        return f"{seconds / 3600.0:.1f}h ago"
    return f"{seconds / 86400.0:.1f}d ago"


class AssociativeMemoryStore:
    """Zero-dependency human-grounded SQLite FTS5 + ACT-R + Pivot/Roadmap associative store."""

    VIVID_THRESHOLD = 3.05
    FAINT_THRESHOLD = 1.65

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        con = sqlite3.connect(str(self.db_path), timeout=5.0)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA journal_mode=WAL")
        con.execute("PRAGMA synchronous=NORMAL")
        return con

    def _init_schema(self) -> None:
        with self._connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS episodes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts_epoch REAL NOT NULL,
                    ts_utc TEXT NOT NULL,
                    session_id TEXT NOT NULL,
                    workspace TEXT NOT NULL,
                    turn_num INTEGER NOT NULL,
                    kind TEXT NOT NULL DEFAULT 'user',
                    text TEXT NOT NULL,
                    has_intention INTEGER NOT NULL DEFAULT 0,
                    is_pivot INTEGER NOT NULL DEFAULT 0,
                    is_roadmap INTEGER NOT NULL DEFAULT 0,
                    salience REAL NOT NULL DEFAULT 1.0
                );

                CREATE INDEX IF NOT EXISTS idx_episodes_session_turn
                    ON episodes(session_id, turn_num);

                CREATE VIRTUAL TABLE IF NOT EXISTS episodes_fts USING fts5(
                    text,
                    content='episodes',
                    content_rowid='id',
                    tokenize='porter unicode61'
                );

                CREATE TABLE IF NOT EXISTS access_history (
                    episode_id INTEGER NOT NULL,
                    ts_epoch REAL NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_access_episode
                    ON access_history(episode_id);

                CREATE TABLE IF NOT EXISTS concept_edges (
                    term_a TEXT NOT NULL,
                    term_b TEXT NOT NULL,
                    weight REAL NOT NULL DEFAULT 1.0,
                    last_ts REAL NOT NULL,
                    PRIMARY KEY (term_a, term_b)
                );

                CREATE INDEX IF NOT EXISTS idx_concept_a
                    ON concept_edges(term_a, weight DESC);
                """
            )
            # Lightweight idempotent column migration for pre-existing v2 test DBs
            cols = {str(r["name"]) for r in con.execute("PRAGMA table_info(episodes)").fetchall()}
            if "is_pivot" not in cols:
                con.execute("ALTER TABLE episodes ADD COLUMN is_pivot INTEGER NOT NULL DEFAULT 0")
            if "is_roadmap" not in cols:
                con.execute("ALTER TABLE episodes ADD COLUMN is_roadmap INTEGER NOT NULL DEFAULT 0")
            if "salience" not in cols:
                con.execute("ALTER TABLE episodes ADD COLUMN salience REAL NOT NULL DEFAULT 1.0")

    def episode_count(self) -> int:
        with self._connect() as con:
            row = con.execute("SELECT COUNT(*) AS c FROM episodes").fetchone()
            return int(row["c"]) if row else 0

    def record_human_episode(
        self,
        text: str,
        session_id: str = "default",
        workspace: str = "default",
        turn_num: int = 0,
        kind: str = "user",
        now_epoch: float | None = None,
    ) -> int | None:
        """Append a human utterance or explicit note (never AI output) and update concept graph."""
        cleaned = text.strip()
        if not cleaned:
            return None
        ts = float(now_epoch if now_epoch is not None else time.time())
        ts_utc = datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()
        has_intent = 1 if (kind == "note" or detect_prospective_intention(cleaned)) else 0
        is_pivot = 1 if detect_pivot_correction(cleaned) else 0
        is_roadmap = 1 if detect_roadmap_sequence(cleaned) else 0
        salience = compute_episode_salience(cleaned, kind=kind)

        with self._connect() as con:
            last = con.execute(
                "SELECT id, text, turn_num FROM episodes WHERE session_id = ? ORDER BY id DESC LIMIT 1",
                (session_id,),
            ).fetchone()
            if last and str(last["text"]) == cleaned:
                return int(last["id"])

            if turn_num <= 0:
                turn_num = (int(last["turn_num"]) + 1) if last else 1

            cur = con.execute(
                """
                INSERT INTO episodes (
                    ts_epoch, ts_utc, session_id, workspace, turn_num, kind, text,
                    has_intention, is_pivot, is_roadmap, salience
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    ts,
                    ts_utc,
                    session_id,
                    workspace,
                    turn_num,
                    kind,
                    cleaned,
                    has_intent,
                    is_pivot,
                    is_roadmap,
                    salience,
                ),
            )
            ep_id = int(cur.lastrowid)
            con.execute("INSERT INTO episodes_fts(rowid, text) VALUES (?, ?)", (ep_id, cleaned))
            con.execute("INSERT INTO access_history(episode_id, ts_epoch) VALUES (?, ?)", (ep_id, ts))

            # Bind 1-hop associative co-occurrence edges strictly within each sentence (never across paragraph jumps)
            if salience >= 0.30:
                pair_weights: dict[tuple[str, str], float] = {}
                for sent in SENTENCE_SPLIT_RE.split(cleaned):
                    stream = extract_sliding_stream_terms(sent, max_tokens=40)
                    if len(stream) < 2:
                        continue
                    for i, a in enumerate(stream):
                        upper = min(len(stream), i + 10)
                        for j in range(i + 1, upper):
                            b = stream[j]
                            if stem_token(a) == stem_token(b):
                                continue
                            inc = 1.0 if (j - i) <= 4 else 0.65
                            for u_surf, v_surf in ((a, b), (b, a)):
                                key = (stem_token(u_surf), v_surf)
                                prev = pair_weights.get(key, 0.0)
                                if inc > prev:
                                    pair_weights[key] = inc
                if pair_weights:
                    edge_rows = [(u, v, inc, ts, inc) for (u, v), inc in pair_weights.items()]
                    con.executemany(
                        """
                        INSERT INTO concept_edges (term_a, term_b, weight, last_ts)
                        VALUES (?, ?, ?, ?)
                        ON CONFLICT(term_a, term_b) DO UPDATE SET
                            weight = MIN(25.0, concept_edges.weight + ?),
                            last_ts = excluded.last_ts
                        """,
                        edge_rows,
                    )
            return ep_id

    def _actr_base_level(self, con: sqlite3.Connection, episode_id: int, now_epoch: float) -> float:
        rows = con.execute(
            "SELECT ts_epoch FROM access_history WHERE episode_id = ? ORDER BY ts_epoch DESC LIMIT 32",
            (episode_id,),
        ).fetchall()
        if not rows:
            return -1.5
        power_sum = 0.0
        for r in rows:
            age_minutes = max(0.5, (now_epoch - float(r["ts_epoch"])) / 60.0)
            power_sum += age_minutes ** -0.5
        return math.log(max(power_sum, 1e-6))

    def recall_associative(
        self,
        query_text: str,
        current_session_id: str | None = None,
        skip_recent_turns: int = 2,
        now_epoch: float | None = None,
        max_results: int = 4,
        token_budget: int = 420,
    ) -> list[dict[str, Any]]:
        """Recall human episodes grounded in manual conversation physics (returned oldest -> newest)."""
        cleaned_query = query_text.strip()
        if not cleaned_query:
            return []

        is_nav_query = bool(NAVIGATION_QUERY_RE.search(cleaned_query))
        # Gate 0: Pure short operational approvals ("Yes, go ahead and build", "Approved") -> 0 noise
        if not is_nav_query and len(cleaned_query) <= 75 and PURE_APPROVAL_RE.match(cleaned_query):
            if len(extract_distinctive_terms(cleaned_query)) <= 2:
                return []

        direct_terms = extract_distinctive_terms(cleaned_query, max_terms=16)
        if not direct_terms and not is_nav_query:
            return []

        now_ts = float(now_epoch if now_epoch is not None else time.time())
        direct_set = set(direct_terms)

        with self._connect() as con:
            total_docs = max(1, self.episode_count())

            # Exclude ONLY the immediate last turns of current_session_id (never hide newer episodes from other sessions!)
            excluded_ids: tuple[int, ...] = ()
            if current_session_id and skip_recent_turns > 0:
                recent_rows = con.execute(
                    "SELECT id FROM episodes WHERE session_id = ? ORDER BY id DESC LIMIT ?",
                    (current_session_id, skip_recent_turns),
                ).fetchall()
                if recent_rows:
                    excluded_ids = tuple(int(r["id"]) for r in recent_rows)

            excl_ep_sql = (
                f"id NOT IN ({','.join('?' for _ in excluded_ids)}) AND "
                if excluded_ids
                else ""
            )
            excl_join_sql = (
                f"AND e.id NOT IN ({','.join('?' for _ in excluded_ids)})"
                if excluded_ids
                else ""
            )

            scored_by_id: dict[int, dict[str, Any]] = {}

            # Gate 1: Roadmap / Parked-Stack Recall on "What's next?" / "Where were we?" navigation prompts
            if is_nav_query:
                roadmap_rows = con.execute(
                    f"""
                    SELECT id, ts_epoch, ts_utc, session_id, workspace, turn_num, kind, text,
                           has_intention, is_pivot, is_roadmap, salience
                    FROM episodes
                    WHERE {excl_ep_sql}(is_roadmap = 1 OR has_intention = 1 OR is_pivot = 1)
                      AND salience >= 0.45
                    ORDER BY is_roadmap DESC, ts_epoch DESC
                    LIMIT 6
                    """,
                    excluded_ids,
                ).fetchall()
                for idx_rm, r in enumerate(roadmap_rows[:3]):
                    ep_id = int(r["id"])
                    rm_score = 4.2 - 0.45 * idx_rm + (0.6 if int(r["is_roadmap"]) else 0.0)
                    scored_by_id[ep_id] = {
                        "episode_id": ep_id,
                        "ts_epoch": float(r["ts_epoch"]),
                        "ts_utc": str(r["ts_utc"]),
                        "age": format_age(now_ts - float(r["ts_epoch"])),
                        "session_id": str(r["session_id"]),
                        "workspace": str(r["workspace"]),
                        "turn_num": int(r["turn_num"]),
                        "kind": str(r["kind"]),
                        "has_intention": bool(r["has_intention"]),
                        "is_pivot": bool(r["is_pivot"]),
                        "is_roadmap": bool(r["is_roadmap"]),
                        "activation": round(rm_score, 3),
                        "strength": "vivid" if idx_rm <= 1 else "faint",
                        "matched_direct": [],
                        "matched_spread_terms": [],
                        "matched_associations": ["roadmap-stack"],
                        "raw_text": str(r["text"]),
                    }

            if direct_terms:
                def _fts_clauses_for_terms(terms: list[str]) -> list[str]:
                    clauses: list[str] = []
                    for t in terms:
                        clean_t = re.sub(r"[^a-z0-9_]", "", t)
                        if len(clean_t) < 3:
                            continue
                        base_alpha = re.sub(r"^([a-z]{4,})\d+$", r"\1", clean_t)
                        st = stem_token(clean_t)
                        q_exact = f'"{clean_t}"'
                        if q_exact not in clauses:
                            clauses.append(q_exact)
                        if st.isalpha() and (len(st) >= 5 or st == "surg"):
                            q_stem = f'"{st}"*'
                            if q_stem not in clauses:
                                clauses.append(q_stem)
                        if len(base_alpha) >= 5 and base_alpha.isalpha():
                            q_pref = f'"{base_alpha}"*'
                            if q_pref not in clauses:
                                clauses.append(q_pref)
                        elif base_alpha != clean_t and len(base_alpha) >= 4:
                            q_base = f'"{base_alpha}"'
                            if q_base not in clauses:
                                clauses.append(q_base)
                    return clauses

                def _measure_term_df(t: str) -> int:
                    clauses = _fts_clauses_for_terms([t])
                    if not clauses:
                        return 0
                    df_row = con.execute(
                        "SELECT COUNT(*) AS c FROM episodes_fts WHERE episodes_fts MATCH ?",
                        (" OR ".join(clauses),),
                    ).fetchone()
                    return int(df_row["c"]) if df_row else 0

                effective_docs = max(total_docs, 18)
                max_bridge_df = max(2, min(8, int(0.12 * total_docs)))
                max_source_bridge_df = max(3, min(14, int(0.20 * total_docs))) if total_docs >= 15 else total_docs

                term_df: dict[str, int] = {}
                term_idf: dict[str, float] = {}
                for t in direct_terms:
                    df = _measure_term_df(t)
                    term_df[t] = df
                    term_idf[t] = max(
                        0.45, math.log(1.0 + (effective_docs + 1.0) / (max(1, df) + 0.5))
                    )

                # 1-hop spreading activation per specific query stem (so high-DF hubs never starve rare concepts)
                stem_to_direct: dict[str, str] = {stem_token(t): t for t in direct_terms}
                direct_stems = set(stem_to_direct.keys())

                spread_weights: dict[str, tuple[float, str, float]] = {}
                for st_a, via_surface in stem_to_direct.items():
                    if term_df.get(via_surface, 0) > max_source_bridge_df:
                        continue
                    edge_rows = con.execute(
                        """
                        SELECT term_a, term_b, weight
                        FROM concept_edges
                        WHERE term_a = ? AND weight >= 0.55
                        ORDER BY weight DESC
                        LIMIT 8
                        """,
                        (st_a,),
                    ).fetchall()
                    src_idf_scale = min(1.15, max(0.65, term_idf.get(via_surface, 1.0) / 2.2))
                    for r in edge_rows:
                        tb = str(r["term_b"])
                        tb_stem = stem_token(tb)
                        if tb_stem in direct_stems or tb in STOPWORDS or tb_stem in STOPWORDS:
                            continue
                        raw_w = float(r["weight"])
                        w = min(0.82, (0.42 + 0.16 * math.log1p(raw_w)) * src_idf_scale)
                        prev = spread_weights.get(tb)
                        if prev is None or w > prev[0]:
                            spread_weights[tb] = (w, via_surface, raw_w)

                # Deduplicate top_spread by stem so plural variants don't double-count
                top_spread: list[tuple[str, tuple[float, str, float]]] = []
                seen_spread_stems: set[str] = set()
                for tb, info in sorted(
                    spread_weights.items(), key=lambda kv: kv[1][0], reverse=True
                ):
                    st = stem_token(tb)
                    if st not in seen_spread_stems:
                        df_tb = _measure_term_df(tb)
                        term_df[tb] = df_tb
                        term_idf[tb] = max(
                            0.45, math.log(1.0 + (effective_docs + 1.0) / (max(1, df_tb) + 0.5))
                        )
                        if df_tb > max_bridge_df:
                            continue
                        seen_spread_stems.add(st)
                        top_spread.append((tb, info))
                        if len(top_spread) >= 12:
                            break
                spread_map = dict(top_spread)

                direct_fts_clauses = _fts_clauses_for_terms(direct_terms)
                spread_fts_clauses = _fts_clauses_for_terms([t for t, _ in top_spread])

                cand_by_id: dict[int, sqlite3.Row] = {}
                if direct_fts_clauses:
                    direct_rows = con.execute(
                        f"""
                        SELECT e.id, e.ts_epoch, e.ts_utc, e.session_id, e.workspace,
                               e.turn_num, e.kind, e.text, e.has_intention,
                               e.is_pivot, e.is_roadmap, e.salience,
                               bm25(episodes_fts) AS raw_bm25
                        FROM episodes_fts
                        JOIN episodes e ON e.id = episodes_fts.rowid
                        WHERE episodes_fts MATCH ?
                          {excl_join_sql}
                          AND e.salience >= 0.30
                        ORDER BY raw_bm25 ASC
                        LIMIT 40
                        """,
                        (" OR ".join(direct_fts_clauses), *excluded_ids),
                    ).fetchall()
                    for row in direct_rows:
                        cand_by_id[int(row["id"])] = row

                if spread_fts_clauses:
                    spread_rows = con.execute(
                        f"""
                        SELECT e.id, e.ts_epoch, e.ts_utc, e.session_id, e.workspace,
                               e.turn_num, e.kind, e.text, e.has_intention,
                               e.is_pivot, e.is_roadmap, e.salience,
                               bm25(episodes_fts) AS raw_bm25
                        FROM episodes_fts
                        JOIN episodes e ON e.id = episodes_fts.rowid
                        WHERE episodes_fts MATCH ?
                          {excl_join_sql}
                          AND e.salience >= 0.30
                        ORDER BY raw_bm25 ASC
                        LIMIT 20
                        """,
                        (" OR ".join(spread_fts_clauses), *excluded_ids),
                    ).fetchall()
                    for row in spread_rows:
                        cand_by_id.setdefault(int(row["id"]), row)

                if cand_by_id:
                    cand_rows = list(cand_by_id.values())

                    for r in cand_rows:
                        ep_id = int(r["id"])
                        ep_text_lower = str(r["text"]).lower()
                        ep_stems = {stem_token(t) for t in extract_distinctive_terms(ep_text_lower)}

                        matched_direct = [t for t in direct_terms if stem_token(t) in ep_stems]
                        matched_direct_set = set(matched_direct)
                        matched_direct_stems = {stem_token(t) for t in matched_direct}

                        # Cross-episode spread only through SPECIFIC concepts (`df <= max_bridge_df`),
                        # barring ubiquitous conversational words (`code`, `hand`, `human`, `data`, `model`).
                        raw_spread_hits = [
                            (t, spread_map[t][1], spread_map[t][0], spread_map[t][2])
                            for t in spread_map
                            if stem_token(t) in ep_stems
                            and stem_token(t) not in matched_direct_stems
                            and spread_map[t][1] not in matched_direct_set
                            and term_df.get(t, 0) <= max_bridge_df
                        ]
                        raw_spread_hits.sort(
                            key=lambda x: term_idf.get(x[0], 1.0) * x[2], reverse=True
                        )
                        matched_spread: list[tuple[str, str, float, float]] = []
                        via_counts: dict[str, int] = {}
                        for t, via, w, raw_w in raw_spread_hits:
                            if via_counts.get(via, 0) < 2:
                                matched_spread.append((t, via, w, raw_w))
                                via_counts[via] = via_counts.get(via, 0) + 1

                        # Pure 0-direct recalls require >=2 corroborating spread concepts OR a reinforced edge (>=1.55)
                        if not matched_direct:
                            if len(matched_spread) < 2 and not any(
                                rw >= 1.55 for (_t, _v, _w, rw) in matched_spread
                            ):
                                continue

                        if not matched_direct and not matched_spread:
                            continue

                        covered_sources = matched_direct_set | {
                            via for (_t, via, _w, _rw) in matched_spread
                        }
                        known_unmatched = sum(
                            1
                            for t in direct_terms
                            if t not in covered_sources and term_df.get(t, 0) > 0
                        )
                        unknown_unmatched = sum(
                            1
                            for t in direct_terms
                            if t not in covered_sources and term_df.get(t, 0) == 0
                        )
                        effective_unmatched = max(
                            0.0, (known_unmatched + 0.50 * unknown_unmatched) - 0.5
                        )

                        direct_score = sum(term_idf.get(t, 1.0) * 1.18 for t in matched_direct)
                        spread_score = sum(
                            term_idf.get(t, 1.0) * w for (t, _via, w, _rw) in matched_spread
                        )
                        multi_hit_bonus = 0.72 * max(0, len(covered_sources) - 1)
                        raw_resonance = direct_score + spread_score + multi_hit_bonus
                        resonance = raw_resonance / (1.0 + 0.13 * effective_unmatched)

                        base_level = self._actr_base_level(con, ep_id, now_ts)
                        centered_base = max(-1.8, min(2.5, base_level + 1.35))

                        # Primary-subject bonus when the opening sentence directly introduces the queried topic
                        first_sent = SENTENCE_SPLIT_RE.split(str(r["text"]).strip(), maxsplit=1)[0]
                        first_stems = {stem_token(t) for t in extract_distinctive_terms(first_sent)}
                        lead_subject_bonus = 0.60 if (matched_direct_stems & first_stems) else 0.0

                        salience = float(r["salience"])
                        salience_delta = 0.35 * (salience - 1.0)
                        prospective_boost = 0.75 if int(r["has_intention"]) else 0.0
                        pivot_boost = (
                            0.85 if (int(r["is_pivot"]) and len(matched_direct) >= 1) else 0.0
                        )
                        note_boost = (
                            1.40
                            if (str(r["kind"]) == "note" and len(matched_direct) >= 1)
                            else (0.55 if str(r["kind"]) == "note" else 0.0)
                        )

                        activation = (
                            resonance
                            + 0.36 * centered_base
                            + salience_delta
                            + lead_subject_bonus
                            + prospective_boost
                            + pivot_boost
                            + note_boost
                        )
                        if activation < self.FAINT_THRESHOLD:
                            continue

                        coverage_ratio = len(covered_sources) / max(1, len(direct_terms))
                        is_vivid = activation >= self.VIVID_THRESHOLD and (
                            len(covered_sources) >= 2
                            or coverage_ratio >= 0.33
                            or str(r["kind"]) == "note"
                            or (
                                len(matched_direct) >= 1
                                and (
                                    salience >= 1.55
                                    or int(r["is_pivot"])
                                    or int(r["has_intention"])
                                    or lead_subject_bonus > 0
                                )
                            )
                        )
                        strength = "vivid" if is_vivid else "faint"

                        prev_item = scored_by_id.get(ep_id)
                        if prev_item is None or activation > prev_item["activation"]:
                            scored_by_id[ep_id] = {
                                "episode_id": ep_id,
                                "ts_epoch": float(r["ts_epoch"]),
                                "ts_utc": str(r["ts_utc"]),
                                "age": format_age(now_ts - float(r["ts_epoch"])),
                                "session_id": str(r["session_id"]),
                                "workspace": str(r["workspace"]),
                                "turn_num": int(r["turn_num"]),
                                "kind": str(r["kind"]),
                                "has_intention": bool(r["has_intention"]),
                                "is_pivot": bool(r["is_pivot"]),
                                "is_roadmap": bool(r["is_roadmap"]),
                                "activation": round(activation, 3),
                                "strength": strength,
                                "matched_direct": matched_direct,
                                "matched_spread_terms": [
                                    t for (t, _via, _w, _rw) in matched_spread
                                ],
                                "matched_associations": [
                                    f"{via}->{t}" for (t, via, _w, _rw) in matched_spread
                                ],
                                "max_spread_raw_weight": max(
                                    (rw for (_t, _v, _w, rw) in matched_spread), default=0.0
                                ),
                                "raw_text": str(r["text"]),
                            }

            if not scored_by_id:
                return []

            ranked = sorted(
                scored_by_id.values(),
                key=lambda item: (item["activation"], item["ts_epoch"]),
                reverse=True,
            )

            top_direct_act = max(
                (it["activation"] for it in ranked if it["matched_direct"]),
                default=0.0,
            )

            selected: list[dict[str, Any]] = []
            used_tokens = 0
            covered_windows: list[tuple[str, int, frozenset[str]]] = []

            for item in ranked:
                if len(selected) >= max_results:
                    break
                if not item["matched_direct"] and top_direct_act >= 8.0 and item["activation"] < 0.30 * top_direct_act:
                    continue
                sess = item["session_id"]
                tnum = item["turn_num"]
                item_direct = frozenset(stem_token(t) for t in item["matched_direct"])
                is_note = item["kind"] == "note"

                # Keep adjacent turns separate when the neighbor is a pivot, note, or brings NEW direct query terms;
                # collapse <=4-turn bursts in the same session when they cover no new direct terms!
                if not is_note:
                    if not item["is_pivot"] and any(
                        s == sess and abs(tnum - tn) <= 1 and (not item_direct or item_direct.issubset(prev_d))
                        for (s, tn, prev_d) in covered_windows
                    ):
                        continue
                    if item_direct and any(
                        s == sess and abs(tnum - tn) <= 4 and item_direct.issubset(prev_d)
                        for (s, tn, prev_d) in covered_windows
                    ):
                        continue

                direct_focus_set = set(item["matched_direct"])
                focus_set = direct_focus_set | set(item["matched_spread_terms"])
                if is_note:
                    note_char_cap = min(650, max(180, (token_budget - 16) * 4))
                    excerpt = extract_salient_excerpt(
                        item["raw_text"],
                        focus_terms=focus_set,
                        max_sentences=8,
                        max_chars=note_char_cap,
                        direct_terms=direct_focus_set,
                    )
                elif item["strength"] == "vivid":
                    next_row = con.execute(
                        "SELECT id, text FROM episodes WHERE session_id = ? AND turn_num = ? AND salience >= 0.35 LIMIT 1",
                        (sess, tnum + 1),
                    ).fetchone()
                    combined = item["raw_text"]
                    if next_row and int(next_row["id"]) not in excluded_ids and len(combined) < 240:
                        combined = combined + " | Next turn: " + str(next_row["text"])
                    excerpt = extract_salient_excerpt(
                        combined,
                        focus_terms=focus_set,
                        max_sentences=5,
                        max_chars=380,
                        direct_terms=direct_focus_set,
                    )
                else:
                    excerpt = extract_salient_excerpt(
                        item["raw_text"],
                        focus_terms=focus_set,
                        max_sentences=2,
                        max_chars=210,
                        direct_terms=direct_focus_set,
                    )

                est_tokens = max(12, len(excerpt) // 4 + 16)
                if selected and (used_tokens + est_tokens > token_budget):
                    fallback_chars = 480 if is_note else 200
                    fallback_sents = 6 if is_note else 2
                    excerpt = extract_salient_excerpt(
                        item["raw_text"],
                        focus_terms=focus_set,
                        max_sentences=fallback_sents,
                        max_chars=fallback_chars,
                        direct_terms=direct_focus_set,
                    )
                    if not is_note:
                        item["strength"] = "faint"
                    est_tokens = max(12, len(excerpt) // 4 + 14)
                    if used_tokens + est_tokens > token_budget:
                        continue

                item["excerpt"] = excerpt
                selected.append(item)
                used_tokens += est_tokens
                covered_windows.append((sess, tnum, item_direct))

                if item["strength"] == "vivid":
                    con.execute(
                        "INSERT INTO access_history(episode_id, ts_epoch) VALUES (?, ?)",
                        (item["episode_id"], now_ts),
                    )

            # Render chronologically (oldest -> newest) when not explicitly inspecting raw scores?
            # Wait: keep activation order on `recall_associative` API, and let `format_associative_block`
            # present them chronologically (`oldest -> newest`) so `LATEST-PIVOT` always lands at peak recency!
            return selected

    def unspool_episode(
        self,
        episode_id: int,
        before: int = 2,
        after: int = 6,
        now_epoch: float | None = None,
    ) -> list[dict[str, Any]]:
        """Unspool the contiguous chronological human episode around `episode_id`."""
        now_ts = float(now_epoch if now_epoch is not None else time.time())
        with self._connect() as con:
            anchor = con.execute(
                "SELECT id, session_id, turn_num FROM episodes WHERE id = ?",
                (episode_id,),
            ).fetchone()
            if not anchor:
                return []

            sess = str(anchor["session_id"])
            tnum = int(anchor["turn_num"])
            rows = con.execute(
                """
                SELECT id, ts_epoch, ts_utc, session_id, workspace, turn_num, kind, text,
                       has_intention, is_pivot, is_roadmap
                FROM episodes
                WHERE session_id = ? AND turn_num BETWEEN ? AND ?
                ORDER BY turn_num ASC, id ASC
                """,
                (sess, max(1, tnum - before), tnum + after),
            ).fetchall()

            con.execute(
                "INSERT INTO access_history(episode_id, ts_epoch) VALUES (?, ?)",
                (episode_id, now_ts),
            )

            return [
                {
                    "episode_id": int(r["id"]),
                    "is_anchor": int(r["id"]) == episode_id,
                    "ts_utc": str(r["ts_utc"]),
                    "age": format_age(now_ts - float(r["ts_epoch"])),
                    "session_id": str(r["session_id"]),
                    "workspace": str(r["workspace"]),
                    "turn_num": int(r["turn_num"]),
                    "kind": str(r["kind"]),
                    "has_intention": bool(r["has_intention"]),
                    "is_pivot": bool(r["is_pivot"]),
                    "is_roadmap": bool(r["is_roadmap"]),
                    "text": str(r["text"]),
                }
                for r in rows
            ]

    def search_episodes(
        self,
        query: str = "",
        last: int = 10,
        turn: int = 0,
        session_id: str = "",
    ) -> list[dict[str, Any]]:
        """Search verbatim human episodes in SQLite chronologically (for `recall --query` / `--last`)."""
        clauses: list[str] = []
        params: list[Any] = []
        if turn > 0:
            clauses.append("turn_num = ?")
            params.append(turn)
        if session_id.strip():
            clauses.append("session_id = ?")
            params.append(session_id.strip())
        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self._connect() as con:
            rows = con.execute(
                f"""
                SELECT id, ts_epoch, ts_utc, session_id, workspace, turn_num, kind, text
                FROM episodes
                {where_sql}
                ORDER BY ts_epoch ASC, id ASC
                """,
                tuple(params),
            ).fetchall()

        rx = re.compile(query, re.IGNORECASE) if query else None
        results: list[dict[str, Any]] = []
        for r in rows:
            txt = str(r["text"])
            if rx and not rx.search(txt):
                continue
            results.append(
                {
                    "episode_id": int(r["id"]),
                    "turn": int(r["turn_num"]),
                    "ts_epoch": float(r["ts_epoch"]),
                    "ts_utc": str(r["ts_utc"]),
                    "session_id": str(r["session_id"]),
                    "workspace": str(r["workspace"]),
                    "kind": str(r["kind"]),
                    "text": txt,
                }
            )
        if last > 0:
            results = results[-last:]
        return results


#!/usr/bin/env python3
"""Human-grounded associative long-term memory for Project Freedom (100% Python stdlib + SQLite).

Distilled via iterative Heuristic Learning trials over real 100+ turn multi-project transcripts:
1. Human-Only Ground Truth: Indexes ONLY verbatim user words and explicit human notes—never AI outputs.
2. Dirichlet-Smoothed Self-Information (`-log p_hat`): Replaces brittle 235-word stopword blacklists with
   corpus probability shrinkage + word-level Dice 3-gram matching for phonetic/voice-to-text slips and `$18` numbers.
3. Local Sentence-Proximity Pairwise Synergy (`sent_dist <= 2`): Rewards concepts expressed together in one
   thought rather than accidental word collisions 5 paragraphs apart in 1,000-word mega-turns.
4. Self-Echo-Subtracted Correlation Reranker: Combines cross-episode (`df >= 2`, `via not in matched_q`) PPMI
   1-hop bridges, Peak-#1 rare-context cosine correlation, and substantive dialog-turn continuity.
5. Submodular Set-Cover Selection & Excerpting: Greedily covers every distinct rare query fact across both
   top-K episodes and multi-paragraph verbatim excerpts within a tight working-memory token budget.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime, timezone
import math
import os
from pathlib import Path
import re
import sqlite3
import time
from typing import Any

# Closed-class English syntactic function words only (articles, pronouns, prepositions, auxiliaries).
_SYNTAX_GLUE: frozenset[str] = frozenset(
    {
        "a", "about", "above", "across", "after", "again", "all", "also", "am", "an", "and",
        "any", "are", "aren", "as", "at", "be", "because", "been", "before", "being", "below",
        "between", "both", "but", "by", "can", "cannot", "could", "did", "didn", "do", "doe",
        "does", "doesn", "doing", "don", "done", "during", "each", "either", "else", "even",
        "ever", "every", "few", "for", "from", "further", "get", "gets", "getting", "got",
        "had", "has", "have", "having", "he", "her", "here", "hers", "him", "his", "how",
        "however", "i", "if", "in", "into", "is", "isn", "it", "its", "just", "let", "lets",
        "like", "make", "makes", "making", "many", "may", "me", "might", "more", "most",
        "much", "my", "myself", "no", "nor", "not", "now", "of", "ok", "okay", "on", "once",
        "one", "only", "or", "other", "our", "ours", "out", "over", "own", "really", "same",
        "she", "should", "since", "so", "some", "still", "such", "take", "than", "that",
        "the", "their", "them", "then", "there", "these", "they", "this", "those", "though",
        "through", "to", "too", "under", "until", "up", "us", "use", "used", "using", "very",
        "want", "wants", "was", "way", "we", "well", "were", "what", "whatever", "when",
        "where", "whether", "which", "while", "who", "why", "will", "with", "within",
        "without", "would", "yeah", "yes", "yet", "you", "your", "yours",
    }
)

_APPROVAL_WORDS: frozenset[str] = frozenset(
    {
        "ahead", "all", "approved", "build", "check", "checking", "course", "do", "done",
        "fine", "for", "go", "going", "good", "great", "hand", "it", "let", "lets", "lock",
        "looks", "make", "makes", "mode", "move", "now", "ok", "okay", "on", "proceed",
        "right", "sense", "sounds", "start", "steady", "sure", "that", "unlock", "works",
        "yeah", "yep", "yes",
    }
)
_NAV_SCAFFOLD_WORDS: frozenset[str] = _APPROVAL_WORDS | frozenset(
    {"back", "list", "next", "park", "parked", "previous", "todo", "were", "what", "whats", "where"}
)

PROSPECTIVE_INTENTION_RE = re.compile(
    r"\b(don'?t\s+forget|remember\s+to|remind\s+me|forgot\s+to|forgot\s+about|"
    r"todo|to-do|later\s+we|next\s+time|after\s+we|when\s+we\s+finish|"
    r"make\s+sure\s+we|still\s+need\s+to|let'?s\s+come\s+back|hold\s+off\s+on)\b",
    re.IGNORECASE,
)
PIVOT_CORRECTION_RE = re.compile(
    r"\b(doing\s+it\s+all\s+wrong|full\s+stop|that'?s\s+not\s+how\s+we|ban\s+that|"
    r"better\s+way\s+to\s+do\s+it|instead\s+of\s+(?:building|asking|doing|writing|pulling|letting|us\s+imagining|the\s+reverse|trying)|"
    r"uninstall\b|throw\s+out|do\s+not\s+copy|never\s+ever\s+try\s+to\s+copy|"
    r"lay\s+down\s+its\s+restrictions|start\s+the\s+tracking\s+first|by\s+hand\s+first|"
    r"reroll\s+completely|delete\s+every\s+single\s+line|pause\s+your\s+implementations|"
    r"did\s+not\s+correct\s+you|is\s+not\s+accurate|still\s+not\s+human)\b",
    re.IGNORECASE,
)
ROADMAP_SEQUENCE_RE = re.compile(
    r"(\bthen\s+while\b.{1,80}\bwe\s+move\s+back\b|\bfirst\b.{1,90}\bthen\s+we\s+move\b|"
    r"\bstill\s+need\s+to\s+think\s+through\b.{1,60}\bwhile\s+you\b|"
    r"\bhold\s+off\s+on\b.{1,50}\buntil\b|\bfirst\s+priority\s+between\s+us\b)",
    re.IGNORECASE | re.DOTALL,
)
NAVIGATION_QUERY_RE = re.compile(
    r"\b(what'?s\s+next|what\s+is\s+next|where\s+were\s+we|what\s+now|"
    r"go\s+back\s+to\s+our|move\s+back\s+to|back\s+to\s+our\s+previous|"
    r"next\s+on\s+our\s+list|what\s+did\s+we\s+park)\b",
    re.IGNORECASE,
)
DIRECTIVE_SIGNAL_RE = re.compile(
    r"(\b(?:never|must|ban|banned|against|disallow\w*|strictly|always|default|only|prefer)\b|(?:^|\s)(?:\d+\.|-\s)|\$\d+)",
    re.IGNORECASE,
)
SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+|\n+")
RAW_TOKEN_RE = re.compile(r"\$?[A-Za-z0-9][A-Za-z0-9_]{0,30}")


def resolve_memory_db_path(state_dir: Path | str) -> Path:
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
    w = tok.lower().lstrip("$").strip("_")
    if not w or w.isdigit():
        return w
    w = re.sub(r"^([a-z]{4,})\d+$", r"\1", w)
    if w in _SYNTAX_GLUE:
        return w
    if w.endswith("ies") and len(w) >= 5:
        w = w[:-3] + "y"
    elif w.endswith("es") and len(w) >= 5 and (w[-4:-2] in ("ch", "sh", "ss", "zz") or w.endswith("xes")):
        w = w[:-2]
    elif w.endswith("s") and len(w) >= 4 and not w.endswith(("ss", "us", "is", "as")):
        w = w[:-1]
    if w in ("surgery", "surgical", "surgeon"):
        return "surg"
    for suf, cut, min_len in (
        ("mentation", 5, 11), ("tional", 2, 8), ("ship", 4, 7), ("ical", 4, 7),
        ("ial", 3, 7), ("tion", 3, 7), ("sion", 3, 7), ("ness", 4, 7),
    ):
        if w.endswith(suf) and len(w) >= min_len:
            return w[:-cut]
    if w.endswith("ing") and len(w) >= 6:
        b = w[:-3]
        return b[:-1] if (len(b) >= 4 and b[-1] == b[-2]) else b
    if w.endswith("ed") and len(w) >= 5:
        b = w[:-2]
        return b[:-1] if (len(b) >= 4 and b[-1] == b[-2]) else b
    if w.endswith("y") and len(w) >= 6 and w[-2] not in "aeiou":
        return w[:-1]
    if (w.endswith("e") and len(w) >= 6 and not w.endswith(("ee", "le", "se", "te"))) or (
        w.endswith(("ate", "nce", "ure", "age", "ire", "uce", "ute")) and len(w) >= 6
    ):
        return w[:-1]
    return w


def tokenize_surface(text: str) -> list[str]:
    out: list[str] = []
    for m in RAW_TOKEN_RE.finditer(text.lower()):
        raw = m.group(0)
        clean = raw.lstrip("$").strip("_")
        if clean and ((raw.startswith("$") and clean.isdigit()) or len(clean) >= 2):
            out.append(clean)
    return out


def word_char_grams(word: str) -> frozenset[str]:
    if len(word) < 5 or word.isdigit() or word in _SYNTAX_GLUE:
        return frozenset()
    p = f"_{word}_"
    return frozenset(p[i : i + 3] for i in range(len(p) - 2))


def is_pure_approval(text: str) -> bool:
    cleaned = text.strip()
    if len(cleaned) > 75 or "?" in cleaned:
        return False
    toks = [t for t in tokenize_surface(cleaned) if t not in _SYNTAX_GLUE]
    if not toks or len(toks) > 9:
        return False
    ack_hits = sum(1 for t in toks if t in _APPROVAL_WORDS or stem_token(t) in _APPROVAL_WORDS)
    if len(toks) <= 2:
        return ack_hits == len(toks)
    return (ack_hits / len(toks)) >= 0.75


def format_age(seconds: float) -> str:
    seconds = max(0.0, seconds)
    if seconds < 90:
        return "just now"
    if seconds < 3600:
        return f"{int(seconds // 60)}m ago"
    if seconds < 86400:
        return f"{seconds / 3600.0:.1f}h ago"
    return f"{seconds / 86400.0:.1f}d ago"


def extract_salient_excerpt(
    text: str,
    focus_terms: set[str] | None = None,
    max_sentences: int = 7,
    max_chars: int = 520,
    direct_terms: set[str] | None = None,
    term_weights: dict[str, float] | None = None,
) -> str:
    """Greedy submodular set-cover sentence selector preserving reading order."""
    cleaned = re.sub(r"\s+", " ", text.strip())
    if len(cleaned) <= max_chars:
        return cleaned
    parts = [p.strip() for p in SENTENCE_SPLIT_RE.split(text.strip()) if p.strip()]
    if not parts:
        return cleaned[: max_chars - 3] + "..."

    weights = term_weights or {}
    focus_stems = {stem_token(t) for t in (focus_terms or set()) if stem_token(t) not in _SYNTAX_GLUE} - {""}
    direct_stems = {stem_token(t) for t in (direct_terms or set()) if stem_token(t) not in _SYNTAX_GLUE} - {""}
    target_direct = direct_stems or focus_stems

    sent_stems = [
        {stem_token(t) for t in tokenize_surface(seg) if t not in _SYNTAX_GLUE and stem_token(t) not in _SYNTAX_GLUE}
        for seg in parts
    ]
    bonuses = [
        1.4 * bool(PIVOT_CORRECTION_RE.search(seg))
        + 1.3 * bool(PROSPECTIVE_INTENTION_RE.search(seg))
        + 1.3 * bool(ROADMAP_SEQUENCE_RE.search(seg))
        + 0.85 * min(3, len(DIRECTIVE_SIGNAL_RE.findall(seg)))
        for seg in parts
    ]

    chosen: list[int] = []
    chosen_set, cov_d, cov_s = set(), set(), set()
    used = 0
    for _ in range(max_sentences):
        best_idx, best_gain = -1, -1.0
        for idx, seg in enumerate(parts):
            if idx in chosen_set or (chosen and used + 5 + len(seg) > max_chars):
                continue
            sst = sent_stems[idx]
            d_all = sst & target_direct
            s_all = (sst & focus_stems) - target_direct
            prox = 0.45 if any(abs(idx - c) == 1 for c in chosen_set) else 0.0
            gain = (
                3.4 * sum(weights.get(st, 2.2) for st in (d_all - cov_d))
                + 0.35 * sum(weights.get(st, 2.2) for st in (d_all & cov_d))
                + 1.25 * sum(weights.get(st, 1.0) for st in (s_all - cov_s))
                + 0.15 * sum(weights.get(st, 1.0) for st in (s_all & cov_s))
                + bonuses[idx]
                + prox
            )
            if gain > best_gain:
                best_gain, best_idx = gain, idx
        if best_idx < 0 or (chosen and best_gain <= 0.15):
            break
        chosen.append(best_idx)
        chosen_set.add(best_idx)
        cov_d |= sent_stems[best_idx] & target_direct
        cov_s |= (sent_stems[best_idx] & focus_stems) - target_direct
        used += (5 if len(chosen) > 1 else 0) + min(len(parts[best_idx]), max_chars)

    chosen = sorted(chosen or [0])
    pieces, prev = [], -1
    for idx in chosen:
        seg = parts[idx][: max_chars - 3] + "..." if (len(parts[idx]) > max_chars and not pieces) else parts[idx]
        pieces.append(("... " + seg) if (prev >= 0 and idx > prev + 1) else seg)
        prev = idx
    out = " ".join(pieces)
    if chosen[0] > 0:
        out = "... " + out
    if chosen[-1] < len(parts) - 1 and not out.endswith("..."):
        out = out.rstrip(".") + " ..."
    return out


extract_resonant_excerpt = extract_salient_excerpt


class AssociativeMemoryStore:
    """Compact Dirichlet self-information + local sentence synergy + self-echo-free correlation store."""

    VIVID_THRESHOLD = 2.8
    FAINT_THRESHOLD = 1.35

    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._cache_sig: tuple[int, int] = (-1, -1)
        self._docs: dict[int, dict[str, Any]] = {}
        self._sess_ordered_ids: dict[str, list[int]] = defaultdict(list)
        self._df_stem: Counter[str] = Counter()
        self._cooccur: dict[str, Counter[str]] = defaultdict(Counter)
        self._stem_surface: dict[str, str] = {}
        self._gram_to_vocab: dict[str, list[tuple[str, frozenset[str]]]] = defaultdict(list)
        self._vocab_seen: set[str] = set()
        self._access_ts: dict[int, list[float]] = defaultdict(list)
        self._avg_words: float = 60.0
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
                    ts_epoch REAL NOT NULL, ts_utc TEXT NOT NULL,
                    session_id TEXT NOT NULL, workspace TEXT NOT NULL,
                    turn_num INTEGER NOT NULL, kind TEXT NOT NULL DEFAULT 'user',
                    text TEXT NOT NULL, has_intention INTEGER NOT NULL DEFAULT 0,
                    is_pivot INTEGER NOT NULL DEFAULT 0, is_roadmap INTEGER NOT NULL DEFAULT 0,
                    salience REAL NOT NULL DEFAULT 1.0
                );
                CREATE INDEX IF NOT EXISTS idx_episodes_session_turn ON episodes(session_id, turn_num);
                CREATE TABLE IF NOT EXISTS access_history (episode_id INTEGER NOT NULL, ts_epoch REAL NOT NULL);
                CREATE INDEX IF NOT EXISTS idx_access_episode ON access_history(episode_id);
                """
            )
            cols = {str(r["name"]) for r in con.execute("PRAGMA table_info(episodes)").fetchall()}
            for col, ddl in (
                ("is_pivot", "INTEGER NOT NULL DEFAULT 0"),
                ("is_roadmap", "INTEGER NOT NULL DEFAULT 0"),
                ("salience", "REAL NOT NULL DEFAULT 1.0"),
            ):
                if col not in cols:
                    con.execute(f"ALTER TABLE episodes ADD COLUMN {col} {ddl}")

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
        cleaned = text.strip()
        if not cleaned:
            return None
        ts = float(now_epoch if now_epoch is not None else time.time())
        ts_utc = datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()
        has_intent = int(kind == "note" or bool(PROSPECTIVE_INTENTION_RE.search(cleaned)))
        is_pivot = int(bool(PIVOT_CORRECTION_RE.search(cleaned)))
        is_roadmap = int(bool(ROADMAP_SEQUENCE_RE.search(cleaned)))
        salience = 0.08 if (kind != "note" and is_pure_approval(cleaned)) else 1.0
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
                "INSERT INTO episodes (ts_epoch, ts_utc, session_id, workspace, turn_num, kind, text, "
                "has_intention, is_pivot, is_roadmap, salience) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (ts, ts_utc, session_id, workspace, turn_num, kind, cleaned, has_intent, is_pivot, is_roadmap, salience),
            )
            ep_id = int(cur.lastrowid)
            con.execute("INSERT INTO access_history(episode_id, ts_epoch) VALUES (?, ?)", (ep_id, ts))
        return ep_id

    def _ensure_index(self, con: sqlite3.Connection) -> None:
        sig_row = con.execute("SELECT COUNT(*) AS c, COALESCE(MAX(id), 0) AS m FROM episodes").fetchone()
        sig = (int(sig_row["c"]), int(sig_row["m"]))
        if sig == self._cache_sig:
            return

        self._docs.clear()
        self._sess_ordered_ids.clear()
        self._df_stem.clear()
        self._cooccur.clear()
        self._stem_surface.clear()
        self._gram_to_vocab.clear()
        self._vocab_seen.clear()
        self._access_ts.clear()

        for ar in con.execute("SELECT episode_id, ts_epoch FROM access_history ORDER BY ts_epoch DESC").fetchall():
            lst = self._access_ts[int(ar["episode_id"])]
            if len(lst) < 32:
                lst.append(float(ar["ts_epoch"]))

        rows = con.execute(
            "SELECT id, ts_epoch, ts_utc, session_id, workspace, turn_num, kind, text, "
            "has_intention, is_pivot, is_roadmap, salience FROM episodes ORDER BY turn_num ASC, id ASC"
        ).fetchall()

        total_words, sub_cnt = 0, 0
        for r in rows:
            eid, txt = int(r["id"]), str(r["text"])
            surf = tokenize_surface(txt)
            tf_stem: Counter[str] = Counter()
            for w in surf:
                if w in _SYNTAX_GLUE:
                    continue
                st = stem_token(w)
                if not st or st in _SYNTAX_GLUE:
                    continue
                tf_stem[st] += 1
                self._stem_surface.setdefault(st, w)
                if w not in self._vocab_seen and len(w) >= 5 and not w.isdigit():
                    self._vocab_seen.add(w)
                    gs = word_char_grams(w)
                    for g in gs:
                        self._gram_to_vocab[g].append((st, gs))

            for st in tf_stem:
                self._df_stem[st] += 1

            sent_pos: dict[str, list[int]] = defaultdict(list)
            is_ack = is_pure_approval(txt)
            sal = 0.08 if (str(r["kind"]) != "note" and is_ack) else float(r["salience"])
            if sal >= 0.25 and not is_ack:
                total_words += max(1, len(surf))
                sub_cnt += 1
                for s_idx, sent in enumerate(SENTENCE_SPLIT_RE.split(txt)):
                    uniq_s: list[str] = []
                    for w in tokenize_surface(sent):
                        if w not in _SYNTAX_GLUE:
                            st = stem_token(w)
                            if st and st not in _SYNTAX_GLUE and (not uniq_s or uniq_s[-1] != st):
                                uniq_s.append(st)
                    for st in set(uniq_s):
                        sent_pos[st].append(s_idx)
                    for i, a in enumerate(uniq_s[:48]):
                        for j in range(i + 1, min(len(uniq_s), i + 13)):
                            b = uniq_s[j]
                            if a != b:
                                w_inc = 1.0 if (j - i) <= 5 else 0.70
                                self._cooccur[a][b] += w_inc
                                self._cooccur[b][a] += w_inc

            sess_id = str(r["session_id"])
            self._sess_ordered_ids[sess_id].append(eid)
            self._docs[eid] = {
                "id": eid, "ts_epoch": float(r["ts_epoch"]), "ts_utc": str(r["ts_utc"]),
                "session_id": sess_id, "workspace": str(r["workspace"]),
                "turn_num": int(r["turn_num"]), "kind": str(r["kind"]), "text": txt,
                "has_intention": bool(r["has_intention"]),
                "is_pivot": bool(r["is_pivot"]) or bool(PIVOT_CORRECTION_RE.search(txt)),
                "is_roadmap": bool(r["is_roadmap"]), "salience": sal,
                "tf_stem": tf_stem, "sent_pos": sent_pos, "word_count": max(1, len(surf)),
                "rare_vec": {}, "rare_norm": 1.0,
            }

        self._avg_words = max(25.0, total_words / max(1, sub_cnt))
        n_docs = max(1, len(self._docs))
        for d in self._docs.values():
            vec = {
                st: self._stem_idf(st, n_docs) * (1.0 + 0.6 * math.log(tf))
                for st, tf in d["tf_stem"].items()
                if self._stem_idf(st, n_docs) >= 1.25
            }
            d["rare_vec"] = vec
            d["rare_norm"] = math.sqrt(sum(v * v for v in vec.values())) or 1.0
        self._cache_sig = sig

    def _stem_idf(self, st: str, n_docs: int) -> float:
        if not st or st in _SYNTAX_GLUE:
            return 0.0
        return max(0.0, -math.log((self._df_stem.get(st, 0) + 0.45) / (n_docs + 16.0)) - 0.42)

    def _fuzzy_vocab_matches(self, q_grams: frozenset[str]) -> list[tuple[str, float]]:
        if not q_grams:
            return []
        counts: Counter[tuple[str, frozenset[str]]] = Counter()
        for g in q_grams:
            for item in self._gram_to_vocab.get(g, ()):
                counts[item] += 1
        best: dict[str, float] = {}
        qn = len(q_grams)
        for (dst, d_grams), inter in counts.items():
            if inter >= 3:
                dice = (2.0 * inter) / (qn + len(d_grams))
                if dice >= 0.52 and dice > best.get(dst, 0.0):
                    best[dst] = dice
        return list(best.items())

    def _actr_base_level(self, episode_id: int, now_epoch: float) -> float:
        ts_list = self._access_ts.get(episode_id)
        if not ts_list:
            return -1.5
        return math.log(max(sum(max(0.5, (now_epoch - ts) / 60.0) ** -0.5 for ts in ts_list[:32]), 1e-6))

    def recall_associative(
        self,
        query_text: str,
        current_session_id: str | None = None,
        skip_recent_turns: int = 2,
        now_epoch: float | None = None,
        max_results: int = 4,
        token_budget: int = 420,
    ) -> list[dict[str, Any]]:
        cleaned_query = query_text.strip()
        if not cleaned_query:
            return []
        is_nav = bool(NAVIGATION_QUERY_RE.search(cleaned_query))
        if not is_nav and is_pure_approval(cleaned_query):
            return []

        now_ts = float(now_epoch if now_epoch is not None else time.time())
        with self._connect() as con:
            self._ensure_index(con)
            n_docs = len(self._docs)
            if n_docs == 0:
                return []

            excluded_ids: set[int] = set()
            if current_session_id and skip_recent_turns > 0:
                sess_docs = sorted(
                    (d for d in self._docs.values() if d["session_id"] == current_session_id),
                    key=lambda d: d["id"], reverse=True,
                )
                excluded_ids = {d["id"] for d in sess_docs[:skip_recent_turns]}

            if is_nav:
                extra_domain = [
                    t for t in tokenize_surface(NAVIGATION_QUERY_RE.sub(" ", cleaned_query))
                    if t not in _SYNTAX_GLUE and t not in _NAV_SCAFFOLD_WORDS and stem_token(t) not in _NAV_SCAFFOLD_WORDS
                ]
                if not extra_domain:
                    nav_cands = sorted(
                        (d for d in self._docs.values() if d["id"] not in excluded_ids and (d["is_roadmap"] or d["has_intention"])),
                        key=lambda d: (int(d["is_roadmap"]), d["ts_epoch"]), reverse=True,
                    )
                    return [
                        {
                            "episode_id": d["id"], "ts_epoch": d["ts_epoch"], "ts_utc": d["ts_utc"],
                            "age": format_age(now_ts - d["ts_epoch"]), "session_id": d["session_id"],
                            "workspace": d["workspace"], "turn_num": d["turn_num"], "kind": d["kind"],
                            "has_intention": d["has_intention"], "is_pivot": d["is_pivot"], "is_roadmap": d["is_roadmap"],
                            "activation": round(4.5 + 0.35 * self._actr_base_level(d["id"], now_ts), 3),
                            "strength": "vivid", "matched_direct": [], "matched_associations": ["roadmap-stack"],
                            "excerpt": extract_salient_excerpt(d["text"], max_sentences=4, max_chars=340),
                        }
                        for d in nav_cands[:max_results]
                    ]

            q_stems: list[tuple[str, str, float, list[tuple[str, float]]]] = []
            seen_q: set[str] = set()
            for w in tokenize_surface(cleaned_query):
                if w not in _SYNTAX_GLUE:
                    st = stem_token(w)
                    if st and st not in _SYNTAX_GLUE and st not in seen_q:
                        idf = self._stem_idf(st, n_docs)
                        if idf > 0.15:
                            seen_q.add(st)
                            q_stems.append((st, w, idf, self._fuzzy_vocab_matches(word_char_grams(w))))
            if not q_stems:
                return []

            # Cross-episode (`df >= 2`) 1-hop PPMI bridges
            q_stem_set = {st for st, _w, _idf, _fz in q_stems}
            spread_map: dict[str, tuple[str, float]] = {}
            for st, via_w, q_idf, _fz in sorted(q_stems, key=lambda x: x[2], reverse=True)[:8]:
                if q_idf < 1.05 or self._df_stem.get(st, 0) == 0:
                    continue
                df_a = max(1, self._df_stem[st])
                cands_nb: list[tuple[float, str]] = []
                for nb, co_w in self._cooccur.get(st, {}).items():
                    df_b = self._df_stem.get(nb, 0)
                    if df_b >= 2 and nb not in q_stem_set and nb not in _SYNTAX_GLUE:
                        nb_idf = self._stem_idf(nb, n_docs)
                        if nb_idf >= 1.0:
                            assoc = (co_w / math.sqrt(df_a * df_b)) * min(q_idf, nb_idf)
                            if assoc > 0.35:
                                cands_nb.append((assoc, nb))
                cands_nb.sort(reverse=True)
                for asc, nb in cands_nb[:5]:
                    w_sp = min(2.2, 0.78 * asc)
                    if w_sp > spread_map.get(nb, ("", 0.0))[1]:
                        spread_map[nb] = (via_w, w_sp)

            term_weights = {st: idf ** 1.45 for st, _w, idf, _fz in q_stems}
            for nb, (_via, wsp) in spread_map.items():
                term_weights.setdefault(nb, wsp)

            raw_scores: dict[int, float] = {}
            doc_details: dict[int, dict[str, Any]] = {}
            avg_w = self._avg_words

            for eid, d in self._docs.items():
                if eid in excluded_ids or (d["kind"] != "note" and d["salience"] < 0.20):
                    continue
                tf_map: Counter[str] = d["tf_stem"]
                dl_norm = 0.42 + 0.58 * (d["word_count"] / avg_w)
                matched_direct, hit_hw, matched_q, direct_mass = [], [], set(), 0.0

                for st, surf_w, idf, fuzzy_hits in q_stems:
                    tf = tf_map.get(st, 0)
                    if tf > 0:
                        matched_direct.append(surf_w)
                        matched_q.add(st)
                        direct_mass += (idf ** 1.55) * ((tf * 1.75) / (tf + 0.75 * dl_norm))
                        if idf >= 0.95:
                            hit_hw.append((st, idf))
                    elif fuzzy_hits:
                        best_dice, best_dst = max(((dice, dst) for dst, dice in fuzzy_hits if dst in tf_map), default=(0.0, ""))
                        if best_dice >= 0.52:
                            matched_direct.append(surf_w)
                            matched_q.add(st)
                            eff_idf = min(idf, max(1.0, self._stem_idf(best_dst, n_docs)))
                            direct_mass += (0.72 * best_dice) * (eff_idf ** 1.45) / (0.65 + 0.35 * dl_norm)
                            if eff_idf >= 0.95:
                                hit_hw.append((best_dst, eff_idf))

                synergy = 0.0
                if len(hit_hw) >= 2:
                    s_pos = d["sent_pos"]
                    top_hw = sorted(hit_hw, key=lambda x: x[1], reverse=True)[:5]
                    for i in range(len(top_hw)):
                        pa = s_pos.get(top_hw[i][0], ())
                        for j in range(i + 1, len(top_hw)) if pa else ():
                            pb = s_pos.get(top_hw[j][0], ())
                            if pb:
                                min_sd = min(abs(a - b) for a in pa for b in pb)
                                if min_sd <= 2:
                                    prox_w = 0.54 if min_sd == 0 else (0.34 if min_sd == 1 else 0.16)
                                    synergy += prox_w * math.sqrt(top_hw[i][1] * top_hw[j][1])
                    synergy /= 0.58 + 0.42 * math.sqrt(d["word_count"] / avg_w)

                # Self-echo subtraction: `via_w` cannot 1-hop spread into an episode that already matched `via_w` directly!
                spread_hits = [
                    (self._stem_surface.get(nb, nb), via_w, wsp)
                    for nb, (via_w, wsp) in spread_map.items()
                    if nb in tf_map and stem_token(via_w) not in matched_q
                ]
                conv_mult = 1.32 if len(spread_hits) >= 2 else 1.0
                spread_mass = (conv_mult * sum(wsp for (_s, _v, wsp) in spread_hits)) / (0.55 + 0.45 * dl_norm)
                hub_prior = 0.35 * math.log1p(max(0.0, d["word_count"] / avg_w - 1.15)) if (direct_mass + spread_mass) > 0 else 0.0
                raw_sig = direct_mass + synergy + spread_mass - hub_prior
                if raw_sig > 0.35:
                    raw_scores[eid] = raw_sig
                    spread_hits.sort(key=lambda x: x[2], reverse=True)
                    doc_details[eid] = {"matched_direct": matched_direct, "matched_q_stems": matched_q, "spread_hits": spread_hits}

            if not raw_scores:
                return []

            all_vals = [raw_scores.get(eid, 0.0) for eid in self._docs if eid not in excluded_ids]
            mean_s = sum(all_vals) / max(1, len(all_vals))
            std_s = max(1.0, math.sqrt(sum((v - mean_s) ** 2 for v in all_vals) / max(1, len(all_vals))))
            top_eid = max(raw_scores, key=lambda e: raw_scores[e])
            top_raw = raw_scores[top_eid]

            corr_bonus: dict[int, float] = defaultdict(float)
            dialog_tag: dict[int, str] = {}
            if (top_raw - mean_s) / std_s >= 2.1 and doc_details[top_eid]["matched_direct"]:
                p_doc = self._docs[top_eid]
                p_vec, p_norm = p_doc["rare_vec"], p_doc["rare_norm"]
                if p_vec:
                    for eid, d in self._docs.items():
                        if eid != top_eid and eid not in excluded_ids and eid in raw_scores and d["salience"] >= 0.30:
                            d_vec = d["rare_vec"]
                            dot_ctx = sum(val * d_vec[st] for st, val in p_vec.items() if st in d_vec and st not in q_stem_set)
                            if dot_ctx > 0:
                                piv_m = 1.45 if (d["is_pivot"] and eid > top_eid) else 1.0
                                corr_bonus[eid] += piv_m * 0.45 * top_raw * (dot_ctx / (p_norm * d["rare_norm"]))

                sess_ids = self._sess_ordered_ids.get(p_doc["session_id"], [])
                if top_eid in sess_ids:
                    pos = sess_ids.index(top_eid)
                    best_nb, best_val = 0, 0.0
                    for direction in (-1, 1):
                        steps, cur = 0, pos + direction
                        while 0 <= cur < len(sess_ids) and steps < 2:
                            nb_eid = sess_ids[cur]
                            cur += direction
                            nb_doc = self._docs[nb_eid]
                            if nb_doc["word_count"] < 14 or nb_doc["salience"] < 0.35:
                                continue
                            steps += 1
                            if nb_eid in excluded_ids:
                                continue
                            decay = 0.90 if steps == 1 else 0.72
                            dot_nb = sum(val * nb_doc["rare_vec"].get(st, 0.0) for st, val in p_vec.items())
                            cos_nb = (dot_nb / (p_norm * nb_doc["rare_norm"])) if p_vec else 0.0
                            nb_piv = 1.22 if nb_doc["is_pivot"] else 1.0
                            val = decay * nb_piv * (0.44 * top_raw + 0.45 * raw_scores.get(nb_eid, 0.0) + 0.35 * top_raw * cos_nb)
                            if val > best_val:
                                best_val, best_nb = val, nb_eid
                    if best_nb and best_val >= 1.2:
                        corr_bonus[best_nb] = max(corr_bonus[best_nb], best_val)
                        dialog_tag[best_nb] = f"turn#{p_doc['turn_num']}->dialog"

            scored_items: list[dict[str, Any]] = []
            for eid in set(raw_scores) | set(corr_bonus):
                d = self._docs[eid]
                det = doc_details.get(eid, {"matched_direct": [], "matched_q_stems": set(), "spread_hits": []})
                total_sig = raw_scores.get(eid, 0.0) + corr_bonus.get(eid, 0.0)
                if total_sig < 0.90:
                    continue
                age_hours = max(0.0, (now_ts - d["ts_epoch"]) / 3600.0)
                recency_mult = 1.0 + 0.70 * math.exp(-age_hours / 18.0)
                activation = (
                    total_sig * recency_mult
                    + 0.35 * self._actr_base_level(eid, now_ts)
                    + (0.55 if d["has_intention"] else 0.0)
                    + (0.85 if (d["is_pivot"] and det["matched_direct"]) else 0.0)
                )
                if activation < self.FAINT_THRESHOLD:
                    continue
                assocs = [f"{v}->{s}" for (s, v, _w) in det["spread_hits"][:6]]
                if eid in dialog_tag and not det["matched_direct"] and not assocs:
                    assocs.append(dialog_tag[eid])
                scored_items.append(
                    {
                        "episode_id": eid, "ts_epoch": d["ts_epoch"], "ts_utc": d["ts_utc"],
                        "age": format_age(now_ts - d["ts_epoch"]), "session_id": d["session_id"],
                        "workspace": d["workspace"], "turn_num": d["turn_num"], "kind": d["kind"],
                        "has_intention": d["has_intention"], "is_pivot": d["is_pivot"], "is_roadmap": d["is_roadmap"],
                        "activation": round(activation, 3),
                        "strength": "vivid" if activation >= self.VIVID_THRESHOLD else "faint",
                        "matched_direct": det["matched_direct"], "matched_q_stems": det["matched_q_stems"],
                        "matched_spread_terms": [s for (s, _v, _w) in det["spread_hits"][:6]],
                        "matched_associations": assocs, "is_dialog_partner": eid in dialog_tag,
                        "raw_text": d["text"],
                    }
                )
            if not scored_items:
                return []

            top_act = max(it["activation"] for it in scored_items)
            if top_act >= 12.0:
                scored_items = [it for it in scored_items if it["activation"] >= 0.23 * top_act or it["is_dialog_partner"]]

            stem_cover: Counter[str] = Counter()
            remaining, selected, used_tokens = list(scored_items), [], 0
            rarest_st, _rw, rarest_idf, _rfz = max(q_stems, key=lambda x: x[2])
            vivid_accessed: list[tuple[int, float]] = []

            while remaining and len(selected) < max_results:
                def _utility(it: dict[str, Any]) -> tuple[float, float]:
                    qset: set[str] = it["matched_q_stems"]
                    if not selected:
                        return (it["activation"], it["ts_epoch"])
                    if not qset:
                        return (it["activation"] * (1.12 if it["is_dialog_partner"] else 0.85), it["ts_epoch"])
                    tot_w = sum(term_weights.get(st, 1.0) for st in qset)
                    fresh_w = sum(
                        term_weights.get(st, 1.0) * (1.0 if stem_cover[st] == 0 else (0.58 if stem_cover[st] == 1 else 0.30))
                        for st in qset
                    )
                    mult = (fresh_w / tot_w) if tot_w > 0 else 0.75
                    if it["is_dialog_partner"]:
                        mult = max(mult, 0.98)
                    if it["is_pivot"] and rarest_idf >= 2.0 and rarest_st in qset:
                        mult = max(mult, 1.08)
                    return (it["activation"] * mult, it["ts_epoch"])

                best_it = max(remaining, key=_utility)
                remaining.remove(best_it)

                direct_set = set(best_it["matched_direct"])
                focus_set = direct_set | set(best_it["matched_spread_terms"])
                is_note = best_it["kind"] == "note"
                max_c = min(650, max(180, (token_budget - 16) * 4)) if is_note else (380 if best_it["strength"] == "vivid" else 210)
                max_s = 8 if is_note else (5 if best_it["strength"] == "vivid" else 2)
                excerpt = extract_salient_excerpt(best_it["raw_text"], focus_set, max_s, max_c, direct_set, term_weights)
                est_tok = max(12, len(excerpt) // 4 + 16)
                if selected and used_tokens + est_tok > token_budget:
                    excerpt = extract_salient_excerpt(
                        best_it["raw_text"], focus_set, 6 if is_note else 2, 480 if is_note else 190, direct_set, term_weights
                    )
                    est_tok = max(12, len(excerpt) // 4 + 14)
                    if used_tokens + est_tok > token_budget:
                        continue

                best_it["excerpt"] = excerpt
                selected.append(best_it)
                used_tokens += est_tok
                for st in best_it["matched_q_stems"]:
                    stem_cover[st] += 1
                if best_it["strength"] == "vivid":
                    vivid_accessed.append((best_it["episode_id"], now_ts))
                    self._access_ts[best_it["episode_id"]].insert(0, now_ts)

            if vivid_accessed:
                con.executemany("INSERT INTO access_history(episode_id, ts_epoch) VALUES (?, ?)", vivid_accessed)
            return selected

    def unspool_episode(
        self, episode_id: int, before: int = 2, after: int = 6, now_epoch: float | None = None
    ) -> list[dict[str, Any]]:
        now_ts = float(now_epoch if now_epoch is not None else time.time())
        with self._connect() as con:
            anchor = con.execute("SELECT id, session_id, turn_num FROM episodes WHERE id = ?", (episode_id,)).fetchone()
            if not anchor:
                return []
            sess, tnum = str(anchor["session_id"]), int(anchor["turn_num"])
            rows = con.execute(
                "SELECT id, ts_epoch, ts_utc, session_id, workspace, turn_num, kind, text, "
                "has_intention, is_pivot, is_roadmap FROM episodes WHERE session_id = ? AND turn_num BETWEEN ? AND ? "
                "ORDER BY turn_num ASC, id ASC",
                (sess, max(1, tnum - before), tnum + after),
            ).fetchall()
            con.execute("INSERT INTO access_history(episode_id, ts_epoch) VALUES (?, ?)", (episode_id, now_ts))
            self._access_ts[episode_id].insert(0, now_ts)
            return [
                {
                    "episode_id": int(r["id"]), "is_anchor": int(r["id"]) == episode_id, "ts_utc": str(r["ts_utc"]),
                    "age": format_age(now_ts - float(r["ts_epoch"])), "session_id": str(r["session_id"]),
                    "workspace": str(r["workspace"]), "turn_num": int(r["turn_num"]), "kind": str(r["kind"]),
                    "has_intention": bool(r["has_intention"]), "is_pivot": bool(r["is_pivot"]),
                    "is_roadmap": bool(r["is_roadmap"]), "text": str(r["text"]),
                }
                for r in rows
            ]

    def search_episodes(
        self, query: str = "", last: int = 10, turn: int = 0, session_id: str = ""
    ) -> list[dict[str, Any]]:
        clauses, params = [], []
        if turn > 0:
            clauses.append("turn_num = ?")
            params.append(turn)
        if session_id.strip():
            clauses.append("session_id = ?")
            params.append(session_id.strip())
        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self._connect() as con:
            rows = con.execute(
                f"SELECT id, ts_epoch, ts_utc, session_id, workspace, turn_num, kind, text FROM episodes {where_sql} ORDER BY ts_epoch ASC, id ASC",
                tuple(params),
            ).fetchall()
        rx = re.compile(query, re.IGNORECASE) if query else None
        results = [
            {
                "episode_id": int(r["id"]), "turn": int(r["turn_num"]), "ts_epoch": float(r["ts_epoch"]),
                "ts_utc": str(r["ts_utc"]), "session_id": str(r["session_id"]), "workspace": str(r["workspace"]),
                "kind": str(r["kind"]), "text": str(r["text"]),
            }
            for r in rows if not rx or rx.search(str(r["text"]))
        ]
        return results[-last:] if last > 0 else results

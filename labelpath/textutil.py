"""Name normalization and conservative phrase matching. Python 3.9 compatible."""
from __future__ import annotations

import re
from typing import Callable, Iterable, List, Optional, Sequence, Tuple

# Trailing tokens stripped only when doing a "core" comparison, so a seed
# like "warfarin" can match a label generic name "WARFARIN SODIUM".
DOSE_FORM_TOKENS = frozenset(
    {
        "tablet",
        "tablets",
        "capsule",
        "capsules",
        "injection",
        "injectable",
        "solution",
        "suspension",
        "cream",
        "ointment",
        "gel",
        "lotion",
        "syrup",
        "elixir",
        "spray",
        "inhalation",
        "inhaler",
        "oral",
        "topical",
        "extended",
        "release",
        "delayed",
        "immediate",
        "disintegrating",
        "chewable",
        "film",
        "coated",
        "for",
        "use",
        "usp",
        "kit",
        "powder",
        "concentrate",
        "prefilled",
        "syringe",
        "vial",
        "iv",
        "im",
        "subcutaneous",
        "intravenous",
        "intramuscular",
    }
)

SALT_TOKENS = frozenset(
    {
        "sodium",
        "potassium",
        "calcium",
        "magnesium",
        "hydrochloride",
        "hydrobromide",
        "sulfate",
        "sulphate",
        "phosphate",
        "acetate",
        "maleate",
        "succinate",
        "tartrate",
        "citrate",
        "mesylate",
        "besylate",
        "fumarate",
        "bitartrate",
        "chloride",
        "bromide",
        "iodide",
        "carbonate",
        "bicarbonate",
        "monohydrate",
        "dihydrate",
        "trihydrate",
        "anhydrous",
        "free",
        "base",
        "lysine",
        "arginine",
        "etexilate",  # dabigatran etexilate vs dabigatran etexilate mesylate
        "tosylate",
        "tromethamine",
        "medoxomil",
        "propionate",
        "valerate",
        "acetonide",
        "hexacetonide",
        "enanthate",
        "cypionate",
        "pivalate",
        "butyrate",
        "complex",
    }
)

# Bare tokens that are too common to use as interaction/ingredient aliases.
STOP_ALIASES = frozenset(
    {
        "sodium",
        "potassium",
        "calcium",
        "magnesium",
        "chloride",
        "hydrochloride",
        "water",
        "starch",
        "lactose",
        "alcohol",
        "acid",
        "base",
        "free",
        "anhydrous",
        "monohydrate",
        "injection",
        "tablet",
        "tablets",
        "oral",
        "human",
        "iron",  # too easy to match "iron deficiency"
        "zinc",
        "gold",
        "urea",
        "oil",
        "and",
        "for",
        "use",
        "usp",
    }
)

# Four-letter tokens that should never be treated as a biosimilar suffix.
NOT_BIOSIMILAR_SUFFIXES = frozenset(
    {
        "acid",
        "oral",
        "plus",
        "forte",
        "free",
        "base",
        "pred",
        "comp",
        "zinc",
        "iron",
        "gold",
        "alpha",
        "beta",
        "alfa",
    }
)

_HYPHEN_SUFFIX = re.compile(r"-([A-Za-z]{4})\s*$")


def strip_comment(line: str) -> str:
    return line.split("#", 1)[0].strip()


def load_name_list(path) -> List[str]:
    names: List[str] = []
    seen = set()
    with open(path, encoding="utf-8") as handle:
        for raw in handle:
            name = strip_comment(raw)
            if not name:
                continue
            key = normalize_name(name)
            if not key or key in seen:
                continue
            seen.add(key)
            names.append(name)
    return names


def strip_biosimilar_hyphen_suffix(name: str) -> str:
    """Remove a trailing -xxxx biosimilar suffix when present, e.g. alfa-epbx."""
    match = _HYPHEN_SUFFIX.search(name.strip())
    if not match:
        return name
    suffix = match.group(1).lower()
    if suffix in NOT_BIOSIMILAR_SUFFIXES:
        return name
    return name[: match.start()]


def normalize_name(name: str) -> str:
    text = strip_biosimilar_hyphen_suffix(name).strip().lower()
    text = text.replace("\u2019", "'")
    text = text.replace("'", "")
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def core_name(name: str) -> str:
    """Lowercase name with trailing salt/dose-form tokens removed when safe."""
    tokens = normalize_name(name).split()
    if not tokens:
        return ""
    # Combination products: only strip trailing dose-form words, keep "and X".
    if "and" in tokens:
        while tokens and tokens[-1] in DOSE_FORM_TOKENS:
            tokens.pop()
        return " ".join(tokens)
    while tokens:
        last = tokens[-1]
        if last in DOSE_FORM_TOKENS:
            tokens.pop()
            continue
        if last in SALT_TOKENS and len(tokens) > 1:
            tokens.pop()
            continue
        break
    return " ".join(tokens)


def generic_matches_seed(generic_name: str, seed: str) -> bool:
    core_generic = core_name(generic_name)
    core_seed = core_name(seed)
    if core_generic and core_seed and core_generic == core_seed:
        return True
    return normalize_name(generic_name) == normalize_name(seed)


def alias_is_usable(name: str, min_chars: int = 5) -> bool:
    norm = normalize_name(name)
    if len(norm) < min_chars:
        return False
    if norm in STOP_ALIASES:
        return False
    tokens = norm.split()
    if len(tokens) == 1 and tokens[0] in STOP_ALIASES:
        return False
    return True


def name_pattern(name: str) -> Optional[re.Pattern]:
    tokens = normalize_name(name).split()
    if not tokens:
        return None
    body = r"\s+".join(re.escape(token) for token in tokens)
    return re.compile(r"\b" + body + r"\b", re.IGNORECASE)


def find_mentions(text: str, name: str) -> List[Tuple[int, int]]:
    """Return start/end spans of word-boundary matches in text."""
    pattern = name_pattern(name)
    if pattern is None or not text:
        return []
    return [(m.start(), m.end()) for m in pattern.finditer(text)]


def clip_text(text: Optional[str], length: int = 400) -> Optional[str]:
    """Trim to length, snapping the cut to a word boundary, with an ellipsis."""
    if not text:
        return text
    compact = " ".join(text.split())
    if len(compact) <= length:
        return compact
    budget = length - 3
    if budget < 1:
        return "..."
    cut = compact[:budget].rstrip()
    if " " in cut:
        cut = cut.rsplit(" ", 1)[0].rstrip()
    if not cut:
        cut = compact[:budget].rstrip()
    return cut + "..."


def snippet_around(text: str, start: int, end: int, radius: int = 140) -> str:
    """Return a window around [start, end), snapped to word boundaries, with ellipses."""
    if not text:
        return ""
    lo = max(0, start - radius)
    hi = min(len(text), end + radius)
    if lo > 0:
        while lo < start and lo < len(text) and not text[lo].isspace():
            lo += 1
        while lo < start and lo < len(text) and text[lo].isspace():
            lo += 1
    if hi < len(text):
        while hi > end and hi > 0 and not text[hi - 1].isspace():
            hi -= 1
        while hi > end and hi > 0 and text[hi - 1].isspace():
            hi -= 1
    chunk = re.sub(r"\s+", " ", text[lo:hi]).strip()
    if lo > 0:
        chunk = "..." + chunk
    if hi < len(text):
        chunk = chunk + "..."
    return chunk


def first_mention_snippet(text: str, name: str, radius: int = 140) -> Optional[str]:
    spans = find_mentions(text, name)
    if not spans:
        return None
    start, end = spans[0]
    return snippet_around(text, start, end, radius=radius)


def join_field(value) -> str:
    """Join an openFDA list-or-string field into one text block."""
    if value is None:
        return ""
    if isinstance(value, list):
        parts = [part.strip() for part in value if isinstance(part, str) and part.strip()]
        return "\n".join(parts)
    if isinstance(value, str):
        return value.strip()
    return str(value)


def unique_strings(values: Iterable[object]) -> List[str]:
    out: List[str] = []
    seen = set()
    for item in values:
        if not isinstance(item, str):
            continue
        text = item.strip()
        if not text:
            continue
        key = normalize_name(text) or text.lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(text)
    return out


def nonoverlapping_phrase_hits(
    text: str,
    phrases: Iterable[str],
    radius: int = 140,
    exclude: Optional[Callable[[str, int, int], bool]] = None,
) -> List[Tuple[str, str]]:
    """Return (phrase, snippet) for word-boundary hits, longest non-overlapping first.

    Each phrase uses its first occurrence that ``exclude(text, start, end)``
    does not reject. With no ``exclude``, that is simply the first occurrence.
    """
    scored = []
    for phrase in phrases:
        spans = [
            span
            for span in find_mentions(text, phrase)
            if exclude is None or not exclude(text, span[0], span[1])
        ]
        if not spans:
            continue
        start, end = spans[0]
        scored.append((-(end - start), start, end, phrase, snippet_around(text, start, end, radius=radius)))
    scored.sort()
    used = []
    hits = []
    for _neg, start, end, phrase, snippet in scored:
        if any(not (end <= lo or start >= hi) for lo, hi in used):
            continue
        used.append((start, end))
        hits.append((phrase, snippet))
    return hits


# ---------------------------------------------------------------------------
# Context filters used by ingest. They only ever remove a match; they never
# add one. Each rule is written against wording observed in this snapshot.
# ---------------------------------------------------------------------------

# A sentence ends at . ; ! ? followed by whitespace (or the end), at a bullet,
# or at a newline (join_field joins openFDA list items with newlines).
_SENTENCE_BREAK = re.compile(r"[.;!?](?=\s|$)|•|\n")
_ABBREVIATIONS = ("e.g.", "i.e.", "etc.", "vs.", "approx.", "fig.", "no.")


def sentence_bounds(text: str, start: int, end: int) -> Tuple[int, int]:
    """Return (lo, hi) of the sentence-like span around text[start:end]."""
    lo, hi = 0, len(text)
    for match in _SENTENCE_BREAK.finditer(text):
        pos = match.start()
        if match.group(0) == "." and text[max(0, pos - 6) : pos + 1].lower().endswith(_ABBREVIATIONS):
            continue
        if pos < start:
            lo = match.end()
        elif pos >= end:
            hi = pos
            break
    return lo, hi


# FDA class labeling for antihypertensives repeats a paragraph about
# cardiovascular risk in many blood-pressure labels ("patients with diabetes or
# hyperlipidemia", "reduction in the risk of stroke", "additional approved
# indications ... heart failure"). Those sentences describe the drug class and
# other drugs, so condition phrases inside them are not this label's indications.
ANTIHYPERTENSIVE_CLASS_SENTENCES = tuple(
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        r"lowering blood pressure (?:reduces|lowers) the risk of fatal and non-?fatal cardiovascular",
        r"benefits have been seen in controlled trials of antihypertensive drugs",
        r"control of high blood pressure should be part of comprehensive cardiovascular risk management",
        r"more than one drug to achieve blood pressure goals",
        r"for specific advice on goals and management",
        r"numerous antihypertensive drugs",
        r"largest and most consistent cardiovascular outcome benefit",
        r"elevated systolic or diastolic pressure causes increased cardiovascular risk",
        r"relative risk reduction from blood pressure reduction",
        r"smaller blood pressure effects",
        r"additional approved indications and effects",
        r"these considerations may guide selection of therapy",
    )
)

# A limitation cue earlier in the same sentence: "not indicated for the
# treatment of hypertension", "not approved for the prevention of prostate
# cancer", "should not be used for the treatment of type 1 diabetes mellitus",
# "may induce hyperthyroidism".
_NEGATION_BEFORE = re.compile(
    r"\b(?:not|never)\s+(?:be\s+)?(?:indicated|approved|recommended)\b"
    r"|\bshould\s+not\s+be\s+(?:used|given|administered)\b"
    r"|\bnot\s+for\s+(?:use|the|treat\w*)\b"
    r"|\b(?:may|can)\s+(?:induce|cause|precipitate|worsen)\b",
    re.IGNORECASE,
)
_CONTRAST = re.compile(r"\b(?:but|however|whereas)\b", re.IGNORECASE)
# "in patients without heart failure", but not "with or without pulmonary embolism".
_WITHOUT_BEFORE = re.compile(
    r"(?<!\bwith or )(?<!\bwith and )\bwithout\s+(?:[\w\-–]+\s+){0,3}$",
    re.IGNORECASE,
)
# "The efficacy ... in the treatment of a migraine attack ... has not been established".
_LIMITATION_SUBJECT = re.compile(r"\b(?:safety|efficacy|effectiveness|use)\b", re.IGNORECASE)
_LIMITATION_AFTER = re.compile(
    r"\b(?:has|have)\s+not\s+been\s+(?:established|adequately\s+studied|studied)\b"
    r"|\bis\s+not\s+recommended\b",
    re.IGNORECASE,
)
# Contraindications: "Pregnancy, except in pregnant women with mechanical heart
# valves, who are at high risk of thromboembolism" names an exception, not a
# contraindication.
_EXCEPTION_BEFORE = re.compile(r"\b(?:except|unless)\b", re.IGNORECASE)
_WINDOW = 90


def is_antihypertensive_class_sentence(sentence: str) -> bool:
    return any(pattern.search(sentence) for pattern in ANTIHYPERTENSIVE_CLASS_SENTENCES)


def indication_hit_excluded(text: str, start: int, end: int) -> bool:
    """True when a condition phrase in indications text is not an indication of this label."""
    lo, hi = sentence_bounds(text, start, end)
    if is_antihypertensive_class_sentence(text[lo:hi]):
        return True
    before = text[max(lo, start - _WINDOW) : start]
    cues = list(_NEGATION_BEFORE.finditer(before))
    if cues and not _CONTRAST.search(before[cues[-1].end() :]):
        return True
    if _WITHOUT_BEFORE.search(before):
        return True
    after = text[end : min(hi, end + 120)]
    if _LIMITATION_AFTER.search(after) and _LIMITATION_SUBJECT.search(text[lo:start]):
        if not re.search(r"\bindicated\b", text[lo:start], re.IGNORECASE):
            return True
    return False


def contraindication_hit_excluded(text: str, start: int, end: int) -> bool:
    """True when a condition phrase in contraindications text sits inside an exception clause."""
    lo, _hi = sentence_bounds(text, start, end)
    before = text[max(lo, start - _WINDOW) : start]
    return bool(_EXCEPTION_BEFORE.search(before))


# Drug-class names that contain a snapshot drug name, so a word-boundary match
# on the drug would be wrong: "serotonin norepinephrine reuptake inhibitors"
# names a class of antidepressants, not norepinephrine.
_MONOAMINE = r"(?:serotonin|norepinephrine|noradrenaline|dopamine)"
CLASS_PHRASE_PATTERNS = tuple(
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        r"\b(?:selective\s+)?" + _MONOAMINE
        + r"(?:\s*(?:[-/,]|\band\b|\bor\b)\s*" + _MONOAMINE + r")*"
        + r"[\s\-]+re-?uptake\b(?:[\s\-]+inhibit\w*)?",
        r"\bre-?uptake\s+of\s+" + _MONOAMINE
        + r"(?:\s*(?:,|\band\b|\bor\b)\s*" + _MONOAMINE + r")*",
    )
)


def class_phrase_spans(text: str, patterns: Sequence[re.Pattern] = CLASS_PHRASE_PATTERNS) -> List[Tuple[int, int]]:
    """Spans of drug-class phrases that should not count as a mention of a drug."""
    spans: List[Tuple[int, int]] = []
    if not text:
        return spans
    for pattern in patterns:
        spans.extend((m.start(), m.end()) for m in pattern.finditer(text))
    return spans


def first_allowed_mention(
    text: str, name: str, excluded: Sequence[Tuple[int, int]] = ()
) -> Optional[Tuple[int, int]]:
    """First word-boundary match of name that is not inside an excluded span."""
    for start, end in find_mentions(text, name):
        if any(lo <= start and end <= hi for lo, hi in excluded):
            continue
        return start, end
    return None

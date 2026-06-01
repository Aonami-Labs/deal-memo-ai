"""Deterministic fact extraction.

This runs BEFORE any AI. Everything here is regex/table scanning over the
Evidence chunks, so every figure traces back to a source locator. The AI is
never allowed to touch these numbers — it only narrates around them.

Output: an ordered dict of Fact objects (or None when not found).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, asdict

from .ingest import Evidence

# --------------------------------------------------------------------------- #
# Fact container
# --------------------------------------------------------------------------- #


@dataclass
class Fact:
    value: str  # human-readable, e.g. "$1.2M", "42%", "Series A"
    locator: str  # "sample_deck.pdf · p.4"
    confidence: str  # high | medium | low
    numeric: float | None = None  # base-unit numeric where meaningful
    source_text: str = ""  # the snippet the value was lifted from

    def to_dict(self) -> dict:
        return asdict(self)


# Field label shown in the rendered Facts table, in display order.
FIELD_LABELS: dict[str, str] = {
    "company": "Company",
    "one_liner": "One-liner",
    "round_stage": "Round / stage",
    "raise_amount": "Raising",
    "valuation": "Valuation",
    "prior_investors": "Prior investors",
    "revenue": "Revenue",
    "arr": "ARR",
    "mrr": "MRR",
    "growth_rate": "Growth",
    "gross_margin": "Gross margin",
    "burn": "Monthly burn",
    "runway": "Runway",
    "cac": "CAC",
    "ltv": "LTV",
    "ltv_cac": "LTV : CAC",
    "customers": "Customers / users",
    "retention": "Retention",
    "team_size": "Team size",
    "founding_year": "Founded",
    "location": "Location",
}

# --------------------------------------------------------------------------- #
# Value parsing helpers
# --------------------------------------------------------------------------- #

_CUR = r"(?P<cur>US\$|\$|USD|SAR|ر\.س|€|£|EUR|GBP)"
_NUM = r"(?P<num>\d[\d,]*(?:\.\d+)?)"
_SUF = r"(?P<suf>k|m|mm|bn|b|million|billion|thousand)?"

# "$1.2M", "USD 1,200,000", "SAR 8,400", "1.2M"
_MONEY_RX = re.compile(rf"{_CUR}?\s?{_NUM}\s?{_SUF}", re.IGNORECASE)
_PERCENT_RX = re.compile(r"(?P<num>\d[\d,]*(?:\.\d+)?)\s?%")
_INT_RX = re.compile(r"(?P<num>\d[\d,]*)(?P<plus>\+)?")
_YEAR_RX = re.compile(r"\b(?P<num>(?:19|20)\d{2})\b")
_RATIO_RX = re.compile(r"(?P<a>\d+(?:\.\d+)?)\s?(?::|to)\s?(?P<b>\d+(?:\.\d+)?)")

_MAG = {
    "k": 1e3,
    "thousand": 1e3,
    "m": 1e6,
    "mm": 1e6,
    "million": 1e6,
    "b": 1e9,
    "bn": 1e9,
    "billion": 1e9,
}


def _norm_currency(cur: str | None) -> str:
    if not cur:
        return "$"
    c = cur.upper()
    if c in ("$", "US$", "USD"):
        return "$"
    if c in ("SAR", "ر.س"):
        return "SAR "
    if c in ("€", "EUR"):
        return "€"
    if c in ("£", "GBP"):
        return "£"
    return cur + " "


def _parse_money(snippet: str) -> tuple[str, float, bool] | None:
    """Return (display, numeric_base_units, is_currency_qualified)."""
    m = _MONEY_RX.search(snippet)
    if not m:
        return None
    num = float(m.group("num").replace(",", ""))
    suf = (m.group("suf") or "").lower()
    cur = m.group("cur")
    mult = _MAG.get(suf, 1.0)
    base = num * mult
    sym = _norm_currency(cur)
    if suf:
        # keep compact magnitude form
        compact = m.group("num").rstrip("0").rstrip(".") if "." in m.group("num") else m.group("num")
        display = f"{sym}{compact}{suf.upper().replace('MM', 'M')}"
    else:
        display = f"{sym}{base:,.0f}"
    qualified = bool(cur) or bool(suf)
    return display, base, qualified


# --------------------------------------------------------------------------- #
# Generic labelled-value finder
# --------------------------------------------------------------------------- #


def _loc(ev: Evidence) -> str:
    return f"{ev.source_file} · {ev.locator}"


def _window(text: str, start: int, end: int, before: int = 32, after: int = 60) -> str:
    return text[max(0, start - before) : min(len(text), end + after)]


def _best(candidates: list[Fact]) -> Fact | None:
    if not candidates:
        return None
    order = {"high": 0, "medium": 1, "low": 2}
    return sorted(candidates, key=lambda f: order.get(f.confidence, 3))[0]


# Sentence/line boundary — a period followed by whitespace, or a newline.
_SENT_END = re.compile(r"\.\s|\n")


def _clip_after(s: str) -> str:
    """Keep only up to the first sentence/line boundary after the label."""
    m = _SENT_END.search(s)
    return s[: m.start()] if m else s


def _clip_before(s: str) -> str:
    """Keep only from the last sentence/line boundary before the label."""
    last = 0
    for m in _SENT_END.finditer(s):
        last = m.end()
    return s[last:]


def _label_regions(text: str, lm: re.Match, before: int, after: int):
    """Yield (region_text, is_after) clipped to the label's own clause.

    Clipping at sentence/line boundaries stops a neighbouring clause's or
    spreadsheet row's figure from being misattributed to this label.
    """
    after_text = _clip_after(text[lm.end() : lm.end() + after])
    before_text = _clip_before(text[max(0, lm.start() - before) : lm.start()])
    return [(after_text, True), (before_text, False)]


def _find_money(
    evidence: list[Evidence], labels: list[str], before: int = 26, after: int = 48
) -> Fact | None:
    """Find a currency value bound to a label, within the label's own clause.

    Selection order: currency/suffix-qualified beats bare numbers; a value after
    the label ("Label: value", next spreadsheet cell) beats one before; then
    nearest; then earliest source. A bare number followed by '%' is a percentage.
    """
    best: Fact | None = None
    best_key = None
    for idx, ev in enumerate(evidence):
        if ev.needs_ocr:
            continue
        for label in labels:
            for lm in re.finditer(label, ev.text, re.IGNORECASE):
                for region, is_after in _label_regions(ev.text, lm, before, after):
                    for m in _MONEY_RX.finditer(region):
                        cur, suf = m.group("cur"), (m.group("suf") or "")
                        nxt = region[m.end() : m.end() + 1]
                        if nxt == "%" and not cur and not suf:
                            continue
                        parsed = _parse_money(m.group(0))
                        if not parsed:
                            continue
                        display, base, qualified = parsed
                        dist = m.start() if is_after else (len(region) - m.end())
                        key = (0 if qualified else 1, 0 if is_after else 1, dist, idx)
                        if best_key is None or key < best_key:
                            best_key = key
                            best = Fact(
                                value=display,
                                numeric=base,
                                locator=_loc(ev),
                                confidence="high" if qualified else "medium",
                                source_text=region.strip()[:90],
                            )
    return best


def _find_percent(
    evidence: list[Evidence], labels: list[str], before: int = 20, after: int = 38
) -> Fact | None:
    """Find a percentage bound to a label, within the label's own clause."""
    best: Fact | None = None
    best_key = None
    for idx, ev in enumerate(evidence):
        if ev.needs_ocr:
            continue
        for label in labels:
            for lm in re.finditer(label, ev.text, re.IGNORECASE):
                for region, is_after in _label_regions(ev.text, lm, before, after):
                    for m in _PERCENT_RX.finditer(region):
                        dist = m.start() if is_after else (len(region) - m.end())
                        key = (0 if is_after else 1, dist, idx)
                        if best_key is None or key < best_key:
                            best_key = key
                            val = m.group("num")
                            best = Fact(
                                value=f"{val}%",
                                numeric=float(val.replace(",", "")),
                                locator=_loc(ev),
                                confidence="high",
                                source_text=region.strip()[:90],
                            )
    return best


def _find_count(evidence: list[Evidence], patterns: list[str]) -> Fact | None:
    """Find a count using tight combined regexes (number bound to its noun).

    Patterns must expose the integer in a group named 'num'. This avoids the
    window-bleed problem where '14 US states' or '132% retention' get mistaken
    for a customer or headcount figure.
    """
    for ev in evidence:
        if ev.needs_ocr:
            continue
        for pat in patterns:
            m = re.search(pat, ev.text, re.IGNORECASE)
            if not m:
                continue
            raw = m.group("num")
            plus = "+" if (m.group(0).rstrip()[-1:] == "+") else ""
            return Fact(
                value=f"{int(raw.replace(',', '')):,}{plus}",
                numeric=float(raw.replace(",", "")),
                locator=_loc(ev),
                confidence="high",
                source_text=m.group(0).strip()[:90],
            )
    return None


# --------------------------------------------------------------------------- #
# Specific extractors
# --------------------------------------------------------------------------- #


def _extract_round_stage(evidence: list[Evidence]) -> Fact | None:
    rx = re.compile(
        r"\b(pre[-\s]?seed|seed|series\s+[a-d]|bridge|angel)\b(?:\s+round)?",
        re.IGNORECASE,
    )
    for ev in evidence:
        if ev.needs_ocr:
            continue
        m = rx.search(ev.text)
        if m:
            stage = re.sub(r"\s+", " ", m.group(1)).title()
            return Fact(
                value=stage,
                locator=_loc(ev),
                confidence="high",
                source_text=_window(ev.text, m.start(), m.end()).strip(),
            )
    return None


def _extract_ltv_cac(evidence: list[Evidence]) -> Fact | None:
    for ev in evidence:
        if ev.needs_ocr:
            continue
        for lm in re.finditer(r"ltv\s*[:/ ]\s*cac|cac\s*[:/ ]\s*ltv|ltv\s*[/:]\s*cac\s*ratio", ev.text, re.IGNORECASE):
            win = _window(ev.text, lm.start(), lm.end(), before=10, after=24)
            rm = _RATIO_RX.search(win)
            if rm:
                return Fact(
                    value=f"{rm.group('a')} : {rm.group('b')}",
                    locator=_loc(ev),
                    confidence="high",
                    source_text=win.strip(),
                )
    return None


def _extract_prior_investors(evidence: list[Evidence]) -> Fact | None:
    rx = re.compile(
        r"(?:backed by|investors?(?:\s+include)?|previously raised from|existing investors?)\s*[:\-]?\s*(?P<names>[A-Z][^\n.]{2,120})",
        re.IGNORECASE,
    )
    for ev in evidence:
        if ev.needs_ocr:
            continue
        m = rx.search(ev.text)
        if m:
            names = m.group("names").strip().rstrip(".")
            return Fact(
                value=names,
                locator=_loc(ev),
                confidence="medium",
                source_text=_window(ev.text, m.start(), m.end()).strip(),
            )
    return None


def _extract_location(evidence: list[Evidence]) -> Fact | None:
    rx = re.compile(
        r"(?:based in|headquartered in|HQ\s*[:\-]?)\s*(?P<loc>[A-Z][A-Za-z]+(?:,\s*[A-Z][A-Za-z]+)?)",
        re.IGNORECASE,
    )
    for ev in evidence:
        if ev.needs_ocr:
            continue
        m = rx.search(ev.text)
        if m:
            return Fact(
                value=m.group("loc").strip(),
                locator=_loc(ev),
                confidence="medium",
                source_text=_window(ev.text, m.start(), m.end()).strip(),
            )
    return None


def _extract_founding_year(evidence: list[Evidence]) -> Fact | None:
    rx = re.compile(r"(?:founded|established|since)\s+(?:in\s+)?(?P<num>(?:19|20)\d{2})", re.IGNORECASE)
    for ev in evidence:
        if ev.needs_ocr:
            continue
        m = rx.search(ev.text)
        if m:
            return Fact(
                value=m.group("num"),
                numeric=float(m.group("num")),
                locator=_loc(ev),
                confidence="high",
                source_text=_window(ev.text, m.start(), m.end()).strip(),
            )
    return None


def _extract_company(evidence: list[Evidence]) -> Fact | None:
    # Prefer an explicit "Company:" label, else the first deck slide title.
    rx = re.compile(r"company\s*[:\-]\s*(?P<name>[A-Z][^\n]{1,60})", re.IGNORECASE)
    for ev in evidence:
        m = rx.search(ev.text)
        if m:
            return Fact(
                value=m.group("name").strip(),
                locator=_loc(ev),
                confidence="medium",
                source_text=m.group(0).strip(),
            )
    for ev in evidence:
        if ev.kind == "pptx" and ev.text.startswith("# "):
            title = ev.text.splitlines()[0][2:].strip()
            if title:
                return Fact(
                    value=title,
                    locator=_loc(ev),
                    confidence="low",
                    source_text=title,
                )
    # Last resort: a title-like line "Name — tagline" near the top of a deck.
    # Restricted to deck sources so email greetings ("Hi — thanks…") don't match.
    title_rx = re.compile(r"^(?P<name>[A-Z][\w&.\- ]{1,40}?)\s+[—\-–]\s+\S")
    greetings = {"hi", "hello", "hey", "dear", "thanks", "regards", "subject", "from"}
    for ev in evidence:
        if ev.needs_ocr or not ev.text or ev.kind not in ("pdf", "pptx"):
            continue
        lines = [l.strip().lstrip("# ").strip() for l in ev.text.splitlines() if l.strip()]
        for line in lines[:3]:
            tm = title_rx.match(line)
            if tm and len(tm.group("name").split()) <= 4 and tm.group("name").strip().lower() not in greetings:
                return Fact(
                    value=tm.group("name").strip(),
                    locator=_loc(ev),
                    confidence="low",
                    source_text=line[:90],
                )
    return None


def _extract_one_liner(evidence: list[Evidence]) -> Fact | None:
    rx = re.compile(r"(?:tagline|one[-\s]?liner|mission)\s*[:\-]\s*(?P<t>[^\n]{6,160})", re.IGNORECASE)
    for ev in evidence:
        if ev.needs_ocr:
            continue
        m = rx.search(ev.text)
        if m:
            return Fact(
                value=m.group("t").strip(),
                locator=_loc(ev),
                confidence="medium",
                source_text=m.group(0).strip(),
            )
    return None


# --------------------------------------------------------------------------- #
# Public API
# --------------------------------------------------------------------------- #


def extract_facts(evidence: list[Evidence]) -> dict[str, Fact | None]:
    """Run every deterministic extractor. Missing facts are explicitly None."""
    facts: dict[str, Fact | None] = {}

    facts["company"] = _extract_company(evidence)
    facts["one_liner"] = _extract_one_liner(evidence)
    facts["round_stage"] = _extract_round_stage(evidence)
    facts["raise_amount"] = _find_money(
        evidence, [r"raising", r"raise of", r"seeking", r"round size", r"target raise"]
    )
    facts["valuation"] = _find_money(
        evidence, [r"valuation", r"pre[-\s]?money", r"post[-\s]?money", r"cap of"]
    )
    facts["prior_investors"] = _extract_prior_investors(evidence)

    facts["revenue"] = _find_money(
        evidence, [r"total revenue", r"revenue of", r"\bGMV\b", r"net sales"]
    )
    facts["arr"] = _find_money(evidence, [r"\bARR\b", r"annual recurring revenue"])
    facts["mrr"] = _find_money(evidence, [r"\bMRR\b", r"monthly recurring revenue"])
    facts["growth_rate"] = _find_percent(
        evidence, [r"growth", r"yoy", r"y/y", r"mom", r"m/m", r"growing"]
    )
    facts["gross_margin"] = _find_percent(evidence, [r"gross margin", r"margin"])
    facts["burn"] = _find_money(evidence, [r"burn", r"monthly burn", r"net burn"])
    facts["runway"] = _find_runway(evidence)
    facts["cac"] = _find_money(evidence, [r"\bCAC\b", r"customer acquisition cost"])
    facts["ltv"] = _find_money(evidence, [r"\bLTV\b", r"lifetime value"])
    facts["ltv_cac"] = _extract_ltv_cac(evidence)

    facts["customers"] = _find_count(
        evidence,
        [
            r"(?P<num>\d[\d,]*)\+?\s+(?:paying\s+|active\s+|monthly\s+|registered\s+|enterprise\s+)?"
            r"(?:customers|users|merchants|clients|logos|subscribers|accounts)",
            r"(?:customers|users|merchants|clients|subscribers|accounts)\s*[:\-]\s*(?P<num>\d[\d,]*)",
        ],
    )
    facts["retention"] = _find_percent(
        evidence, [r"retention", r"\bNRR\b", r"net revenue retention", r"churn"]
    )
    facts["team_size"] = _find_count(
        evidence,
        [
            r"team of\s+(?P<num>\d{1,4})",
            r"(?P<num>\d{1,4})\+?\s+(?:full[-\s]?time\s+)?(?:employees|FTEs?|people|staff)",
            r"headcount\s*[:\-]?\s*(?:of\s+)?(?P<num>\d{1,4})",
        ],
    )
    facts["founding_year"] = _extract_founding_year(evidence)
    facts["location"] = _extract_location(evidence)

    return facts


def _find_runway(evidence: list[Evidence]) -> Fact | None:
    rx = re.compile(r"runway", re.IGNORECASE)
    months_rx = re.compile(r"(?P<num>\d{1,2})\s*(?:months|mo\b)", re.IGNORECASE)
    for ev in evidence:
        if ev.needs_ocr:
            continue
        for lm in rx.finditer(ev.text):
            win = _window(ev.text, lm.start(), lm.end(), before=20, after=40)
            mm = months_rx.search(win)
            if mm:
                return Fact(
                    value=f"{mm.group('num')} months",
                    numeric=float(mm.group("num")),
                    locator=_loc(ev),
                    confidence="high",
                    source_text=win.strip(),
                )
    return None


def facts_coverage(facts: dict[str, Fact | None]) -> tuple[int, int]:
    """(found, total) — how much of the template the materials actually support."""
    total = len(facts)
    found = sum(1 for v in facts.values() if v is not None)
    return found, total

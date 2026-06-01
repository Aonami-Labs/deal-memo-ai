"""Extraction is the credibility of the product — these lock its behaviour."""

from dealmemo.extract import extract_facts, facts_coverage
from dealmemo.ingest import Evidence


def _ev(text, locator="p.1", source="deck.pdf", kind="pdf", needs_ocr=False):
    return Evidence(source_file=source, locator=locator, kind=kind, text=text, needs_ocr=needs_ocr)


def test_money_with_magnitude_is_high_confidence():
    ev = [_ev("Traction\nARR: $1.2M, growing 18% MoM", locator="p.4")]
    facts = extract_facts(ev)
    assert facts["arr"] is not None
    assert facts["arr"].value == "$1.2M"
    assert facts["arr"].confidence == "high"
    assert facts["arr"].locator == "deck.pdf · p.4"


def test_percent_extraction():
    facts = extract_facts([_ev("Net revenue retention: 132%")])
    assert facts["retention"].value == "132%"
    assert facts["retention"].numeric == 132.0


def test_round_stage_and_raise():
    ev = [_ev("Raising $6M Series A at a $30M post-money valuation.", locator="p.8")]
    facts = extract_facts(ev)
    assert facts["round_stage"].value == "Series A"
    assert facts["raise_amount"].value == "$6M"
    assert facts["valuation"].value == "$30M"


def test_runway_in_months():
    facts = extract_facts([_ev("Monthly burn: $180k. Runway: 14 months.")])
    assert facts["runway"].value == "14 months"
    assert facts["burn"].value == "$180K"


def test_team_year_location():
    facts = extract_facts([_ev("Team of 14. Founded in 2022. Based in Austin.")])
    assert facts["team_size"].value == "14"
    assert facts["founding_year"].value == "2022"
    assert facts["location"].value == "Austin"


def test_missing_facts_are_none_not_invented():
    facts = extract_facts([_ev("We build software for plumbers.")])
    assert facts["arr"] is None
    assert facts["valuation"] is None
    found, total = facts_coverage(facts)
    assert found < total


def test_scanned_pages_are_skipped():
    ev = [_ev("[scanned page]", needs_ocr=True)]
    facts = extract_facts(ev)
    assert all(v is None for v in facts.values())


def test_every_found_fact_has_a_locator():
    ev = [_ev("ARR: $1.2M. CAC: $420. LTV: $9,800. 240 paying customers.", locator="slide 5", source="deck.pptx")]
    facts = extract_facts(ev)
    for key, f in facts.items():
        if f is not None:
            assert f.locator, f"fact {key} has no locator"
            assert "·" in f.locator

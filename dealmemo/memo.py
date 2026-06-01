"""Memo assembly — deterministic structure, AI synthesis.

Fixed 8-section template so output is consistent and auditable. Section 3
(Traction & financials) is rendered straight from Facts; the AI never touches
those numbers. Markdown is canonical; HTML is offered for clean PDF export.
"""

from __future__ import annotations

import html
from datetime import date

from . import MEMO_DISCLAIMER
from .extract import FIELD_LABELS, Fact, facts_coverage

_NOT_FOUND = "Not found in provided materials"

# Which fact fields belong in the Section-3 financial/traction table.
_TABLE_FIELDS = [
    "round_stage",
    "raise_amount",
    "valuation",
    "prior_investors",
    "revenue",
    "arr",
    "mrr",
    "growth_rate",
    "gross_margin",
    "burn",
    "runway",
    "cac",
    "ltv",
    "ltv_cac",
    "customers",
    "retention",
    "team_size",
    "founding_year",
    "location",
]


def kpis(facts: dict[str, Fact | None]) -> list[dict]:
    """Headline chips for the web UI: raise / valuation / runway."""
    out = []
    for key, label in (("raise_amount", "Raising"), ("valuation", "Valuation"), ("runway", "Runway")):
        f = facts.get(key)
        out.append(
            {
                "label": label,
                "value": f.value if f else "—",
                "locator": f.locator if f else None,
                "found": f is not None,
            }
        )
    return out


def _bullets(value) -> list[str]:
    if value is None:
        return [_NOT_FOUND]
    if isinstance(value, str):
        return [value] if value.strip() else [_NOT_FOUND]
    return [str(v) for v in value] or [_NOT_FOUND]


# --------------------------------------------------------------------------- #
# Markdown
# --------------------------------------------------------------------------- #


def facts_table_md(facts: dict[str, Fact | None]) -> str:
    rows = ["| Field | Value | Confidence | Source |", "|---|---|---|---|"]
    for key in _TABLE_FIELDS:
        label = FIELD_LABELS[key]
        f = facts.get(key)
        if f is None:
            rows.append(f"| {label} | {_NOT_FOUND} | — | — |")
        else:
            rows.append(f"| {label} | {f.value} | {f.confidence} | {f.locator} |")
    return "\n".join(rows)


def _section_md(num: int, title: str, body: str) -> str:
    return f"## {num}. {title}\n\n{body}\n"


def to_markdown(
    facts: dict[str, Fact | None],
    sections: dict,
    *,
    company: str | None = None,
    sources: list[str] | None = None,
) -> str:
    company = company or (facts["company"].value if facts.get("company") else "Untitled company")
    lean = sections.get("recommendation_lean", _NOT_FOUND)
    found, total = facts_coverage(facts)

    parts: list[str] = []
    parts.append(f"# Deal Memo — {company}")
    parts.append(
        f"_Generated {date.today().isoformat()} · {found}/{total} fact fields supported by materials · Lean: **{lean}**_\n"
    )

    parts.append(_section_md(1, "Snapshot", sections.get("snapshot", _NOT_FOUND)))
    parts.append(_section_md(2, "What they do", sections.get("what_they_do", _NOT_FOUND)))
    parts.append(
        _section_md(
            3,
            "Traction & financials",
            "_Rendered directly from extracted facts — figures are not AI-generated._\n\n"
            + facts_table_md(facts),
        )
    )
    parts.append(_section_md(4, "Market", sections.get("market", _NOT_FOUND)))
    parts.append(_section_md(5, "Team", sections.get("team", _NOT_FOUND)))

    raise_f = facts.get("raise_amount")
    val_f = facts.get("valuation")
    deal_lines = [
        f"- **Raise:** {raise_f.value if raise_f else _NOT_FOUND}"
        + (f"  [{raise_f.locator}]" if raise_f else ""),
        f"- **Valuation:** {val_f.value if val_f else _NOT_FOUND}"
        + (f"  [{val_f.locator}]" if val_f else ""),
        f"- **Use of funds:** {sections.get('use_of_funds', _NOT_FOUND)}"
        if sections.get("use_of_funds")
        else f"- **Use of funds:** {_NOT_FOUND}",
    ]
    parts.append(_section_md(6, "Deal terms", "\n".join(deal_lines)))

    sr = []
    sr.append("**Strengths**\n" + "\n".join(f"- {b}" for b in _bullets(sections.get("strengths"))))
    sr.append("\n**Risks**\n" + "\n".join(f"- {b}" for b in _bullets(sections.get("risks"))))
    sr.append(
        "\n**Open questions**\n"
        + "\n".join(f"- {b}" for b in _bullets(sections.get("open_questions")))
    )
    parts.append(_section_md(7, "Strengths / Risks / Open questions", "\n".join(sr)))

    rec = sections.get("recommendation", _NOT_FOUND)
    parts.append(_section_md(8, "Recommendation", f"**Lean: {lean}**\n\n{rec}"))

    if sources:
        parts.append("---\n\n**Source materials:** " + ", ".join(sorted(set(sources))) + "\n")

    parts.append(f"\n---\n_{MEMO_DISCLAIMER}_\n")
    return "\n".join(parts)


# --------------------------------------------------------------------------- #
# HTML (for clean PDF export via the print CSS / weasyprint)
# --------------------------------------------------------------------------- #


def _esc(s) -> str:
    return html.escape(str(s))


def facts_table_html(facts: dict[str, Fact | None]) -> str:
    rows = []
    for key in _TABLE_FIELDS:
        label = FIELD_LABELS[key]
        f = facts.get(key)
        if f is None:
            rows.append(
                f'<tr><td>{_esc(label)}</td><td class="nf">{_NOT_FOUND}</td>'
                f'<td>—</td><td class="loc">—</td></tr>'
            )
        else:
            rows.append(
                f'<tr><td>{_esc(label)}</td><td class="mono">{_esc(f.value)}</td>'
                f'<td><span class="conf conf-{f.confidence}">{f.confidence}</span></td>'
                f'<td class="loc mono">{_esc(f.locator)}</td></tr>'
            )
    return (
        '<table class="facts"><thead><tr><th>Field</th><th>Value</th>'
        "<th>Confidence</th><th>Source</th></tr></thead><tbody>"
        + "".join(rows)
        + "</tbody></table>"
    )


def to_html(
    facts: dict[str, Fact | None],
    sections: dict,
    *,
    company: str | None = None,
    sources: list[str] | None = None,
) -> str:
    company = company or (facts["company"].value if facts.get("company") else "Untitled company")
    lean = sections.get("recommendation_lean", _NOT_FOUND)

    def ul(items):
        return "<ul>" + "".join(f"<li>{_esc(i)}</li>" for i in items) + "</ul>"

    raise_f, val_f = facts.get("raise_amount"), facts.get("valuation")
    body = f"""
<h1>Deal Memo — {_esc(company)}</h1>
<p class="meta">Generated {date.today().isoformat()} · Lean: <strong>{_esc(lean)}</strong></p>

<h2>1 · Snapshot</h2><p>{_esc(sections.get('snapshot', _NOT_FOUND))}</p>
<h2>2 · What they do</h2><p>{_esc(sections.get('what_they_do', _NOT_FOUND))}</p>
<h2>3 · Traction &amp; financials</h2>
<p class="note">Rendered directly from extracted facts — figures are not AI-generated.</p>
{facts_table_html(facts)}
<h2>4 · Market</h2><p>{_esc(sections.get('market', _NOT_FOUND))}</p>
<h2>5 · Team</h2><p>{_esc(sections.get('team', _NOT_FOUND))}</p>
<h2>6 · Deal terms</h2>
<ul>
  <li><strong>Raise:</strong> {_esc(raise_f.value if raise_f else _NOT_FOUND)}</li>
  <li><strong>Valuation:</strong> {_esc(val_f.value if val_f else _NOT_FOUND)}</li>
</ul>
<h2>7 · Strengths / Risks / Open questions</h2>
<h3>Strengths</h3>{ul(_bullets(sections.get('strengths')))}
<h3>Risks</h3>{ul(_bullets(sections.get('risks')))}
<h3>Open questions</h3>{ul(_bullets(sections.get('open_questions')))}
<h2>8 · Recommendation</h2>
<p><strong>Lean: {_esc(lean)}</strong></p>
<p>{_esc(sections.get('recommendation', _NOT_FOUND))}</p>
<hr/>
<p class="disclaimer">{_esc(MEMO_DISCLAIMER)}</p>
"""
    css = """
@page { size: A4; margin: 22mm; }
body { font-family: 'Manrope', system-ui, sans-serif; color: #090A0F; font-size: 12px; line-height: 1.5; }
h1 { font-family: 'Khand', sans-serif; font-size: 26px; margin: 0 0 4px; }
h2 { font-family: 'Khand', sans-serif; font-size: 16px; margin: 22px 0 6px; border-bottom: 1px solid #C9CBD2; padding-bottom: 4px; }
h3 { font-size: 12px; margin: 12px 0 4px; }
.meta { color: #6B7280; font-size: 11px; }
.note { color: #6B7280; font-size: 10px; font-style: normal; }
table.facts { width: 100%; border-collapse: collapse; margin: 8px 0; }
table.facts th { text-align: left; font-size: 9px; text-transform: uppercase; letter-spacing: .08em; color: #6B7280; border-bottom: 1px solid #C9CBD2; padding: 6px 8px; }
table.facts td { border-bottom: 1px solid #E8E8EA; padding: 6px 8px; font-size: 11px; }
.mono { font-family: 'JetBrains Mono', monospace; }
.loc { color: #6B7280; font-size: 10px; }
.nf { color: #B45309; }
.conf { font-size: 9px; text-transform: uppercase; letter-spacing: .06em; }
.conf-high { color: #16A34A; } .conf-medium { color: #B45309; } .conf-low { color: #6B7280; }
.disclaimer { color: #6B7280; font-size: 10px; }
"""
    return f"<!doctype html><html><head><meta charset='utf-8'><style>{css}</style></head><body>{body}</body></html>"


def to_pdf(facts, sections, *, company=None, sources=None) -> bytes:
    """Render a clean PDF. Requires the optional `weasyprint` extra."""
    try:
        from weasyprint import HTML
    except ImportError as e:  # pragma: no cover
        raise RuntimeError(
            "PDF export needs weasyprint. Install with: pip install 'dealmemo[pdf]'"
        ) from e
    html_doc = to_html(facts, sections, company=company, sources=sources)
    return HTML(string=html_doc).write_pdf()

"""Regenerate the example artefacts.

Produces a realistic (fictional) pitch deck PDF, a financials workbook, and a
founder email so `dealmemo facts examples/` has something to chew on.

Requires the dev extra for the PDF: pip install 'dealmemo[dev]'  (reportlab)
Run:  python examples/generate_samples.py
"""

from __future__ import annotations

from pathlib import Path

HERE = Path(__file__).parent

DECK_SLIDES = [
    ("Northwind", "Northwind — the operating system for field service teams.\nTagline: Dispatch, invoice, and get paid in one flow."),
    ("Problem", "Field service teams run on whiteboards, texts, and three disconnected tools.\nJobs slip. Invoices go out late. Cash collection takes weeks."),
    ("Product", "Northwind unifies scheduling, dispatch, invoicing, and payments for HVAC,\nplumbing, and electrical contractors. Mobile-first for technicians in the field."),
    ("Traction", "ARR: $1.2M, growing 18% MoM over the last two quarters.\n240 paying customers across 14 US states.\nNet revenue retention: 132%."),
    ("Unit economics", "Gross margin: 78%.\nCAC: $420.\nLTV: $9,800.\nLTV:CAC = 23:1.\nPayback period under 5 months."),
    ("Market", "TAM: $42B US field-service software spend.\nSAM: $6.5B for SMB trade contractors.\nGrowing 11% per year as trades digitise."),
    ("Team", "Team of 14. Founded in 2022. Based in Austin.\nBacked by Initialized Capital and Y Combinator (S22)."),
    ("The ask", "Raising $6M Series A at a $30M post-money valuation.\nMonthly burn: $180k. Runway: 14 months.\nUse of funds: go-to-market (50%), engineering (35%), ops (15%)."),
]


def make_deck_pdf(path: Path) -> None:
    from reportlab.lib.pagesizes import letter
    from reportlab.pdfgen import canvas

    c = canvas.Canvas(str(path), pagesize=letter)
    width, height = letter
    for title, body in DECK_SLIDES:
        c.setFont("Helvetica-Bold", 30)
        c.drawString(72, height - 120, title)
        c.setFont("Helvetica", 15)
        y = height - 180
        for line in body.split("\n"):
            c.drawString(72, y, line)
            y -= 26
        c.showPage()
    c.save()


def make_financials_xlsx(path: Path) -> None:
    from openpyxl import Workbook

    wb = Workbook()
    pl = wb.active
    pl.title = "P&L"
    pl.append(["Month", "Revenue", "Gross Margin %", "Net Burn"])
    rows = [
        ("Jan 2025", 78000, "78%", 165000),
        ("Feb 2025", 84000, "78%", 168000),
        ("Mar 2025", 91000, "79%", 172000),
        ("Apr 2025", 97000, "78%", 175000),
        ("May 2025", 104000, "78%", 180000),
        ("Jun 2025", 112000, "79%", 180000),
    ]
    for r in rows:
        pl.append(list(r))

    m = wb.create_sheet("Metrics")
    m.append(["Metric", "Value"])
    for k, v in [
        ("ARR", "$1.2M"),
        ("MRR", "$112,000"),
        ("Monthly burn", "$180,000"),
        ("Runway", "14 months"),
        ("Gross margin", "78%"),
        ("CAC", "$420"),
        ("LTV", "$9,800"),
        ("Net revenue retention", "132%"),
        ("Paying customers", "240"),
    ]:
        m.append([k, v])
    wb.save(str(path))


def make_email(path: Path) -> None:
    path.write_text(
        "From: Dana Okafor <dana@northwind.io>\n"
        "Subject: Northwind Series A — quick context before our call\n\n"
        "Hi — thanks for the interest. Quick context ahead of Thursday:\n\n"
        "We're raising $6M Series A. We closed our seed (led by Initialized Capital)\n"
        "in 2022 and have been default-alive-ish since. We're at $1.2M ARR, growing\n"
        "~18% month over month, with 240 paying customers and 132% net retention.\n"
        "Team of 14, headquartered in Austin.\n\n"
        "The honest risk: we're concentrated in HVAC today and need to prove the\n"
        "plumbing/electrical expansion. Happy to walk through the data room.\n\n"
        "Best,\nDana\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    make_deck_pdf(HERE / "sample_deck.pdf")
    make_financials_xlsx(HERE / "sample_financials.xlsx")
    make_email(HERE / "founder_email.txt")
    print("Wrote sample_deck.pdf, sample_financials.xlsx, founder_email.txt")

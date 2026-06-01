"""dealmemo CLI — facts (no key), build (BYOK), serve."""

from __future__ import annotations

from pathlib import Path

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from . import DEFAULT_MODEL, __version__
from .ai import ALLOWED_MODELS, PROVIDERS, provider_for_model
from .extract import FIELD_LABELS, extract_facts, facts_coverage
from .ingest import ingest_path, ingest_summary

app = typer.Typer(
    add_completion=False,
    help="Drop in a pitch deck or data dump. Get a structured investment deal memo out.",
)
console = Console()

_CONF_STYLE = {"high": "green", "medium": "yellow", "low": "dim"}


def _render_ingest(summary: dict) -> None:
    line = f"{summary['files']} file(s) · {summary['chunks']} evidence chunk(s)"
    if summary["needs_ocr"]:
        line += f" · [yellow]{summary['needs_ocr']} scanned page(s) flagged needs-OCR[/yellow]"
    console.print(Panel(line, title="Ingest", border_style="blue", expand=False))


def _render_facts_table(facts: dict) -> None:
    table = Table(title="Extracted Facts (deterministic — no AI)", header_style="bold")
    table.add_column("Field")
    table.add_column("Value")
    table.add_column("Conf.", justify="center")
    table.add_column("Source", style="dim")
    for key, label in FIELD_LABELS.items():
        f = facts.get(key)
        if f is None:
            table.add_row(label, "[dim]Not found[/dim]", "—", "—")
        else:
            style = _CONF_STYLE.get(f.confidence, "white")
            table.add_row(label, f.value, f"[{style}]{f.confidence}[/{style}]", f.locator)
    console.print(table)
    found, total = facts_coverage(facts)
    console.print(f"[dim]{found}/{total} fact fields supported by the provided materials.[/dim]")


@app.command()
def facts(path: str = typer.Argument(..., help="Folder or file of deal artefacts")):
    """Extract and print the Facts table. No API key required."""
    evidence = ingest_path(path)
    _render_ingest(ingest_summary(evidence))
    facts_dict = extract_facts(evidence)
    _render_facts_table(facts_dict)


@app.command()
def build(
    path: str = typer.Argument(..., help="Folder or file of deal artefacts"),
    out: Path = typer.Option("memo.md", "-o", "--out", help="Output file"),
    fmt: str = typer.Option("md", "--format", help="md | pdf"),
    model: str = typer.Option(
        DEFAULT_MODEL, "--model", help=f"Any of: {', '.join(ALLOWED_MODELS)}"
    ),
):
    """Build a full deal memo (BYOK — Anthropic / OpenAI / Google / Groq).

    The provider is inferred from the model. Set the matching key env var
    (ANTHROPIC_API_KEY / OPENAI_API_KEY / GOOGLE_API_KEY / GROQ_API_KEY).
    """
    from .ai import MissingKeyError, AIError, synthesize
    from . import memo as memo_mod

    if model not in ALLOWED_MODELS:
        console.print(f"[red]Unknown model '{model}'.[/red] Allowed: {', '.join(ALLOWED_MODELS)}")
        raise typer.Exit(2)

    provider = provider_for_model(model)
    evidence = ingest_path(path)
    _render_ingest(ingest_summary(evidence))
    facts_dict = extract_facts(evidence)
    _render_facts_table(facts_dict)

    console.print(f"[blue]Synthesising memo with {PROVIDERS[provider]['label']} · {model}…[/blue]")
    try:
        sections = synthesize(facts_dict, evidence, model=model)
    except MissingKeyError as e:
        console.print(Panel(str(e), title="No API key", border_style="red"))
        console.print("[dim]Tip: `dealmemo facts` works with no key if you just need the figures.[/dim]")
        raise typer.Exit(1)
    except AIError as e:
        console.print(Panel(str(e), title="AI error", border_style="red"))
        raise typer.Exit(1)

    company = facts_dict["company"].value if facts_dict.get("company") else None
    sources = sorted({e.source_file for e in evidence})

    if fmt == "pdf":
        try:
            data = memo_mod.to_pdf(facts_dict, sections, company=company, sources=sources)
        except RuntimeError as e:
            console.print(Panel(str(e), title="PDF unavailable", border_style="red"))
            raise typer.Exit(1)
        out = out.with_suffix(".pdf") if out.suffix != ".pdf" else out
        out.write_bytes(data)
    else:
        md = memo_mod.to_markdown(facts_dict, sections, company=company, sources=sources)
        out = out.with_suffix(".md") if out.suffix not in (".md", ".markdown") else out
        out.write_text(md, encoding="utf-8")

    console.print(Panel(f"Memo written to [bold]{out}[/bold]", title="Done", border_style="green"))


@app.command()
def serve(
    port: int = typer.Option(8000, "--port", help="Port for the local web UI"),
    host: str = typer.Option("127.0.0.1", "--host"),
):
    """Launch the local drag-and-drop web UI."""
    import uvicorn

    console.print(f"[blue]Deal Memo AI[/blue] — http://{host}:{port}")
    uvicorn.run("dealmemo.web.server:app", host=host, port=port, log_level="info")


@app.command()
def models():
    """List available models per provider and whether a key is detected."""
    from .ai import resolve_key

    table = Table(title="Models by provider (BYOK)", header_style="bold")
    table.add_column("Provider")
    table.add_column("Key env")
    table.add_column("Key found", justify="center")
    table.add_column("Models")
    for prov, cfg in PROVIDERS.items():
        found = resolve_key(prov) is not None
        mark = "[green]yes[/green]" if found else "[dim]no[/dim]"
        table.add_row(cfg["label"], " / ".join(cfg["env"]), mark, ", ".join(cfg["models"]))
    console.print(table)
    console.print(f"[dim]Default model: {DEFAULT_MODEL}[/dim]")


@app.command()
def version():
    """Print version."""
    console.print(f"dealmemo {__version__}")


if __name__ == "__main__":
    app()

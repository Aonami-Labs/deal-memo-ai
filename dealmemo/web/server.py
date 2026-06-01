"""FastAPI server: serves one static page and one build endpoint.

BYOK: the API key is read from the server environment if present, otherwise
taken from the request (sent by the page, kept in the browser, never persisted
server-side).
"""

from __future__ import annotations

import tempfile
from pathlib import Path

from fastapi import FastAPI, File, Form, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .. import DEFAULT_MODEL
from ..ai import (
    ALLOWED_MODELS,
    AIError,
    MissingKeyError,
    models_by_provider,
    provider_for_model,
    resolve_key,
    server_key_status,
    synthesize,
)
from ..extract import FIELD_LABELS, extract_facts, facts_coverage
from ..ingest import ingest_path, ingest_summary
from ..memo import kpis, to_markdown

STATIC_DIR = Path(__file__).parent / "static"

app = FastAPI(title="Deal Memo AI", docs_url=None, redoc_url=None)


@app.get("/")
def index():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/health")
def health():
    return {
        "ok": True,
        "default_model": DEFAULT_MODEL,
        "providers": models_by_provider(),
        "server_keys": server_key_status(),
    }


def _facts_payload(facts: dict) -> list[dict]:
    out = []
    for key, label in FIELD_LABELS.items():
        f = facts.get(key)
        out.append(
            {
                "key": key,
                "label": label,
                "value": f.value if f else None,
                "confidence": f.confidence if f else None,
                "locator": f.locator if f else None,
                "found": f is not None,
            }
        )
    return out


@app.post("/api/build")
async def build(
    files: list[UploadFile] = File(...),
    model: str = Form(DEFAULT_MODEL),
    api_key: str = Form(""),
    synthesize_memo: str = Form("true"),
):
    if model not in ALLOWED_MODELS:
        return JSONResponse({"error": f"Unknown model '{model}'."}, status_code=400)

    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        for uf in files:
            dest = tmp / Path(uf.filename).name
            dest.write_bytes(await uf.read())
        try:
            evidence = ingest_path(tmp)
        except (ValueError, FileNotFoundError) as e:
            return JSONResponse({"error": str(e)}, status_code=400)

        facts = extract_facts(evidence)
        found, total = facts_coverage(facts)
        summary = ingest_summary(evidence)
        sources = sorted({e.source_file for e in evidence})

        result = {
            "ingest": summary,
            "facts": _facts_payload(facts),
            "kpis": kpis(facts),
            "coverage": {"found": found, "total": total},
            "memo_md": None,
            "memo_error": None,
        }

        if synthesize_memo.lower() == "true":
            provider = provider_for_model(model)
            key = resolve_key(provider, api_key or None)
            if not key:
                result["memo_error"] = (
                    f"No API key for {model}. Add your key above (BYOK) to "
                    "synthesise the memo. Facts are extracted without a key."
                )
            else:
                try:
                    sections = synthesize(facts, evidence, model=model, api_key=key)
                    company = facts["company"].value if facts.get("company") else None
                    result["memo_md"] = to_markdown(
                        facts, sections, company=company, sources=sources
                    )
                except (MissingKeyError, AIError) as e:
                    result["memo_error"] = str(e)

        return JSONResponse(result)


app.mount("/", StaticFiles(directory=str(STATIC_DIR)), name="static")

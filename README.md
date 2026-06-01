# Deal Memo AI

**Drop in a pitch deck or data dump. Get a structured investment deal memo out.**

An [Aonami Labs](https://github.com/aonami-labs) open-source tool. Built for operators doing due diligence — the document an analyst would otherwise spend a day assembling.

```
pitch deck + financials + founder email  ──►  structured, cited deal memo
```

---

## How it works

Two layers, on purpose:

1. **Deterministic extraction first.** Parsers (`pypdf`, `python-pptx`, `openpyxl`, `pandas`) pull every number and fact they can — revenue, ARR, burn, runway, raise, valuation, retention, team — and tag each with its **source locator** (page / slide / sheet+cell). No model touches these figures.
2. **AI for synthesis only.** The model writes the prose sections *around* those facts, citing locators, and writes **"Not found in provided materials"** wherever data is absent. It is explicitly forbidden from inventing figures.

> A memo whose numbers trace back to source is the whole point. The model narrates; the parsers decide.

### House rules

- **Deterministic extraction first, AI for synthesis.** Section 3 (Traction & financials) is rendered straight from the extracted Facts and never passes through the model.
- **BYOK, any of four providers.** You supply your own key — **Anthropic, OpenAI, Google, or Groq** — via env var for the CLI or the in-app field for the web UI. No shipped keys, no server-side secrets, everything runs locally.
- **Honest gaps.** Missing data is shown as "Not found in provided materials", never fabricated. Scanned PDF pages are flagged *needs-OCR*, not silently dropped.

---

## Install

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e .
```

Optional extras: `pip install -e ".[pdf]"` (PDF export via WeasyPrint), `pip install -e ".[dev]"` (tests + sample generator).

---

## CLI

```bash
# 1. Extract the Facts table — NO API KEY NEEDED
dealmemo facts ./examples/

# 2. Build the full memo (BYOK) — set the key for whichever provider you use
export ANTHROPIC_API_KEY=sk-ant-...        # or OPENAI_API_KEY / GOOGLE_API_KEY / GROQ_API_KEY
dealmemo build ./examples/ -o memo.md                       # default claude-sonnet-4-6
dealmemo build ./examples/ --format pdf --model claude-opus-4-8
dealmemo build ./examples/ --model gpt-4o                   # OpenAI
dealmemo build ./examples/ --model gemini-2.0-flash         # Google
dealmemo build ./examples/ --model llama-3.3-70b-versatile  # Groq

# 3. Inspect available providers / models and which keys are found in your env
dealmemo models

# 4. Launch the drag-and-drop web UI
dealmemo serve            # http://127.0.0.1:8000
```

| Command | What it does | Needs key |
|---|---|---|
| `dealmemo facts <path>` | Ingest + print the auditable Facts table with locators | No |
| `dealmemo build <path> [-o out] [--format md\|pdf] [--model …]` | Full 8-section memo | Yes |
| `dealmemo models` | List providers, their env vars, key-found status, and models | No |
| `dealmemo serve [--port 8000]` | Local web UI | Key entered in-app |

The provider is inferred from `--model`, so you only set the matching env var.

Accepted inputs: **PDF, PPTX, XLSX, CSV, TXT, MD** — a folder or individual files.

---

## Web UI

`dealmemo serve` opens an Aonami-styled page: pick a model, drop files, paste your key, hit **Build memo →**. The model dropdown is grouped by provider (Anthropic / OpenAI / Google / Groq); the key field's label and placeholder update to match the selected provider, and a **SERVER KEY** chip appears when a matching key is already in the environment. The left panel is the auditable Facts table (every value linked to its locator); the right panel is the rendered memo. KPI chips surface raise / valuation / runway. Export as Markdown.

**BYOK behaviour:** for the selected provider, the key is read from the server environment if present, otherwise taken from the in-page field — kept in your browser, sent per request, never persisted server-side.

---

## The memo

A fixed 8-section template, so output is consistent and auditable:

1. **Snapshot** · 2. **What they do** · 3. **Traction & financials** *(rendered from Facts)* · 4. **Market** · 5. **Team** · 6. **Deal terms** · 7. **Strengths / Risks / Open questions** · 8. **Recommendation** (Pass / Explore / Strong interest, with reasoning).

Every memo carries the footer:

> _Drafted from provided materials by Deal Memo AI — verify all figures against source._

---

## Models & providers

Default `claude-sonnet-4-6`. Choose any supported model with `--model` (CLI) or the dropdown (web). The provider is inferred from the model name, and the call is made CLI/server-side with that provider's native API.

| Provider | Env var(s) | Models |
|---|---|---|
| **Anthropic** | `ANTHROPIC_API_KEY` | `claude-sonnet-4-6` (default), `claude-opus-4-8` |
| **OpenAI** | `OPENAI_API_KEY` | `gpt-4o`, `gpt-4o-mini` |
| **Google** | `GOOGLE_API_KEY` (or `GEMINI_API_KEY`) | `gemini-2.0-flash`, `gemini-1.5-pro` |
| **Groq** | `GROQ_API_KEY` | `llama-3.3-70b-versatile`, `llama-3.1-8b-instant` |

Anthropic uses `x-api-key` + `anthropic-version: 2023-06-01`; OpenAI and Groq use the OpenAI-compatible chat-completions API (`Authorization: Bearer`); Google uses `generateContent` with `x-goog-api-key`. Run `dealmemo models` to see which keys are already present in your environment.

---

## Regenerate the examples

```bash
pip install -e ".[dev]"
python examples/generate_samples.py     # fictional Northwind deck + financials + email
```

## Tests

```bash
pip install -e ".[dev]"
pytest
```

---

## Disclaimer

Deal Memo AI is a drafting aid, not an investment decision. **Always verify every figure against the source materials.** Extraction is best-effort over messy documents; treat low-confidence facts and any "Not found" gaps as prompts to go look, not conclusions.

## License

MIT © Aonami Labs

"""AI synthesis — multi-provider BYOK.

The model's only job is to write tight prose around facts that were already
extracted deterministically. It is explicitly forbidden from inventing figures
and instructed to write "Not found in provided materials" where data is absent.
Section 3 (Traction & financials) is rendered from Facts elsewhere and never
passes through the model.

Providers (all BYOK — bring your own key, nothing shipped):
  - anthropic : ANTHROPIC_API_KEY
  - openai    : OPENAI_API_KEY
  - google    : GOOGLE_API_KEY (or GEMINI_API_KEY)
  - groq      : GROQ_API_KEY
"""

from __future__ import annotations

import json
import os

import httpx

from . import DEFAULT_MODEL
from .extract import FIELD_LABELS, Fact

ANTHROPIC_VERSION = "2023-06-01"

# --------------------------------------------------------------------------- #
# Provider registry
# --------------------------------------------------------------------------- #

PROVIDERS: dict[str, dict] = {
    "anthropic": {
        "label": "Anthropic",
        "kind": "anthropic",
        "env": ["ANTHROPIC_API_KEY"],
        "key_hint": "sk-ant-…",
        "url": "https://api.anthropic.com/v1/messages",
        "models": ["claude-sonnet-4-6", "claude-opus-4-8"],
    },
    "openai": {
        "label": "OpenAI",
        "kind": "openai",
        "env": ["OPENAI_API_KEY"],
        "key_hint": "sk-…",
        "url": "https://api.openai.com/v1/chat/completions",
        "models": ["gpt-4o", "gpt-4o-mini"],
    },
    "google": {
        "label": "Google",
        "kind": "google",
        "env": ["GOOGLE_API_KEY", "GEMINI_API_KEY"],
        "key_hint": "AIza…",
        "url": "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
        "models": ["gemini-2.0-flash", "gemini-1.5-pro"],
    },
    "groq": {
        "label": "Groq",
        "kind": "openai",  # Groq exposes an OpenAI-compatible API
        "env": ["GROQ_API_KEY"],
        "key_hint": "gsk_…",
        "url": "https://api.groq.com/openai/v1/chat/completions",
        "models": ["llama-3.3-70b-versatile", "llama-3.1-8b-instant"],
    },
}

# model -> provider key
MODEL_PROVIDER: dict[str, str] = {
    m: prov for prov, cfg in PROVIDERS.items() for m in cfg["models"]
}
ALLOWED_MODELS: tuple[str, ...] = tuple(MODEL_PROVIDER.keys())


def provider_for_model(model: str) -> str:
    prov = MODEL_PROVIDER.get(model)
    if prov is None:
        raise ValueError(
            f"Unknown model '{model}'. Allowed: {', '.join(ALLOWED_MODELS)}"
        )
    return prov


def models_by_provider() -> list[dict]:
    """For the web dropdown: ordered provider groups with their models."""
    return [
        {"provider": prov, "label": cfg["label"], "models": cfg["models"]}
        for prov, cfg in PROVIDERS.items()
    ]


def resolve_key(provider: str, explicit: str | None = None) -> str | None:
    if explicit:
        return explicit
    for env in PROVIDERS[provider]["env"]:
        val = os.environ.get(env)
        if val:
            return val
    return None


def server_key_status() -> dict[str, bool]:
    return {prov: resolve_key(prov) is not None for prov in PROVIDERS}


class MissingKeyError(RuntimeError):
    pass


class AIError(RuntimeError):
    pass


# --------------------------------------------------------------------------- #
# Prompt construction
# --------------------------------------------------------------------------- #

SECTION_KEYS = [
    "snapshot",
    "what_they_do",
    "market",
    "team",
    "strengths",
    "risks",
    "open_questions",
    "recommendation",
    "recommendation_lean",
]

_NOT_FOUND = "Not found in provided materials"


def _facts_block(facts: dict[str, Fact | None]) -> str:
    lines = []
    for key, label in FIELD_LABELS.items():
        f = facts.get(key)
        if f is None:
            lines.append(f"- {label}: {_NOT_FOUND}")
        else:
            lines.append(f"- {label}: {f.value}  [{f.locator}]")
    return "\n".join(lines)


def _evidence_block(evidence, max_chars: int = 24000) -> str:
    out: list[str] = []
    total = 0
    for ev in evidence:
        chunk = f"<<{ev.source_file} · {ev.locator}>>\n{ev.text}\n"
        if total + len(chunk) > max_chars:
            out.append(chunk[: max(0, max_chars - total)] + "\n[...truncated...]\n")
            break
        out.append(chunk)
        total += len(chunk)
    return "\n".join(out)


SYSTEM_PROMPT = (
    "You are an investment analyst drafting a deal memo for an operator doing "
    "due diligence. You write in tight, plain prose. Hard rules:\n"
    "1. NEVER invent, estimate, or round any figure. Use only numbers present "
    "in the FACTS or EVIDENCE provided.\n"
    "2. Every concrete claim must cite a source locator in square brackets, "
    "e.g. [sample_deck.pdf · p.4]. Use the locators given in FACTS/EVIDENCE.\n"
    "3. If a section has no supporting data, write exactly: "
    f'"{_NOT_FOUND}". Do not speculate to fill gaps.\n'
    "4. Strengths / Risks / Open questions are your analytical value-add: they "
    "may reason about what the facts imply, but must stay grounded in them and "
    "flag what is missing.\n"
    "5. Output ONLY valid JSON matching the requested schema. No prose outside JSON."
)


def _user_prompt(facts, evidence) -> str:
    schema = {
        "snapshot": "1-2 sentences: company, stage, raise, one-line of what they do.",
        "what_they_do": "Plain-language product/market description, 2-4 sentences.",
        "market": "Market size/dynamics AS STATED in materials; flag if unsupported.",
        "team": "Team summary from materials; '" + _NOT_FOUND + "' if absent.",
        "strengths": ["bullet string", "bullet string"],
        "risks": ["bullet string", "bullet string"],
        "open_questions": ["bullet string", "bullet string"],
        "recommendation": "Structured reasoning grounded in the facts above.",
        "recommendation_lean": "One of: Pass | Explore | Strong interest",
    }
    return (
        "Write the deal memo sections as JSON.\n\n"
        "=== FACTS (deterministically extracted — treat as ground truth, do not alter) ===\n"
        f"{_facts_block(facts)}\n\n"
        "=== EVIDENCE (source chunks, cite by locator) ===\n"
        f"{_evidence_block(evidence)}\n\n"
        "=== REQUIRED JSON SCHEMA ===\n"
        f"{json.dumps(schema, indent=2)}\n\n"
        "Return ONLY the JSON object with exactly these keys: "
        f"{', '.join(SECTION_KEYS)}."
    )


def _parse_json(text: str) -> dict:
    text = text.strip()
    if text.startswith("```"):
        text = text.split("```", 2)[1]
        if text.startswith("json"):
            text = text[4:]
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1:
        raise AIError("Model did not return JSON.")
    return json.loads(text[start : end + 1])


# --------------------------------------------------------------------------- #
# Provider call adapters
# --------------------------------------------------------------------------- #


def _post(url: str, headers: dict, payload: dict, timeout: float) -> dict:
    try:
        resp = httpx.post(url, json=payload, headers=headers, timeout=timeout)
    except httpx.HTTPError as e:
        raise AIError(f"Request failed: {e}") from e
    if resp.status_code != 200:
        raise AIError(f"API error {resp.status_code}: {resp.text[:500]}")
    return resp.json()


def _call_anthropic(cfg, model, key, system, user, max_tokens, timeout) -> str:
    data = _post(
        cfg["url"],
        {"x-api-key": key, "anthropic-version": ANTHROPIC_VERSION, "content-type": "application/json"},
        {
            "model": model,
            "max_tokens": max_tokens,
            "system": system,
            "messages": [{"role": "user", "content": user}],
        },
        timeout,
    )
    return "".join(
        b.get("text", "") for b in data.get("content", []) if b.get("type") == "text"
    )


def _call_openai(cfg, model, key, system, user, max_tokens, timeout) -> str:
    data = _post(
        cfg["url"],
        {"Authorization": f"Bearer {key}", "content-type": "application/json"},
        {
            "model": model,
            "max_tokens": max_tokens,
            "temperature": 0.2,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        },
        timeout,
    )
    try:
        return data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as e:
        raise AIError(f"Unexpected response shape: {e}") from e


def _call_google(cfg, model, key, system, user, max_tokens, timeout) -> str:
    url = cfg["url"].format(model=model)
    data = _post(
        url,
        {"x-goog-api-key": key, "content-type": "application/json"},
        {
            "system_instruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": {
                "responseMimeType": "application/json",
                "maxOutputTokens": max_tokens,
                "temperature": 0.2,
            },
        },
        timeout,
    )
    try:
        return "".join(
            p.get("text", "")
            for p in data["candidates"][0]["content"]["parts"]
        )
    except (KeyError, IndexError, TypeError) as e:
        raise AIError(f"Unexpected response shape: {e}") from e


_CALLERS = {
    "anthropic": _call_anthropic,
    "openai": _call_openai,
    "google": _call_google,
}


# --------------------------------------------------------------------------- #
# Public API
# --------------------------------------------------------------------------- #


def synthesize(
    facts: dict[str, Fact | None],
    evidence,
    *,
    model: str = DEFAULT_MODEL,
    api_key: str | None = None,
    max_tokens: int = 4000,
    timeout: float = 120.0,
) -> dict:
    provider = provider_for_model(model)
    cfg = PROVIDERS[provider]
    key = resolve_key(provider, api_key)
    if not key:
        envs = " / ".join(cfg["env"])
        raise MissingKeyError(
            f"No {cfg['label']} API key for model '{model}'. "
            f"Set {envs} or pass one in (BYOK)."
        )

    caller = _CALLERS[cfg["kind"]]
    text = caller(cfg, model, key, SYSTEM_PROMPT, _user_prompt(facts, evidence), max_tokens, timeout)

    sections = _parse_json(text)
    for k in SECTION_KEYS:
        sections.setdefault(k, _NOT_FOUND)
    return sections

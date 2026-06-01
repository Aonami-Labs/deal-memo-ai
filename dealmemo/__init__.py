"""Deal Memo AI — deterministic extraction first, AI for synthesis.

Drop in a pitch deck or data dump. Get a structured investment deal memo out.
"""

__version__ = "0.1.0"

# Default model. The full multi-provider registry (Anthropic / OpenAI / Google
# / Groq) and the list of allowed models live in dealmemo.ai.
DEFAULT_MODEL = "claude-sonnet-4-6"

MEMO_DISCLAIMER = (
    "Drafted from provided materials by Deal Memo AI — verify all figures against source."
)

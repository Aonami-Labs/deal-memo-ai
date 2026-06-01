// Edit this file to change everything on the page. No build step — refresh to see changes.
export const ORG = "Aonami-labs";

export const content = {
  slug: "deal-memo-ai",
  name: "Deal Memo AI",
  status: "live", // "live" | "in-progress" | "featured"
  tags: ["Due diligence", "Deterministic extraction", "BYOK", "Multi-LLM", "Python"],
  repo: "Aonami-labs/deal-memo-ai",

  hero: {
    tagline: "Drop the deck. Draft the memo.",
    subhead:
      "Deal Memo AI turns a pitch deck and a data dump into a structured, cited investment memo. Every figure is pulled deterministically by parsers — the model only narrates.",
  },

  // The ACCESS button. Swap this URL for your deployed instance.
  // Set url to null to render a disabled "Coming soon" button.
  primaryCta: { label: "Launch the tool", url: "https://deal-memo-ai.aonamitech.com" },

  // The GITHUB button. Defaults to https://github.com/{ORG}/{slug} if omitted.
  githubUrl: "https://github.com/Aonami-labs/deal-memo-ai",

  problem:
    "Diligence means assembling the same memo by hand every time — copy a number off a slide, cross-check a spreadsheet, paste it into a template. It takes a day, and the figures still need re-verifying.",

  how: [
    {
      step: "01",
      title: "Drop your files",
      text: "Pitch deck, financials, founder emails — PDF, PPTX, XLSX, CSV or notes. A whole folder or a handful of files.",
    },
    {
      step: "02",
      title: "Facts get extracted",
      text: "Parsers pull every number — revenue, ARR, burn, runway, raise, valuation, retention — and tag each with its source locator. No model touches the figures.",
    },
    {
      step: "03",
      title: "The memo drafts itself",
      text: "Bring your own key. The model writes the prose around the facts, cites locators, flags gaps, and gives a Pass / Explore / Strong-interest read. Export as Markdown.",
    },
  ],

  features: [
    {
      title: "Deterministic extraction first",
      text: "Numbers come from parsers, not a model. Section 3 — Traction & financials — is rendered straight from the extracted facts and never passes through the LLM.",
    },
    {
      title: "Every figure cites its source",
      text: "Page, slide, sheet and cell. Each value links back to the artefact it came from, so the whole memo is auditable, not just plausible.",
    },
    {
      title: "Bring your own key",
      text: "Anthropic, OpenAI, Google or Groq. Your key stays in your browser and is sent per request — never stored, no server-side secrets.",
    },
    {
      title: "Honest about gaps",
      text: "Missing data reads “Not found in provided materials” — never fabricated. Scanned PDFs are flagged as needing OCR, not silently dropped.",
    },
    {
      title: "Fixed 8-section template",
      text: "Snapshot, traction, market, team, terms, strengths & risks, recommendation. Consistent and comparable across every deal you run.",
    },
    {
      title: "CLI or local web UI",
      text: "A Python CLI for the terminal and a drag-and-drop web app. Runs on your machine; nothing leaves it except the model call you authorise.",
    },
  ],

  audience:
    "Built for operators, angels and analysts doing first-pass diligence — the memo you'd otherwise spend a day assembling.",

  trust: [
    "MIT licensed",
    "BYOK — no shipped keys",
    "Runs locally",
    "Drafts, doesn't decide — verify every figure against source",
    "Not investment advice",
  ],

  faqs: [
    {
      q: "Does the model make up the numbers?",
      a: "No. Every figure is extracted deterministically by parsers and tagged with its source locator. The model only writes prose around those facts, and is instructed to write “Not found in provided materials” wherever data is absent.",
    },
    {
      q: "Which file types can I drop in?",
      a: "PDF decks, PPTX, XLSX and CSV financials, and TXT or MD notes and emails — a folder or individual files.",
    },
    {
      q: "Whose API key does it use?",
      a: "Yours. Pick Anthropic, OpenAI, Google or Groq, paste your key in the web UI (or set an env var for the CLI). It's sent per request and never persisted server-side.",
    },
    {
      q: "What happens with scanned PDFs?",
      a: "Pages with no extractable text are flagged as needing OCR rather than silently dropped. This version doesn't run OCR for you.",
    },
    {
      q: "Is this investment advice?",
      a: "No. Deal Memo AI is a drafting aid. Treat low-confidence facts and any “Not found” gaps as prompts to go look — and verify every figure against the source before you act.",
    },
  ],

  // "hero.jpg" placed under /site/public, or null for the on-brand gradient fallback.
  image: null,
};

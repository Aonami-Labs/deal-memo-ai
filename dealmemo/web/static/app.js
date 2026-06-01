"use strict";

const $ = (id) => document.getElementById(id);
let selectedFiles = [];
let lastMemoMd = null;

// ---- file selection ---------------------------------------------------------
const dz = $("dropzone");
const fileInput = $("fileInput");

dz.addEventListener("click", () => fileInput.click());
dz.addEventListener("dragover", (e) => { e.preventDefault(); dz.classList.add("drag"); });
dz.addEventListener("dragleave", () => dz.classList.remove("drag"));
dz.addEventListener("drop", (e) => {
  e.preventDefault();
  dz.classList.remove("drag");
  addFiles(e.dataTransfer.files);
});
fileInput.addEventListener("change", () => addFiles(fileInput.files));

const ALLOWED = [".pdf", ".pptx", ".xlsx", ".csv", ".txt", ".md"];
function addFiles(list) {
  for (const f of list) {
    const ok = ALLOWED.some((ext) => f.name.toLowerCase().endsWith(ext));
    if (ok && !selectedFiles.some((x) => x.name === f.name)) selectedFiles.push(f);
  }
  renderFiles();
}
function removeFile(name) {
  selectedFiles = selectedFiles.filter((f) => f.name !== name);
  renderFiles();
}
function renderFiles() {
  const wrap = $("filelist");
  wrap.innerHTML = "";
  for (const f of selectedFiles) {
    const chip = document.createElement("span");
    chip.className = "chip chip-grey";
    chip.innerHTML = `${escapeHtml(f.name)} <span class="x" data-n="${escapeHtml(f.name)}">✕</span>`;
    wrap.appendChild(chip);
  }
  wrap.querySelectorAll(".x").forEach((x) =>
    x.addEventListener("click", (e) => { e.stopPropagation(); removeFile(x.dataset.n); })
  );
  const has = selectedFiles.length > 0;
  $("buildBtn").disabled = !has;
  $("factsOnlyBtn").disabled = !has;
}

// ---- build ------------------------------------------------------------------
$("buildBtn").addEventListener("click", () => run(true));
$("factsOnlyBtn").addEventListener("click", () => run(false));

async function run(withMemo) {
  if (!selectedFiles.length) return;
  setBanner("");
  if (withMemo) {
    $("memoBody").innerHTML =
      `<div class="loading"><span class="live-dot live-dot-pulse"></span> Synthesising memo…</div>`;
  }
  $("factsBody").innerHTML =
    `<div class="loading"><span class="live-dot live-dot-pulse"></span> Extracting facts…</div>`;

  const fd = new FormData();
  selectedFiles.forEach((f) => fd.append("files", f));
  fd.append("model", $("model").value);
  fd.append("api_key", $("apiKey").value.trim());
  fd.append("synthesize_memo", withMemo ? "true" : "false");

  try {
    const res = await fetch("/api/build", { method: "POST", body: fd });
    const data = await res.json();
    if (!res.ok) { handleError(data.error || "Request failed."); return; }
    renderResult(data, withMemo);
  } catch (err) {
    handleError(String(err));
  }
}

function handleError(msg) {
  $("factsBody").innerHTML = `<div class="errbox">${escapeHtml(msg)}</div>`;
  $("memoBody").innerHTML = `<div class="empty"><p>No memo — resolve the issue above.</p></div>`;
}

function renderResult(data, withMemo) {
  renderKpis(data.kpis);
  renderFacts(data.facts, data.coverage);

  if (data.memo_error) setBanner(data.memo_error, "warn");
  if (data.memo_md) {
    lastMemoMd = data.memo_md;
    $("memoBody").innerHTML = `<div class="memo">${renderMarkdown(data.memo_md)}</div>`;
    $("exportActions").style.display = "flex";
  } else if (withMemo && !data.memo_error) {
    $("memoBody").innerHTML = `<div class="empty"><p>No memo returned.</p></div>`;
  } else if (!withMemo) {
    $("memoBody").innerHTML =
      `<div class="empty"><p>Facts extracted. Add your key and hit <b>Build memo</b> to draft the narrative.</p></div>`;
  }
}

function renderKpis(kpis) {
  const el = $("kpis");
  if (!kpis || !kpis.length) { el.style.display = "none"; return; }
  el.style.display = "grid";
  el.innerHTML = kpis
    .map((k) => `
      <div class="kpi">
        <div class="label">${escapeHtml(k.label)}</div>
        <div class="num ${k.found ? "" : "missing"}">${escapeHtml(k.value)}</div>
        <div class="loc">${k.locator ? escapeHtml(k.locator) : "Not found in materials"}</div>
      </div>`)
    .join("");
}

function renderFacts(facts, coverage) {
  $("coverage").textContent = coverage ? `${coverage.found}/${coverage.total} fields` : "";
  const rows = facts
    .map((f) => {
      if (!f.found) {
        return `<tr><td class="field-name">${escapeHtml(f.label)}</td>
          <td class="val nf">Not found</td><td></td><td class="loc">—</td></tr>`;
      }
      return `<tr>
        <td class="field-name">${escapeHtml(f.label)}</td>
        <td class="val">${escapeHtml(f.value)}</td>
        <td><span class="conf conf-${f.confidence}">${escapeHtml(f.confidence)}</span></td>
        <td class="loc">${escapeHtml(f.locator)}</td></tr>`;
    })
    .join("");
  $("factsBody").innerHTML =
    `<table class="tbl"><thead><tr><th>Field</th><th>Value</th><th>Conf.</th><th>Source</th></tr></thead><tbody>${rows}</tbody></table>`;
}

function setBanner(msg, kind) {
  const b = $("banner");
  if (!msg) { b.innerHTML = ""; return; }
  b.innerHTML = `<div class="banner banner-${kind === "error" ? "error" : "warn"}">${escapeHtml(msg)}</div>`;
}

// ---- export -----------------------------------------------------------------
$("copyMd").addEventListener("click", async () => {
  if (!lastMemoMd) return;
  await navigator.clipboard.writeText(lastMemoMd);
  $("copyMd").textContent = "Copied ✓";
  setTimeout(() => ($("copyMd").textContent = "Copy MD"), 1500);
});
$("downloadMd").addEventListener("click", () => {
  if (!lastMemoMd) return;
  const blob = new Blob([lastMemoMd], { type: "text/markdown" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "deal-memo.md";
  a.click();
});

// ---- providers / models (BYOK, multi-LLM) -----------------------------------
let MODEL_PROVIDER = {};       // model -> provider key
let PROVIDER_META = {};        // provider -> { label, hint }
let SERVER_KEYS = {};          // provider -> bool
const KEY_HINTS = {
  anthropic: "sk-ant-…", openai: "sk-…", google: "AIza…", groq: "gsk_…",
};

function onModelChange() {
  const model = $("model").value;
  const prov = MODEL_PROVIDER[model];
  const meta = PROVIDER_META[prov] || {};
  $("keyLabel").textContent = `${meta.label || "API"} key`;
  $("apiKey").placeholder = KEY_HINTS[prov] || "API key";
  $("serverKeyChip").style.display = SERVER_KEYS[prov] ? "inline-flex" : "none";
}
$("model").addEventListener("change", onModelChange);

fetch("/api/health").then((r) => r.json()).then((h) => {
  SERVER_KEYS = h.server_keys || {};
  const sel = $("model");
  sel.innerHTML = "";
  (h.providers || []).forEach((group) => {
    PROVIDER_META[group.provider] = { label: group.label };
    const og = document.createElement("optgroup");
    og.label = group.label;
    group.models.forEach((m) => {
      MODEL_PROVIDER[m] = group.provider;
      const opt = document.createElement("option");
      opt.value = m;
      opt.textContent = m;
      if (m === h.default_model) opt.selected = true;
      og.appendChild(opt);
    });
    sel.appendChild(og);
  });
  onModelChange();
}).catch(() => {});

// ---- tiny markdown renderer (memo-shaped subset) ----------------------------
function escapeHtml(s) {
  return String(s).replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}
function inline(s) {
  s = escapeHtml(s);
  s = s.replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
  s = s.replace(/(^|[^*])\*([^*]+?)\*/g, "$1<em>$2</em>");
  s = s.replace(/`([^`]+?)`/g, "<code>$1</code>");
  s = s.replace(/\[([^\]]+?)\]\(([^)]+?)\)/g, '<a href="$2">$1</a>');
  return s;
}
function renderMarkdown(md) {
  const lines = md.split("\n");
  const out = [];
  let i = 0;
  while (i < lines.length) {
    const line = lines[i];

    if (/^\s*$/.test(line)) { i++; continue; }
    if (/^---+\s*$/.test(line)) { out.push("<hr/>"); i++; continue; }

    let m;
    if ((m = line.match(/^(#{1,3})\s+(.*)$/))) {
      const lvl = m[1].length;
      out.push(`<h${lvl}>${inline(m[2])}</h${lvl}>`);
      i++; continue;
    }

    // table
    if (line.includes("|") && i + 1 < lines.length && /^\s*\|?[-:\s|]+\|?\s*$/.test(lines[i + 1])) {
      const header = splitRow(line);
      i += 2;
      const body = [];
      while (i < lines.length && lines[i].includes("|")) { body.push(splitRow(lines[i])); i++; }
      out.push(renderTable(header, body));
      continue;
    }

    // list
    if (/^\s*[-*]\s+/.test(line)) {
      const items = [];
      while (i < lines.length && /^\s*[-*]\s+/.test(lines[i])) {
        items.push(`<li>${inline(lines[i].replace(/^\s*[-*]\s+/, ""))}</li>`);
        i++;
      }
      out.push(`<ul>${items.join("")}</ul>`);
      continue;
    }

    out.push(`<p>${inline(line)}</p>`);
    i++;
  }
  return out.join("\n");
}
function splitRow(line) {
  return line.replace(/^\s*\|/, "").replace(/\|\s*$/, "").split("|").map((c) => c.trim());
}
function renderTable(header, body) {
  const th = header.map((h) => `<th>${inline(h)}</th>`).join("");
  const tr = body
    .map((r) => `<tr>${r.map((c) => `<td>${inline(c)}</td>`).join("")}</tr>`)
    .join("");
  return `<table><thead><tr>${th}</tr></thead><tbody>${tr}</tbody></table>`;
}

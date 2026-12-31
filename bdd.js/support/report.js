// Builds a self-contained, Extent-style HTML report from Cucumber's JSON results.
import { writeFileSync } from "node:fs";

const ORDER = ["PASS", "FAIL", "BLOCKED", "SKIP"];
const COLOUR = { PASS: "#2eab63", FAIL: "#e5484d", BLOCKED: "#f5a524", SKIP: "#8b93a1" };
const esc = (v) => String(v).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const decode = (e) => (e.mime_type === "text/plain" && /^[A-Za-z0-9+/]+=*$/.test(e.data) ? Buffer.from(e.data, "base64").toString("utf8") : e.data);

function stepStatus(result) {
  if (result.status === "passed") return "PASS";
  if (result.status === "skipped") return "SKIP";
  if (result.status === "failed") return /(^|Error: )BLOCKED:|TimeoutError/.test(result.error_message ?? "") ? "BLOCKED" : "FAIL";
  return "BLOCKED"; // undefined, ambiguous, pending
}
const rollup = (list) => ["FAIL", "BLOCKED", "PASS"].find((s) => list.includes(s)) ?? "SKIP";

export function readResults(json) {
  return json.map((feature) => ({
    name: feature.name,
    scenarios: (feature.elements ?? []).filter((s) => s.type === "scenario").map((s) => {
      const all = s.steps ?? [];
      const steps = all.filter((st) => !st.hidden).map((st) => ({ keyword: st.keyword.trim(), name: st.name, status: stepStatus(st.result), seconds: (st.result.duration ?? 0) / 1e9, error: st.result.error_message ?? "" }));
      const hooks = all.filter((st) => st.hidden).map((st) => stepStatus(st.result));
      const extras = all.flatMap((st) => st.embeddings ?? []);
      const statuses = steps.map((st) => st.status);
      return {
        name: s.name, line: s.line, uri: feature.uri, tags: (s.tags ?? []).map((t) => t.name), steps,
        status: statuses.every((x) => x === "SKIP") && !hooks.includes("FAIL") ? "SKIP" : rollup([...statuses, ...hooks.filter((x) => x !== "SKIP" && x !== "PASS")]),
        seconds: all.reduce((n, st) => n + (st.result.duration ?? 0), 0) / 1e9,
        notes: extras.filter((e) => e.mime_type === "text/plain").map(decode),
        shot: extras.find((e) => e.mime_type === "image/jpeg")?.data ?? "",
      };
    }),
  }));
}

const pill = (s) => `<span class="pill" style="background:${COLOUR[s]}">${s}</span>`;
function donut(title, statuses) {
  let start = 0;
  const parts = [], legend = [];
  for (const name of ORDER) {
    const n = statuses.filter((s) => s === name).length;
    const end = start + (statuses.length ? (n / statuses.length) * 100 : 0);
    parts.push(`${COLOUR[name]} ${start.toFixed(2)}% ${end.toFixed(2)}%`);
    legend.push(`<div><span class="dot" style="background:${COLOUR[name]}"></span>${name}: <b>${n}</b></div>`);
    start = end;
  }
  return `<div class="card"><h2>${title}</h2><div class="row"><div class="donut" style="background:conic-gradient(${parts})"><span>${statuses.length}</span></div><div>${legend.join("")}</div></div></div>`;
}

const CSS = `:root{--bg:#f2f4f8;--card:#fff;--ink:#1d2430;--mut:#6b7385;--line:#e3e7ee}
.dark{--bg:#12151b;--card:#1b2029;--ink:#e8ebf1;--mut:#99a1b3;--line:#2b323e}
*{box-sizing:border-box}[hidden]{display:none!important}body{margin:0;background:var(--bg);color:var(--ink);font:14px/1.5 system-ui,sans-serif}
header{background:#1f2735;color:#fff;padding:12px 20px;display:flex;gap:10px;align-items:center;flex-wrap:wrap}h1{font-size:17px;margin:0 auto 0 0}
button{font:inherit;cursor:pointer;border:1px solid var(--line);background:var(--card);color:var(--ink);border-radius:6px;padding:5px 12px}button.on{background:#4c6ef5;color:#fff}
main{padding:18px;max-width:1300px;margin:auto}.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:14px}
.card,details{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px;min-width:0}.wide{margin-top:14px}details{margin:8px 0}summary{cursor:pointer}
h2{font-size:14px;margin:0 0 12px}.row{display:flex;gap:18px;align-items:center}.donut{width:120px;height:120px;border-radius:50%;display:grid;place-items:center;flex:none}
.donut span{width:82px;height:82px;border-radius:50%;background:var(--card);display:grid;place-items:center;font-size:22px;font-weight:700}
.dot{display:inline-block;width:10px;height:10px;margin-right:6px}table{width:100%;border-collapse:collapse}td{padding:6px 8px;border-bottom:1px solid var(--line);vertical-align:top;overflow-wrap:anywhere}
.bar{display:grid;grid-template-columns:minmax(0,2fr) minmax(0,3fr) 55px;gap:10px;align-items:center}.bar i{display:block;height:10px;border-radius:5px;min-width:3px}
.pill{border-radius:4px;padding:1px 8px;color:#fff;font-size:11px;font-weight:700}.kw{font-weight:700;color:#4c6ef5;margin-right:6px}.mut{color:var(--mut);font-size:12px}
pre{white-space:pre-wrap;overflow-wrap:anywhere;background:var(--bg);padding:8px;border-radius:6px;font-size:12px}img{max-width:100%;margin-top:8px;border:1px solid var(--line)}`;

const JS = `const all=s=>document.querySelectorAll(s);
all('[data-view]').forEach(b=>b.onclick=()=>{all('[data-view]').forEach(x=>x.classList.toggle('on',x===b));all('.view').forEach(v=>v.hidden=v.id!==b.dataset.view)});
all('[data-filter]').forEach(b=>b.onclick=()=>{all('[data-filter]').forEach(x=>x.classList.toggle('on',x===b));
all('details').forEach(d=>d.hidden=b.dataset.filter!=='ALL'&&d.dataset.status!==b.dataset.filter);all('.feature').forEach(f=>f.hidden=!f.querySelector('details:not([hidden])'))});
document.getElementById('theme').onclick=()=>document.body.classList.toggle('dark');`;

export function writeReport(file, features, info, summary) {
  const scenarios = features.flatMap((f) => f.scenarios);
  const ran = scenarios.filter((s) => s.status !== "SKIP");
  const longest = Math.max(...scenarios.map((s) => s.seconds), 0.001);
  const tags = [...new Set(scenarios.flatMap((s) => s.tags))].sort();
  const tagRows = tags.map((t) => `<tr><td>${esc(t)}</td>${ORDER.map((st) => `<td>${scenarios.filter((s) => s.tags.includes(t) && s.status === st).length} ${st.toLowerCase()}</td>`).join("")}</tr>`).join("");
  const timeline = scenarios.map((s) => `<div class="bar"><span>${esc(s.name)}</span><span><i style="width:${(s.seconds / longest) * 100}%;background:${COLOUR[s.status]}"></i></span><span class="mut">${s.seconds.toFixed(1)} s</span></div>`).join("");
  const tests = features.map((f) => `<section class="feature"><h2 class="wide">${pill(rollup(f.scenarios.map((s) => s.status)))} Feature: ${esc(f.name)}</h2>${f.scenarios.map((s) => `
<details data-status="${s.status}"${s.status === "FAIL" ? " open" : ""}><summary>${pill(s.status)} ${esc(s.name)} <span class="mut">${esc(s.tags.join(" "))}</span></summary><table>${s.steps.map((st) => `
<tr><td style="width:80px">${pill(st.status)}</td><td><span class="kw">${esc(st.keyword)}</span>${esc(st.name)}${st.error ? `<pre>${esc(st.error)}</pre>` : ""}</td><td class="mut" style="width:60px">${st.seconds.toFixed(1)} s</td></tr>`).join("")}</table>
${s.notes.map((n) => `<pre>${esc(n)}</pre>`).join("")}${s.shot ? `<img loading="lazy" alt="Screen at end of scenario" src="data:image/jpeg;base64,${esc(s.shot)}">` : ""}</details>`).join("")}</section>`).join("");

  writeFileSync(file, `<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Marigold Market test report</title><style>${CSS}</style></head><body>
<header><h1>Marigold Market · BDD Test Report</h1><button data-view="dash" class="on">Dashboard</button><button data-view="tests">Tests</button><button id="theme">Light / dark</button></header><main>
<div id="dash" class="view"><div class="cards">${donut("Features", features.map((f) => rollup(f.scenarios.map((s) => s.status))))}${donut("Scenarios", scenarios.map((s) => s.status))}${donut("Steps", scenarios.flatMap((s) => s.steps.map((st) => st.status)))}
<div class="card"><h2>Pass rate of scenarios run</h2><div style="font-size:44px;font-weight:800">${ran.length ? Math.round((ran.filter((s) => s.status === "PASS").length / ran.length) * 100) + "%" : "n/a"}</div></div>
<div class="card"><h2>System information</h2><table>${Object.entries(info).map(([k, v]) => `<tr><td class="mut">${esc(k)}</td><td>${esc(v)}</td></tr>`).join("")}</table></div>
</div>
<div class="card wide"><h2>Tags</h2><table>${tagRows}</table></div>
${summary ? `<div class="card wide"><h2>Reporter agent summary</h2><p style="white-space:pre-wrap">${esc(summary)}</p></div>` : ""}
<div class="card wide"><h2>Scenario timeline</h2>${timeline}</div></div>
<div id="tests" class="view" hidden><p>${["ALL", ...ORDER].map((s) => `<button data-filter="${s}"${s === "ALL" ? ' class="on"' : ""}>${s}</button>`).join(" ")}</p>${tests}</div></main><script>${JS}</script></body></html>`);
}

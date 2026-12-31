// Starts the store once, then gives every scenario a fresh browser session.
import { After, AfterAll, Before, BeforeAll, setDefaultTimeout, setWorldConstructor, World } from "@cucumber/cucumber";
import Anthropic from "@anthropic-ai/sdk";
import { spawn } from "node:child_process";
import { existsSync, mkdtempSync, openSync, rmSync } from "node:fs";
import net from "node:net";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../..");
const agentMode = process.env.BDD_MODE === "agent";
const plan = process.env.BDD_PLAN ? JSON.parse(process.env.BDD_PLAN) : null;
let server, browser, url, folder, count = 0;

setDefaultTimeout(180000);
setWorldConstructor(class extends World {});

function python() {
  const venv = [".venv/Scripts/python.exe", ".venv/bin/python"].map((p) => path.join(ROOT, p)).find(existsSync);
  return process.env.PYTHON || venv || (process.platform === "win32" ? "python" : "python3");
}
const freePort = () => new Promise((resolve) => {
  const s = net.createServer().listen(0, "127.0.0.1", () => { const { port } = s.address(); s.close(() => resolve(port)); });
});

BeforeAll(async () => {
  folder = mkdtempSync(path.join(os.tmpdir(), "bdd-"));
  const port = await freePort();
  const env = { ...process.env, PORT: String(port), SHOP_DB: path.join(folder, "bdd.db") }; // your real data is safe
  if (!agentMode) env.ANTHROPIC_API_KEY = ""; // a free run never spends API credit
  const log = openSync(path.join(folder, "server.log"), "w");
  server = spawn(python(), ["app.py"], { cwd: ROOT, env, stdio: ["ignore", log, log] });
  server.on("error", () => {});
  url = `http://127.0.0.1:${port}`;
  for (let i = 0; ; i++) {
    try { await fetch(url); break; } catch {
      if (i > 100) throw new Error("The store did not start. Activate .venv and check that 'python app.py' works.");
      await new Promise((r) => setTimeout(r, 100));
    }
  }
  browser = await chromium.launch({ headless: !process.env.BDD_HEADED });
});

Before(async function ({ pickle, gherkinDocument }) {
  const line = pickle.location?.line;
  if (plan && !plan.includes(`${gherkinDocument.uri}:${line}`)) return "skipped";
  if (!agentMode && pickle.tags.some((t) => t.name === "@needs_key")) return "skipped";
  if (agentMode && pickle.tags.some((t) => t.name === "@scripted_only")) return "skipped";
  this.title = pickle.name;
  this.client = agentMode ? new Anthropic() : null;
  this.url = url;
  this.email = `bdd${++count}@test.com`;
  this.session = await browser.newContext({ viewport: { width: 1200, height: 800 } });
  await this.session.addInitScript(() => {
    window.__pending = 0;
    const real = window.fetch;
    window.fetch = (...a) => { window.__pending++; return real(...a).finally(() => setTimeout(() => window.__pending--, 30)); };
  });
  this.page = await this.session.newPage();
  this.page.setDefaultTimeout(8000);
});

After(async function () {
  if (!this.page) return;
  try {
    await this.attach(await this.page.screenshot({ type: "jpeg", quality: 55 }), "image/jpeg");
  } catch { /* a missing screenshot must not fail the scenario */ }
  await this.session.close();
});

AfterAll(async () => {
  await browser?.close();
  if (server && server.exitCode === null) {
    const closed = new Promise((r) => server.once("exit", r));
    server.kill();
    await closed;
  }
  try { rmSync(folder, { recursive: true, force: true }); } catch { /* Windows may still hold the log */ }
});

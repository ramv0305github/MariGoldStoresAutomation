"""Run from the project folder:
    python -m qa.run_tests                  # AI agents if ANTHROPIC_API_KEY is set, else scripted
    python -m qa.run_tests --mode scripted  # plain Playwright, free
    python -m qa.run_tests --mode agent --goal "smoke test payments"
    add --headed to watch the browser
"""
import argparse
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv
from playwright.sync_api import sync_playwright

from qa import agents
from qa.cases import CASES, settle
from qa.report import write_report

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "qa" / "results"
TRACK = """window.__pending = 0; const real = window.fetch;
window.fetch = (...a) => { window.__pending++; return real(...a).finally(() => setTimeout(() => window.__pending--, 30)); };"""


def start_server(mode, folder):
    """A separate copy of the store on a throwaway database, so your real data is safe."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    env = dict(os.environ, SHOP_DB=os.path.join(folder, "qa.db"), PORT=str(port))
    if mode == "scripted":
        env["ANTHROPIC_API_KEY"] = ""  # a free run must never spend API credit
    log = open(os.path.join(folder, "server.log"), "w")
    proc = subprocess.Popen([sys.executable, "app.py"], cwd=ROOT, env=env, stdout=log, stderr=log)
    url = f"http://127.0.0.1:{port}"
    for _ in range(100):
        try:
            urllib.request.urlopen(url, timeout=1)
            return proc, url, env["SHOP_DB"]
        except OSError:
            time.sleep(0.1)
    proc.kill()
    raise SystemExit("The store did not start. Run 'python app.py' to see why.")


def run_case(browser, case, mode, client, url, db):
    email = f"{case['id'].lower()}@test.com"
    env = {"email": email, "db": db}
    result = {k: case[k] for k in ("id", "module", "priority", "title", "pre", "steps", "expected")}
    result.update(mode="AI agents" if mode == "agent" else "Scripted Playwright", notes="", shot="",
                  when=datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    if case["needs_key"] and mode == "scripted":
        result.update(status="BLOCKED", actual="Not run: needs a Claude API key", notes="Run with --mode agent")
        return result
    context = browser.new_context(viewport={"width": 1280, "height": 900})
    context.add_init_script(TRACK)
    page = context.new_page()
    page.set_default_timeout(8000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    try:
        page.goto(url)
        settle(page)
        if case["setup"]:
            case["setup"](page, env)
        if mode == "scripted":
            actual, passed = case["script"](page, env)
            status, notes = "PASS" if passed else "FAIL", ""
        else:
            actual = agents.execute(client, page, case, email, settle)
            if actual is None:
                actual, status, notes = "The executor agent did not finish", "BLOCKED", ""
            else:
                status, notes = agents.judge(client, case, actual, page.inner_text("body"))
        if errors:
            status, notes = "FAIL", f"{notes} JavaScript error: {errors[0]}".strip()
        result.update(actual=actual, status=status, notes=notes)
    except Exception as error:
        first = (str(error).splitlines() or [type(error).__name__])[0]
        result.update(actual=f"Test could not finish: {first}", status="BLOCKED")
    try:
        page.screenshot(path=OUT / f"{case['id']}.png")
        result["shot"] = f"{case['id']}.png"
    except Exception:
        pass
    context.close()
    return result


def main():
    load_dotenv(ROOT / ".env")
    key = os.environ.get("ANTHROPIC_API_KEY", "")
    has_key = bool(key) and not key.startswith("paste-")
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["agent", "scripted"], default="agent" if has_key else "scripted")
    parser.add_argument("--goal", default="Full regression: run every test case")
    parser.add_argument("--headed", action="store_true")
    args = parser.parse_args()
    client = None
    if args.mode == "agent":
        if not has_key:
            raise SystemExit("Agent mode needs ANTHROPIC_API_KEY in .env")
        import anthropic
        client = anthropic.Anthropic()

    OUT.mkdir(parents=True, exist_ok=True)
    for old in OUT.glob("TC*.png"):
        old.unlink()
    cases = agents.plan(client, CASES, args.goal) if client else CASES
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        server, url, db = start_server(args.mode, folder)
        try:
            with sync_playwright() as pw:
                browser = pw.chromium.launch(headless=not args.headed)
                results = []
                for case in cases:
                    results.append(run_case(browser, case, args.mode, client, url, db))
                    print(f"{case['id']} {results[-1]['status']:8} {case['title']}")
                browser.close()
        finally:
            server.terminate()
            server.wait()

    mode = "AI agents (planner, executor, judge, reporter)" if client else "scripted Playwright (no AI agents used)"
    summary = f"Mode: {mode}. {len(results)} of {len(CASES)} cases selected."
    if client:
        try:
            summary += "\n" + agents.summarise(client, results)
        except Exception as error:
            summary += f"\nReporter agent failed: {error}"
    else:
        summary += "\nFailed: " + (", ".join(f"{r['id']} {r['title']}" for r in results if r["status"] == "FAIL") or "none")
    write_report(OUT / "test_cases.xlsx", results, summary)
    print(f"\nReport: {OUT / 'test_cases.xlsx'}")
    sys.exit(1 if any(r["status"] == "FAIL" for r in results) else 0)


if __name__ == "__main__":
    main()

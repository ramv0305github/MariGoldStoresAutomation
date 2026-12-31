# Marigold Market: online store with an AI shopping agent

## Run it
Needs Python 3.10 or newer.

    python -m venv .venv
    source .venv/bin/activate        # Windows: .venv\Scripts\activate
    pip install -r requirements.txt
    cp .env.example .env             # Windows: copy .env.example .env
    # edit .env: add your API key from https://console.anthropic.com
    python app.py                    # open http://127.0.0.1:5000

The API is paid per use and is billed separately from the Claude app.
The store works without a key; only the agent is off.

Make yourself admin (register on the site first):

    flask --app app make-admin you@example.com

Run the tests (no API key needed):

    pytest

## Features
Accounts, product search, cart, coupon SAVE10, stock control, checkout by cash on delivery or a dummy UPI/card gateway,
order history, admin (products, stock, order status), AI shopping agent.

## How it fits together
    Browser (static/) -> Flask (app.py) -> shop rules (store.py) -> SQLite
                              |                    ^
                              v                    |
                         agent.py  <--- tool calls --- Claude API

## Why it is "agentic" (useful for your viva)
The shopper states a goal. Claude picks a tool (search, change cart, view cart, coupon),
our code runs it, the result goes back to Claude, and this repeats until the goal is met
(at most 8 rounds). The agent cannot place orders: that needs the shopper's click.

## Safety measures
Hashed passwords, parameterised SQL, JSON-only POSTs with SameSite cookies, admin checks,
stock updated in one transaction, per-user limit on agent requests, API key kept on the server.

## Limits
Online payment is simulated: the browser reports success or failure, so it proves nothing.
A real gateway (for example Razorpay or Stripe in test mode) must be verified on the server.
No email, password reset or login attempt limit. The built-in server is for
development; before putting it on the internet, use a production server (e.g. gunicorn),
HTTPS and `SESSION_COOKIE_SECURE`.

## Test automation (Playwright with multiple AI agents)
    pip install -r requirements.txt
    python -m playwright install chromium
    python -m qa.run_tests                    # AI agents if a key is in .env, else scripted
    python -m qa.run_tests --mode scripted    # free, repeatable
    python -m qa.run_tests --headed           # watch the browser

Results: `qa/results/test_cases.xlsx` (close it in Excel before running again) and screenshots.
The exit code is 1 if any test fails.

| Agent | Job |
|---|---|
| Planner | picks and orders test cases for your `--goal` |
| Executor | drives the browser with tools, following the plain-English steps |
| Judge | separately compares what happened with the expected result |
| Reporter | writes the run summary |

Scripted mode uses no agents. AI verdicts can vary between runs and can be wrong, so check
failures against the screenshots.

## BDD framework (cucumber-js + Playwright + AI agents)
Needs Node.js 20 or newer, and the Python setup above (the tests start the store themselves).

    cd bdd-js
    npm install
    npx playwright install chromium
    npm test                                  # AI agents if a key is in ../.env, else scripted
    npm test -- --mode scripted               # free and repeatable
    npm test -- --tags "@payment" --headed
    npm test -- --mode agent --goal "check payments before the demo"

Report: open `bdd-js/reports/extent_report.html`. It is an Extent-style report made by
`support/report.js`, not the Java/.NET ExtentReports library.

In agent mode the Executor performs each When step and checks each Then step, the Judge decides
pass or fail, the Planner chooses scenarios for `--goal`, and the Reporter writes the summary.
Given steps are always scripted. AI verdicts can be wrong, so check failures against screenshots.

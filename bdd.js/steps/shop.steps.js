// Given steps are always plain Playwright (a known starting state).
// In agent mode, When steps are done by the Executor and Then steps are decided by the Judge.
// Otherwise the functions below run.
import { BeforeStep, Given, Then, When } from "@cucumber/cucumber";
import assert from "node:assert/strict";
import * as agents from "../support/agents.js";
import { addToCart, checkout, click, PASSWORD, register, settle, text } from "../support/shop.js";

BeforeStep(function ({ pickleStep }) { this.stepText = pickleStep.text; });

async function runExecutor(world, instruction) {
  const context = `Scenario: ${world.title}. Account email: ${world.email}, password: ${PASSWORD}.`;
  const report = await agents.execute(world.client, world.page, instruction, context, settle);
  if (report === null) throw new Error("BLOCKED: the Executor agent did not finish");
  await world.attach(`Executor: ${report}`, "text/plain");
  return report;
}

// Cucumber checks a step function's argument count, so the wrapper must report the same one.
const sameArity = (fn, wrapper) => Object.defineProperty(wrapper, "length", { value: fn.length });

const action = (pattern, script) => When(pattern, sameArity(script, async function (...args) {
  if (this.client) await runExecutor(this, `Do only this: ${this.stepText}`);
  else await script.apply(this, args);
}));

const check = (pattern, script) => Then(pattern, sameArity(script, async function (...args) {
  if (!this.client) return script.apply(this, args);
  const report = await runExecutor(this, `Check without changing anything: ${this.stepText}`);
  const { status, reason } = await agents.judge(this.client, this.stepText, report, await this.page.innerText("body"));
  await this.attach(`Judge: ${status}. ${reason}`, "text/plain");
  if (status === "BLOCKED") throw new Error(`BLOCKED: ${reason}`);
  assert.equal(status, "PASS", reason);
}));

// ---------- Given ----------
Given("the shopper is on the home page", async function () {
  await this.page.goto(this.url);
  await settle(this.page);
});
Given("the shopper is logged in", async function () {
  await register(this.page, this.email);
  assert.equal(await this.page.innerText("#who"), this.email, "could not log in");
});
Given("the cart contains {string}", async function (product) {
  await addToCart(this.page, product);
  assert.ok((await text(this.page, "#cart")).includes(product), "could not fill the cart");
});

// ---------- When ----------
action("the shopper searches for {string}", async function (term) { await this.page.fill("#q", term); await settle(this.page); });
action("the shopper opens the {string} category", async function (name) { await click(this.page, `#cats button:has-text('${name}')`); });
action("the shopper sorts by price from low to high", async function () { await this.page.selectOption("#sort", "low"); await settle(this.page); });
action("the shopper registers a new account", async function () { await register(this.page, this.email); });
action("the shopper adds {string} to the cart", async function (product) { await addToCart(this.page, product); });
action("the shopper removes one item from the cart", async function () { await click(this.page, "#cart button:has-text('−')"); });
action("the shopper checks out with cash on delivery", async function () { await checkout(this.page); });
action("the shopper pays by UPI and the payment fails", async function () { await checkout(this.page, "upi", "failure"); });
action("the shopper pays by card and the payment succeeds", async function () { await checkout(this.page, "card", "success"); });
action("the shopper applies the coupon {string}", async function (code) {
  const result = await this.page.evaluate(async (coupon) => {
    const response = await fetch("/api/coupon", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ code: coupon }),
    });
    return { ok: response.ok, body: await response.json() };
  }, code);
  if (!result.ok) throw new Error(result.body.error || `Could not apply coupon ${code}`);
  await this.page.reload();
  await settle(this.page);
});
action("the shopper asks the agent {string}", async function (message) {
  await this.page.fill("#msg", message);
  await this.page.click("#send");
  await this.page.waitForFunction("!document.querySelector('#send').disabled", null, { timeout: 120000 });
  await settle(this.page);
});

// ---------- Then ----------
check("only the product {string} is shown", async function (product) {
  assert.deepEqual(await this.page.locator(".card strong").allInnerTexts(), [product]);
});
check("{int} products are shown", async function (n) { assert.equal(await this.page.locator(".card").count(), n); });
check("the prices are in rising order", async function () {
  const prices = (await this.page.locator(".price").allInnerTexts()).map((t) => Number(t.replace(/\D/g, "")));
  assert.ok(prices.length);
  assert.deepEqual(prices, [...prices].sort((a, b) => a - b));
});
check("the header shows the shopper's email", async function () { assert.equal(await this.page.innerText("#who"), this.email); });
check("the login dialog is shown", async function () { assert.ok(await this.page.locator("#auth").isVisible()); });
check("the admin orders API answers with status {int}", async function (status) {
  assert.equal(await this.page.evaluate(() => fetch("/api/admin/orders").then((r) => r.status)), status);
});
check("the cart count is {int}", async function (n) { assert.equal(await this.page.innerText("#count"), String(n)); });
check("the cart total is {string}", async function (total) {
  const cart = await text(this.page, "#cart");
  assert.ok(cart.includes(`Total | ${total}`), `cart: ${cart}`);
});
check("the message contains {string}", async function (part) {
  const got = await this.page.innerText("#notice");
  assert.ok(got.includes(part), `message: ${got}`);
});
check("the payment error contains {string}", async function (part) {
  const got = await this.page.innerText("#payErr");
  assert.ok(got.includes(part), `error: ${got}`);
});
check("the cart contains the product {string}", async function (product) {
  const cart = await text(this.page, "#cart");
  assert.ok(cart.includes(product), `cart: ${cart}`);
});

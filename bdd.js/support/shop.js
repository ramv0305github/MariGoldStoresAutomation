// Plain Playwright helpers for the store.
export const PASSWORD = "password123";

export async function settle(page) { // wait until no request is in flight
  await page.waitForTimeout(100);
  await page.waitForFunction("window.__pending === 0");
  await page.waitForTimeout(100);
}
export async function click(page, selector) {
  await page.locator(selector).first().click();
  await settle(page);
}
export async function text(page, selector) {
  return (await page.locator(selector).first().innerText()).split("\n").map((s) => s.trim()).filter(Boolean).join(" | ");
}
export async function addToCart(page, product) {
  await page.locator(".card", { hasText: product }).getByRole("button", { name: "Add to cart" }).click();
  await settle(page);
}
export async function register(page, email) {
  await click(page, "#authBtn");
  await page.fill("#authForm [name=email]", email);
  await page.fill("#authForm [name=password]", PASSWORD);
  await click(page, "#authForm button[value=register]");
}
export async function checkout(page, method = "cod", outcome) {
  await click(page, "#cart button:has-text('Checkout')");
  await page.fill("#orderForm [name=name]", "Test User");
  await page.fill("#orderForm [name=phone]", "9999999999");
  await page.fill("#orderForm [name=address]", "1 College Road");
  await page.selectOption("#orderForm [name=method]", method);
  await click(page, "#orderForm button.p");
  if (outcome) await click(page, outcome === "success" ? "#payOk" : "#payFail");
}

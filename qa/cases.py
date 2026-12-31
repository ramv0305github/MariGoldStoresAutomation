"""Test cases. Each has plain-English steps (read by the AI agents) and a Playwright
script (used when there is no API key). A script returns (actual_result, passed)."""
import sqlite3

PASSWORD = "password123"


# ---------- small helpers ----------
def settle(page):
    """Wait until the page has no request in flight."""
    page.wait_for_timeout(100)
    page.wait_for_function("window.__pending === 0")
    page.wait_for_timeout(100)


def click(page, selector):
    page.locator(selector).first.click()
    settle(page)


def txt(page, selector):
    return " | ".join(s.strip() for s in page.locator(selector).first.inner_text().split("\n") if s.strip())


def names(page):
    return page.locator(".card strong").all_inner_texts()


def add(page, product):
    page.locator(".card", has_text=product).get_by_role("button", name="Add to cart").click()
    settle(page)


def register(page, email, password=PASSWORD):
    click(page, "#authBtn")
    page.fill("#authForm [name=email]", email)
    page.fill("#authForm [name=password]", password)
    click(page, "#authForm button[value=register]")


def checkout(page, method="cod", outcome=None):
    click(page, "#cart button:has-text('Checkout')")
    page.fill("#orderForm [name=name]", "Test User")
    page.fill("#orderForm [name=phone]", "9999999999")
    page.fill("#orderForm [name=address]", "1 College Road")
    page.select_option("#orderForm [name=method]", method)
    click(page, "#orderForm button.p")
    if outcome:
        click(page, "#payOk" if outcome == "success" else "#payFail")


def stock(env, product):
    with sqlite3.connect(env["db"]) as con:
        return con.execute("SELECT stock FROM products WHERE name=?", (product,)).fetchone()[0]


# ---------- setups: put the app in the starting state ----------
def logged_in(page, env):
    register(page, env["email"])


def with_earbuds(page, env):
    logged_in(page, env)
    add(page, "Wireless Earbuds")


def as_admin(page, env):
    logged_in(page, env)
    with sqlite3.connect(env["db"]) as con:
        con.execute("UPDATE users SET is_admin=1 WHERE email=?", (env["email"],))
    page.reload()
    settle(page)


# ---------- scripts ----------
def s_home(p, e):
    n = len(names(p))
    return f"{n} product cards shown", n == 16


def s_search(p, e):
    p.fill("#q", "rice")
    settle(p)
    return f"Shown: {', '.join(names(p))}", names(p) == ["Basmati Rice 5 kg"]


def s_category(p, e):
    click(p, "#cats button:has-text('Home')")
    got = names(p)
    return f"{len(got)} shown: {', '.join(got)}", set(got) == {"Steel Water Bottle", "Ceramic Mug", "LED Desk Lamp", "Money Plant in Pot"}


def s_sort(p, e):
    p.select_option("#sort", "low")
    settle(p)
    prices = [int(t.strip("₹").replace(",", "")) for t in p.locator(".price").all_inner_texts()]
    return f"Prices: {prices}", len(prices) == 16 and prices == sorted(prices)


def s_guest_add(p, e):
    add(p, "Ceramic Mug")
    shown = p.locator("#auth").is_visible()
    return f"Login dialog visible: {shown}; cart count: {txt(p, '#count')}", shown and txt(p, "#count") == "0"


def s_register(p, e):
    register(p, e["email"])
    who = p.inner_text("#who")
    return f"Header shows '{who}', button says '{txt(p, '#authBtn')}'", who == e["email"] and txt(p, "#authBtn") == "Log out"


def s_short_password(p, e):
    register(p, e["email"], "abc")
    opened = p.locator("#auth").is_visible()
    msg = p.eval_on_selector("#authForm [name=password]", "x => x.validationMessage")
    return f"Dialog still open: {opened}; browser message: {msg}", opened and bool(msg) and p.inner_text("#who") == ""


def s_wrong_password(p, e):
    register(p, e["email"])
    click(p, "#authBtn")  # log out
    click(p, "#authBtn")
    p.fill("#authForm [name=email]", e["email"])
    p.fill("#authForm [name=password]", "wrongpassword")
    click(p, "#authForm button[value=login]")
    err = p.inner_text("#authForm .err")
    return f"Error: '{err}'; header user: '{p.inner_text('#who')}'", err == "Wrong email or password." and p.inner_text("#who") == ""


def s_add(p, e):
    add(p, "Wireless Earbuds")
    cart = txt(p, "#cart")
    return f"Count {txt(p, '#count')}; cart: {cart}", txt(p, "#count") == "1" and "Total | ₹1,799" in cart


def s_delivery(p, e):
    add(p, "Ceramic Mug")
    cart = txt(p, "#cart")
    return f"Cart: {cart}", "Delivery | ₹49" in cart and "Total | ₹298" in cart


def s_remove(p, e):
    click(p, "#cart button:has-text('−')")
    return f"Count {txt(p, '#count')}; cart: {txt(p, '#cart')}", txt(p, "#count") == "0" and "Your cart is empty." in txt(p, "#cart")


def s_cod(p, e):
    before = stock(e, "Wireless Earbuds")
    checkout(p)
    note, after = p.inner_text("#notice"), stock(e, "Wireless Earbuds")
    return f"{note} Stock {before} -> {after}", "Pay ₹1,799 on delivery" in note and after == before - 1


def s_pay_fail(p, e):
    checkout(p, "upi", "failure")
    err = p.inner_text("#payErr")
    return f"Gateway: '{err}'; cart count {txt(p, '#count')}", "Payment failed" in err and txt(p, "#count") == "1"


def s_pay_ok(p, e):
    checkout(p, "card", "success")
    note = p.inner_text("#notice")
    return f"{note} Cart count {txt(p, '#count')}", "paid (₹1,799, demo ref DEMO-" in note and txt(p, "#count") == "0"


def s_coupon(p, e):
    click(p, "#cart button:has-text('Checkout')")
    fields = p.locator("input[name*=coupon i], input[placeholder*=coupon i]").count()
    if not fields:
        return "No coupon field in cart or checkout, so SAVE10 cannot be entered by hand", False
    p.locator("input[name*=coupon i], input[placeholder*=coupon i]").first.fill("SAVE10")
    p.keyboard.press("Enter")
    settle(p)
    body = txt(p, "body")
    return f"Page after entering code: {body[:200]}", "₹1,619" in body


def s_logout(p, e):
    click(p, "#authBtn")
    return (f"Button '{txt(p, '#authBtn')}', count {txt(p, '#count')}, My orders visible: {p.locator('#ordersBtn').is_visible()}",
            txt(p, "#authBtn") == "Log in" and txt(p, "#count") == "0" and not p.locator("#ordersBtn").is_visible())


def s_not_admin(p, e):
    status = p.evaluate("fetch('/api/admin/orders').then(r => r.status)")
    visible = p.locator("#adminBtn").is_visible()
    return f"Admin button visible: {visible}; admin API status: {status}", not visible and status == 403


def s_admin_add(p, e):
    click(p, "#adminBtn")
    for field, value in [("name", "Test Kettle"), ("category", "Home"), ("price", "799"), ("stock", "5")]:
        p.fill(f"#productForm [name={field}]", value)
    click(p, "#productForm button.p")
    click(p, "#panel button.close")
    found = "Test Kettle" in names(p)
    return f"'Test Kettle' listed in shop: {found}", found


def s_admin_cancel(p, e):
    add(p, "Yoga Mat")
    before = stock(e, "Yoga Mat")
    checkout(p)
    click(p, "#adminBtn")
    p.locator("#list .box").first.locator("select").select_option("cancelled")
    settle(p)
    after, order = stock(e, "Yoga Mat"), txt(p, "#list .box")
    return f"Stock before {before}, after cancel {after}; {order[:90]}", after == before and "cancelled" in order


def s_agent(p, e):
    p.fill("#msg", "Add one Ceramic Mug to my cart")
    p.click("#send")
    p.wait_for_function("!document.querySelector('#send').disabled", timeout=120000)
    settle(p)
    return f"Chat: {txt(p, '#chat')[:200]}; cart: {txt(p, '#cart')[:120]}", "Ceramic Mug" in txt(p, "#cart")


def case(id, module, priority, title, steps, expected, script, setup=None, needs_key=False):
    pre = {None: "Fresh visit, not logged in", logged_in: "Logged in as a new shopper",
           with_earbuds: "Logged in, 1 Wireless Earbuds in cart", as_admin: "Logged in as admin"}[setup]
    return dict(id=id, module=module, priority=priority, title=title, pre=pre, steps=steps,
                expected=expected, script=script, setup=setup, needs_key=needs_key)


CASES = [
    case("TC01", "Catalogue", "High", "Home page lists products", "Open the home page.", "16 product cards are shown", s_home),
    case("TC02", "Catalogue", "High", "Search by name", "Type 'rice' in the search box.", "Only 'Basmati Rice 5 kg' is shown", s_search),
    case("TC03", "Catalogue", "Medium", "Filter by category", "Click the 'Home' category.", "Only the 4 Home products are shown", s_category),
    case("TC04", "Catalogue", "Low", "Sort by price", "Choose sort 'Price: low to high'.", "All 16 products are in rising price order", s_sort),
    case("TC05", "Cart", "High", "Guest cannot add to cart", "Click 'Add to cart' on Ceramic Mug.", "Login dialog opens and cart count stays 0", s_guest_add),
    case("TC06", "Account", "High", "Register", "Click Log in, enter a new email (given below) and password 'password123', click Create account.", "Header shows the email and a Log out button", s_register),
    case("TC07", "Account", "Medium", "Short password rejected", "Click Log in, enter the email below and password 'abc', click Create account.", "Account is not created and a password length message appears", s_short_password),
    case("TC08", "Account", "High", "Wrong password rejected", "Register with the email below, log out, then log in with password 'wrongpassword'.", "Error 'Wrong email or password.' and user stays logged out", s_wrong_password),
    case("TC09", "Cart", "High", "Add product to cart", "Click 'Add to cart' on Wireless Earbuds.", "Cart count is 1 and total is ₹1,799", s_add, logged_in),
    case("TC10", "Cart", "Medium", "Delivery fee under ₹999", "Click 'Add to cart' on Ceramic Mug.", "Delivery is ₹49 and total is ₹298", s_delivery, logged_in),
    case("TC11", "Cart", "Medium", "Remove product", "Click the minus button in the cart.", "Cart count is 0 and cart says it is empty", s_remove, with_earbuds),
    case("TC12", "Checkout", "High", "Cash on delivery order", "Checkout with any name, phone and address, method Cash on delivery.", "Order is placed for ₹1,799 and stock drops by 1", s_cod, with_earbuds),
    case("TC13", "Payment", "High", "Failed dummy UPI payment", "Checkout with method UPI, then click Simulate failure.", "'Payment failed' is shown and the cart keeps its item", s_pay_fail, with_earbuds),
    case("TC14", "Payment", "High", "Successful dummy card payment", "Checkout with method Card, then click Simulate success.", "Order is paid with a DEMO reference and cart is empty", s_pay_ok, with_earbuds),
    case("TC15", "Checkout", "Medium", "Apply coupon SAVE10 by hand", "Look in the cart and checkout for a coupon field and apply SAVE10.", "Shopper can enter SAVE10 and the total becomes ₹1,619", s_coupon, with_earbuds),
    case("TC16", "Account", "Medium", "Log out", "Click Log out.", "Log in button returns, cart count is 0, My orders is hidden", s_logout, with_earbuds),
    case("TC17", "Security", "High", "Shopper cannot use admin", "Check for an Admin button and request /api/admin/orders.", "No Admin button and the API returns 403", s_not_admin, logged_in),
    case("TC18", "Admin", "Medium", "Admin adds a product", "Open Admin, add 'Test Kettle' (Home, price 799, stock 5), close the panel.", "'Test Kettle' appears in the shop", s_admin_add, as_admin),
    case("TC19", "Admin", "Medium", "Cancelling restores stock", "Add Yoga Mat, checkout by cash on delivery, open Admin and set that order to cancelled.", "Order shows cancelled and Yoga Mat stock is back to its old value", s_admin_cancel, as_admin),
    case("TC20", "AI agent", "High", "Shopping agent fills the cart", "In the Shopping agent box send 'Add one Ceramic Mug to my cart' and wait for the reply.", "Ceramic Mug appears in the cart", s_agent, logged_in, needs_key=True),
]

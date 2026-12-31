const $ = (id) => document.getElementById(id);
const el = (tag, cls, text) => {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text != null) e.textContent = text; // textContent only, so data is never run as HTML
  return e;
};
const money = (n) => "₹" + n.toLocaleString("en-IN");
let user = null, cart = null, history = [];

async function api(path, data) {
  const options = data ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) } : {};
  const res = await fetch("/api/" + path, options);
  const json = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(json.error || "Something went wrong.");
  return json;
}
const notice = (t) => { $("notice").textContent = t; };
const guard = (fn) => async (...args) => { notice(""); try { await fn(...args); } catch (e) { notice(e.message); } };
const line = (box, a, b) => { const r = el("div", "row"); r.append(el("span", null, a), el("span", null, b)); box.append(r); };

function totals(box) {
  line(box, "Subtotal", money(cart.subtotal));
  if (cart.discount) line(box, "Coupon " + cart.coupon, "−" + money(cart.discount));
  line(box, "Delivery", money(cart.delivery));
  line(box, "Total", money(cart.total));
}

const setQty = guard(async (id, quantity) => {
  if (!user) return $("auth").showModal();
  cart = await api("cart", { product_id: id, quantity });
  drawCart();
});

function drawCart() {
  const box = $("cart");
  box.textContent = "";
  $("count").textContent = cart ? cart.items.reduce((n, i) => n + i.qty, 0) : 0;
  if (!cart || !cart.items.length) return box.append(el("div", "m", user ? "Your cart is empty." : "Log in to start a cart."));
  for (const i of cart.items) {
    const r = el("div", "row"), less = el("button", null, "−"), more = el("button", null, "+");
    less.onclick = () => setQty(i.product_id, i.qty - 1);
    more.onclick = () => setQty(i.product_id, i.qty + 1);
    r.append(el("span", null, `${i.icon} ${i.name}`), less, el("span", null, i.qty), more);
    box.append(r);
  }
  totals(box);
  const go = el("button", "p", "Checkout");
  go.onclick = () => { $("sum").textContent = ""; totals($("sum")); $("checkout").showModal(); };
  box.append(go);
}

let category = "";

function drawCategories(names) {
  for (const name of ["", ...names]) {
    const b = el("button", name === category ? "on" : "", name || "All products");
    b.onclick = () => {
      category = name;
      $("heading").textContent = name || "All products";
      for (const other of $("cats").children) other.classList.toggle("on", other === b);
      shelf();
    };
    $("cats").append(b);
  }
}

const shelf = guard(async () => {
  const products = await api(`products?q=${encodeURIComponent($("q").value)}&category=${encodeURIComponent(category)}`);
  if (!$("cats").children.length) drawCategories([...new Set(products.map((p) => p.category))]);
  const order = { low: (a, b) => a.price - b.price, high: (a, b) => b.price - a.price, name: (a, b) => a.name.localeCompare(b.name) }[$("sort").value];
  if (order) products.sort(order);
  const grid = $("grid");
  grid.textContent = products.length ? "" : "No products match.";
  for (const p of products) {
    const card = el("div", "card"), add = el("button", "p", p.stock ? "Add to cart" : "Out of stock");
    add.disabled = !p.stock;
    add.onclick = () => setQty(p.id, (cart?.items.find((i) => i.product_id === p.id)?.qty || 0) + 1);
    const stock = el("small", p.stock <= 15 ? "low" : "", p.stock <= 15 ? `Only ${p.stock} left` : "In stock");
    card.append(el("div", "pic " + p.category, p.icon), el("small", null, p.category), el("strong", null, p.name), el("div", "price", money(p.price)), stock, add);
    grid.append(card);
  }
});

async function refresh() {
  user = (await api("me")).user;
  cart = user ? await api("cart") : null;
  $("who").textContent = user ? user.email : "";
  $("authBtn").textContent = user ? "Log out" : "Log in";
  $("ordersBtn").hidden = !user;
  $("adminBtn").hidden = !user?.is_admin;
  drawCart();
}

async function showOrders(admin) {
  const orders = await api(admin ? "admin/orders" : "orders");
  $("panelTitle").textContent = admin ? "Admin" : "My orders";
  $("productForm").hidden = !admin;
  const list = $("list");
  list.textContent = orders.length ? "" : "No orders yet.";
  for (const o of orders) {
    const box = el("div", "box");
    box.append(el("strong", null, `Order #${o.id} · ${money(o.total)} · ${o.status}`),
      el("div", "m", `Payment: ${o.payment_method.toUpperCase()}, ${o.payment_status}`),
      el("div", "m", o.items.map((i) => `${i.qty} × ${i.name}`).join(", ")));
    if (admin) {
      box.append(el("div", "m", `${o.name}, ${o.phone}, ${o.address}`));
      const pick = el("select");
      for (const s of ["placed", "shipped", "delivered", "cancelled"]) pick.add(new Option(s, s, false, s === o.status));
      pick.onchange = guard(async () => {
        try { await api("admin/orders/" + o.id, { status: pick.value }); }
        finally { await showOrders(true); await shelf(); }
      });
      box.append(pick);
    }
    list.append(box);
  }
  if (!$("panel").open) $("panel").showModal();
}

// Forms inside dialogs show their errors inside the dialog.
function onSubmit(id, fn) {
  $(id).onsubmit = async (event) => {
    event.preventDefault();
    const form = event.target, err = form.querySelector(".err");
    err.textContent = "";
    try { await fn(Object.fromEntries(new FormData(form)), event.submitter, form); }
    catch (e) { err.textContent = e.message; }
  };
}
onSubmit("authForm", async (data, button, form) => {
  await api(button.value, data);
  form.reset(); $("auth").close(); await refresh();
});
let pending = null; // checkout details waiting for the dummy gateway

async function finishOrder(details) {
  const done = await api("orders", details);
  $("orderForm").reset(); $("checkout").close(); $("gateway").close(); history = []; pending = null;
  await refresh(); await shelf();
  notice(done.method === "cod"
    ? `Order #${done.order_id} placed. Pay ${money(done.total)} on delivery.`
    : `Order #${done.order_id} paid (${money(done.total)}, demo ref ${done.payment_ref}).`);
}
onSubmit("orderForm", async (data) => {
  if (data.method === "cod") return finishOrder(data);
  pending = data;
  $("payInfo").textContent = `Pay ${money(cart.total)} by ${data.method === "upi" ? "UPI" : "card"}`;
  $("payErr").textContent = "";
  $("gateway").showModal();
});
for (const [id, outcome] of [["payOk", "success"], ["payFail", "failure"]]) {
  $(id).onclick = async () => {
    $("payOk").disabled = $("payFail").disabled = true; // no double orders
    try { await finishOrder({ ...pending, outcome }); }
    catch (e) { $("payErr").textContent = e.message; }
    $("payOk").disabled = $("payFail").disabled = false;
  };
}
onSubmit("productForm", async (data, _, form) => {
  await api("admin/products", data);
  form.reset(); await shelf(); notice("Product saved.");
});

const say = (cls, text) => { $("chat").append(el("div", cls, text)); $("chat").scrollTop = 1e9; return $("chat").lastChild; };
$("ask").onsubmit = async (event) => {
  event.preventDefault();
  if (!user) return $("auth").showModal();
  const message = $("msg").value.trim();
  if (!message) return;
  $("msg").value = "";
  say("msg me", message);
  const out = say("msg", "Thinking…");
  $("send").disabled = true;
  try {
    const r = await api("agent", { message, history });
    for (const s of r.steps) $("chat").insertBefore(el("div", "step", s), out);
    out.textContent = r.reply;
    history.push({ role: "user", content: message }, { role: "assistant", content: r.reply });
  } catch (e) { out.textContent = e.message; }
  $("send").disabled = false;
  await refresh(); // the agent may have changed the cart
  $("chat").scrollTop = 1e9;
};

$("authBtn").onclick = guard(async () => {
  if (!user) return $("auth").showModal();
  await api("logout", {});
  history = []; $("chat").textContent = "";
  await refresh();
});
$("ordersBtn").onclick = guard(() => showOrders(false));
$("adminBtn").onclick = guard(() => showOrders(true));
for (const b of document.querySelectorAll(".close")) b.onclick = () => b.closest("dialog").close();
$("q").oninput = $("sort").onchange = shelf;
shelf();
guard(refresh)();

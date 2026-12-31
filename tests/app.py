"""Web server. Run: python app.py  (make an admin: flask --app app make-admin you@example.com)"""
import os
import secrets
import time
from functools import wraps

import anthropic
import click
from dotenv import load_dotenv
from flask import Flask, abort, g, jsonify, request, session
from werkzeug.security import check_password_hash, generate_password_hash

load_dotenv()
import agent  # noqa: E402  (after load_dotenv so settings are picked up)
import store  # noqa: E402

app = Flask(__name__, static_folder="static", static_url_path="/static")
app.config.update(SECRET_KEY=os.environ.get("SECRET_KEY") or secrets.token_hex(32),
                  SESSION_COOKIE_SAMESITE="Lax", SESSION_COOKIE_HTTPONLY=True,
                  MAX_CONTENT_LENGTH=64 * 1024)
store.init_db()
agent_calls = {}  # user id -> recent request times (protects your API bill)


def db():
    if "db" not in g:
        g.db = store.connect()
    return g.db


@app.teardown_appcontext
def close_db(_):
    if "db" in g:
        g.db.close()


@app.before_request
def json_only():
    # Other websites cannot send JSON with our cookie, which blocks forged requests.
    if request.method == "POST" and not request.is_json:
        abort(415)


@app.errorhandler(store.ShopError)
def shop_error(error):
    return jsonify(error=str(error)), 400


def current_user():
    uid = session.get("uid")
    return db().execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone() if uid else None


def login_required(admin=False):
    def decorate(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            g.user = current_user()
            if not g.user:
                return jsonify(error="Please log in first."), 401
            if admin and not g.user["is_admin"]:
                return jsonify(error="Admins only."), 403
            return view(*args, **kwargs)
        return wrapped
    return decorate


def body():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise store.ShopError("Invalid request.")
    return data


def text(data, key, limit=200):
    value = str(data.get(key, "")).strip()
    if not value or len(value) > limit:
        raise store.ShopError(f"Please enter a valid {key}.")
    return value


def number(data, key):
    try:
        return int(data[key])
    except (KeyError, ValueError, TypeError):
        raise store.ShopError(f"Please enter a valid {key}.")


@app.get("/")
def home():
    return app.send_static_file("index.html")


@app.get("/api/me")
def me():
    u = current_user()
    return jsonify(user={"email": u["email"], "is_admin": bool(u["is_admin"])} if u else None)


@app.post("/api/register")
def register():
    data = body()
    email, password = text(data, "email").lower(), text(data, "password")
    if "@" not in email or len(password) < 8:
        raise store.ShopError("Use a valid email and a password of at least 8 characters.")
    if db().execute("SELECT 1 FROM users WHERE email = ?", (email,)).fetchone():
        raise store.ShopError("That email is already registered.")
    with db():
        uid = db().execute("INSERT INTO users(email,password_hash) VALUES(?,?)",
                           (email, generate_password_hash(password))).lastrowid
    session.clear()
    session["uid"] = uid
    return me()


@app.post("/api/login")
def login():
    data = body()
    user = db().execute("SELECT * FROM users WHERE email = ?", (text(data, "email").lower(),)).fetchone()
    if not user or not check_password_hash(user["password_hash"], text(data, "password")):
        raise store.ShopError("Wrong email or password.")
    session.clear()
    session["uid"] = user["id"]
    return me()


@app.post("/api/logout")
def logout():
    session.clear()
    return jsonify(user=None)


@app.get("/api/products")
def products():
    return jsonify(store.search_products(db(), request.args.get("q", ""), request.args.get("category", "")))


@app.get("/api/cart")
@login_required()
def cart():
    return jsonify(store.get_cart(db(), g.user["id"]))


@app.post("/api/cart")
@login_required()
def change_cart():
    data = body()
    return jsonify(store.set_quantity(db(), g.user["id"], number(data, "product_id"), number(data, "quantity")))


@app.post("/api/coupon")
@login_required()
def coupon():
    return jsonify(store.apply_coupon(db(), g.user["id"], text(body(), "code", 20)))


@app.post("/api/orders")
@login_required()
def order():
    data = body()
    return jsonify(store.place_order(db(), g.user["id"], text(data, "name", 80),
                                     text(data, "phone", 20), text(data, "address", 300),
                                     str(data.get("method", "cod")), data.get("outcome")))


@app.get("/api/orders")
@login_required()
def my_orders():
    return jsonify(store.list_orders(db(), g.user["id"]))


@app.post("/api/agent")
@login_required()
def chat():
    data = body()
    message = text(data, "message", 500)
    # Only plain text turns are accepted from the browser.
    raw = data.get("history") if isinstance(data.get("history"), list) else []
    history = [{"role": m["role"], "content": str(m["content"])[:2000]} for m in raw[-8:]
               if isinstance(m, dict) and m.get("role") in ("user", "assistant") and m.get("content")]
    now = time.time()
    recent = [t for t in agent_calls.get(g.user["id"], []) if now - t < 60]
    if len(recent) >= 6:
        return jsonify(error="Too many requests. Wait a minute."), 429
    agent_calls[g.user["id"]] = recent + [now]
    if not os.environ.get("ANTHROPIC_API_KEY"):
        return jsonify(error="The agent is off: set ANTHROPIC_API_KEY in .env and restart."), 503
    try:
        return jsonify(agent.run_agent(db(), g.user["id"], history, message))
    except anthropic.APIError:
        app.logger.exception("Claude API call failed")
        return jsonify(error="The agent could not reach Claude. Check your cart, then try again."), 502


@app.get("/api/admin/orders")
@login_required(admin=True)
def all_orders():
    return jsonify(store.list_orders(db()))


@app.post("/api/admin/orders/<int:order_id>")
@login_required(admin=True)
def update_order(order_id):
    store.set_order_status(db(), order_id, text(body(), "status", 20))
    return jsonify(ok=True)


@app.post("/api/admin/products")
@login_required(admin=True)
def save_product():
    """Add a product, or update price and stock if the name already exists."""
    data = body()
    price, stock = number(data, "price"), number(data, "stock")
    if price <= 0 or stock < 0:
        raise store.ShopError("Price must be above 0 and stock cannot be negative.")
    with db():
        db().execute(
            "INSERT INTO products(name,category,price,stock,icon,tags) VALUES(?,?,?,?,'📦','') "
            "ON CONFLICT(name) DO UPDATE SET category=excluded.category, price=excluded.price, stock=excluded.stock",
            (text(data, "name", 80), text(data, "category", 40), price, stock))
    return jsonify(ok=True)


@app.cli.command("make-admin")
@click.argument("email")
def make_admin(email):
    con = store.connect()
    with con:
        changed = con.execute("UPDATE users SET is_admin = 1 WHERE email = ?", (email.lower(),)).rowcount
    click.echo("Done." if changed else "Register that email on the website first.")


if __name__ == "__main__":
    app.run(port=int(os.environ.get("PORT", 5000)))

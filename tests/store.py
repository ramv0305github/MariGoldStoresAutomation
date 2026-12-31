"""Database and shop rules. The web routes and the AI agent both go through here."""
import os
import secrets
import sqlite3

DB_PATH = os.environ.get("SHOP_DB", os.path.join(os.path.dirname(__file__), "shop.db"))
COUPONS = {"SAVE10": {"percent": 10, "min_subtotal": 999}}
FREE_DELIVERY_FROM, DELIVERY_FEE, MAX_QTY = 999, 49, 20
STATUSES = ("placed", "shipped", "delivered", "cancelled")

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, email TEXT UNIQUE NOT NULL,
  password_hash TEXT NOT NULL, is_admin INTEGER NOT NULL DEFAULT 0, coupon TEXT);
CREATE TABLE IF NOT EXISTS products(id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL,
  category TEXT NOT NULL, price INTEGER NOT NULL CHECK(price > 0),
  stock INTEGER NOT NULL CHECK(stock >= 0), icon TEXT NOT NULL, tags TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS cart(user_id INTEGER REFERENCES users(id),
  product_id INTEGER REFERENCES products(id), qty INTEGER NOT NULL,
  PRIMARY KEY(user_id, product_id));
CREATE TABLE IF NOT EXISTS orders(id INTEGER PRIMARY KEY, user_id INTEGER REFERENCES users(id),
  name TEXT, phone TEXT, address TEXT, discount INTEGER, delivery INTEGER, total INTEGER,
  status TEXT NOT NULL DEFAULT 'placed', payment_method TEXT, payment_status TEXT, payment_ref TEXT, created TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS order_items(order_id INTEGER REFERENCES orders(id),
  product_id INTEGER, name TEXT, price INTEGER, qty INTEGER);
"""

SEED = [  # name, category, price (INR), stock, icon, tags
    ("Basmati Rice 5 kg", "Grocery", 549, 40, "🍚", "vegan staple"),
    ("Toor Dal 1 kg", "Grocery", 179, 60, "🫘", "vegan protein"),
    ("Sunflower Oil 1 L", "Grocery", 165, 50, "🌻", "cooking vegan"),
    ("Masala Box, 7 spices", "Grocery", 325, 25, "🌶️", "cooking gift"),
    ("Filter Coffee 500 g", "Grocery", 340, 30, "☕", "breakfast gift"),
    ("Dark Chocolate Trio", "Grocery", 420, 20, "🍫", "gift snack"),
    ("Steel Water Bottle", "Home", 449, 35, "🧴", "office fitness"),
    ("Ceramic Mug", "Home", 249, 45, "🍵", "office gift"),
    ("LED Desk Lamp", "Home", 899, 15, "💡", "study office"),
    ("Money Plant in Pot", "Home", 299, 12, "🪴", "decor gift"),
    ("Wireless Earbuds", "Electronics", 1799, 18, "🎧", "music travel gift"),
    ("Power Bank 10000 mAh", "Electronics", 1199, 22, "🔋", "travel"),
    ("Yoga Mat", "Fitness", 699, 16, "🧘", "exercise"),
    ("Skipping Rope", "Fitness", 199, 40, "🪢", "exercise"),
    ("Notebook Pack of 3", "Stationery", 210, 80, "📓", "study office"),
    ("Gel Pens, 10 colours", "Stationery", 150, 70, "🖊️", "study art"),
]


class ShopError(Exception):
    """A message that is safe to show to the shopper (and to the agent)."""


def connect():
    db = sqlite3.connect(DB_PATH, timeout=10)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    return db


def init_db():
    db = connect()
    with db:
        db.executescript(SCHEMA)
        if not db.execute("SELECT 1 FROM products").fetchone():
            db.executemany("INSERT INTO products(name,category,price,stock,icon,tags) VALUES(?,?,?,?,?,?)", SEED)
    db.close()


def search_products(db, query="", category="", max_price=None):
    sql, args = "SELECT * FROM products WHERE (name || ' ' || tags || ' ' || category) LIKE ?", [f"%{query}%"]
    if category:
        sql, args = sql + " AND lower(category) = lower(?)", args + [category]
    if max_price:
        sql, args = sql + " AND price <= ?", args + [max_price]
    return [dict(r) for r in db.execute(sql + " ORDER BY category, id", args)]


def get_cart(db, user_id):
    items = [dict(r) for r in db.execute(
        "SELECT p.id product_id, p.name, p.icon, p.price, c.qty FROM cart c "
        "JOIN products p ON p.id = c.product_id WHERE c.user_id = ? ORDER BY p.id", (user_id,))]
    subtotal = sum(i["price"] * i["qty"] for i in items)
    code = db.execute("SELECT coupon FROM users WHERE id = ?", (user_id,)).fetchone()["coupon"]
    rule = COUPONS.get(code)
    discount = round(subtotal * rule["percent"] / 100) if rule and subtotal >= rule["min_subtotal"] else 0
    delivery = 0 if not items or subtotal >= FREE_DELIVERY_FROM else DELIVERY_FEE
    return {"items": items, "subtotal": subtotal, "coupon": code if discount else None,
            "discount": discount, "delivery": delivery, "total": subtotal - discount + delivery}


def set_quantity(db, user_id, product_id, qty):
    p = db.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
    if not p:
        raise ShopError("No such product.")
    if not 0 <= qty <= MAX_QTY:
        raise ShopError(f"Quantity must be between 0 and {MAX_QTY}.")
    if qty > p["stock"]:
        raise ShopError(f"Only {p['stock']} of {p['name']} in stock.")
    with db:
        if qty:
            db.execute("INSERT INTO cart VALUES(?,?,?) ON CONFLICT(user_id, product_id) "
                       "DO UPDATE SET qty = excluded.qty", (user_id, product_id, qty))
        else:
            db.execute("DELETE FROM cart WHERE user_id = ? AND product_id = ?", (user_id, product_id))
    return get_cart(db, user_id)


def apply_coupon(db, user_id, code):
    code = code.strip().upper()
    if code not in COUPONS:
        raise ShopError("Invalid coupon code.")
    if get_cart(db, user_id)["subtotal"] < COUPONS[code]["min_subtotal"]:
        raise ShopError(f"{code} needs a subtotal of at least ₹{COUPONS[code]['min_subtotal']}.")
    with db:
        db.execute("UPDATE users SET coupon = ? WHERE id = ?", (code, user_id))
    return get_cart(db, user_id)


def place_order(db, user_id, name, phone, address, method="cod", outcome=None):
    """One transaction: check stock, reduce it, save the order, empty the cart."""
    if method not in ("cod", "upi", "card"):
        raise ShopError("Choose a payment method.")
    if method != "cod" and outcome != "success":  # DUMMY gateway: no money moves
        raise ShopError("Payment failed (simulated). Your cart is unchanged.")
    status, ref = ("pending", None) if method == "cod" else ("paid", "DEMO-" + secrets.token_hex(6).upper())
    with db:
        db.execute("BEGIN IMMEDIATE")  # lock so two shoppers cannot buy the last item
        cart = get_cart(db, user_id)
        if not cart["items"]:
            raise ShopError("Your cart is empty.")
        order_id = db.execute(
            "INSERT INTO orders(user_id,name,phone,address,discount,delivery,total,payment_method,payment_status,"
            "payment_ref) VALUES(?,?,?,?,?,?,?,?,?,?)",
            (user_id, name, phone, address, cart["discount"], cart["delivery"], cart["total"],
             method, status, ref)).lastrowid
        for i in cart["items"]:
            done = db.execute("UPDATE products SET stock = stock - ? WHERE id = ? AND stock >= ?",
                              (i["qty"], i["product_id"], i["qty"]))
            if not done.rowcount:
                raise ShopError(f"{i['name']} no longer has enough stock.")  # rolls everything back
            db.execute("INSERT INTO order_items VALUES(?,?,?,?,?)",
                       (order_id, i["product_id"], i["name"], i["price"], i["qty"]))
        db.execute("DELETE FROM cart WHERE user_id = ?", (user_id,))
        db.execute("UPDATE users SET coupon = NULL WHERE id = ?", (user_id,))
    return {"order_id": order_id, "total": cart["total"], "method": method, "payment_ref": ref}


def list_orders(db, user_id=None):
    where, args = ("WHERE user_id = ?", (user_id,)) if user_id else ("", ())
    orders = [dict(r) for r in db.execute(f"SELECT * FROM orders {where} ORDER BY id DESC", args)]
    for o in orders:
        o["items"] = [dict(r) for r in db.execute(
            "SELECT name, price, qty FROM order_items WHERE order_id = ?", (o["id"],))]
    return orders


def set_order_status(db, order_id, status):
    if status not in STATUSES:
        raise ShopError("Unknown status.")
    with db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT status FROM orders WHERE id = ?", (order_id,)).fetchone()
        if not row:
            raise ShopError("No such order.")
        if row["status"] == "cancelled":
            raise ShopError("A cancelled order cannot be changed.")
        if status == "cancelled":  # put the items back on the shelf
            for i in db.execute("SELECT product_id, qty FROM order_items WHERE order_id = ?", (order_id,)):
                db.execute("UPDATE products SET stock = stock + ? WHERE id = ?", (i["qty"], i["product_id"]))
        db.execute("UPDATE orders SET status = ? WHERE id = ?", (status, order_id))
        if status == "delivered":  # cash is collected at the door
            db.execute("UPDATE orders SET payment_status = 'paid' WHERE id = ? AND payment_method = 'cod'", (order_id,))
        if status == "cancelled":
            db.execute("UPDATE orders SET payment_status = CASE payment_status WHEN 'paid' "
                       "THEN 'refunded (demo)' ELSE 'not charged' END WHERE id = ?", (order_id,))

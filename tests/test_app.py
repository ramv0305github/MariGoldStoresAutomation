import os
import sys
import tempfile
from types import SimpleNamespace as NS

import pytest

os.environ["SHOP_DB"] = os.path.join(tempfile.mkdtemp(), "test.db")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import agent  # noqa: E402
import store  # noqa: E402
from app import app  # noqa: E402


def account(email):
    client = app.test_client()
    assert client.post("/api/register", json={"email": email, "password": "password123"}).status_code == 200
    return client


def stock(product_id):
    return next(p["stock"] for p in app.test_client().get("/api/products").json if p["id"] == product_id)


def test_order_reduces_stock_and_cancel_restores_it():
    shopper = account("a@x.com")
    before = stock(1)
    assert shopper.post("/api/cart", json={"product_id": 1, "quantity": 2}).json["total"] == 1098
    assert shopper.post("/api/coupon", json={"code": "save10"}).json["total"] == 988
    order = shopper.post("/api/orders", json={"name": "A", "phone": "1", "address": "B"}).json
    assert stock(1) == before - 2
    assert shopper.get("/api/cart").json["items"] == []
    db = store.connect()
    store.set_order_status(db, order["order_id"], "cancelled")
    with pytest.raises(store.ShopError):
        store.set_order_status(db, order["order_id"], "placed")
    assert stock(1) == before


def test_dummy_payment():
    shopper = account("p@x.com")
    shopper.post("/api/cart", json={"product_id": 3, "quantity": 1})
    details = {"name": "A", "phone": "1", "address": "B", "method": "upi"}
    before = stock(3)
    assert shopper.post("/api/orders", json={**details, "outcome": "failure"}).status_code == 400
    assert stock(3) == before and shopper.get("/api/cart").json["items"]
    done = shopper.post("/api/orders", json={**details, "outcome": "success"}).json
    assert done["payment_ref"].startswith("DEMO-") and stock(3) == before - 1
    store.set_order_status(store.connect(), done["order_id"], "cancelled")
    assert shopper.get("/api/orders").json[0]["payment_status"] == "refunded (demo)"


def test_access_rules():
    assert app.test_client().get("/api/cart").status_code == 401
    shopper = account("b@x.com")
    assert shopper.get("/api/admin/orders").status_code == 403
    assert shopper.post("/api/cart", data="product_id=1").status_code == 415
    assert shopper.post("/api/cart", json={"product_id": 1, "quantity": 999}).status_code == 400


def test_agent_runs_tools_with_a_stand_in_for_claude():
    account("c@x.com")
    db = store.connect()
    uid = db.execute("SELECT id FROM users WHERE email='c@x.com'").fetchone()[0]

    def call(i, name, args):
        return NS(type="tool_use", id=str(i), name=name, input=args)

    replies = [
        NS(stop_reason="tool_use", content=[call(1, "set_cart_quantity", {"product_id": 2, "quantity": 3}),
                                            call(2, "set_cart_quantity", {"product_id": 999, "quantity": 1})]),
        NS(stop_reason="end_turn", content=[NS(type="text", text="Done")]),
    ]
    seen = []
    fake = NS(messages=NS(create=lambda **kw: (seen.append(kw), replies.pop(0))[1]))
    out = agent.run_agent(db, uid, [], "3 packs of dal", client=fake)
    assert out["reply"] == "Done" and len(out["steps"]) == 1
    assert store.get_cart(db, uid)["items"][0]["qty"] == 3
    assert seen[1]["messages"][-1]["content"][1]["is_error"]

"""The shopping agent: Claude decides which shop functions to call, we run them."""
import json
import os

import anthropic

import store

MODEL = os.environ.get("CLAUDE_MODEL", "claude-sonnet-5-6")
MAX_STEPS = 8

SYSTEM = (
    "You are the shopping agent of Marigold Market. Prices are in INR. Work toward the shopper's goal "
    "using the tools: search, compare, edit the cart, apply coupons. Stay within any stated budget, "
    "including delivery. Only mention products the tools return. You cannot place orders or take "
    "payment; the shopper does that with the Checkout button. Coupon SAVE10 gives 10% off from 999. "
    "Reply briefly in plain text, saying what you changed and the cart total."
)


def _tool(name, description, properties=None, required=()):
    return {"name": name, "description": description, "input_schema": {
        "type": "object", "properties": properties or {}, "required": list(required)}}


TOOLS = [
    _tool("search_products", "Search the catalogue. All filters are optional. Returns id, price, stock and tags.",
          {"query": {"type": "string", "description": "one keyword"}, "category": {"type": "string"},
           "max_price": {"type": "integer"}}),
    _tool("set_cart_quantity", "Set the quantity of a product in the cart (0 removes it). Returns the cart.",
          {"product_id": {"type": "integer"}, "quantity": {"type": "integer"}}, ["product_id", "quantity"]),
    _tool("view_cart", "Return the cart with discount, delivery fee and total."),
    _tool("apply_coupon", "Apply a coupon code to the cart.", {"code": {"type": "string"}}, ["code"]),
]


def run_tool(db, user_id, name, args):
    """Returns (result for Claude, short line shown to the shopper)."""
    if name == "search_products":
        found = store.search_products(db, str(args.get("query", "")), str(args.get("category", "")),
                                      args.get("max_price"))
        return found, f"Searched the shelves: {len(found)} found"
    if name == "set_cart_quantity":
        qty = int(args["quantity"])
        cart = store.set_quantity(db, user_id, int(args["product_id"]), qty)
        return cart, f"Set product #{int(args['product_id'])} to quantity {qty}"
    if name == "view_cart":
        return store.get_cart(db, user_id), "Checked the cart"
    if name == "apply_coupon":
        return store.apply_coupon(db, user_id, str(args["code"])), "Applied a coupon"
    raise store.ShopError("Unknown tool.")


def run_agent(db, user_id, history, message, client=None):
    client = client or anthropic.Anthropic()  # reads ANTHROPIC_API_KEY
    messages = history + [{"role": "user", "content": message}]
    steps = []
    for _ in range(MAX_STEPS):
        response = client.messages.create(
            model=MODEL, max_tokens=4000, system=SYSTEM, tools=TOOLS, messages=messages)
        if response.stop_reason != "tool_use":
            text = "".join(b.text for b in response.content if b.type == "text")
            return {"reply": text or "I could not finish that. Please try rephrasing.", "steps": steps}
        messages.append({"role": "assistant", "content": response.content})
        results = []
        for block in response.content:
            if block.type != "tool_use":
                continue
            try:
                result, line = run_tool(db, user_id, block.name, block.input)
                steps.append(line)
                results.append({"type": "tool_result", "tool_use_id": block.id, "content": json.dumps(result)})
            except (store.ShopError, KeyError, ValueError, TypeError) as error:
                results.append({"type": "tool_result", "tool_use_id": block.id,
                                "content": str(error), "is_error": True})
        messages.append({"role": "user", "content": results})
    return {"reply": "I stopped after too many steps. Please check your cart.", "steps": steps}

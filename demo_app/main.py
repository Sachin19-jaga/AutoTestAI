import random
import time
import uuid
from typing import Optional

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel

app = FastAPI(
    title="Demo Shop API",
    version="1.0.0",
    description="Small shopping API used as a testing target for AutoTestAI.",
)

# ---------- in-memory data ----------
USERS = {"user@test.com": "pass1234", "admin@test.com": "admin1234"}
PRODUCTS = {
    1: {"id": 1, "name": "Laptop", "price": 55000.0, "stock": 10},
    2: {"id": 2, "name": "Phone", "price": 20000.0, "stock": 25},
    3: {"id": 3, "name": "Headphones", "price": 1500.0, "stock": 5},
}
TOKENS: dict = {}
CARTS: dict = {}
ORDERS: dict = {}


# ---------- schemas ----------
class LoginRequest(BaseModel):
    email: str
    password: str


class LoginResponse(BaseModel):
    token: str
    email: str


class Product(BaseModel):
    id: int
    name: str
    price: float
    stock: int


class CartItem(BaseModel):
    product_id: int
    quantity: int


def get_user(authorization: Optional[str]):
    if not authorization or not authorization.startswith("Bearer "):
        return None
    return TOKENS.get(authorization.split(" ", 1)[1])


# ---------- auth ----------
@app.post("/login", response_model=LoginResponse, tags=["auth"],
          summary="Login with email and password",
          description="Email must be a valid email address. Password is required "
                      "and must be at least 8 characters. Returns 401 for wrong "
                      "credentials and 422 for invalid input.")
def login(req: LoginRequest):
    # BUG B02: empty email is accepted and returns a guest token
    if req.email == "":
        token = uuid.uuid4().hex
        TOKENS[token] = "guest"
        return {"token": token, "email": "guest"}

    if req.email not in USERS:
        raise HTTPException(status_code=401, detail="Invalid credentials")

    # BUG B01: password is never checked for existing users
    token = uuid.uuid4().hex
    TOKENS[token] = req.email
    return {"token": token, "email": req.email}


# ---------- products ----------
@app.get("/products", response_model=list[Product], tags=["products"],
         summary="List products",
         description="Returns products. 'limit' must be a positive integer "
                     "(1 or more). Returns 422 for invalid limit.")
def list_products(limit: int = 10):
    # BUG B05: random slow responses
    if random.random() < 0.2:
        time.sleep(random.uniform(2, 3))
    # BUG B04: negative / zero limit accepted
    return list(PRODUCTS.values())[:limit]


@app.get("/products/{product_id}", tags=["products"],
         summary="Get product by id",
         description="Returns one product. Returns 404 if the product does not exist.",
         responses={200: {"model": Product},
                    404: {"description": "Product not found"}})
def get_product(product_id: int):
    # BUG B03: KeyError -> 500 instead of 404
    p = PRODUCTS[product_id]
    # BUG B06: price returned as string for product 2
    if product_id == 2:
        return {**p, "price": str(p["price"])}
    return p


# ---------- cart ----------
@app.post("/cart", status_code=201, tags=["cart"],
          summary="Add item to cart",
          description="Requires Bearer token (401 if missing). product_id must "
                      "exist (404 otherwise). quantity must be at least 1 and "
                      "not exceed product stock (400 otherwise).")
def add_to_cart(item: CartItem, authorization: Optional[str] = Header(default=None)):
    # BUG B10: missing/invalid token is accepted
    user = get_user(authorization) or "anonymous"
    # BUG B09: product existence not checked
    # BUG B07: negative / zero quantity accepted
    # BUG B08: quantity above stock accepted
    cart = CARTS.setdefault(user, {})
    cart[item.product_id] = cart.get(item.product_id, 0) + item.quantity
    return {"message": "Added to cart", "cart": cart}


@app.delete("/cart/{product_id}", tags=["cart"],
            summary="Remove item from cart",
            description="Requires Bearer token. Returns 404 if the item is not in the cart.")
def remove_from_cart(product_id: int, authorization: Optional[str] = Header(default=None)):
    user = get_user(authorization)
    if not user:
        raise HTTPException(status_code=401, detail="Unauthorized")
    # BUG B11: always returns 200 even if item is not in cart
    CARTS.get(user, {}).pop(product_id, None)
    return {"message": "Removed from cart"}


# ---------- orders ----------
@app.post("/orders", status_code=201, tags=["orders"],
          summary="Create order from cart",
          description="Requires Bearer token. Returns 400 if the cart is empty. "
                      "Total must equal sum of price x quantity for all items.")
def create_order(authorization: Optional[str] = Header(default=None)):
    user = get_user(authorization)
    if not user:
        raise HTTPException(status_code=401, detail="Unauthorized")
    cart = CARTS.get(user, {})
    # BUG B12: empty cart is allowed
    # BUG B13: total ignores quantity
    total = sum(PRODUCTS[pid]["price"] for pid in cart if pid in PRODUCTS)
    order_id = uuid.uuid4().hex[:8]
    ORDERS[order_id] = {"order_id": order_id, "user": user,
                        "items": cart, "total": total, "status": "created"}
    CARTS[user] = {}
    return ORDERS[order_id]


@app.get("/orders/{order_id}", tags=["orders"],
         summary="Get order",
         description="Requires Bearer token. Users can only view their own orders "
                     "(403 otherwise). Returns 404 if order does not exist.")
def get_order(order_id: str, authorization: Optional[str] = Header(default=None)):
    user = get_user(authorization)
    if not user:
        raise HTTPException(status_code=401, detail="Unauthorized")
    order = ORDERS.get(order_id)
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    # BUG B14: no ownership check, any user can read any order
    return order


# ---------- helper for repeatable test runs ----------
@app.post("/reset", include_in_schema=False)
def reset():
    TOKENS.clear()
    CARTS.clear()
    ORDERS.clear()
    return {"status": "reset"}
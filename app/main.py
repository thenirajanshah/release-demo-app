import os
import random
import time
import uuid

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from pydantic import BaseModel, Field

VERSION = os.getenv("APP_VERSION", "dev")
ERROR_RATE = float(os.getenv("ERROR_RATE", "0"))                  # 0.0 - 1.0
ARTIFICIAL_LATENCY_MS = int(os.getenv("ARTIFICIAL_LATENCY_MS", "0"))

app = FastAPI(title="Order Service", version=VERSION)

# ---------- Metrics ----------
REQUESTS = Counter(
    "http_requests_total", "Total HTTP requests", ["method", "route", "status"]
)
LATENCY = Histogram(
    "http_request_duration_seconds",
    "Request latency in seconds",
    ["route"],
    buckets=[0.05, 0.1, 0.25, 0.5, 1, 2, 5],
)
ORDERS_PLACED = Counter("orders_placed_total", "Orders successfully placed")

# ---------- In-memory data ----------
PRODUCTS = {
    1: {"id": 1, "name": "Wireless Mouse", "price": 799.0, "stock": 100},
    2: {"id": 2, "name": "Mechanical Keyboard", "price": 3499.0, "stock": 50},
    3: {"id": 3, "name": "USB-C Hub", "price": 1299.0, "stock": 75},
}
ORDERS: dict[str, dict] = {}


class OrderRequest(BaseModel):
    product_id: int
    quantity: int = Field(gt=0, le=10)


# ---------- Middleware: metrics + fault injection ----------
@app.middleware("http")
async def observe(request: Request, call_next):
    start = time.perf_counter()
    path = request.url.path
    is_business_call = path.startswith("/api/")

    # Fault injection only touches business endpoints, never /health or /metrics
    if is_business_call:
        if ARTIFICIAL_LATENCY_MS:
            time.sleep(ARTIFICIAL_LATENCY_MS / 1000)
        if random.random() < ERROR_RATE:
            response = JSONResponse({"detail": "injected failure"}, status_code=500)
        else:
            response = await call_next(request)
    else:
        response = await call_next(request)

    route_obj = request.scope.get("route")
    route = route_obj.path if route_obj else path
    REQUESTS.labels(request.method, route, str(response.status_code)).inc()
    LATENCY.labels(route).observe(time.perf_counter() - start)
    return response


# ---------- Platform endpoints ----------
@app.get("/health")
def health():
    return {"status": "UP", "version": VERSION}

@app.get("/")
def root():
    return {"service": "order-service", "version": VERSION, "docs": "/docs"}

@app.get("/")
def root():
    return {"service": "order-service", "version": VERSION, "docs": "/docs"}


@app.get("/metrics")
def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


# ---------- Business endpoints ----------
@app.get("/api/products")
def list_products():
    return list(PRODUCTS.values())


@app.get("/api/products/{product_id}")
def get_product(product_id: int):
    product = PRODUCTS.get(product_id)
    if not product:
        raise HTTPException(status_code=404, detail="product not found")
    return product


@app.post("/api/orders", status_code=201)
def create_order(req: OrderRequest):
    product = PRODUCTS.get(req.product_id)
    if not product:
        raise HTTPException(status_code=404, detail="product not found")
    if product["stock"] < req.quantity:
        raise HTTPException(status_code=409, detail="insufficient stock")

    product["stock"] -= req.quantity
    order = {
        "id": str(uuid.uuid4()),
        "product_id": req.product_id,
        "quantity": req.quantity,
        "total": round(product["price"] * req.quantity, 2),
        "status": "CONFIRMED",
    }
    ORDERS[order["id"]] = order
    ORDERS_PLACED.inc()
    return order


@app.get("/api/orders/{order_id}")
def get_order(order_id: str):
    order = ORDERS.get(order_id)
    if not order:
        raise HTTPException(status_code=404, detail="order not found")
    return order
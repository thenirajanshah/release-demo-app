from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health():
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "UP"


def test_list_products():
    r = client.get("/api/products")
    assert r.status_code == 200
    assert len(r.json()) >= 1


def test_place_and_fetch_order():
    r = client.post("/api/orders", json={"product_id": 1, "quantity": 2})
    assert r.status_code == 201
    order = r.json()
    assert order["total"] == 1598.0

    r2 = client.get(f"/api/orders/{order['id']}")
    assert r2.status_code == 200
    assert r2.json()["id"] == order["id"]


def test_unknown_product_returns_404():
    r = client.post("/api/orders", json={"product_id": 999, "quantity": 1})
    assert r.status_code == 404


def test_insufficient_stock_returns_409():
    r = client.post("/api/orders", json={"product_id": 2, "quantity": 10})
    assert r.status_code == 201  # stock is 50, so this passes
    for _ in range(4):
        client.post("/api/orders", json={"product_id": 2, "quantity": 10})
    r = client.post("/api/orders", json={"product_id": 2, "quantity": 10})
    assert r.status_code == 409


def test_metrics_endpoint_exposes_counters():
    client.get("/health")
    r = client.get("/metrics")
    assert r.status_code == 200
    assert "http_requests_total" in r.text
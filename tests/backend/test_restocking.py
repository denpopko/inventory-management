"""
Tests for restocking API endpoints.
"""
import pytest

import main


@pytest.fixture(autouse=True)
def clear_restock_orders():
    """Submitted orders live in module-level memory; reset so tests stay independent."""
    main.restock_orders.clear()
    yield
    main.restock_orders.clear()


def _forecast(client, sku):
    return next(f for f in client.get("/api/demand").json() if f["item_sku"] == sku)


class TestRestockingEndpoints:
    """Test suite for restocking order endpoints."""

    def test_demand_forecasts_include_cost_and_lead_time(self, client):
        """Test that demand forecasts carry unit cost and lead time."""
        for forecast in client.get("/api/demand").json():
            assert isinstance(forecast["unit_cost"], (int, float))
            assert forecast["unit_cost"] > 0
            assert isinstance(forecast["lead_time_days"], int)
            assert forecast["lead_time_days"] > 0

    def test_get_restock_orders_empty(self, client):
        """Test that no orders are returned before any are submitted."""
        response = client.get("/api/restocking/orders")
        assert response.status_code == 200
        assert response.json() == []

    def test_create_restock_order(self, client):
        """Test submitting a valid order."""
        fast = _forecast(client, "GSK-203")
        slow = _forecast(client, "MTR-304")
        payload = {
            "budget": 10000,
            "items": [
                {"item_sku": "GSK-203", "quantity": 100},
                {"item_sku": "MTR-304", "quantity": 2},
            ],
        }
        response = client.post("/api/restocking/orders", json=payload)
        assert response.status_code == 201

        order = response.json()
        expected_total = 100 * fast["unit_cost"] + 2 * slow["unit_cost"]
        assert abs(order["total_cost"] - expected_total) < 0.01
        # Order lead time is the slowest item, not the sum
        assert order["lead_time_days"] == max(fast["lead_time_days"], slow["lead_time_days"])
        assert order["status"] == "Submitted"
        assert order["order_number"].startswith("RST-")
        assert len(order["items"]) == 2
        assert len(order["expected_delivery_date"]) == 10

    def test_create_restock_order_uses_server_prices(self, client):
        """Test that unit cost comes from server data, not the client."""
        payload = {
            "budget": 10000,
            "items": [{"item_sku": "GSK-203", "quantity": 1, "unit_cost": 0.01}],
        }
        order = client.post("/api/restocking/orders", json=payload).json()
        assert order["items"][0]["unit_cost"] == _forecast(client, "GSK-203")["unit_cost"]

    def test_create_restock_order_empty_items(self, client):
        """Test that an order without items is rejected."""
        response = client.post("/api/restocking/orders", json={"budget": 1000, "items": []})
        assert response.status_code == 400
        assert "detail" in response.json()

    def test_create_restock_order_unknown_sku(self, client):
        """Test that an unknown SKU is rejected."""
        payload = {"budget": 1000, "items": [{"item_sku": "NOPE-999", "quantity": 1}]}
        response = client.post("/api/restocking/orders", json=payload)
        assert response.status_code == 400
        assert "unknown sku" in response.json()["detail"].lower()

    def test_create_restock_order_invalid_quantity(self, client):
        """Test that a non-positive quantity is rejected."""
        payload = {"budget": 1000, "items": [{"item_sku": "GSK-203", "quantity": 0}]}
        response = client.post("/api/restocking/orders", json=payload)
        assert response.status_code == 400

    def test_create_restock_order_over_budget(self, client):
        """Test that an order above the budget is rejected and not stored."""
        payload = {"budget": 10, "items": [{"item_sku": "MTR-304", "quantity": 5}]}
        response = client.post("/api/restocking/orders", json=payload)
        assert response.status_code == 400
        assert "budget" in response.json()["detail"].lower()
        assert client.get("/api/restocking/orders").json() == []

    def test_get_restock_orders_newest_first(self, client):
        """Test that submitted orders are listed newest first."""
        for qty in (1, 2):
            payload = {"budget": 10000, "items": [{"item_sku": "GSK-203", "quantity": qty}]}
            assert client.post("/api/restocking/orders", json=payload).status_code == 201

        orders = client.get("/api/restocking/orders").json()
        assert len(orders) == 2
        assert orders[0]["items"][0]["quantity"] == 2
        assert orders[1]["items"][0]["quantity"] == 1

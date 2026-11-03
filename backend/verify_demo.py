import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
tmp = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = f"sqlite:///{tmp}/scia.db"
os.environ["RUNTIME_DIR"] = f"{tmp}/runtime"
os.environ["AI_PROVIDER"] = "mock"
os.environ["MOCK_RPA"] = "true"

from fastapi.testclient import TestClient

from app.main import app


def main() -> None:
    with TestClient(app) as client:
        overview = client.get("/api/dashboard/overview")
        assert overview.status_code == 200, overview.text
        body = overview.json()
        assert body["supplier_count"] == 128
        assert body["material_count"] == 1284
        assert body["purchase_order_count"] == 532
        assert body["inventory_risk_count"] == 36
        assert body["logistics_exception_count"] == 18
        assert body["high_risk_alerts"] == 5
        assert body["medium_risk_alerts"] == 13
        assert body["pending_work_orders"] == 18
        assert body["today_rpa_tasks"] == 12
        assert len(body["trend"]) == 7
        assert body["high_risk_events"]

        prices = client.get("/api/price-monitor", params={"keyword": "RM-205"})
        assert prices.status_code == 200, prices.text
        row = prices.json()["items"][0]
        assert row["material_code"] == "RM-205"
        assert row["material_name"] == "电子控制模组"
        assert row["current_price"] == 108.6
        assert row["previous_price"] == 100
        assert abs(row["change_ratio"] - 0.086) < 0.0001
        assert row["supplier_name"] == "华南电子科技有限公司"
        assert row["risk_level"] == "中风险"
        detail = client.get(f"/api/price-monitor/{row['id']}")
        assert detail.status_code == 200
        assert detail.json()["history"][-1]["price"] == 108.6

        inventory = client.get("/api/inventory", params={"keyword": "RM-102"})
        assert inventory.status_code == 200, inventory.text
        item = inventory.json()["items"][0]
        assert item["current_qty"] == 120
        assert item["safety_qty"] == 200
        assert item["available_days"] == 4
        assert item["lead_time_days"] == 6
        assert item["risk_level"] == "高风险"
        inv_detail = client.get(f"/api/inventory/{item['id']}")
        assert inv_detail.status_code == 200, inv_detail.text
        alert_id = inv_detail.json()["alert"]["id"]

        analysis = client.post(f"/api/alerts/{alert_id}/analyze")
        assert analysis.status_code == 200, analysis.text
        assert analysis.json()["risk_level"] == "HIGH"
        assert "2天" in analysis.json()["summary"] or "2 天" in analysis.json()["summary"] or "供应缺口" in analysis.json()["summary"]

        created = client.post("/api/work-orders", json={"alert_id": alert_id, "department": "仓储部", "owner": "供应链负责人", "opinion": "先确认交期"})
        assert created.status_code == 200, created.text
        assert created.json()["code"] == "WO-20261102-001"
        assert created.json()["status"] == "待处理"

        orders = client.get("/api/purchase-orders", params={"keyword": "PO-20261101-001"})
        assert orders.status_code == 200, orders.text
        assert orders.json()["items"][0]["status"] == "延期"

        logistics = client.get("/api/logistics", params={"keyword": "LOG-20261102-001"})
        assert logistics.status_code == 200, logistics.text
        assert logistics.json()["items"][0]["stale_hours"] == 56

        rules = client.get("/api/settings/rules")
        assert rules.status_code == 200
        updated = client.put("/api/settings/rules", json={"rules": {"price_mid_ratio": 9}})
        assert updated.status_code == 200, updated.text
        again = client.get("/api/price-monitor", params={"keyword": "RM-205"}).json()["items"][0]
        assert again["risk_level"] == "正常"
        restored = client.put("/api/settings/rules", json={"rules": {"price_mid_ratio": 5}})
        assert restored.status_code == 200, restored.text
        back = client.get("/api/price-monitor", params={"keyword": "RM-205"}).json()["items"][0]
        assert back["risk_level"] == "中风险"

        before = client.get("/api/alerts").json()["summary"]["total"]
        task = client.post("/api/rpa/tasks", json={"task_type": "COLLECT_INVENTORY", "trigger_mode": "手动"})
        assert task.status_code == 200, task.text
        ran = client.post(f"/api/rpa/tasks/{task.json()['id']}/mock-run")
        assert ran.status_code == 200, ran.text
        assert ran.json()["task"]["status"] == "成功"
        assert ran.json()["files"][0]["records"] == 1284
        after = client.get("/api/alerts", params={"page_size": 5}).json()
        assert after["summary"]["total"] == before + 1

        missing = client.get("/api/purchase-orders/does-not-exist")
        assert missing.status_code == 404
        print("VERIFY_OK")


if __name__ == "__main__":
    main()

from __future__ import annotations

import importlib.util
import os
import unittest
from pathlib import Path

try:
    import flask  # noqa: F401
    import sqlalchemy  # noqa: F401

    HAS_FLASK_STACK = True
except ImportError:
    HAS_FLASK_STACK = False


def _load_service_module(module_name: str, filename: str):
    path = Path(__file__).resolve().parents[1] / "app" / "services" / filename
    spec = importlib.util.spec_from_file_location(module_name, path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


if HAS_FLASK_STACK:
    from app.services.pii import mask_pii_text
    from app.services.stats_verify import evaluate_before_after
    from app.services.taxonomy import (
        clean_transcript,
        enrich_analysis,
        rule_tag,
        safety_hit_terms,
    )
else:
    _pii = _load_service_module("_test_pii", "pii.py")
    _stats = _load_service_module("_test_stats_verify", "stats_verify.py")
    _tax = _load_service_module("_test_taxonomy", "taxonomy.py")
    mask_pii_text = _pii.mask_pii_text
    evaluate_before_after = _stats.evaluate_before_after
    clean_transcript = _tax.clean_transcript
    enrich_analysis = _tax.enrich_analysis
    rule_tag = _tax.rule_tag
    safety_hit_terms = _tax.safety_hit_terms


class TestPiiMasking(unittest.TestCase):
    def test_masks_phone_id_email_and_order_no(self) -> None:
        raw = (
            "客户手机13812345678，身份证44010119900101123X，"
            "邮箱test.user@example.com，订单号：202612090012345678，"
            "快递单号 SF1234567890123。"
        )
        masked, count, hit_types = mask_pii_text(raw)
        self.assertNotIn("13812345678", masked)
        self.assertIn("138****5678", masked)
        self.assertNotIn("44010119900101123X", masked)
        self.assertNotIn("test.user@example.com", masked)
        self.assertNotIn("202612090012345678", masked)
        self.assertNotIn("SF1234567890123", masked)
        self.assertGreaterEqual(count, 5)
        self.assertIn("phone", hit_types)
        self.assertIn("id_card", hit_types)
        self.assertIn("email", hit_types)
        self.assertIn("order_no", hit_types)

    def test_leaves_normal_complaint_text_unchanged(self) -> None:
        raw = "小熊电饭煲煮饭30分钟后内胆涂层轻微脱落，申请换货。"
        masked, count, hit_types = mask_pii_text(raw)
        self.assertEqual(masked, raw)
        self.assertEqual(count, 0)
        self.assertEqual(hit_types, [])


class TestStatsVerification(unittest.TestCase):
    def test_detects_significant_drop(self) -> None:
        weeks = [
            {"week": "2026-09-07", "count": 20},
            {"week": "2026-09-14", "count": 22},
            {"week": "2026-09-21", "count": 18},
            {"week": "2026-09-28", "count": 5},
            {"week": "2026-10-05", "count": 4},
            {"week": "2026-10-12", "count": 6},
        ]
        result = evaluate_before_after(weeks, "2026-09-28")
        self.assertTrue(result["enough_data"])
        self.assertEqual(result["before_weeks"], 3)
        self.assertEqual(result["after_weeks"], 3)
        self.assertEqual(result["before_avg"], 20.0)
        self.assertEqual(result["after_avg"], 5.0)
        self.assertEqual(result["change_pct"], -75.0)
        self.assertTrue(result["significant"])
        self.assertLess(result["p_value"], 0.01)
        self.assertIn("显著下降", result["verdict"])

    def test_insufficient_data_when_less_than_two_weeks(self) -> None:
        weeks = [{"week": "2026-09-07", "count": 10}]
        result = evaluate_before_after(weeks, "2026-10-01")
        self.assertFalse(result["enough_data"])
        self.assertFalse(result["significant"])
        self.assertIsNone(result["p_value"])
        self.assertIn("不足", result["verdict"])


class TestTaxonomyAndSafetyRules(unittest.TestCase):
    def test_safety_hit_terms_and_p0_override(self) -> None:
        text = "刚插上电源就冒烟，还有一股焦糊味，差点起火了！"
        hits = safety_hit_terms(text)
        self.assertIn("冒烟", hits)
        self.assertIn("起火", hits)

        enriched = enrich_analysis(
            text,
            {"severity": 1, "voc_type": "T3"},
            category_l3="电饭煲",
        )
        self.assertTrue(enriched["is_safety"])
        self.assertEqual(enriched["voc_type"], "T6")
        self.assertEqual(enriched["severity"], 4)
        self.assertTrue(enriched["owner_dept"])

    def test_clean_transcript_strips_br_and_html(self) -> None:
        raw = "客服：您好<br>用户：豆浆机通电不转，<b>底盘发热严重</b>。"
        raw_out, cleaned, turns = clean_transcript(raw)
        self.assertEqual(raw_out, raw)
        self.assertIn("豆浆机通电不转", cleaned)
        self.assertNotIn("<br>", cleaned)
        self.assertNotIn("<b>", cleaned)
        self.assertEqual(turns, 2)

    def test_rule_tag_sets_attribution_basis(self) -> None:
        res = rule_tag(
            "这款空气炸锅用了一周炸篮涂层掉皮严重，建议更换。",
            category_l3="空气炸锅",
        )
        self.assertEqual(res["production_stage"], "原材料")
        self.assertEqual(res["attribution_confidence"], "高")
        self.assertTrue(res["attribution_basis"])


@unittest.skipUnless(HAS_FLASK_STACK, "Flask/SQLAlchemy 未在当前本地环境安装，请在项目虚拟环境或服务器运行集成测试")
class TestFlaskIntegration(unittest.TestCase):
    def setUp(self) -> None:
        os.environ["DATABASE_URL"] = "sqlite:///:memory:"
        os.environ["AUTH_ENABLED"] = "true"
        os.environ["SECRET_KEY"] = "test-secret-key"
        from app import create_app

        self.app = create_app()
        self.client = self.app.test_client()

    def _login(self, username: str, password: str) -> str:
        resp = self.client.post(
            "/api/auth/login",
            json={"username": username, "password": password},
        )
        self.assertEqual(resp.status_code, 200)
        return resp.get_json()["token"]

    def test_auth_rbac_and_rules_crud(self) -> None:
        # Unauthenticated write should be blocked when AUTH_ENABLED=true
        resp = self.client.put("/api/rules/safety_words", json={"value": ["冒烟"]})
        self.assertEqual(resp.status_code, 401)

        # Dept user cannot edit rules
        dept_token = self._login("rd", "rd123456")
        resp = self.client.put(
            "/api/rules/safety_words",
            headers={"Authorization": f"Bearer {dept_token}"},
            json={"value": ["冒烟"]},
        )
        self.assertEqual(resp.status_code, 403)

        # Admin can read, update, and reset rules
        admin_token = self._login("admin", "admin123456")
        headers = {"Authorization": f"Bearer {admin_token}"}
        resp = self.client.get("/api/rules", headers=headers)
        self.assertEqual(resp.status_code, 200)
        self.assertIn("safety_words", resp.get_json()["items"])

        resp = self.client.put(
            "/api/rules/safety_words",
            headers=headers,
            json={"value": ["冒烟", "起火", "测试安全词"]},
        )
        self.assertEqual(resp.status_code, 200)
        self.assertIn("测试安全词", resp.get_json()["item"]["value"])

        resp = self.client.post("/api/rules/safety_words/reset", headers=headers)
        self.assertEqual(resp.status_code, 200)

    def test_sales_metrics_and_campaign_review(self) -> None:
        admin_token = self._login("admin", "admin123456")
        headers = {"Authorization": f"Bearer {admin_token}"}

        resp = self.client.post(
            "/api/metrics/sales",
            headers=headers,
            json={
                "period": "2026-10",
                "category_l3": "电饭煲",
                "order_count": 10000,
                "gmv": 1990000,
            },
        )
        self.assertEqual(resp.status_code, 201)

        resp = self.client.get("/api/metrics/complaint-rate?period=2026-10", headers=headers)
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(len(resp.get_json()["items"]) >= 1)

        resp = self.client.post(
            "/api/metrics/campaigns",
            headers=headers,
            json={
                "name": "双十一大促",
                "start_date": "2026-10-20",
                "end_date": "2026-11-11",
                "category_l3": "电饭煲",
                "planned_orders": 5000,
            },
        )
        self.assertEqual(resp.status_code, 201)
        camp_id = resp.get_json()["item"]["id"]

        resp = self.client.get(f"/api/metrics/campaigns/{camp_id}/review", headers=headers)
        self.assertEqual(resp.status_code, 200)
        self.assertIn("summary", resp.get_json())


if __name__ == "__main__":
    unittest.main()

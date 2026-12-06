"""烧窑、见证试片与合格票领域的单元测试。"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from clay_mold.core import load_json, verify_package  # noqa: E402
from clay_mold.kiln import (  # noqa: E402
    QualityLedger,
    audit_kilns,
    build_inspection_plans,
    evaluate_certificate,
    run_inspection_day,
    witness_material_desk,
)
from clay_mold.kiln_render import (  # noqa: E402
    render_certificate_html,
    render_desk_html,
    render_inspection_html,
)


class KilnCertificateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.package_path = ROOT / "examples" / "package.json"
        cls.pkg = load_json(cls.package_path)
        cls.base_dir = cls.package_path.parent

    def test_kiln_and_coupon_chain_registrations_verify(self) -> None:
        # 既有通用链校验仍然通过（新增 6 段：2 窑 + 4 试片）。
        report = verify_package(self.pkg, self.base_dir)
        self.assertTrue(report["fingerprints_ok"])
        kinds = [(e["kind"], e["subject_id"]) for e in self.pkg["chain"]]
        self.assertIn(("kiln_firing", "KILN-A"), kinds)
        self.assertIn(("kiln_firing", "KILN-B"), kinds)
        for coupon_id in ("SW-A-BOTH", "SW-A-1", "SW-A-1-ALT", "SW-B-1"):
            self.assertIn(("witness_coupon", coupon_id), kinds)

        audit = audit_kilns(self.pkg)
        self.assertTrue(audit["complete"], [c["code"] for c in audit["checks"]
                                            if c["severity"] == "error"])
        self.assertEqual(audit["error_count"], 0)

    def test_material_desk_only_lists_chain_covered_pieces(self) -> None:
        desk = witness_material_desk(self.pkg)
        ids = {a["artifact_id"]: a for a in desk["chain_covered_artifacts"]}
        self.assertTrue(all(a["chain_covered"] for a in desk["chain_covered_artifacts"]))
        # 同外形库存件被登记但不随订单发货。
        self.assertFalse(ids["ART-A-STOCK-TWIN"]["shippable"])
        # 同外形组内两件真实层位不同。
        self.assertNotEqual(ids["ART-A-1"]["layer_id"], ids["ART-A-2"]["layer_id"])
        coupons = {c["coupon_id"]: c for c in desk["witness_coupons"]}
        self.assertTrue(all(c["chain_registered"] for c in desk["witness_coupons"]))
        self.assertEqual(coupons["SW-A-BOTH"]["scope"], "batch")
        self.assertEqual(coupons["SW-A-1"]["scope"], "single")

    def test_legal_single_piece_certificate_consumes_one_coupon_and_releases(self) -> None:
        ledger = QualityLedger()
        result = evaluate_certificate(
            self.pkg, "ORD-KILN-B", "single", "SW-B-1", ["ART-B-1"],
            ledger, tested_at="13:30")
        self.assertEqual(result["status"], "certified")
        self.assertEqual(result["certificate_ids"], ["CERT-ART-B-1"])
        self.assertEqual(result["released_artifact_ids"], ["ART-B-1"])
        self.assertEqual(ledger.consumed_coupons["SW-B-1"]["mode"], "single")
        self.assertIn("ART-B-1", ledger.released_artifacts)
        # 实测值原样采纳。
        self.assertEqual(result["measurements"][0]["measured_strength_mpa"], 55.1)
        html = render_certificate_html(result, "t")
        self.assertIn("CERT-ART-B-1", html)

    def test_legal_batch_certificate_covers_whole_order(self) -> None:
        ledger = QualityLedger()
        result = evaluate_certificate(
            self.pkg, "ORD-KILN-A", "batch", "SW-A-BOTH",
            ["ART-A-1", "ART-A-2"], ledger, tested_at="13:40")
        self.assertEqual(result["status"], "certified")
        self.assertEqual(set(result["released_artifact_ids"]), {"ART-A-1", "ART-A-2"})
        self.assertEqual(list(ledger.consumed_coupons), ["SW-A-BOTH"])

    def test_swap_coupon_layer_with_same_measurements_is_blocked(self) -> None:
        # 实测完全不动，只把见证片换成另一真实层位的同外形货对应试片。
        result = evaluate_certificate(
            self.pkg, "ORD-KILN-A", "single", "SW-A-1-ALT", ["ART-A-1"],
            QualityLedger(), tested_at="13:55")
        self.assertEqual(result["status"], "blocked")
        codes = {c["code"] for c in result["checks"] if c["severity"] == "error"}
        self.assertIn("WITNESS_CROSS_LAYER_LOOKALIKE", codes)
        self.assertIn("SINGLE_COUPON_SCOPE_MISMATCH", codes)
        # 阻断时不发票、不放实物。
        self.assertEqual(result["certificate_ids"], [])
        self.assertEqual(result["released_artifact_ids"], [])

    def test_stress_direction_record_change_alone_is_blocked(self) -> None:
        result = evaluate_certificate(
            self.pkg, "ORD-KILN-A", "single", "SW-A-1", ["ART-A-1"],
            QualityLedger(), tested_at="13:55",
            stress_override={"ART-A-1": "lateral"})
        self.assertEqual(result["status"], "blocked")
        codes = {c["code"] for c in result["checks"] if c["severity"] == "error"}
        self.assertIn("STRESS_DIRECTION_TAMPERED", codes)
        self.assertIn("CABINET_READING_BELOW_BASELINE", codes)

    def test_consumed_coupon_cannot_be_broken_by_second_shift(self) -> None:
        ledger = QualityLedger()
        first = evaluate_certificate(
            self.pkg, "ORD-KILN-B", "single", "SW-B-1", ["ART-B-1"],
            ledger, tested_at="13:30")
        self.assertEqual(first["status"], "certified")
        second = evaluate_certificate(
            self.pkg, "ORD-KILN-B", "single", "SW-B-1", ["ART-B-1"],
            ledger, tested_at="14:05")
        self.assertEqual(second["status"], "blocked")
        self.assertIn("WITNESS_ALREADY_CONSUMED",
                      {c["code"] for c in second["checks"] if c["severity"] == "error"})
        # 重复办理不会产生第二张票，实物集合不变。
        self.assertEqual(len(ledger.certificates), 1)
        self.assertEqual(ledger.released(), ["ART-B-1"])

    def test_batch_coupon_cannot_underwrite_single_piece_test(self) -> None:
        result = evaluate_certificate(
            self.pkg, "ORD-KILN-A", "single", "SW-A-BOTH", ["ART-A-1"],
            QualityLedger(), tested_at="13:50")
        self.assertEqual(result["status"], "blocked")
        self.assertIn("SINGLE_REQUIRES_SINGLE_COUPON",
                      {c["code"] for c in result["checks"] if c["severity"] == "error"})

    def test_single_coupon_cannot_run_partial_batch(self) -> None:
        result = evaluate_certificate(
            self.pkg, "ORD-KILN-A", "batch", "SW-A-1", ["ART-A-1", "ART-A-2"],
            QualityLedger(), tested_at="13:40")
        self.assertEqual(result["status"], "blocked")
        codes = {c["code"] for c in result["checks"] if c["severity"] == "error"}
        self.assertIn("BATCH_REQUIRES_BATCH_COUPON", codes)

    def test_deadline_miss_is_blocked(self) -> None:
        result = evaluate_certificate(
            self.pkg, "ORD-KILN-B", "single", "SW-B-1", ["ART-B-1"],
            QualityLedger(), tested_at="13:45")
        self.assertEqual(result["status"], "blocked")
        self.assertIn("CERT_DEADLINE_MISSED",
                      {c["code"] for c in result["checks"] if c["severity"] == "error"})

    def test_dry_run_does_not_consume_coupon_or_issue_certificate(self) -> None:
        ledger = QualityLedger()
        result = evaluate_certificate(
            self.pkg, "ORD-KILN-B", "single", "SW-B-1", ["ART-B-1"],
            ledger, tested_at="13:30", dry_run=True)
        self.assertEqual(result["status"], "certified")
        self.assertTrue(result["dry_run"])
        self.assertEqual(ledger.consumed_coupons, {})
        self.assertEqual(ledger.certificates, {})
        self.assertEqual(ledger.released(), [])

    def test_inspection_day_releases_b_and_one_a_with_pending_ticket(self) -> None:
        plans = build_inspection_plans(self.pkg)
        by_id = {p["plan_id"]: p for p in plans}
        # 先做甲整批：乙错过 13:40。
        self.assertFalse(by_id["plan-batch-a-first"]["feasible"])
        self.assertFalse(by_id["plan-batch-a-first"]["jobs"][1]["meets_deadline"])
        # 先乙单件再甲整批：闸门都过，但超出检测员一次窗口能力。
        self.assertFalse(by_id["plan-batch-b-then-a"]["feasible"])
        self.assertFalse(by_id["plan-batch-b-then-a"]["within_inspector_capacity"])
        # 先乙单件再逐件验甲一件：唯一可行。
        self.assertTrue(by_id["plan-split-singles"]["feasible"])

        day = run_inspection_day(self.pkg)
        self.assertEqual(day["recommended_plan_id"], "plan-split-singles")
        self.assertEqual(day["released_artifact_ids"], ["ART-A-1", "ART-B-1"])
        pending = {p["artifact_id"]: p for p in day["pending_certificates"]}
        self.assertEqual(pending["ART-A-2"]["status"], "pending")
        self.assertIsNone(pending["ART-A-2"]["ticket"])
        self.assertEqual(pending["ART-A-1"]["ticket"], "CERT-ART-A-1")
        states = {c["coupon_id"]: c["state"] for c in day["remaining_coupons"]}
        self.assertEqual(states, {
            "SW-A-BOTH": "intact",
            "SW-A-1": "consumed",
            "SW-A-1-ALT": "intact",
            "SW-B-1": "consumed",
        })
        html = render_inspection_html(day, "t")
        self.assertIn("plan-split-singles", html)
        self.assertIn("ART-A-2", html)

    def test_rendered_desk_and_certificate_html_are_offline_documents(self) -> None:
        desk = witness_material_desk(self.pkg)
        desk_html = render_desk_html(desk, "材料台")
        self.assertIn("SW-A-1-ALT", desk_html)
        self.assertIn("ART-A-STOCK-TWIN", desk_html)
        ledger = QualityLedger()
        result = evaluate_certificate(
            self.pkg, "ORD-KILN-B", "single", "SW-B-1", ["ART-B-1"],
            ledger, tested_at="13:30")
        cert_html = render_certificate_html(result, "合格票")
        self.assertTrue(cert_html.lstrip().startswith("<!doctype html>"))
        self.assertIn("55.1", cert_html)


if __name__ == "__main__":
    unittest.main(verbosity=2)

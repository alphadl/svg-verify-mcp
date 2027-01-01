"""Offline review of chart checks, diagnostic proposals and accepted native edits."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from lxml import html

from svg_verify.repair_report import write


class RepairReportTests(unittest.TestCase):
    def report(self, **row):
        with TemporaryDirectory() as tmp:
            out = Path(tmp) / "review"
            write(out, row, {})
            self.assertEqual(row, json.loads((out / "report.json").read_bytes()))
            return html.fromstring((out / "report.html").read_text("utf-8"))

    def test_chart_review_keeps_contract_failures_visible(self):
        checks = [dict(status="pass", message="Native label matches.")] * 14
        mismatch = dict(status="review", message="Vertical bar is off scale.", id="sales",
                        expected_y=[10, 60], measured_y=[30, 60])
        chart = dict(status="review", checks=checks + [mismatch], protected=[1, 2],
                     paint_links=[{}], scope="No OCR or inferred data.")
        doc = self.report(operation="repair", status="needs_review", chart=chart,
                          chart_after=chart, deliverable=False, proposed=4,
                          proposals_by_type=dict(geometry=2, layout=1, data_moves_held=3),
                          fallback_reason="Could not isolate the repairs.")
        text = doc.text_content()
        for label in ("Chart consistency", "No OCR", "Review needed", "sales",
                      "Expected Y [10, 60]", "Measured Y [30, 60]", "Data moves held",
                      "encoded value", "Could not isolate the repairs.", "JSON for all checks"):
            self.assertIn(label, text)
        self.assertEqual(text.count("Vertical bar is off scale."), 1)
        self.assertEqual(len(doc.xpath("//li")), 12)
        self.assertEqual(doc.xpath('//dt[text()="Delivery"]/../dd/text()'), ["Held"])

    def test_advisory_is_not_an_accepted_edit(self):
        doc = self.report(operation="diagnose", status="ready", chart=dict(status="unknown"),
                          suggestions=[dict(attr="transform", kind="text", advisory=True, id="Q1",
                                            reason="Shift label.", value="translate(-3 0)")])
        text = doc.text_content()
        for label in ("No applicable checks", "No changes were applied", "Manual review only",
                      "Shift label.", "translate(-3 0)", "Native label position"):
            self.assertIn(label, text)
        self.assertNotIn("Object changes", text)

    def test_path_label_and_local_evidence(self):
        evidence = dict(before=1001, after=12, changed=10, matched_regressions=0,
                        near_regressions=0, text_touched=False, passed=True)
        edits = [dict(kind="rect", attr="fill", value="#abcdef")] * 16 + [
            dict(kind="path", attr="insert", reason="Missing rule.",
                 value={"d":"M2 5H80", "stroke":"#559944", "stroke-width":"2"},
                 evidence={"inkscape":evidence, "librsvg":evidence}),
            dict(kind="text", attr="transform", reason="Moved label.", value="translate(2 3)")]
        doc = self.report(operation="repair", status="ready", edits=edits)
        for label in ("New path", "M2 5H80", "Stroke width", "#559944", "Moved label.",
                      "translate(2 3)", "Error before", "1,001", "Near match losses",
                      "inkscape", "librsvg", "JSON for all changes"):
            self.assertIn(label, doc.text_content())

    def test_escape_chart_proposals_and_evidence(self):
        payload = '</h3><img src="x" onerror="bad"><script>bad()</script><svg/>'
        doc = self.report(status="needs_review", chart=dict(status="pass", scope=payload,
                          checks=[dict(id=payload, status="pass", message=payload)]),
                          chart_after=dict(status="review", checks=[dict(status="review", message="Check axis.")]),
                          fallback_reason=payload, proposed_mae={payload:3.2},
                          suggestions=[dict(reason=payload, attr="insert", value={"d":payload})],
                          edits=[dict(attr="transform", kind="text", value=payload,
                                      evidence={payload:dict(after=payload)})])
        self.assertFalse(doc.xpath("//script|//svg|//img|//*[@onerror]"))
        self.assertGreaterEqual(doc.text_content().count(payload), 9)
        self.assertIn("Check axis.", doc.text_content())

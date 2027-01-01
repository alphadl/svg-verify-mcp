"""Negative controls that can pass an appearance-only or a locality-only check."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless
from unittest.mock import patch
import json
import shutil

from svg_verify import core
from svg_verify.model import SVGError, edit, parse, sha
from svg_verify.proof import _alternate, verify_handoff
from svg_verify.render import RenderError, version

ROOT = Path(__file__).resolve().parents[1]
PRICE = (ROOT / "examples" / "price.svg").read_bytes()
PRICE_ARGS = dict(target="price", op="text", value="$1,299", box=[15, 45, 270, 124])
CHIP = (b'<svg xmlns="http://www.w3.org/2000/svg" width="100" height="90">'
        b'<rect id="chip" x="20" y="20" width="40" height="40" fill="#ff0000"/></svg>')
BLUE = CHIP.replace(b"#ff0000", b"#0000ff")
CHIP_ARGS = dict(target="chip", op="fill", value="#0000ff", box=[18, 18, 62, 62])


def cross_check():
    try:
        version("librsvg")
    except RenderError:
        return False
    return True


def clipped(width):
    slot = (f'<defs><clipPath id="slot"><rect x="15" y="45" width="{width}" '
            'height="80"/></clipPath></defs><g clip-path="url(#slot)"><text id="price"')
    return PRICE.replace(b'<text id="price"', slot.encode()).replace(b"$99</text>", b"$99</text></g>")


class HandoffInputTests(TestCase):
    def test_wrong_value_lost_target_and_replaced_object_fail_before_export(self):
        wrong = PRICE.replace(b"$99", b"$1,999")
        missing = PRICE.replace(b"$99", b"$1,299").replace(b'id="price"', b'id="other"')
        disguised = BLUE.replace(b"<rect", b"<circle")
        with patch("svg_verify.core.export_plain") as exporter:
            for src, candidate, args in ((PRICE, wrong, PRICE_ARGS), (PRICE, missing, PRICE_ARGS),
                                         (CHIP, disguised, CHIP_ARGS)):
                result = verify_handoff(src, candidate, **args)
                self.assertEqual(result["checks"]["requested_content"], "failed")
                self.assertFalse(result["deliverable"])
            exporter.assert_not_called()

    def test_external_edit_keeps_plain_text_metadata(self):
        source = CHIP.replace(b"<rect", b"<metadata>Keep this</metadata><rect")
        with patch("svg_verify.core.export_plain") as exporter:
            result = verify_handoff(source, BLUE, **CHIP_ARGS)
            self.assertEqual(result["checks"]["requested_content"], "failed")
            self.assertIn("metadata", result["reasons"][0])
            exporter.assert_not_called()

    def test_followup_changes_one_digit_in_the_same_script(self):
        for script in ("0123456789", "０１２３４５６７８９", "٠١٢٣٤٥٦٧٨٩"):
            self.assertEqual(_alternate("text", script + " 元"), script[:-1] + script[8] + " 元")

    def test_shared_instance_keeps_nested_references_protected(self):
        svg = (b'<svg xmlns="http://www.w3.org/2000/svg" width="40" height="40">'
               b'<defs><g id="shape"><rect id="nested" width="20" height="20" '
               b'fill="#ff0000"/></g></defs><use id="target" href="#shape"/>'
               b'<use href="#nested" x="20"/></svg>')
        with self.assertRaisesRegex(SVGError, "Nested IDs"):
            edit(parse(svg), "target", "fill", "#0000ff", "#ff0000")


@skipUnless(shutil.which("inkscape"), "requires Inkscape")
class ProofTests(TestCase):
    def setUp(self):
        self.cross = cross_check()

    def test_visible_price_intent_and_original_preserved(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "report"
            r = verify_handoff(PRICE, PRICE.replace(b"$99", b"$1,299"), out=path,
                               cross=self.cross, **PRICE_ARGS)
            self.assertEqual(r["status"], "ready", r)
            self.assertTrue(r["deliverable"])
            self.assertEqual(set(r["checks"].values()), {"ready"})
            self.assertEqual(len(r["engines"]), 1 + self.cross)
            for stats in r["engines"].values():
                self.assertEqual(stats["visibility"]["missing_pixels"], 0)
                self.assertGreater(stats["reedit_inside"], 0)
                self.assertEqual(stats["reedit_outside"], 0)
                self.assertEqual(stats["reedit_export_drift"], 0)
                self.assertEqual(stats["reedit_expected_mismatch"], 0)
            candidate = (path / "candidate.svg").read_bytes()
            self.assertEqual(sha(candidate), r["candidate_sha256"])
            self.assertIn("$1,299", parse(candidate).texts())
            self.assertNotEqual(sha(candidate), r["reedit_sha256"])
            self.assertEqual(r["source_sha256"], sha(PRICE))
            self.assertEqual(json.loads((path / "report.json").read_bytes())["checks"], r["checks"])

    def test_clipped_last_digit_has_no_counterfactual_signal(self):
        r = core.run(clipped(130), operation="probe", cross=self.cross, **PRICE_ARGS)
        self.assertEqual(r["status"], "failed", r)
        self.assertTrue(r["export_verified"])
        self.assertEqual(r["checks"]["visibility"], "failed")
        self.assertEqual(r["checks"]["reedit"], "failed")
        self.assertFalse(r["deliverable"])
        for stats in r["engines"].values():
            self.assertEqual(stats["outside"], 0)
            self.assertGreater(stats["visibility"]["missing_pixels"], 0)
            self.assertEqual(stats["reedit_inside"], 0)
        clear = core.run(clipped(230), operation="probe", cross=self.cross, **PRICE_ARGS)
        self.assertTrue(clear["deliverable"], clear)

    def test_occluded_middle_glyph_fails_even_with_visible_last_digit(self):
        data = PRICE.replace(b"</svg>", b'<rect x="93" y="45" width="28" height="78" fill="red"/></svg>')
        r = core.run(data, operation="probe", cross=self.cross, **PRICE_ARGS)
        self.assertEqual(r["checks"]["visibility"], "failed", r)
        self.assertEqual(r["checks"]["reedit"], "ready")
        for stats in r["engines"].values():
            self.assertGreater(stats["visibility"]["missing_pixels"], 0)
            self.assertGreater(stats["reedit_inside"], 0)

    def test_inline_span_keeps_surrounding_text_layout(self):
        original = PRICE.replace(b'id="price"', b"").replace(b"$99", b'X<tspan id="price">$99</tspan>!')
        # Keep the advance of the inline run fixed. A longer run can move
        # the trailing exclamation mark outside the approved price region.
        original = original.replace(b'font-family="sans-serif"', b'font-family="DejaVu Sans Mono"')
        args = dict(PRICE_ARGS, value="$79")
        r = core.run(original, operation="probe", cross=self.cross, **args)
        self.assertTrue(r["deliverable"], r)
        for stats in r["engines"].values():
            self.assertEqual(stats["outside"], 0)
            self.assertEqual(stats["visibility"]["missing_pixels"], 0)
            self.assertGreater(stats["reedit_inside"], 0)

    def test_inline_span_cannot_push_punctuation_outside_region(self):
        original = PRICE.replace(b'id="price"', b"").replace(b"$99", b'X<tspan id="price">$99</tspan>!')
        original = original.replace(b'font-family="sans-serif"', b'font-family="DejaVu Sans Mono"')
        # The replacement fits inside this box. The following punctuation moves
        # past its right edge. The first frame must be rejected on both engines.
        args = dict(PRICE_ARGS, box=[15,45,249,124])
        r = core.run(original, operation="probe", cross=self.cross, **args)
        self.assertEqual(r["checks"]["locality"], "failed", r)
        self.assertFalse(r["deliverable"])
        for stats in r["engines"].values():
            self.assertGreater(stats["outside"], 0)

    def test_appearance_identical_overlay_cannot_be_handed_off(self):
        with TemporaryDirectory() as folder:
            for width in (40, 20):
                layer = (f'<rect x="20" y="20" width="{width}" height="40" fill="#0000ff"/></svg>').encode()
                # Even the requested property is present. Only a behavioral
                # check exposes the complete or partial covering rectangle.
                covered = BLUE.replace(b"</svg>", layer)
                path = Path(folder) / str(width)
                r = verify_handoff(CHIP, covered, out=path, cross=self.cross, **CHIP_ARGS)
                self.assertTrue(r["export_verified"])
                self.assertEqual(r["checks"]["requested_content"], "ready")
                self.assertEqual(r["checks"]["reedit"], "failed")
                self.assertFalse((path / "candidate.svg").exists())
                for stats in r["engines"].values():
                    self.assertEqual(stats["expected_mismatch"], 0)
                    self.assertEqual(stats["reedit_inside"], (40 - width)*40)
                    self.assertEqual(stats["reedit_expected_mismatch"], width*40)
            good = verify_handoff(CHIP, BLUE, cross=self.cross, **CHIP_ARGS)
            self.assertTrue(good["deliverable"], good)

    def test_renderer_failure_never_approves_without_second_evidence(self):
        with patch("svg_verify.proof._repeat", side_effect=RenderError("missing renderer")):
            result = verify_handoff(CHIP, BLUE, **CHIP_ARGS)
            self.assertFalse(result["deliverable"])
            self.assertEqual(result["checks"]["reedit"], "needs_review")
            self.assertEqual(result["status"], "needs_review")

    def test_discovered_id_is_bound_to_original_bytes(self):
        from svg_verify.targets import prepare
        raw = CHIP.replace(b' id="chip"', b"")
        working, discovery = prepare(raw, cross=self.cross)
        args = {**CHIP_ARGS, "target": discovery["targets"][0]["id"]}
        probe = core.run(raw, operation="probe", cross=self.cross, **args)
        self.assertTrue(probe["deliverable"], probe)
        self.assertEqual(probe["source_sha256"], sha(raw))
        self.assertEqual(probe["working_sha256"], sha(working))
        stale = core.run(raw+b"\n", operation="probe", **args)
        self.assertEqual(stale["status"], "failed")
        self.assertFalse(stale["deliverable"])
        for key in ("source_sha256", "working_sha256"):
            tampered = {**discovery, key: "0"*64}
            with patch("svg_verify.targets.prepare", return_value=(working, tampered)):
                invalid = core.run(raw, operation="probe", **args)
                self.assertEqual(invalid["status"], "failed")
                self.assertFalse(invalid["deliverable"])

    def test_growing_text_over_another_label_requires_review(self):
        data = PRICE.replace(b'<text id="price"',
                             b'<text id="other" x="135" y="89" fill="red">Other</text><text id="price"')
        result = verify_handoff(data, data.replace(b"$99", b"$1,299"), cross=self.cross, **PRICE_ARGS)
        self.assertEqual(result["overlapping_label"], "other")
        self.assertEqual(result["checks"]["visibility"], "needs_review")
        self.assertFalse(result["deliverable"])

    def test_second_edit_must_reopen_without_drift(self):
        # An untouched primary export cannot mask a broken second export.
        broken = BLUE.replace(b"#0000ff", b"#ffff00").replace(b'width="40"', b'width="39"')
        with patch("svg_verify.core.export_plain", side_effect=[BLUE, broken]):
            result = core.run(CHIP, operation="probe", **CHIP_ARGS)
        self.assertEqual(result["checks"]["export"], "ready")
        self.assertEqual(result["checks"]["reedit"], "failed")
        self.assertGreater(result["engines"]["inkscape"]["reedit_export_drift"], 0)
        self.assertFalse(result["deliverable"])

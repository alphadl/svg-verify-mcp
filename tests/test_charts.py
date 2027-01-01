"""Chart controls with fixed, hand-measured page bounds and real renderer probes."""
from pathlib import Path
import shutil
import unittest

from svg_verify import charts
from svg_verify.model import parse, SVGError
from svg_verify.targets import prepare

CHART = b'''<svg xmlns="http://www.w3.org/2000/svg" width="240" height="180">
<g id="bars" fill="#185aad">
<rect id="first" x="50" y="90" width="20" height="30"/>
<rect id="second" x="100" y="60" width="20" height="60"/>
<rect id="third" x="150" y="30" width="20" height="90"/>
</g>
<g id="legend"><rect x="195" y="10" width="20" height="9" fill="#185aad"/></g>
<g id="axis" font-size="9">
<text x="15" y="30">90</text>
<text x="15" y="60">60</text>
<text x="15" y="90">30</text>
<text x="15" y="120">0</text>
</g>
<g id="value-labels" font-size="9">
<text id="a" x="55" y="87">30</text>
<text id="b" x="105" y="57">60</text>
<text id="c" x="155" y="27">90</text>
</g></svg>'''
FACTS = {"labels":{"a":"30","b":"60"}, "bars":{"first":30,"third":90},
         "zero_y":120,"pixels_per_unit":1}
BOXES = {2:[49,89,71,121], 3:[99,59,121,121], 4:[149,29,171,121], 6:[194,9,216,20],
         8:[14,22,26,31], 9:[14,52,26,61], 10:[14,82,26,91], 11:[14,112,21,121],
         13:[54,79,66,88], 14:[104,49,116,58], 15:[154,19,166,28]}


def targets(data=CHART):
    nodes = list(parse(data).root.iter())
    return [dict(index=i, id=nodes[i].get("id", f"local-{i}"), generated="id" not in nodes[i].attrib,
                 kind="text" if i>=8 else "rect", text=nodes[i].text, box=box.copy(),
                 fill=nodes[i].get("fill", "#185aad"), stroke="none")
            for i,box in BOXES.items()]


class ChartTests(unittest.TestCase):
    def test_structure_and_contract(self):
        a = charts.analyze(CHART,targets(),FACTS)
        self.assertTrue(a["detected"])
        self.assertEqual(a["status"], "pass")
        self.assertEqual(a["protected"], [2,3,4,6])
        self.assertTrue({"tick_order", "tick_spacing", "bar_value_order",
                         "contract_label","contract_bar","legend_links"}
                        <= {c["code"] for c in a["checks"]})

    def test_contract_rejects_wrong_and_missing_facts(self):
        for contract, finding in [
                ({"labels":{"a":"20"}}, "contract_label"),
                ({"labels":{"absent":"30"}}, "contract_label"),
                ({"labels":{"local-8":"90"}}, "contract_label"),
                (dict(FACTS, bars={"first":25}), "contract_bar"),
                (dict(FACTS, bars={"first":-30}), "contract_bar"),
                (dict(FACTS, bars={"a":30}), "contract_bar"),
                (dict(FACTS, zero_y=132), "contract_bar")]:
            with self.subTest(contract=contract):
                result = charts.analyze(CHART, targets(), contract)
                self.assertIn(finding, [c["code"] for c in result["checks"] if c["status"] == "review"])

    def test_missing_or_malformed_contract_is_not_approval(self):
        self.assertEqual(charts.analyze(CHART, [])["status"], "unknown")
        self.assertEqual(charts.analyze(CHART, [], FACTS)["status"], "review")
        for contract in [None, {}, {"labels":{}}, {"labels":{"x":1}}, {"bars":{"a":20}},
                         dict(FACTS, bars={"first":True}), dict(FACTS, tolerance_px=-1),
                         dict(FACTS, pixels_per_unit=0), dict(FACTS, zero_y=float("nan")),
                         dict(FACTS, unknown_field=True)]:
            if contract is None:
                continue
            with self.subTest(contract=contract), self.assertRaises(SVGError):
                charts.analyze(CHART, targets(), contract)

    def test_tick_order_spacing_and_label_assignment(self):
        good = charts.analyze(CHART,targets())
        for i, prop, value, code in [
                (9, "text", "90", "tick_order"), (9,"box",[14,60,26,69], "tick_spacing"),
                (13,"text","85","bar_value_order"), (15,"box",[94,19,106,28],"bar_label_alignment")]:
            with self.subTest(code=code):
                rows = targets()
                next(row for row in rows if row["index"] == i)[prop] = value
                bad = charts.analyze(CHART,rows)
                self.assertEqual(bad["status"],"review")
                self.assertIn(code, charts.regressions(good,bad))
        self.assertEqual(charts.regressions(good,good), [])
        self.assertIn("bar_baseline",charts.regressions(good,charts.analyze(CHART, [])))

    def test_legend_color_edits_are_atomic(self):
        initial = charts.analyze(CHART, targets())
        edits = [dict(index=i,attr="fill",value="#abcdef") for i in (2,3,4,6)]
        self.assertEqual(charts.filter_paints(initial,edits), edits)
        self.assertEqual(charts.filter_paints(initial,edits[:-1]), [])
        self.assertEqual(charts.filter_paints(initial,edits[-1:]), [])
        self.assertEqual(charts.filter_paints(initial,[{"attr":"insert"}]), [{"attr":"insert"}])
        changed = CHART.replace(b'height="9" fill="#185aad"',b'height="9" fill="#abcdef"')
        self.assertIn("legend_links",charts.regressions(initial,charts.analyze(changed,targets(changed))))

    def test_numbers_and_off_page_bounds(self):
        self.assertEqual(charts._number("−10 525.0%"),-10525)
        for value in ("1,2","3.1 million","H1 2026","1 2","1e1000"):
            self.assertIsNone(charts._number(value))
        rows = targets()
        rows[0]["box"][1] = 0
        self.assertEqual(charts.analyze(CHART,rows,FACTS)["status"],"review")

    @unittest.skipUnless(shutil.which("inkscape"), "needs Inkscape")
    def test_real_bounds_and_generated_ids(self):
        _, d = prepare(CHART)
        self.assertEqual(d["status"],"ready")
        a = charts.analyze(CHART,d["targets"],FACTS)
        self.assertEqual(a["status"],"pass", a)
        demo = Path(__file__).resolve().parents[1] / "examples" / "repair.svg"
        _, doc = prepare(demo.read_bytes())
        synthetic = charts.analyze(demo.read_bytes(),doc["targets"])
        self.assertEqual(len(synthetic["paint_links"]),2)
        locked = {t["id"] for t in doc["targets"] if t["index"] in synthetic["protected"]}
        self.assertIn("current-04", locked)
        self.assertNotIn("cap-06", locked)

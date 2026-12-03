"""Offline unit tests of the engine's pure parts (no AxisVM, no COM calls): parsers, the ops -> shorthand translation,
arc geometry, project memory files. Run with the setup's Python (it has comtypes, which the modules import):

  %LOCALAPPDATA%\\NextraAxisVM\\venv\\Scripts\\python.exe -m unittest discover -s test/unit -v
"""
import math
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "engine"))

from nextra_axisvm import comkit, core, edit, memory, ops  # noqa: E402
from nextra_axisvm.core import NxError  # noqa: E402


class Handles(unittest.TestCase):
    def test_parse_handle(self):
        self.assertEqual(core.parse_handle("l3"), ("l", [3]))
        self.assertEqual(core.parse_handle("l3-l5"), ("l", [3, 4, 5]))
        self.assertEqual(core.parse_handle("d2-4"), ("d", [2, 3, 4]))
        self.assertIsNone(core.parse_handle("l3-n5"))       # mixed kinds are not a range
        self.assertIsNone(core.parse_handle("type:beam"))
        self.assertIsNone(core.parse_handle(""))

    def test_edit_handles(self):
        self.assertEqual(edit.handles(["l1", "l4-6"], "l"), [1, 4, 5, 6])
        self.assertIsNone(edit.handles(["l1", "d2"], "l"))

    def test_ranges_round_trip(self):
        self.assertEqual(core.ranges([1, 2, 3, 7, 9, 10], "l"), "l1-l3 l7 l9-l10")
        ids = []
        for t in core.ranges([1, 2, 3, 7, 9, 10], "l").split():
            ids += core.parse_handle(t)[1]
        self.assertEqual(ids, [1, 2, 3, 7, 9, 10])


class Shorthand(unittest.TestCase):
    def test_split_kv(self):
        self.assertEqual(edit.split_kv("0,0,0 6,0,0 sec=IPE 300 mat=S 235"),
                         (["0,0,0", "6,0,0"], {"sec": "IPE 300", "mat": "S 235"}))

    def test_parse_list(self):
        self.assertEqual(edit.parse_list("0,6,12"), [0.0, 6.0, 12.0])
        self.assertEqual(edit.parse_list("0:6:24"), [0.0, 6.0, 12.0, 18.0, 24.0])
        self.assertEqual(edit.parse_list("24:-6:0"), [24.0, 18.0, 12.0, 6.0, 0.0])
        with self.assertRaises(NxError):
            edit.parse_list("0:-6:24")

    def test_repeats(self):
        self.assertEqual(edit.repeats({}, 1.0), [(0.0, 0.0, 0.0)])
        self.assertEqual(edit.repeats({"@": "x=0:6:12 y=0,5"}, 1.0),
                         [(0.0, 0.0, 0.0), (6.0, 0.0, 0.0), (12.0, 0.0, 0.0), (0.0, 5.0, 0.0), (6.0, 5.0, 0.0), (12.0, 5.0, 0.0)])
        self.assertEqual(edit.repeats({"@": "z=0,300"}, 0.001), [(0.0, 0.0, 0.0), (0.0, 0.0, 0.3)])

    def test_positions(self):
        self.assertAlmostEqual(edit._pos("0.25", 6.0, "at"), 1.5)
        self.assertAlmostEqual(edit._pos("2.4m", 6.0, "at"), 2.4)
        with self.assertRaises(NxError):
            edit._pos("7m", 6.0, "at")


class Ops(unittest.TestCase):
    """Every ops function becomes exactly one shorthand line (live equality with edit is a regress step)."""

    def test_to_lines(self):
        calls = [
            {"fn": "beam", "args": {"points": [[0, 0, 3], [6, 0, 3]], "sec": "IPE 300", "mat": "S 235"}},
            {"fn": "line_load", "targets": ["$1"], "args": {"case": "Q", "qz": -5}},
            {"fn": "member_point_load", "targets": ["l1"], "args": {"case": "Q", "at": 0.5, "fz": -10}},
            {"fn": "partial_load", "targets": ["l1"], "args": {"case": "Q", "qz": -2, "qz_end": -6, "from": 0.25, "to": 0.75}},
            {"fn": "arc", "args": {"points": [[0, 0, 0], [3, 0, 1.5], [6, 0, 0]], "sec": "IPE 300", "mat": "S 235"}},
            {"fn": "copy", "targets": ["l1-l4", "d1"], "args": {"dx": 6, "copies": 3}},
            {"fn": "mirror", "targets": ["l1"], "args": {"plane": "y=-3"}},
            {"fn": "move", "targets": ["n7"], "args": {"dz": 0.5}},
            {"fn": "design", "targets": ["l1-l4"], "args": {"material": "timber", "kz": 0.7, "braced": True}},
            {"fn": "auto_combinations", "args": {"kinds": ["uls", "sls"]}},
            {"fn": "panel", "targets": ["l1-l4"]},
            {"fn": "panel_load", "args": {"case": "Q", "panel": 1, "pz": -5}},
            {"fn": "rigid", "targets": ["l3"]},
        ]
        self.assertEqual(ops.to_lines(calls), [
            "beam 0,0,3 6,0,3 sec=IPE 300 mat=S 235",
            "load Q $1 qz=-5",
            "load Q l1 at=0.5 fz=-10",
            "load Q l1 from=0.25 to=0.75 qz=-2..-6",
            "arc 0,0,0 3,0,1.5 6,0,0 sec=IPE 300 mat=S 235",
            "copy l1-l4 d1 dx=6 n=3",
            "mirror l1 y=-3",
            "move n7 dz=0.5",
            "design timber l1-l4 kz=0.7 braced",
            "combo auto uls sls",
            "panel l1-l4",
            "load Q p1 pz=-5",
            "rigid l3",
        ])

    def test_bad_args(self):
        with self.assertRaises(NxError):
            ops.to_lines([{"fn": "mirror", "targets": ["l1"], "args": {"plane": "w=3"}}])
        with self.assertRaises(NxError):
            ops.to_lines([{"fn": "arc", "args": {"points": [[0, 0, 0], [6, 0, 0]]}}])

    def test_every_word_has_an_op(self):
        names = {o.name for o in ops.MENU}
        for w in ("beam", "column", "rib", "truss", "slab", "wall", "shell", "membrane", "support", "release", "set", "case",
                  "combo", "select", "delete", "intersect", "arc", "move", "copy", "mirror", "design", "panel", "rigid"):
            self.assertIn(w, names)

    def test_elements_with_nodes(self):
        """elements {nodes:true} on a stand-in snapshot: boxes for lines, domains and every node; supports and selection."""
        class Snap:
            def __init__(self, model, loads=False):
                self.nodes = [None, (0, 0, 0), (0, 0, 4), (6, 0, 4), (6, 0, 0)]
                self.lines = [None, {"type": "beam", "n1": 1, "n2": 2, "sec": 1, "mat": 1},
                              {"type": "beam", "n1": 2, "n2": 3, "sec": 1, "mat": 1},
                              {"type": "edge", "n1": 1, "n2": 4, "sec": 0, "mat": 0}]
                self.domains = [None, {"type": "plate", "t": 0.2, "mat": 1, "poly": [1, 2, 3, 4]}]
                self.secs, self.mats, self.nsup = ["", "IPE 300"], ["", "S 235"], {1: [1]}

            def line_info(self, i):
                return 4.0, "vertical az0", (0, 0, 2)

        class Coll:
            def __init__(self, ids):
                self.ids = ids

            def GetSelectedItemIds(self):
                return (self.ids, 0)

        class Model:
            Lines, Domains, Nodes = Coll([2]), Coll([]), Coll([3])

        class S:
            model = Model()

        old = ops.Snapshot, ops._model_lists
        ops.Snapshot, ops._model_lists = Snap, lambda m: {"cases": ["G"]}
        try:
            r = core.Reply()
            ops.elements(S(), 100, r, True)
            import json
            out = json.loads(r.lines[-1])
        finally:
            ops.Snapshot, ops._model_lists = old
        by = {e["h"]: e for e in out["elements"]}
        self.assertEqual(sorted(by), ["d1", "l1", "l2", "n1", "n2", "n3", "n4"])       # the edge line is left out
        self.assertEqual(by["l2"]["box"], [[0, 0, 4], [6, 0, 4]])
        self.assertTrue(by["l2"]["selected"])
        self.assertEqual(by["d1"]["box"], [[0, 0, 0], [6, 0, 4]])
        self.assertEqual(by["d1"]["corners"], ["n1", "n2", "n3", "n4"])    # its own outline nodes, for supports on it
        self.assertEqual(by["l2"]["ends"], ["n2", "n3"])
        self.assertTrue(by["n1"]["supported"] and by["n3"]["selected"])
        self.assertNotIn("supported", by["n2"])
        self.assertEqual(out["total"], 7)
        self.assertEqual(out["model"], {"cases": ["G"]})

    def test_box(self):
        self.assertEqual(ops._box([(0, 0, 0), (4.123456, -1, 3)]), [[0, -1, 0], [4.1235, 0, 3]])
        self.assertIsNone(ops._box([None, None]))


class Arcs(unittest.TestCase):
    def test_arc_data(self):
        c, n, sweep = comkit.arc_data((0, 0, 0), (3, 0, 1.5), (6, 0, 0))
        R = math.dist((0, 0, 0), c)
        self.assertAlmostEqual(R, 3.75)
        self.assertAlmostEqual(R * sweep, 6.9547, places=4)      # the arc length AxisVM reports
        self.assertIsNone(comkit.arc_data((0, 0, 0), (1, 0, 0), (2, 0, 0)))

    def test_rotate_midpoint(self):
        c, n, sweep = comkit.arc_data((0, 0, 0), (3, 0, 1.5), (6, 0, 0))
        u = [a - b for a, b in zip((0, 0, 0), c)]
        mid = [c[i] + v for i, v in enumerate(comkit._rotate(u, n, sweep / 2))]
        for a, b in zip(mid, (3, 0, 1.5)):
            self.assertAlmostEqual(a, b)


class ProjectMemory(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self._ud = memory.user_dir
        memory.user_dir = lambda: self.tmp

    def tearDown(self):
        memory.user_dir = self._ud

    def test_note_sections_and_follow(self):
        f = os.path.join(self.tmp, "Hall A.axs")
        memory.project_save(f, "assumptions", "EN 1990, CC2")
        memory.project_save(f, "Decisions", "beams IPE 300")
        memory.project_save(f, "Assumptions", "service class 1", replace=True)
        t = memory.project_text(f)
        self.assertIn("## Assumptions\n- service class 1", t)
        self.assertNotIn("CC2", t)
        self.assertRegex(t, r"- beams IPE 300 \(\d{4}-\d\d-\d\d\)")
        self.assertLess(t.index("## Assumptions"), t.index("## Decisions"))
        g = os.path.join(self.tmp, "Hall B.axs")
        self.assertIn("copied", memory.project_follow(f, g))
        self.assertIn("IPE 300", memory.project_text(g))
        with self.assertRaises(NxError):
            memory.project_save(f, "Colours", "red")

    def test_distinct_files_distinct_notes(self):
        self.assertNotEqual(memory.project_path(os.path.join(self.tmp, "a", "Model.axs")),
                            memory.project_path(os.path.join(self.tmp, "b", "Model.axs")))


if __name__ == "__main__":
    unittest.main()



class RunChecks(unittest.TestCase):
    """phase G5: checks on run code before it executes (no AxisVM needed)"""

    def test_blocks_another_axisvm_and_new_model(self):
        from nextra_axisvm.runtool import lint
        for code in ("from comtypes.client import CreateObject\napp2 = CreateObject('AxisVM.AxisVMApplication')",
                     "import win32com.client as w\nx = w.GetActiveObject('AxisVM.AxisVMApplication')",
                     "app.Models.New()"):
            self.assertIsNotNone(lint(code)[1], code)

    def test_warns_on_repeated_or_looped_analysis(self):
        from nextra_axisvm.runtool import lint
        w, b = lint("model.Calculation.LinearAnalysis(0)\nmodel.Calculation.LinearAnalysis(0)")
        self.assertIsNone(b)
        self.assertTrue(any("2 analysis calls" in x for x in w))
        w, _ = lint("for t in (0.2, 0.3):\n    model.Calculation.Buckling(p, 0)")
        self.assertTrue(any("inside a loop" in x for x in w))

    def test_quiet_on_ordinary_code(self):
        from nextra_axisvm.runtool import lint
        self.assertEqual(lint("n = model.Nodes.Count\nmodel.Calculation.LinearAnalysis(0)\nprint(n)"), ([], None))
        self.assertEqual(lint("def broken(:"), ([], None))     # a syntax error is left to exec's own report


class Nonlinear(unittest.TestCase):
    """nonlinear results: the load case maps to AxisVM's own result-case number, and displacements are read node by node
    (AxisVM 27's bulk read ignores the load level); fakes, no AxisVM needed"""

    class A:
        atLinearStatic, atNonLinearStatic, lbFalse = 0, 1, 0

    def test_result_case_found_by_load_case(self):
        from types import SimpleNamespace as NS
        from nextra_axisvm import results
        params = {1: 5, 2: 2}                                  # result case -> load case

        class R:
            LoadLevelCount = {(1, 1): 4, (1, 2): 10}
            def GetNonLinearAnalysisParameters(self, rc, rec):
                return [NS(LoadCase=params[rc]), 1] if rc in params else [None, -1]
        old = results._rec
        results._rec = lambda name, **kw: None
        try:
            self.assertEqual(results.nl_levels(NS(Results=R()), self.A, 2), (2, 10))
            self.assertEqual(results.nl_levels(NS(Results=R()), self.A, 7), (0, 0))
        finally:
            results._rec = old

    def test_nonlinear_displacements_per_node_at_the_level(self):
        from types import SimpleNamespace as NS
        from nextra_axisvm import results
        seen = []

        class D:
            def GetAllNodalDisplacementsByLoadCaseId(self, cid, lvl, at, wr):
                return [["bulk"], 3]
            def GetNodalDisplacementByLoadCaseId(self, i, cid, lvl, at, wr):
                seen.append((i, lvl)); return [NS(ex=0.001 * i * lvl), "Q", 2]
        vals, ok = results.nodal_displacements(D(), self.A, "LoadCaseId", 2, 10, 1, 3)
        self.assertTrue(ok)
        self.assertEqual([round(v.ex, 3) for v in vals], [0.01, 0.02, 0.03])
        self.assertEqual(seen, [(1, 10), (2, 10), (3, 10)])
        self.assertEqual(results.nodal_displacements(D(), self.A, "LoadCaseId", 2, 0, 0, 3), (["bulk"], True))


class TaskContext(unittest.TestCase):
    """phase G1: query {scope:'context'} from the skill's own grammar (no AxisVM needed)"""

    def test_rare_words_lead_and_the_budget_holds(self):
        if not memory.skill_dir():
            self.skipTest("no skill folder here")
        t = memory.context("timber beam design check", 1500)
        self.assertIn("design timber", t)
        self.assertLessEqual(len(t), 1500 + 400)        # the budget, plus the closing hint
        f = memory.context("two-bay steel frame with pinned feet and a slab", 4000)
        self.assertIn("support", f)
        self.assertIn("slab", f)

    def test_needs_words(self):
        with self.assertRaises(NxError):
            memory.context("the a of", 1000)


class DefineArity(unittest.TestCase):
    """phase G5: Define* argument counts from the type library (AxisVM 27: DefineAsTimberBeam takes 7, not the 5 a hint said)"""

    def test_wrong_count_warns_right_count_quiet(self):
        from nextra_axisvm.runtool import lint
        ar = {"DefineAsTimberBeam": {7: "IAxisVMLine.DefineAsTimberBeam(long MaterialIndex, …) -> long"}}
        w, b = lint("line.DefineAsTimberBeam(m, 1, 0.6, s, s)", ar)
        self.assertIsNone(b)
        self.assertTrue(any("5 arguments" in x and "wants 7" in x for x in w), w)
        self.assertEqual(lint("line.DefineAsTimberBeam(m, 1, 0.6, s, s, e, e)", ar), ([], None))
        self.assertEqual(lint("line.DefineAsTimberBeam(*a)", ar), ([], None))     # unpacked: not counted

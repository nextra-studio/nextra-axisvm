"""NextraAxisVM regression suite: drives a real AxisVM through the MCP bridge (same path as an AI app) and checks results.

  python test/regress.py                 # uses the only open AxisVM with the add-on (its model is REPLACED: use a test instance)
  python test/regress.py --instance 1234
  python test/regress.py --launch        # starts a separate AxisVM for the test

Every step prints PASS/FAIL; the exit code is the number of failures. Outputs go to test/out/.
"""
import json
import os
import re
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from nx import Client  # noqa: E402

OUT = os.path.join(ROOT, "test", "out")
os.makedirs(OUT, exist_ok=True)
sys.stdout.reconfigure(encoding="utf-8", errors="replace")     # check names contain ≈, ² …; cp1252 consoles
fails, steps, log = 0, 0, []


def check(name, cond, text=""):
    global fails, steps
    steps += 1
    ok = bool(cond)
    fails += 0 if ok else 1
    line = "%s %s" % ("PASS" if ok else "FAIL", name)
    print(line + ("" if ok else "\n      " + text.replace("\n", "\n      ")[:1500]), flush=True)
    log.append({"step": name, "ok": ok, "text": text[:4000]})


def num(pattern, text):
    m = re.search(pattern, text)
    return float(m.group(1)) if m else None


def main():
    env = {"NEXTRA_OPS": "1", "NEXTRA_NO_AUTOLOG": "1"}                                   # the ops tool is off the default tool list
    if "--launch" in sys.argv:
        env["NEXTRA_AXISVM_ALLOW_LAUNCH"] = "1"
    c = Client(env=env)
    call = lambda tool, args=None: c.call(tool, args or {})
    if "--launch" in sys.argv:
        t, _, e = call("edit", {"launch": True})
        check("launch AxisVM", not e and "pid" in t, t)
    elif "--instance" in sys.argv:
        t, _, e = call("query", {"instance": sys.argv[sys.argv.index("--instance") + 1], "scope": "instances"})
        check("bind instance", not e, t)
    # before each analysis the model is saved into test/out: AxisVM names a new model Model.axs in the last folder
    # used and the analysis saves there (the engine refuses when that file exists). X8 cannot save an empty model,
    # so the save comes after the first edit.
    new = lambda: call("edit", {"new": True})
    save = lambda: call("edit", {"save": os.path.join(OUT, "regress-%d.axs" % os.getpid())})   # another AxisVM may hold the last one
    t, _, e = call("edit", {"new": True})
    check("new model", not e, t)

    # ---- the shorthand example from shorthand.md
    ops = """use mat=S 235
sec COL = HEB 200
sec BM = IPE 300
column 0,0,0 0,0,3.5 sec=COL @ x=0:6:12 y=0,5
beam 0,0,3.5 12,0,3.5 sec=BM @ y=0,5
beam 0,0,3.5 0,5,3.5 sec=BM @ x=0:6:12
slab 0,0,3.5 12,0,3.5 12,5,3.5 0,5,3.5 t=0.2 mat=C30/37
support z=0 fixed
case G self
case Q
load Q d1 pz=-3
combo ULS = 1.35 G + 1.5 Q"""
    t, _, e = call("edit", {"ops": ops})
    check("frame shorthand applies fully", "ok: 12/12" in t, t)
    check("delta + checkpoint reported", "model delta" in t and "checkpoint c" in t, t)
    t, _, _ = call("query", {})
    check("summary counts", "nodal 6" in t and "plate 1" in t and "combinations 1" in t, t)
    t, _, _ = call("query", {"filter": "type:beam vertical"})
    check("filter columns", len([l for l in t.splitlines() if l.startswith("l")]) == 6, t)
    t, imgs, _ = call("view", {})
    check("view returns image with tags", imgs and "tagged:" in t, t)
    open(os.path.join(OUT, "view_frame.png"), "wb").write(imgs[0]) if imgs else None
    t, imgs, _ = call("view", {"focus": "C3:E5"})
    check("view zoom by cells", imgs and "focus C3:E5" in t, t)

    # ---- analysis and equilibrium
    save()
    t, _, e = call("edit", {"analyze": "linear"})
    check("linear analysis (auto mesh)", not e and "analysis done" in t, t)
    t, _, _ = call("query", {"scope": "results", "case": "G", "kind": "reactions"})
    rz = num(r"Rz (-?[\d.]+) kN", t)
    check("G reactions ≈ slab 294 + steel 29 kN", rz is not None and 300 < abs(rz) < 345, t)
    t, _, _ = call("query", {"scope": "results", "combo": "ULS"})
    rz = num(r"Rz (-?[\d.]+) kN", t)
    check("ULS reactions = 1.35 G + 1.5 x 3 x 60", rz is not None and abs(abs(rz) - 706.2) < 8, t)
    check("member + surface extremes", "max |My|" in t and "surface max |Mx|" in t, t)
    t, imgs, _ = call("view", {"combo": "ULS", "result": "deformed"})
    check("deformed shape image", imgs and "deformed shape" in t, t)
    open(os.path.join(OUT, "view_deformed.png"), "wb").write(imgs[0]) if imgs else None
    t, imgs, _ = call("view", {"target": "axisvm"})
    check("AxisVM window capture", bool(imgs), t)

    # ---- changes, partial failure, undo
    t, _, _ = call("edit", {"ops": "set l1 l2 sec=HEB 240\nbogus line"})
    check("partial apply reports failed line only", t.startswith("partial: 1/2") and "L2" in t, t)
    cp = re.search(r"checkpoint (c\d+)", t)
    t, _, _ = call("query", {"filter": "l1", "level": "list"})
    check("set changed section", "HEB 240" in t, t)
    t, _, e = call("undo", {"checkpoint": cp.group(1) if cp else "c1"})
    check("undo reverts", not e and "reverted" in t, t)
    t, _, _ = call("query", {"filter": "l1"})
    check("section back after undo", "HEB 200" in t, t)

    # ---- second model: releases, hole, nodal/line loads, line support, points
    new()
    ops2 = """units mm
use mat=S 355 sec=rect 200x400
beam 0,0,0 8000,0,0 start=hinge end=hinge
support 0,0,0 8000,0,0 pinned
case P
load P 4000,0,0 fz=-50
load P l1 l2 qz=-5"""
    t, _, e = call("edit", {"ops": ops2})
    check("mm units, parametric section, point load splits beam", "ok:" in t and "split" in t, t)
    save()
    t, _, e = call("edit", {"analyze": "linear"})
    t, _, _ = call("query", {"scope": "results", "case": "P", "kind": "reactions"})
    rz = num(r"Rz (-?[\d.]+) kN", t)
    check("simply supported: 50 + 5x8 = 90 kN", rz is not None and abs(abs(rz) - 90) < 0.5, t)
    t, _, _ = call("query", {"scope": "results", "case": "P", "kind": "forces"})
    my = num(r"max \|My\| = (-?[\d.]+)", t)
    check("max moment = PL/4 + qL²/8 = 100 + 40 = 140 kNm", my is not None and abs(abs(my) - 140) < 1.5, t)

    new()
    t, _, _ = call("edit", {"ops": "shell 0,0,0 6,0,0 6,4,0 0,4,0 t=0.25 mat=C25/30\nhole d1 2,1,0 3,1,0 3,2,0 2,2,0\nsupport l1 l2 l3 l4 pinned\ncase G self"})
    check("shell with hole + line supports", t.startswith("ok:") and "ls" in t, t)
    t, _, _ = call("query", {"filter": "d1", "level": "detail"})
    check("hole detected", "holes: 1" in t, t)

    # ---- catalog, api, docs, status, memory, run
    t, _, _ = call("query", {"scope": "catalog", "filter": "IPE 3*"})
    check("catalog search", "IPE 300" in t, t)
    t, _, _ = call("query", {"scope": "api", "filter": "IAxisVMLoads.AddNodalForce"})
    check("api exact signature + record", "RLoadNodalForce" in t and "Fz" in t, t)
    t, _, _ = call("query", {"scope": "docs", "filter": "shorthand#supports"})
    check("docs section", "support" in t.lower(), t)
    t, _, _ = call("query", {"scope": "status"})
    check("status", "idle" in t or "busy" in t, t)
    t, _, _ = call("memory", {"action": "list"})
    check("memory list", "your preferences" in t, t)
    t, _, e = call("run", {"code": "n, l, d = q('type:shell')\nprint('domains', d)\nprint(model.Domains.Item[d[0]].Area)"})
    check("run with helpers", not e and "domains [1]" in t, t)
    t, _, e = call("run", {"code": "x = model.Nodes.Count\ny = model.Nope"})
    check("run error shows failing line", e and ">   2|" in t, t)
    t, _, e = call("run", {"patch": [{"find": "model.Nope", "replace": "model.Lines.Count"}]})
    check("run patch fixes", not e, t)

    # ---- export / import round trip
    dxf = os.path.join(OUT, "roundtrip.dxf")
    t, _, e = call("edit", {"export": dxf})
    check("export dxf", not e and os.path.exists(dxf), t)
    new()
    t, _, e = call("edit", {"import": dxf, "import_options": {"unit": "m"}})
    check("import dxf", not e, t)
    t, _, _ = call("query", {})
    check("dxf geometry arrived", re.search(r"lines [1-9]", t) is not None, t)

    # ---- ops (typed functions for the assistant): the same model as the shorthand, batch = one undo step
    portal = """use mat=S 235
column 0,0,0 0,0,3.5 sec=HEB 200
column 6,0,0 6,0,3.5 sec=HEB 200
beam 0,0,3.5 6,0,3.5 sec=IPE 300
support n1 n3 fixed
case G self
load Q l3 qz=-5
combo ULS uls = 1.35 G + 1.5 Q"""
    new()
    call("edit", {"ops": portal})
    s_edit, _, _ = call("query", {"filter": "type:beam"})
    l_edit, _, _ = call("query", {"scope": "loads"})
    new()
    batch = [{"fn": "column", "args": {"points": [[0, 0, 0], [0, 0, 3.5]], "sec": "HEB 200", "mat": "S 235"}},
             {"fn": "column", "args": {"points": [[6, 0, 0], [6, 0, 3.5]], "sec": "HEB 200", "mat": "S 235"}},
             {"fn": "beam", "args": {"points": [[0, 0, 3.5], [6, 0, 3.5]], "sec": "IPE 300", "mat": "S 235"}},
             {"fn": "support", "targets": ["n1", "n3"], "args": {"kind": "fixed"}},
             {"fn": "case", "args": {"name": "G", "self_weight": True}},
             {"fn": "line_load", "targets": ["$3"], "args": {"case": "Q", "qz": -5}},
             {"fn": "combo", "args": {"name": "ULS", "type": "uls", "factors": {"G": 1.35, "Q": 1.5}}}]
    t, _, e = call("ops", {"action": "run", "calls": batch})
    check("ops batch: all calls, one checkpoint", not e and t.startswith("made all 7 calls") and t.count("checkpoint c") == 1, t)
    s_ops, _, _ = call("query", {"filter": "type:beam"})
    l_ops, _, _ = call("query", {"scope": "loads"})
    check("ops batch = the same model as edit shorthand", s_ops == s_edit and l_ops == l_edit, s_edit + "\n----\n" + s_ops)
    t, _, e = call("ops", {"action": "run", "calls": [{"fn": "case", "args": {"name": "W"}},
                                                      {"fn": "line_load", "targets": ["l3"], "args": {"case": "W", "qy": 1}}]})
    t, _, e = call("undo", {"steps": 1})
    l_undo, _, _ = call("query", {"scope": "loads"})
    check("undo reverts the whole ops batch", not e and l_undo == l_ops, l_undo)
    t, _, e = call("ops", {"action": "run", "calls": [{"fn": "delete", "targets": ["l1"]}, {"fn": "case", "args": {"name": "W"}}]})
    check("ops: delete refused in a batch", e and "cannot run in a batch" in t, t)
    t, _, e = call("ops", {"action": "run", "fn": "line_load", "targets": ["l99"], "args": {"case": "Q", "qz": -1}})
    check("ops: a failing single call changes nothing", e and "does not exist" in t and "checkpoint" not in t, t)
    save()
    t, _, e = call("ops", {"action": "run", "fn": "analyze"})
    t, _, _ = call("query", {"scope": "results", "case": "Q", "kind": "reactions"})
    rz = num(r"Rz (-?[\d.]+) kN", t)
    check("ops portal: Q reactions = 5 x 6 = 30 kN", rz is not None and abs(abs(rz) - 30) < 0.3, t)
    t, _, e = call("ops", {"action": "list"})
    check("ops list: slots + model lists", not e and '"slots"' in t and '"cases"' in t and "IPE 300" in t, t[:600])

    # ---- shorthand words added 2026-12-03 (ported from the Rhino import's verified COM calls), hand-checked
    ss = "use mat=S 235 sec=IPE 300\nbeam 0,0,0 6,0,0\nsupport n1 xyzrx\nsupport n2 yz\n"

    def reactions(ops, case="P"):
        new()
        t, _, e = call("edit", {"ops": ops})
        save()
        call("edit", {"analyze": "linear"})
        r_, _, _ = call("query", {"scope": "results", "case": case, "kind": "reactions"})
        return t, r_, [float(x) for x in re.findall(r"R \S+ \S+ (-?[\d.]+) kN", r_)]

    t, r_, rz = reactions(ss + "case P\nload P l1 fz=-10 at=0.25")
    check("member point load at 0.25 L: 7.5 / 2.5 kN", [abs(x) for x in rz] == [7.5, 2.5], t + r_)
    t, r_, rz = reactions(ss + "case P\nload P l1 qz=0..-6")
    check("trapezoid 0..6 kN/m: 6 / 12 kN", [abs(x) for x in rz] == [6, 12], t + r_)
    t, r_, rz = reactions(ss + "case P\nload P l1 qz=-5 from=0.25 to=0.75")
    check("partial 5 kN/m over the middle half: 7.5 / 7.5 kN", [abs(x) for x in rz] == [7.5, 7.5], t + r_)
    t, r_, rz = reactions("use mat=S 235 sec=IPE 300\nline 0,0,0 0,0,1\nbeam 6,0,0 0,0,0\nsupport 0,0,0 xyzrx\n"
                          "support 6,0,0 yz\ncase P\nload P l2 fz=-10 at=0.25")
    check("reversed member: position from its start (n3, x=6), named in the reply",
          "from n3" in t and [abs(x) for x in rz] == [2.5, 7.5], t + r_)
    new()
    call("edit", {"ops": "use mat=S 235 sec=IPE 300\nbeam 0,0,0 6,0,0\nsupport n1 fixed\nsupport n2 fixed\ncase T\nload T l1 dt=20"})
    save()
    call("edit", {"analyze": "linear"})
    t, _, _ = call("query", {"scope": "results", "case": "T", "kind": "forces"})
    nx = num(r"max \|Nx\| = (-?[\d.]+)", t)
    check("temperature dt=20 on a restrained IPE 300: N = E A a dT = 271 kN", nx is not None and abs(abs(nx) - 271.2) < 1, t)
    ez = []
    for a_ in ("z", "y"):
        new()
        call("edit", {"ops": "use mat=S 235 sec=IPE 300\nbeam 0,0,0 3,0,0 axis=%s\nsupport n1 fixed\ncase P\nload P n2 fz=-1" % a_})
        save()
        call("edit", {"analyze": "linear"})
        t, _, _ = call("query", {"scope": "results", "case": "P", "kind": "displacements", "filter": "n2"})
        ez.append(num(r"n2 ex \S+ ey \S+ ez (-?[\d.]+)", t))
    check("axis=y vs axis=z: weak/strong deflection = Iy/Iz = 13.8",
          all(ez) and 13 < abs(ez[1] / ez[0]) < 14.7, str(ez))
    new()
    t, _, e = call("edit", {"ops": ss + "group G permanent gamma=1.35 gamma_inf=1\n"
                                       "group Q incidental psi0=0.7 psi1=0.5 psi2=0.3 gamma=1.5\n"
                                       "case DL self group=G\ncase LL group=Q\nload LL l1 qz=-2\ncombo auto uls"})
    t2, _, _ = call("query", {"scope": "loads"})
    check("load groups + combo auto: AxisVM makes 1.35 DL + 1.5 LL", "generated" in t and "1.35 DL + 1.5 LL" in t2, t + t2)
    new()
    call("edit", {"ops": ss + "group G permanent gamma=1.35 gamma_inf=1\ngroup Q incidental psi0=0.7 psi1=0.5 psi2=0.3 gamma=1.5\n"
                              "case DL group=G\nload DL l1 qz=-2\ncase LL group=Q\nload LL l1 qz=-4\ncombo auto"})
    save()
    call("edit", {"analyze": "linear"})
    t, _, _ = call("query", {"scope": "results", "combo": "envelope:uls"})
    my = num(r"max \|My\|: l1 My: (-?[\d.]+)", t)
    check("ULS envelope: M = (1.35x2 + 1.5x4) x 36/8 = 39.15 kNm, with the governing combination",
          my is not None and abs(abs(my) - 39.15) < 0.05 and "[Co." in t, t)
    new()
    call("edit", {"ops": "use mat=S 235 sec=IPE 300\nbeam 0,0,0 0,0,0.3 0,0,0.6 0,0,0.9 0,0,1.2 0,0,1.5 0,0,1.8 0,0,2.1 "
                         "0,0,2.4 0,0,2.7 0,0,3\nsupport n1 fixed\ncase G self\ncase P\nload P n11 fz=-100"})
    save()
    t, _, e = call("edit", {"analyze": "vibration", "analysis_case": "G", "modes": 2})
    f1 = num(r"mode 1 ([\d.]+) Hz", t)
    check("vibration: 3 m IPE 300 cantilever f1 = 3.516/(2 pi L2) sqrt(EIz/m) = 10.8 Hz", f1 and abs(f1 - 10.78) < 0.3, t)
    t, _, e = call("edit", {"analyze": "buckling", "analysis_case": "P", "modes": 1})
    a1 = num(r"mode 1 ([\d.]+)", t)
    check("buckling: Ncr = pi2 EIz / (4 L2) = 347.6 kN, factor 3.476 for 100 kN", a1 and abs(a1 - 3.476) < 0.03, t)
    # ---- design utilisation (steel EN 1993 / timber EN 1995), surface envelopes, geometry words (2026-12-03)
    new()
    call("edit", {"ops": ss + "beam 0,3,0 4,3,0 sec=rect 160x360 mat=GL 24h\nsupport n3 xyzrx\nsupport n4 yz\n"
                              "case P\nload P l1 qz=-10\nload P l2 qz=-10\ndesign steel l1 braced\ndesign timber l2 braced"})
    save()
    call("edit", {"analyze": "linear"})
    t, _, e = call("query", {"scope": "results", "kind": "design"})
    us = num(r"steel l1 \(IPE 300\): ([\d.]+)", t)
    ut = num(r"timber l2 \(rect 160x360\): ([\d.]+)", t)
    check("steel design: braced IPE 300, 6 m, 10 kN/m: M / (Wpl fy) = 45 / 147.7 = 0.305", us and abs(us - 0.3047) < 0.003, t)
    check("timber design: GL 24h 160x360, 4 m, 10 kN/m: sm,d / (kmod kh fm,k / gM) = 5.79 / (0.8 x 1.052 x 24 / 1.25) = 0.358",
          ut and abs(ut - 0.358) < 0.004, t)
    d, _, _ = call("run", {"code": "print('ldc', model.LoadCases.LoadDurationClass[2], 'sc', model.Lines.Item[2].Timber_ServiceClass)"})
    check("timber kmod 0.8 is AxisVM's setting: case P medium-term (3), service class 2", "ldc 3 sc 2" in d, d)
    new()
    call("edit", {"ops": "use mat=S 235 sec=HEB 200\ncolumn 0,0,0 0,0,4\nsupport n1 xyzrz\nsupport n2 xy\ncase P\n"
                         "load P n2 fz=-500\ndesign steel l1"})
    save()
    call("edit", {"analyze": "linear"})
    t, _, e = call("query", {"scope": "results", "kind": "design"})
    ub = num(r"steel l1 \(HEB 200\): ([\d.]+)", t)
    check("steel design with buckling: pinned HEB 200, 4 m, 500 kN: curve c, chi 0.637, Nb,Rd 1168 kN -> 0.428",
          ub and abs(ub - 0.428) < 0.004, t)
    new()
    call("edit", {"ops": "slab 0,0,0 6,0,0 6,2,0 0,2,0 t=0.2 mat=C25/30\nsupport l2 l4 pinned\ncase G\ncase Q\n"
                         "load G d1 pz=-2\nload Q d1 pz=-4\ncombo ULS uls = 1.35 G + 1.5 Q"})
    save()
    call("edit", {"analyze": "linear", "mesh_size": 0.25})
    t, _, _ = call("query", {"scope": "results", "combo": "envelope:uls"})
    mx = num(r"Mx (-?[\d.]+) \[ULS\]", t)
    check("surface envelope: one-way slab m = 8.7 x 36 / 8 = 39.15 kNm/m (element centres, within 1 %)",
          mx is not None and abs(abs(mx) - 39.15) < 0.4, t)
    new()
    t, _, e = call("edit", {"ops": "use mat=S 235 sec=IPE 300\narc 0,0,0 3,0,1.5 6,0,0\ncopy l1 dy=5 n=2\nmirror l1 y=-3\n"
                                   "move l1 dz=1\narc 0,0,0 1,0,0 2,0,0"})
    GEO = ("for i in range(1, model.Lines.Count + 1):\n    p = kit.line_mid(model, i)\n"
           "    print('l%d %d %.4f %.3f %.3f %.3f' % (i, model.Lines.Item[i].GeomType, model.Lines.Item[i].Length, *p))")
    g, _, _ = call("run", {"code": GEO})
    want = {"l1": (6.9547, 3, 0, 2.5), "l2": (6.9547, 3, 5, 1.5), "l3": (6.9547, 3, 10, 1.5), "l4": (6.9547, 3, -6, 1.5)}
    got = {m_.group(1): tuple(float(x) for x in m_.groups()[2:])
           for m_ in re.finditer(r"(l\d+) (\d) ([\d.]+) (-?[\d.]+) (-?[\d.]+) (-?[\d.]+)", g)}
    check("arc R 3.75 m (L = 3.75 x 1.8546 = 6.955), copies at y 5 and 10, mirror at y -6, moved arc top at 2.5",
          all(k_ in got and all(abs(a_ - b_) < 2e-3 for a_, b_ in zip(got[k_], v)) for k_, v in want.items()), t + g)
    check("arc through three points on a line is refused before anything is made",
          "on one straight line" in t and "NOT clean" not in t.split("arc 0,0,0 1,0,0")[-1], t)
    new()
    call("edit", {"ops": "use mat=S 235 sec=IPE 300\narc 0,0,0 3,0,1.5 6,0,0\nslab 0,1,0 2,1,0 2,2,0 0,2,0 t=0.2 mat=C25/30\n"
                         "copy l1 dy=5\nmirror l2-l5 d1 x=10\ndesign steel l1"})
    q_edit, _, _ = call("query", {})
    new()
    t, _, e = call("ops", {"action": "run", "calls": [
        {"fn": "arc", "args": {"points": [[0, 0, 0], [3, 0, 1.5], [6, 0, 0]], "sec": "IPE 300", "mat": "S 235"}},
        {"fn": "slab", "args": {"corners": [[0, 1, 0], [2, 1, 0], [2, 2, 0], [0, 2, 0]], "t": 0.2, "mat": "C25/30"}},
        {"fn": "copy", "targets": ["l1"], "args": {"dy": 5}},
        {"fn": "mirror", "targets": ["l2-l5", "d1"], "args": {"plane": "x=10"}},
        {"fn": "design", "targets": ["l1"], "args": {"material": "steel"}}]})
    q_ops, _, _ = call("query", {})
    check("ops arc / copy / mirror / design = the same model as the shorthand", not e and q_ops == q_edit,
          q_edit + "\n----\n" + q_ops + "\n" + t)
    # ---- load panels and rigid bodies (2026-12-03, hand values; verified on AxisVM 27)
    new()
    t, _, e = call("edit", {"ops": "use mat=S 235 sec=IPE 300\nbeam 0,0,0 6,0,0\nbeam 6,0,0 6,4,0\nbeam 6,4,0 0,4,0\n"
                                   "beam 0,4,0 0,0,0\nsupport 0,0,0 6,0,0 6,4,0 0,4,0 pinned\ncase Q\npanel l1-l4\nload Q p1 pz=-5"})
    save()
    call("edit", {"analyze": "linear"})
    r, _, _ = call("query", {"scope": "results", "case": "Q", "kind": "reactions"})
    rz = num(r"Rz (-?[\d.]+) kN", r)
    check("load panel: 5 kN/m2 on 6 x 4 m reaches the beams, sum Rz = 120 kN, 30 kN per corner",
          not e and "load panel p1" in t and rz is not None and abs(abs(rz) - 120) < 0.1 and r.count("-30 kN") + r.count(" 30 kN") >= 4, t + r)
    new()
    t, _, e = call("edit", {"ops": "use mat=S 235 sec=HEB 200\ncolumn 0,0,0 0,0,3\ncolumn 6,0,0 6,0,3\nline 0,0,3 6,0,3\n"
                                   "rigid l3\nsupport z=0 fixed\ncase Q\nload Q 0,0,3 fx=10"})
    save()
    call("edit", {"analyze": "linear"})
    r, _, _ = call("query", {"scope": "results", "case": "Q", "kind": "reactions"})
    rows = re.findall(r"R (-?[\d.]+) 0 (-?[\d.]+) kN · M 0 (-?[\d.]+) 0", r)
    check("rigid body ties the column heads: 10 kN shared 5 + 5, base M = 5 x 3 / 2 = 7.5 kNm, Rz = (30 - 15) / 6 = ±2.5 kN",
          not e and "rigid body" in t and len(rows) == 2 and all(abs(float(x) - 5) < 0.05 and abs(abs(float(z)) - 2.5) < 0.05
                                                                  and abs(float(my) - 7.5) < 0.05 for x, z, my in rows), t + r)
    t, _, _ = call("query", {"scope": "api", "filter": "families"})
    check("api families: every area with Nextra's route", all(f in t for f in ("ui:", "geometry:", "loads:", "results:", "design:")), t)
    new()
    t, _, e = call("edit", {"ops": "use mat=S 235 sec=IPE 300\ncolumn 0,0,0 0,0,3 axis=z"})
    check("axis along the member is refused before anything is made", "along the member" in t and "NOT clean" not in t, t)
    # project memory: a note per saved model, shown at session start, copied on save-as
    t, _, e = call("memory", {"action": "project"})
    check("a new model (only named like an existing file) has no project note", e and "no file yet" in t, t)
    call("edit", {"ops": "use mat=S 235 sec=IPE 300\nbeam 0,0,0 6,0,0"})
    save()
    t, _, e = call("memory", {"action": "save_project", "section": "Decisions", "text": "regress: beams IPE 300 (test)"})
    t2, _, _ = call("memory", {"action": "list"})
    check("project note saved and shown in memory list", not e and "## this project" in t2 and "IPE 300 (test)" in t2, t + t2)
    other = os.path.join(OUT, "regress-saveas-%d.axs" % os.getpid())
    t, _, _ = call("edit", {"save": other})
    t2, _, _ = call("memory", {"action": "project"})
    check("project note follows save-as", "copied" in t and "IPE 300 (test)" in t2, t + t2)
    t, _, _ = call("memory", {"action": "list"})
    check("memory list says the shorthand setting", "shorthand ON" in t or "shorthand OFF" in t, t)

    c.close()
    with open(os.path.join(OUT, "regress.json"), "w", encoding="utf-8") as f:
        json.dump({"time": time.strftime("%Y-%m-%d %H:%M"), "steps": steps, "fails": fails, "log": log}, f, indent=1)
    print("\n%d/%d passed" % (steps - fails, steps))
    sys.exit(fails)


if __name__ == "__main__":
    main()

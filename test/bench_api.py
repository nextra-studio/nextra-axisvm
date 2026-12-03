"""Offline benchmark of query {scope:'api'} search (no AxisVM needed, only the cached type-library index).

    python test/bench_api.py            (with the NextraAxisVM venv python)

For each query: the rank of the expected member in the reply (1 = first line) and the reply size.
TUNED was used while improving the scorer (2026-12-02); HELDOUT was written afterwards and is never tuned on.
A change to apidocs.search is kept only if both sets get better or stay equal and the bytes do not grow.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "engine"))
from nextra_axisvm import apidocs  # noqa: E402

TUNED = [("add node", "Nodes.Add"), ("bulk add nodes", "Nodes.BulkAdd"), ("add line", "Lines.Add"),
         ("bulk add lines", "Lines.BulkAdd"), ("define timber beam", "DefineAsTimberBeam"),
         ("define beam", "DefineAsBeam"), ("beam self weight", "AddBeamSelfWeight"),
         ("nodal support global", "AddNodalGlobal"), ("rectangular cross section", "CrossSections.AddRectangular"),
         ("material from catalog", "Materials.AddFromCatalog"), ("load group", "LoadGroups.Add"),
         ("load case with group", "AddWithGroup"), ("linear analysis", "LinearAnalysis"),
         ("beam distributed load", "AddBeamDistributed"), ("domain self weight", "AddDomainSelfWeight"),
         ("snow cases", "CreateSnowCases"), ("nodal displacement", "NodalDisplacement"),
         ("line forces", "LineForce"), ("catalog cross section", "AddFromCatalog"), ("mesh domains", "GenerateMesh")]
HELDOUT = [("add domain", "Domains.Add"), ("nodal force", "AddNodalForce"),
           ("constant area load domain", "AddDomainConstant"), ("edge support", "AddEdgeGlobal"),
           ("add load combination", "LoadCombinations.Add"), ("save model to file", "Model.SaveToFile"),
           ("undo", "Model.Undo"), ("wind load parameters", "WindLoadParams"),
           ("clear member eccentricity", "ClearEccentricit"), ("catalog material names", "GetMaterialNames"),
           ("hollow core slab", "AddHollowCore"), ("xlam domain", "AddXLAM")]


def rank(text, exp):
    lines = [l for l in text.splitlines() if l and not l.startswith("full:")]
    return next((i + 1 for i, l in enumerate(lines) if exp.lower() in l.lower()), None)


def run(name, qs):
    rows = [(q, rank(out, exp), len(out.encode())) for q, exp in qs for out in [apidocs.search(q)]]
    total = sum(b for _, _, b in rows)
    print("%-8s top1 %2d/%d  top3 %2d  miss %d  %6d bytes (~%d tokens)" % (
        name, sum(r == 1 for _, r, _ in rows), len(rows), sum(bool(r) and r <= 3 for _, r, _ in rows),
        sum(r is None for _, r, _ in rows), total, total // 4))
    for q, r, _ in rows:
        if r != 1:
            print("    %-28s rank %s" % (q, r or "MISS"))


if __name__ == "__main__":
    print("type library", apidocs.index()["version"])
    run("tuned", TUNED)
    run("heldout", HELDOUT)

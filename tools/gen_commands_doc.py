"""Write skill/nextra-axisvm/commands.md from the ops menu: every function the panel's command line (and ops) knows.

  python tools/gen_commands_doc.py            write it
  python tools/gen_commands_doc.py --check    exit 1 if the file is out of date (the menu changed)
The website's AxisVM "Commands" page is the same text (nextra-site scripts/content/axisvm-docs/commands.md).
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "engine"))
from nextra_axisvm import ops  # noqa: E402

OUT = os.path.join(ROOT, "skill", "nextra-axisvm", "commands.md")
GROUPS = [("members", "Members"), ("surfaces", "Surfaces"), ("supports", "Supports"), ("loads", "Loads and combinations"),
          ("geometry", "Move, copy, mirror"), ("design", "Design"), ("selection", "Selection"), ("edit", "Edit"),
          ("analysis", "Analysis and results")]
TARGET = {"lines": "members/lines", "domains": "surfaces", "nodes": "nodes"}

HEAD = """# Command line: every function

Command mode in the Nexiy panel (and the `ops` tool) knows the functions below. Type a name and press Enter: the line asks
for each input in turn, shows the format and offers a default. Nothing goes through an AI model, and one command is one
undo step in AxisVM.

## How the command line works

- **Start:** type the function name (Tab completes it) and press Enter. You can give values on the same line:
  `beam sec=IPE 300` or `support kind=pinned n5 n6`.
- **Points:** type them one at a time and press Enter after each.
  - `x,y,z` in m, or `x,y` (z = 0)
  - `@dx,dy,dz` relative to the last point
  - `n5` a node, or `sel` the nodes selected in AxisVM
  - or click in the small model view: a node, or the 0.5 m grid in Top / Front / Side

  A rubber band shows the next member. **Undo** takes back the last point, and **Enter** on an empty line means done.
- **Elements (targets):**
  - handles: `l3`, `l4-l9`, `d1`, `n5`
  - a filter: `type:beam`, `section:IPE*`, `vertical`
  - `sel`: what is selected in AxisVM
  - or click members, surfaces and nodes in the model view

  A selection made in AxisVM before the command is used without asking, and while a step waits, selecting in AxisVM
  fills it.
- **Either:** steps that take points or elements say so ("first point, or pick members").
- **Options** come as chips. The `<default>` is the value you used last, or else the model's newest section or material.
  Press Enter to take all defaults.
- **Keys:**
  - Esc goes back one layer: the open list, then the current step, then the command.
  - Enter or Space on an empty line repeats the last command.
  - Up / Down move through what you typed before.
- **Shorthand:** a full shorthand line (`beam 0,0,0 6,0,0 sec=IPE 300 mat=S 235`) runs as it is. Several lines run
  together as one undo step. The shorthand reference is `query {scope:'docs', filter:'shorthand'}`.

## Inputs many functions share

- `sec`: a cross-section: a catalogue name (IPE 300, HEB 200) or parametric in mm (rect 160x320, rhs 200x100x8,
  shs 100x5, pipe 168x8, circle 300)
- `mat`: a material: a catalogue name (S 235, S 355, C30/37, C24, GL 24h)
- `case`: the load case (created if missing)
- `axis`: where the member's local z points: z | y | x | -z | -y (default automatic: z up for beams). `y` turns an
  I-section onto its weak axis for vertical loads.
- `start`, `end`: the end releases, hinge | rigid (default rigid)

## Functions

`*` = required. Units: m, kN, kN/m, kN/m², kNm, °C. Loads: z < 0 is downward.
"""

FOOT = """
## For AI apps: the ops tool

The same functions are the `ops` tool of the MCP server. It is listed only when `NEXTRA_OPS=1` is set, because every tool
costs tokens in every session. AI apps normally use the shorthand through `edit`.
`ops {action:'run', calls:[{fn, args, targets}, …]}` runs several functions as ONE undo step. A target `$2` means what
call 2 made, for example beams and then loads on them. A failing call is reported and the others are kept, unless
`atomic: true` is given. `delete`, `intersect`, `analyze` and `results` run on their own, not in a batch.
"""


COMMON = {"sec", "mat", "case", "axis", "start", "end"}


def common(s):
    return s["name"] in COMMON and (s["name"] != "case" or s["description"] == ops.CASE["description"])


def slot(s):
    if common(s):
        return "`%s`%s" % (s["name"], "" if s.get("optional") else " *")
    d = s["description"]
    if s.get("values") and "|" not in d:
        d += ": " + " | ".join(s["values"])
    if s.get("unit") and s["unit"] not in d:
        d += " [%s]" % s["unit"]
    return "`%s`%s %s" % (s["name"], "" if s.get("optional") else " *", d)


def target(o):
    if not o.target:
        return ""
    kinds = ", ".join(TARGET.get(k, k) for k in o.target.split())
    return "Acts on %s%s." % (kinds, " (optional)" if o.target_optional else "")


def render():
    out = [HEAD]
    for g, title in GROUPS:
        fs = [o for o in ops.MENU if o.group == g]
        if not fs:
            continue
        out.append("\n### %s\n" % title)
        for o in fs:
            line = "- **%s**: %s." % (o.name, o.desc.rstrip("."))
            t = target(o)
            if t:
                line += " " + t
            out.append(line)
            shared = [slot(x) for x in o.slots if common(x)]
            for x in o.slots:
                if not common(x):
                    out.append("  - " + slot(x))
            if shared:
                out.append("  - also " + ", ".join(shared))
    missing = [o.name for o in ops.MENU if o.group not in dict(GROUPS)]
    assert not missing, missing
    out.append(FOOT)
    return "\n".join(out)


if __name__ == "__main__":
    text = render()
    if "--check" in sys.argv:
        old = open(OUT, encoding="utf-8").read() if os.path.exists(OUT) else ""
        sys.exit(0 if old == text else 1)
    open(OUT, "w", encoding="utf-8", newline="\n").write(text)
    print("wrote %s (%d functions, %d chars)" % (OUT, len(ops.MENU), len(text)))

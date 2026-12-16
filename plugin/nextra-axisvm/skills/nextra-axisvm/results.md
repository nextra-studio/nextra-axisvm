---
description: results: the exact query for each question (forces, shear, stresses / von Mises, reactions, line and surface supports, edge hinges, envelopes, the selection)
---
# Results: question → call

All results: `query {scope:'results', …}`. Analyse first: `edit {analyze:'linear'}` (results are gone after a model change).
Pick **one load case** (`case:'Q'`), **one combination** (`combo:'ULS'`), or an **envelope** over combinations
(`combo:'envelope:uls'` | `'envelope:sls'` | `'envelope'`; it names the governing combination of each extreme).
Limit to elements with `filter`: `'sel'` (selected in AxisVM), `'l3 l7'`, `'type:column'` (every vertical member),
`'section:HEB*'`, `'material:GL*'`, `'bbox:x0,y0,z0,x1,y1,z1'`, `'d2'` (surfaces). With a filter, each element is listed too.

## Recipes
| question | call |
|---|---|
| max tension / compression in the selected columns (ULS) | `{combo:'envelope:uls', kind:'forces', filter:'sel'}` → "largest tension Nx … largest compression" |
| member forces N, Vy, Vz, T, My, Mz in one combination | `{combo:'ULS', kind:'forces', filter:'l3 l7'}` |
| largest shear in the beams | `{combo:'envelope:uls', kind:'forces', filter:'type:beam'}` → Vz and Vy lines |
| member stresses, von Mises | `{combo:'ULS', kind:'stresses', filter:'section:IPE*'}` (N/mm²; S normal, V shear, vonMises) |
| support reactions at nodes, and their sum | `{case:'G', kind:'reactions'}` (the sum checks equilibrium with the loads) |
| line support reactions (walls, slab edges) | `{case:'G', kind:'line_supports'}` → per metre, and the total along all of them |
| soil pressure under a slab (elastic foundation) | `{combo:'SLS', kind:'surface_supports'}` (kN/m²) |
| forces through an edge hinge (edge connection) | `{combo:'ULS', kind:'edges'}` (kN/m, kNm/m; a hinge passes no moment) |
| slab / wall internal forces (mx, my, nx, vxz…) | `{combo:'ULS', kind:'surface'}` (element centres) |
| average nxy (or any surface force) over a wall / domain, area-weighted, every ULS combination, max / min | `{combo:'envelope:uls', kind:'surface', filter:'d3'}` → "d3 avg": max [governing] · min [governing], then the average per combination |
| surface forces of one domain (nx, ny, nxy, mx, my, mxy, vxz, vyz) | `{combo:'ULS', kind:'surface', filter:'d2'}` (its elements only, extremes + area-weighted average) |
| slab / wall stresses top, middle, bottom, von Mises | `{combo:'ULS', kind:'surface_stresses', filter:'d2'}` (N/mm²) |
| largest deflection | `{combo:'SLS', kind:'displacements'}` (mm) or `{combo:'envelope:sls'}` |
| steel / timber utilisation | `{kind:'design'}` (design members first: `design steel l1-l4`; see design.md) |
| a quick overview | `{combo:'ULS'}` (summary: displacements, reaction sum, member and surface extremes) |

## Kinds
`summary` (default) · `displacements` · `reactions` · `forces` · `surface` (with domains in the filter: `surface_forces`, per domain
and its area-weighted average) · `design` · `edges` · `line_supports` ·
`surface_supports` · `stresses` · `surface_stresses`. Each one also works with an envelope.
Units: m, kN, kNm; displacements mm; stresses N/mm²; per-length results kN/m, kNm/m; pressures kN/m².

## Large models
- A whole-model envelope with no filter is refused above 20 000 lines + nodes: AxisVM reads the whole model once per
  combination. Add a filter (`'sel'`, `'type:column'`, handles) and one kind.
- An envelope stops after 90 s and says **PARTIAL** (the combinations read so far): narrow it, do not repeat it.
- "Still running after 120s" or `query {scope:'status'}` saying "this session's own query call has run …" means **your own
  call** is still working. AxisVM is not busy unless status lists a dialog. Wait, then ask for less; do not tell the
  user that AxisVM is busy.
- To act on what the user selected, use `filter:'sel'`. Do not copy thousands of handles from `ops {action:'selection'}`
  into a filter.

## Showing results in AxisVM
A results query shows that case in AxisVM. Other displays: `ops {action:'run', fn:'show', args:{…}}`
(`ops {action:'list'}`), or a picture: `view {combo:'ULS', result:'My'}`, `view {target:'axisvm'}`.

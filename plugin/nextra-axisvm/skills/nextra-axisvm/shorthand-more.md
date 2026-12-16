---
description: shorthand details: load groups and automatic combinations, member load positions, local axes, arcs and move/copy/mirror, steel/timber design members, what is not covered and where to go instead
---
# Shorthand: more

## Load groups and automatic combinations
```
group G permanent gamma=1.35 gamma_inf=1
group Q incidental psi0=0.7 psi1=0.5 psi2=0.3 gamma=1.5
group W incidental psi0=0.6 psi1=0.2 psi2=0 gamma=1.5 exclusive   # its cases never act together (wind directions)
case DL self group=G
case LL group=Q
combo auto                     # AxisVM generates ULS, SLS char., frequent, quasi-permanent combinations from the groups
combo auto uls sls             # only these kinds; uls_ab = ULS by EN 1990 6.10a/b
```
Types: permanent · incidental (variable: imposed, snow, wind) · exceptional · seismic. Factors not given keep AxisVM's defaults. A case gets its group when it is created (`case X group=Y` before its first load). The generator uses the model's design code (AxisVM: Settings → Design codes).

## Member load positions
`at=`, `from=`, `to=` are measured from the start of the member's local x: the first point it was drawn from. The reply says `positions measured l2 from n3`. A ratio 0..1 of the length, or a length with m (`at=2.4m`). A trapezoid `qz=-2..-6` goes from `from` to `to`. Loads on members are global unless `local` (member axes; checked on a 45° beam). Beams and ribs alike (ribs checked by equilibrium). `projected` (per m of plan length) is for uniform whole-length loads only.

## Local axes
`axis=z` (default for horizontal beams: local z up, strong axis carries vertical load) · `axis=y` (weak axis carries vertical load) · `axis=x` · `axis=-z` · `axis=0.6,0,0.8`. Also `set l3 axis=y`. An axis along the member itself is rejected. Columns: `axis=x` = the strong axis resists loads in x (local z along x); `axis=y` = strong axis for loads in y (verified: 0.51 vs 7.1 mm for IPE 300).

## Arcs, move, copy, mirror
```
arc 0,0,0 3,0,1.5 6,0,0 sec=IPE 300     # one true circle-arc member: start, a point ON the arc, end (type=rib|truss|line)
copy l1-l4 d1 dx=6 n=3                  # 3 copies, each 6 m further: type, section, material, thickness kept
mirror l1-l4 d1 x=10                    # a mirrored copy about the plane x=10 (or y=…, z=…)
move l3 d2 n7 dz=0.5                    # the nodes move; members attached to them stretch
```
Copies carry geometry and element properties only: supports, loads, releases and local axes are not copied (add them to the new handles the reply names). A move that would bend an arc (one end only) is refused.

## Steel and timber design
`design steel l1-l4` (EN 1993) · `design timber l5` (EN 1995) · `design steel type:column ky=0.7` (a filter works too) make beams design members (all settings: design.md); `ky=`/`kz=` are buckling length factors (default 1), `braced` checks the cross-section only. After `edit {analyze:'linear'}`: `query {scope:'results', kind:'design'}` gives each member's utilisation (> 1 fails) with the governing combination, over every ULS combination by default (or `case:`/`combo:`). Timber uses AxisVM's load-duration and service-class settings (medium-term: kmod 0.8 by default). Checked: braced IPE 300 0.305 = M/(Wpl fy); GL 24h 0.358 by hand. RC design: `run`.

## Load panels and rigid bodies
```
panel l1-l4            # two-way load panel on a closed loop of lines (no stiffness): reply 'load panel p1'
panel l1-l4 oneway     # one-way: spans the short way, so the long edges carry it · span=x | span=y · onto=l1,l3
load Q p1 pz=-5        # area load on it [kN/m2], carried to the members along its edges (local / projected flags work)
line 0,0,3 6,0,3       # a plain line (no element) …
rigid l3               # … made a rigid body: the column heads move together, rotations included
```
One panel per outline (a second one on the same lines is refused; `query {scope:'loads'}` lists the panels, one- or two-way, and the lines that take the load). Checked on AxisVM 27 and X8: 5 kN/m² on a 6 × 4 m panel gives ΣRz = 120 kN; one-way: 30 kN shear at each end of the 6 m beams (10 kN/m) and none in the 4 m ones; two-way: 10 kN in the 4 m ones (triangles); two 3 m fixed columns tied by `rigid` share 10 kN as 5 + 5 with base M = 7.5 kNm.
Not offered: **diaphragms** (`model.Diaphragm` adds them, but AxisVM 27 R1b then stops the analysis with "I/O Error … TModel.Create"; use `rigid`, or define the diaphragm in AxisVM) and **edge hinges through COM** (`EdgeConnections.Add`/`Add_V172` return success, but a two-span plate gave the same results with and without; check edge hinges in AxisVM's own view).

## Not in the shorthand: where to go
| Need | Use |
|---|---|
| eccentricity, semi-rigid (spring) releases, springs, gaps, links, edge hinges, diaphragms, coupled DOFs | `run` (Python, `query {scope:'api'}`), or Rhino import with Ax_Eccentricity / Ax_Release / Ax_Stiffness / Ax_CoupledDOF |
| support settlement, temperature gradient, moving loads, seismic, wind/snow generators | `run` |
| ellipse arcs, curved surfaces | Rhino import or `run` |
| vibration, buckling | `edit {analyze:'vibration'|'buckling', analysis_case}` |
| nonlinear analysis, RC design, design parameters beyond ky/kz/braced | `run` (see `api/axisvm-com.md`; `query {scope:'api', filter:'family:design'}`) |
| anything repeated in your projects | save it as a library script: `memory {action:'save_script'}` |

## Typed functions (assistants)
The same actions exist as typed functions with slots: the `ops` tool (`ops {action:'list'}`), when it is enabled (NEXTRA_OPS=1). One `ops {action:'run', calls:[…]}` batch is one undo step; `'$2'` targets what call 2 made. Each call runs as one shorthand line, so both give the same model.

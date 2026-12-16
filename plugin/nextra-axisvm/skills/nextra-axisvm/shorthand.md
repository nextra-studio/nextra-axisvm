---
description: edit {ops} grammar: one action per line for geometry, sections, supports, loads, combinations
---
# NextraAxisVM shorthand (`edit {ops:'…'}`)

One action per line; a failed line is reported, the others stay applied (`atomic:true` = all or nothing). `#` = comment. The whole call is ONE AxisVM undo step: **batch the whole model in one call**.
Units: m, kN, kN/m, kN/m², kNm (`units mm` switches lengths). Points `x,y,z` (a node within 1 mm is reused) or `n5`. Names with spaces are fine after `key=`: `sec=IPE 300 mat=S 235`.

## Use it / don't
- **Use** for: frames, trusses, slabs/walls/shells, sections and materials, supports, releases, loads (nodal, line, partial, trapezoidal, point-on-member, area, temperature), load groups, combinations, edits (set/delete/select/intersect).
- **Don't** for: springs, gaps, links, edge hinges, diaphragms, eccentricity, semi-rigid releases, support settlement, wind/snow generators, RC design (geometric nonlinear: `edit {analyze:'nonlinear', analysis_case:'Q'}`) → `run` (Python) or a library script. Arcs, move/copy/mirror, load panels, rigid bodies, steel/timber design members, load groups, load positions, local axes: `query {scope:'docs', filter:'shorthand-more'}`. Rhino geometry with Ax_* attributes → `edit {import:'…json'}` (it also covers eccentricity, springs, edge hinges, coupled DOFs, one-way load panels).
- Unknown keys and words are rejected, never ignored.

## Settings
```
units mm | tol 0.002 | use mat=S 235 sec=IPE 300 t=0.25      # defaults for the following lines
mat S = S 235 · sec C = HEB 240 · sec R = rect 300x500          # aliases; parametric mm: rect BxH · rhs BxHxT · shs BxT · pipe DxT · circle D
```

## Members and surfaces
```
beam   0,0,3.5 6,0,3.5 12,0,3.5 sec=IPE 300 mat=S 235   # polyline: one member per segment; column/rib/truss/line alike
beam   l3 l4 sec=IPE 330                                 # define existing lines
column 0,0,0 0,0,3.5 sec=HEB 240 @ x=0:6:24 y=0,6        # repeat: lists 0,6 or ranges start:step:end
beam   0,0,3.5 6,0,3.5 start=hinge end=hinge axis=y      # end releases; axis = where local z points (y: weak axis for vertical load)
slab   0,0,3.5 12,0,3.5 12,6,3.5 0,6,3.5 t=0.25 mat=C30/37   # plate · shell · wall · membrane; or from lines: shell l1 l2 l3 l4 t=0.2
hole   d1 2,2,3.5 3,2,3.5 3,3,3.5 2,3,3.5
```
Members are split at existing nodes and existing lines at new nodes, so everything connects (`split=no` turns off the first). A beam on a slab edge becomes a rib. Shells whose edges run along part of an existing edge (plates of a connection) reuse the split pieces, so they mesh together.

## Supports, releases
```
support n1 n4 fixed     # fixed | pinned | roller (z) | xyz | xyzrx (rotations after r) | k=kx,ky,kz,kxx,kyy,kzz
support z=0 fixed       # every node in a plane · support 0,0,0 12,0,0 pinned (at points) · support l3 pinned (line)
release l9 both=hinge   # start= / end= / both= : hinge | rigid | free:yy,zz
```

## Loads, groups, combinations
```
case G self                      # case + self-weight; case Q group=VAR (in a load group)
load Q d1 d2 pz=-3               # area [kN/m²]; flags local | projected
load G l7 l8 qz=-2               # uniform on the whole member [kN/m]; projected = per m of plan (snow)
load Q n5 fz=-10 mx=2            # nodal [kN, kNm] · load Q 6,0,3.5 fz=-10 (at a point)
load Q l3 fz=-10 at=0.5          # point load ON a member: ratio of length or at=2m
load Q l3 qz=-5 from=0.25 to=0.75    # partial; trapezoid qz=-2..-6 (from→to)
load T l3 dt=20                  # uniform temperature change [°C]
combo ULS = 1.35 G + 1.5 Q       # type from the name, or: combo C1 quasi = 1 G + 0.3 Q
```
Positions (`at from to`) start at the member's start node; the reply names it. Load groups and automatic combinations: `query {scope:'docs', filter:'shorthand-more'}`.

## Changing
```
set l3 l4 sec=IPE 360      # also mat= type=beam|rib|truss axis=
delete l3 d2 n7            # AxisVM renumbers the rest: re-query before reusing handles
select l3 d1 · intersect   # intersect: lines that CROSS without a node. Lines lying ON each other (mesh error names pairs l3/l37): delete one of each pair and its shells, redraw the shells from the existing nodes (shell n1 n4 n23 n7)
split l3 n=4               # each line into 4 equal parts · node 0,0,0 6,0,0 makes nodes only
```

## Example
```
use mat=S 235
column 0,0,0 0,0,3.5 sec=HEB 200 @ x=0:6:12 y=0,5
beam 0,0,3.5 12,0,3.5 sec=IPE 300 @ y=0,5
beam 0,0,3.5 0,5,3.5 sec=IPE 300 @ x=0:6:12
slab 0,0,3.5 12,0,3.5 12,5,3.5 0,5,3.5 t=0.2 mat=C30/37
support z=0 fixed
case G self
load Q d1 pz=-3
combo ULS = 1.35 G + 1.5 Q
```
Then `edit {analyze:'linear'}`, `query {scope:'results', combo:'ULS'}`. Other edit fields: `mesh` `import` `export` `open` `save` `new` `dry_run`.
A line marked **NOT clean** created objects before its error: `undo {steps:1}` and resend the corrected batch.

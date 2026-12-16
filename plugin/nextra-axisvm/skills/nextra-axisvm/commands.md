# Command line: every function

Command mode in the Nexiy panel (and the `ops` tool) knows the functions below. Type a name and press Enter: the line asks
for each input in turn, shows the format and offers a default. Nothing goes through an AI model, and one command is one
undo step in AxisVM.

## How the command line works

- **All commands:** type `?` (or `help`) to list every function with what it does; scroll and press Tab to take one.
- **Start:** type the function name (Tab completes it) and press Enter. You can give values on the same line:
  `beam sec=IPE 300` or `support kind=pinned n5 n6`.
  - Part of a name finds it too: `load` lists line_load, area_load, point_load …
  - Other words work as well: `point` → node, `opening` → hole, `polar` / `turn` → rotate, `divide` → split,
    `erase` → delete, `check` → structure_check, `open` → import.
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


| Function | What it does | Example | Makes |
|---|---|---|---|
| `beam` | beams | `beam 0,0,3 6,0,3 sec=IPE 300 mat=S 235` | a 6 m steel beam at 3 m height |
| `column` | columns | `column 0,0,0 0,0,3 sec=HEB 200 mat=S 235` | a 3 m column |
| `rib` | ribs | `rib l4 sec=rect 300x500 mat=C30/37` | line l4 as a concrete rib |
| `truss` | truss members | `truss 0,0,0 3,0,2 6,0,0 sec=pipe 88.9x4` | two truss members |
| `release` | end releases | `release l3 end=hinge` | a hinge at the end of l3 |
| `rigid` | make lines one rigid body | `rigid l10-l12` | l10-l12 move as one rigid body |
| `set` | change the section, material or type of members | `set l1-l4 sec=IPE 360` | l1-l4 become IPE 360 (targets also take filters: section:IPE 300) |
| `arc` | a true circle-arc member | `arc 0,0,0 3,0,1.5 6,0,0 sec=IPE 200 mat=S 235` | a circular arch member |
| `add_section` | add a cross-section to the model's list without placing it | `sec HEB 300` | HEB 300 in the model's section list |
| `add_material` | add a material to the model's list without using it yet | `mat GL 24h` | GL 24h in the model's material list |
| `slab` | a slab | `slab 0,0,3 6,0,3 6,5,3 0,5,3 t=0.2 mat=C30/37` | a 6 × 5 m slab, 200 mm |
| `wall` | a wall | `wall 0,0,0 6,0,0 6,0,3 0,0,3 t=0.25 mat=C30/37` | a 6 m × 3 m wall |
| `shell` | a shell | `shell l1-l4 t=0.15` | a shell on the closed loop l1-l4 |
| `membrane` | a membrane | `membrane 0,0,0 4,0,0 4,4,0 t=0.1` | a triangular membrane |
| `hole` | an opening in a slab, wall or shell, from its corner points | `hole d1 2,2,0 3,2,0 3,3,0 2,3,0` | a 1 x 1 m opening in d1 |
| `support` | supports at nodes or along lines | `support n1 n2 pinned` | pinned supports at n1 and n2 |
| `case` | create a load case, optionally with the self-weight of all elements | `case G self` | load case G with self-weight |
| `self_weight` | self-weight of all elements into a load case | `load G self` | self-weight into G |
| `area_load` | uniform area load on slabs, walls or shells [kN/m²] | `load Q d1 pz=-3` | 3 kN/m² down on slab d1 |
| `panel` | a load panel on a closed loop of lines | `panel l5-l8` | a load panel on the loop l5-l8 |
| `panel_load` | uniform area load on a load panel [kN/m²] | `load Q p1 pz=-2.5` | 2.5 kN/m² on panel 1 |
| `line_load` | uniform load along beams or ribs [kN/m] | `load Q l1-l4 qz=-6` | 6 kN/m down on l1-l4 (or type:beam: every beam) |
| `point_load` | force or moment at nodes, or at a point [kN, kNm] | `load Q n7 fz=-10` | 10 kN down at n7 |
| `member_point_load` | a point force or moment ON beams/ribs at a position along them [kN, kNm]; the position is measured from the member's start | `load Q l2 at=0.5 fz=-20` | 20 kN at midspan of l2 |
| `partial_load` | a distributed load on PART of beams/ribs, or a trapezoid | `load Q l3 from=0.25 to=0.75 qz=-2..-6` | a trapezoid on the middle half of l3 |
| `temperature` | a uniform temperature change of members [deg C, + = warmer] | `load T l1-l4 dt=20` | +20 °C on l1-l4 |
| `load_group` | a load group | `group Imposed incidental psi0=0.7 psi1=0.5 psi2=0.3` | a variable load group |
| `auto_combinations` | AxisVM generates the design-code combinations from the load groups | `combo auto uls` | AxisVM's ULS combinations from the groups |
| `combo` | a load combination of existing cases | `combo ULS1 uls = 1.35 G + 1.5 Q` | ULS1 = 1.35 G + 1.5 Q |
| `node` | nodes at points, nothing else | `node 0,3,0 6,3,0` | two nodes, nothing else |
| `line` | geometry lines through points | `line 0,3,0 6,3,0` | a geometry line (no element yet) |
| `split` | split lines into equal parts | `split l2 n=4` | l2 in four equal parts |
| `move` | move members, surfaces or nodes by dx/dy/dz; attached members stretch | `move l5 dz=0.5` | l5 0.5 m up (sel: what is selected in AxisVM) |
| `copy` | copy members and surfaces by dx/dy/dz | `copy l1-l6 dx=6 n=3` | three copies, 6 m apart |
| `mirror` | a mirrored copy of members and surfaces about a plane x=…, y=… or z=… | `mirror l1-l6 x=6` | a mirrored copy about x = 6 |
| `rotate` | turn members, surfaces or nodes about an axis parallel to x, y or z | `rotate l1-l4 angle=30 n=11` | 11 copies of l1-l4, each turned 30° further about z |
| `design` | make beams steel | `design timber l1 braced` | l1 as a timber design member (cross-section checks) |
| `design_check` | steel and timber design check after an analysis | `design_check` | utilisation of every design member; AxisVM opens its design tab |
| `select` | select elements in AxisVM | `select l3 d1` | selects l3 and d1 in AxisVM (or section:HEB*: every HEB) |
| `delete` | delete elements; AxisVM renumbers the rest | `delete d2` | deletes slab d2 |
| `intersect` | intersect lines so crossing members connect | `intersect` | connects crossing lines |
| `mesh` | mesh the surfaces | `mesh size=0.5 d1` | d1 meshed at 0.5 m |
| `structure_check` | check the frame from its numbers | `structure_check` | a list of loose ends, columns on beams, odd levels, duplicates |
| `analyze` | run an analysis | `analyze kind=linear` | linear analysis (meshes first) |
| `results` | answer | `results of=ULS` | max displacement, reactions and member forces of ULS |
| `model` | answer | `model filter=type:beam` | one line per beam |
| `loads` | answer | `loads case=Q` | the loads of case Q |
| `catalog` | answer | `catalog filter=IPE 3*` | IPE 300, IPE 330, IPE 360 |
| `tab` | open a tab of AxisVM's window | `tab name=loads` | AxisVM shows the Loads tab |
| `show` | show a result in AxisVM's window | `show result=my of=ULS display=diagram` | My diagrams of ULS in AxisVM |
| `view` | AxisVM's view | `view direction=top render=wireframe` | top view, lines only |
| `show_selected` | show only the selected elements in AxisVM's window, or everything again | `show_selected only=true` | only the selection is drawn |
| `save` | save the model as an AxisVM file | `save path=C:/Work/frame.axs` | the model saved there |
| `export` | export the model to DXF | `export path=C:/Work/frame.dxf` | a DXF of the model |
| `import` | import a file into the open model | `import path=C:/Work/plan.dxf` | the DXF's lines in the model |

## Each function


### Members

- **beam**: beams (bending members) between points, or define existing lines as beams. Acts on members/lines (optional).
  - `points` two or more points [[x,y,z], …] in m; a polyline gives one member per segment (when no targets)
  - also `sec`, `mat`, `axis`, `start`, `end`
  - example: `beam 0,0,3 6,0,3 sec=IPE 300 mat=S 235` (a 6 m steel beam at 3 m height)
- **column**: columns: beams, usually vertical. Acts on members/lines (optional).
  - `points` two or more points [[x,y,z], …] in m; a polyline gives one member per segment (when no targets)
  - also `sec`, `mat`, `axis`, `start`, `end`
  - example: `column 0,0,0 0,0,3 sec=HEB 200 mat=S 235` (a 3 m column)
- **rib**: ribs: beams that stiffen a slab or wall edge. Acts on members/lines (optional).
  - `points` two or more points [[x,y,z], …] in m; a polyline gives one member per segment (when no targets)
  - also `sec`, `mat`, `axis`, `start`, `end`
  - example: `rib l4 sec=rect 300x500 mat=C30/37` (line l4 as a concrete rib)
- **truss**: truss members (axial force only). Acts on members/lines (optional).
  - `points` two or more points [[x,y,z], …] in m; a polyline gives one member per segment (when no targets)
  - also `sec`, `mat`, `axis`, `start`, `end`
  - example: `truss 0,0,0 3,0,2 6,0,0 sec=pipe 88.9x4` (two truss members)
- **release**: end releases (hinges) of members. Acts on members/lines.
  - `at` which end (default both): both | start | end
  - `kind` hinge (default) | rigid
  - example: `release l3 end=hinge` (a hinge at the end of l3)
- **rigid**: make lines one rigid body: their nodes move together (rotations included), e.g. a rigid floor tying column heads. Acts on members/lines.
  - example: `rigid l10-l12` (l10-l12 move as one rigid body)
- **set**: change the section, material or type of members. Acts on members/lines.
  - `type` member type: beam | rib | truss
  - also `sec`, `mat`, `axis`
  - example: `set l1-l4 sec=IPE 360` (l1-l4 become IPE 360 (targets also take filters: section:IPE 300))
- **arc**: a true circle-arc member (one AxisVM line) from a start point through a point on the arc to an end point.
  - `points` * [start, a point on the arc, end] in m
  - `type` beam (default) | rib | truss | line (geometry only)
  - also `sec`, `mat`
  - example: `arc 0,0,0 3,0,1.5 6,0,0 sec=IPE 200 mat=S 235` (a circular arch member)
- **add_section**: add a cross-section to the model's list without placing it (catalogue or parametric).
  - also `sec` *
  - example: `sec HEB 300` (HEB 300 in the model's section list)
- **add_material**: add a material to the model's list without using it yet.
  - also `mat` *
  - example: `mat GL 24h` (GL 24h in the model's material list)

### Surfaces

- **slab**: a slab (plate in bending) from corner points or contour lines. Acts on members/lines (optional).
  - `corners` three or more corner points [[x,y,z], …] in m (when no targets: the contour lines)
  - `t` * thickness [m]
  - also `mat`
  - example: `slab 0,0,3 6,0,3 6,5,3 0,5,3 t=0.2 mat=C30/37` (a 6 × 5 m slab, 200 mm)
- **wall**: a wall (shell) from corner points or contour lines. Acts on members/lines (optional).
  - `corners` three or more corner points [[x,y,z], …] in m (when no targets: the contour lines)
  - `t` * thickness [m]
  - also `mat`
  - example: `wall 0,0,0 6,0,0 6,0,3 0,0,3 t=0.25 mat=C30/37` (a 6 m × 3 m wall)
- **shell**: a shell (bending and membrane) from corner points or contour lines. Acts on members/lines (optional).
  - `corners` three or more corner points [[x,y,z], …] in m (when no targets: the contour lines)
  - `t` * thickness [m]
  - also `mat`
  - example: `shell l1-l4 t=0.15` (a shell on the closed loop l1-l4)
- **membrane**: a membrane (in-plane only) from corner points or contour lines. Acts on members/lines (optional).
  - `corners` three or more corner points [[x,y,z], …] in m (when no targets: the contour lines)
  - `t` * thickness [m]
  - also `mat`
  - example: `membrane 0,0,0 4,0,0 4,4,0 t=0.1` (a triangular membrane)
- **hole**: an opening in a slab, wall or shell, from its corner points (inside the surface). Acts on surfaces.
  - `corners` * three or more corner points [[x,y,z], …] in m
  - example: `hole d1 2,2,0 3,2,0 3,3,0 2,3,0` (a 1 x 1 m opening in d1)

### Supports

- **support**: supports at nodes or along lines (targets), or at points. Acts on nodes, members/lines (optional).
  - `kind` fixed (default) | pinned | roller (vertical only)
  - `points` points [[x,y,z], …] in m (when no targets)
  - example: `support n1 n2 pinned` (pinned supports at n1 and n2)

### Loads and combinations

- **case**: create a load case, optionally with the self-weight of all elements.
  - `name` * case name, one word (G, Q, SNOW)
  - `self_weight` add self-weight
  - `group` the load group it belongs to (made with load_group), for automatic combinations
  - example: `case G self` (load case G with self-weight)
- **self_weight**: self-weight of all elements into a load case.
  - also `case` *
  - example: `load G self` (self-weight into G)
- **area_load**: uniform area load on slabs, walls or shells [kN/m²] (pz < 0 is downward). Acts on surfaces.
  - `pz` vertical (global z) [kN/m2]
  - `px` x [kN/m2]
  - `py` y [kN/m2]
  - `mode` global (default) | local | projected
  - also `case` *
  - example: `load Q d1 pz=-3` (3 kN/m² down on slab d1)
- **panel**: a load panel on a closed loop of lines: it has no stiffness and hands area loads to the members along its edges (floors and roofs carried by beams). Two-way by default; one-way spans the short way (the long edges carry it), or along x / y. Reply: its number pN. Acts on members/lines.
  - `way` two (default) | one
  - `span` one-way span direction: short (default) | x | y
  - example: `panel l5-l8` (a load panel on the loop l5-l8)
- **panel_load**: uniform area load on a load panel [kN/m²] (pz < 0 is downward).
  - `panel` * load panel number (pN from 'panel')
  - `pz` vertical (global z) [kN/m2]
  - `px` x [kN/m2]
  - `py` y [kN/m2]
  - `mode` global (default) | local | projected
  - also `case` *
  - example: `load Q p1 pz=-2.5` (2.5 kN/m² on panel 1)
- **line_load**: uniform load along beams or ribs [kN/m] (qz < 0 is downward). Acts on members/lines.
  - `qz` vertical (global z) [kN/m]
  - `qx` x [kN/m]
  - `qy` y [kN/m]
  - `mode` global (default) | local (member axes) | projected (per m of plan length: snow)
  - also `case` *
  - example: `load Q l1-l4 qz=-6` (6 kN/m down on l1-l4 (or type:beam: every beam))
- **point_load**: force or moment at nodes, or at a point [kN, kNm] (fz < 0 is downward). Acts on nodes (optional).
  - `fz` fz [kN]
  - `fx` fx [kN]
  - `fy` fy [kN]
  - `mx` mx [kNm]
  - `my` my [kNm]
  - `mz` mz [kNm]
  - `point` a point [x,y,z] in m (when no targets)
  - also `case` *
  - example: `load Q n7 fz=-10` (10 kN down at n7)
- **member_point_load**: a point force or moment ON beams/ribs at a position along them [kN, kNm]; the position is measured from the member's start (the reply names that node). Acts on members/lines.
  - `at` * ratio 0..1 of the length (0.5 = midspan) or a length '2.4m'
  - `fz` fz [kN]
  - `fx` fx [kN]
  - `fy` fy [kN]
  - `mx` mx [kNm]
  - `my` my [kNm]
  - `mz` mz [kNm]
  - `mode` global (default) | local (member axes)
  - also `case` *
  - example: `load Q l2 at=0.5 fz=-20` (20 kN at midspan of l2)
- **partial_load**: a distributed load on PART of beams/ribs, or a trapezoid (qz at 'from', qz_end at 'to') [kN/m]. Acts on members/lines.
  - `qz` vertical at the start of the loaded part [kN/m]
  - `qz_end` vertical at the end of the loaded part (trapezoid; default = qz) [kN/m]
  - `qx` x [kN/m]
  - `qy` y [kN/m]
  - `from` start: ratio 0..1 or length '1.2m' (default 0)
  - `to` end: ratio 0..1 or length '4.8m' (default 1)
  - `mode` global (default) | local
  - also `case` *
  - example: `load Q l3 from=0.25 to=0.75 qz=-2..-6` (a trapezoid on the middle half of l3)
- **temperature**: a uniform temperature change of members [deg C, + = warmer]. Acts on members/lines.
  - `dt` * temperature change [C]
  - also `case` *
  - example: `load T l1-l4 dt=20` (+20 °C on l1-l4)
- **load_group**: a load group (permanent / variable actions with psi and gamma factors) for automatic combinations.
  - `name` * group name, one word
  - `type` * permanent | incidental (variable: imposed, snow, wind) | exceptional | seismic
  - `psi0` combination factor
  - `psi1` frequent
  - `psi2` quasi-permanent
  - `gamma` partial factor (unfavourable)
  - `gamma_inf` partial factor (favourable)
  - `exclusive` its cases never act together (e.g. wind directions)
  - example: `group Imposed incidental psi0=0.7 psi1=0.5 psi2=0.3` (a variable load group)
- **auto_combinations**: AxisVM generates the design-code combinations from the load groups.
  - `kinds` which (default all four): uls | sls | freq | quasi | uls_ab
  - example: `combo auto uls` (AxisVM's ULS combinations from the groups)
- **combo**: a load combination of existing cases.
  - `name` * combination name, one word (ULS1)
  - `type` * uls | sls (characteristic) | freq | quasi | seismic | acc | other
  - `factors` * {case: factor}, e.g. {G: 1.35, Q: 1.5}
  - example: `combo ULS1 uls = 1.35 G + 1.5 Q` (ULS1 = 1.35 G + 1.5 Q)

### Geometry: nodes, lines, split, move, copy, mirror, rotate

- **node**: nodes at points, nothing else (a point to build from, support or load later).
  - `points` * one or more points [[x,y,z], …] in m
  - example: `node 0,3,0 6,3,0` (two nodes, nothing else)
- **line**: geometry lines through points (no element yet: make them beams, ribs or trusses later).
  - `points` * two or more points [[x,y,z], …] in m: one line per segment
  - example: `line 0,3,0 6,3,0` (a geometry line (no element yet))
- **split**: split lines into equal parts (the parts keep the element type, section and loads). Acts on members/lines.
  - `n` how many parts (default 2)
  - example: `split l2 n=4` (l2 in four equal parts)
- **move**: move members, surfaces or nodes by dx/dy/dz; attached members stretch. Acts on nodes, members/lines, surfaces.
  - `dx` dx [m]
  - `dy` dy [m]
  - `dz` dz [m]
  - example: `move l5 dz=0.5` (l5 0.5 m up (sel: what is selected in AxisVM))
- **copy**: copy members and surfaces by dx/dy/dz (several copies, each further); geometry, type, section, material and thickness are copied, supports and loads are not. Acts on members/lines, surfaces.
  - `dx` dx [m]
  - `dy` dy [m]
  - `dz` dz [m]
  - `copies` how many copies (default 1)
  - example: `copy l1-l6 dx=6 n=3` (three copies, 6 m apart)
- **mirror**: a mirrored copy of members and surfaces about a plane x=…, y=… or z=…. Acts on members/lines, surfaces.
  - `plane` * the mirror plane: 'x=6' | 'y=0' | 'z=3' (m)
  - example: `mirror l1-l6 x=6` (a mirrored copy about x = 6)
- **rotate**: turn members, surfaces or nodes about an axis parallel to x, y or z (default z) through the middle of the targets (or cx, cy, cz); with n: n turned copies, each turned further (a polar array). Acts on nodes, members/lines, surfaces.
  - `angle` * the angle in degrees (+ = counter-clockwise looking down the axis)
  - `about` the axis: x | y | z (default z)
  - `cx` centre x (default: the middle of the targets)
  - `cy` centre y [m]
  - `cz` centre z [m]
  - `n` turned copies (default: none, the targets themselves turn)
  - example: `rotate l1-l4 angle=30 n=11` (11 copies of l1-l4, each turned 30° further about z)

### Design

- **design**: make beams steel (EN 1993) or timber (EN 1995) design members, so the analysis also gives their utilisation (results: of 'design'). Acts on members/lines.
  - `material` * steel | timber
  - `ky` buckling length factor about y (default 1)
  - `kz` about z (default 1)
  - `braced` fully braced: cross-section checks only, no (lateral-torsional) buckling
  - example: `design timber l1 braced` (l1 as a timber design member (cross-section checks))
- **design_check**: steel and timber design check after an analysis: the utilisation of every design member over the ULS combinations (or a case / combination), and AxisVM opens that design tab on the governing one.
  - `of` a case or combination name; default: every ULS combination
  - `limit` uls (default) | sls
  - example: `design_check` (utilisation of every design member; AxisVM opens its design tab)

### Selection

- **select**: select elements in AxisVM (so the user sees them, or for a later 'sel' target). Acts on nodes, members/lines, surfaces.
  - example: `select l3 d1` (selects l3 and d1 in AxisVM (or section:HEB*: every HEB))

### Edit

- **delete**: delete elements; AxisVM renumbers the rest (not in a batch). Acts on nodes, members/lines, surfaces.
  - example: `delete d2` (deletes slab d2)
- **intersect**: intersect lines so crossing members connect (fixes mesh errors; not in a batch). Acts on members/lines (optional).
  - example: `intersect` (connects crossing lines)

### Analysis, checks and results

- **mesh**: mesh the surfaces (all, or the targets) with a mesh size; the analysis meshes unmeshed surfaces itself, so this is for a chosen size (not in a batch). Acts on surfaces (optional).
  - `size` mesh size (default: automatic)
  - example: `mesh size=0.5 d1` (d1 meshed at 0.5 m)
- **structure_check**: check the frame from its numbers: member ends that meet nothing or lie on a member with no node there, columns standing on beams, beams on a level of their own, members placed twice, loose parts with no support (changes nothing).
  - `tol` how close counts as touching (default 0.01) [m]
  - example: `structure_check` (a list of loose ends, columns on beams, odd levels, duplicates)
- **analyze**: run an analysis: linear (meshes unmeshed surfaces first), vibration (frequencies) or buckling (critical load factors); not in a batch.
  - `kind` linear (default) | nonlinear (geometric, one case) | vibration | buckling
  - `case` nonlinear: the case to analyse; vibration: the case whose loads give the masses; buckling: the case whose loads buckle
  - `modes` how many modes (vibration 6, buckling 3)
  - `mesh_size` mesh size (default: automatic)
  - example: `analyze kind=linear` (linear analysis (meshes first))
- **results**: answer: maximum displacement, reactions and member forces of a case or combination (changes nothing; not in a batch).
  - `of` * case or combination name, or envelope:uls / envelope:sls (max/min with the governing combination), or design (steel/timber utilisation)
  - example: `results of=ULS` (max displacement, reactions and member forces of ULS)

### Questions about the model (change nothing)

- **model**: answer: what the model holds (counts, sections, materials), or one line per element matching a filter (changes nothing).
  - `filter` handles 'l3 d1', 'type:beam', 'section:IPE*', 'vertical', 'sel', 'bbox:…' (default: the summary)
  - example: `model filter=type:beam` (one line per beam)
- **loads**: answer: the load cases and combinations, or the loads of one case (changes nothing).
  - `case` a load case name (default: every case and combination)
  - example: `loads case=Q` (the loads of case Q)
- **catalog**: answer: search AxisVM's section and material catalogue (changes nothing).
  - `filter` * 'IPE 3*', 'HEB*', 'material C30*', 'material GL*'
  - example: `catalog filter=IPE 3*` (IPE 300, IPE 330, IPE 360)

### AxisVM's window: tabs, results, view

- **tab**: open a tab of AxisVM's window (changes nothing in the model).
  - `name` * the tab: geometry | elements | loads | mesh | static | buckling | vibration | dynamic | steel_design | timber_design | rc_design | masonry | wind | stages
  - example: `tab name=loads` (AxisVM shows the Loads tab)
- **show**: show a result in AxisVM's window: a displacement, member force or slab force of a case or combination as contours (isosurfaces 2D or 3D), on the solid members (3D), iso-lines or diagrams, on the deformed or undeformed shape.
  - `result` ez (default) | ex | ey | er | nx | vy | vz | tx | my | mz | slab_mx | slab_my | slab_mxy | slab_nx | slab_ny | slab_vxz | slab_vyz
  - `of` a case or combination name (default: the newest loaded case)
  - `display` contour (isosurfaces 2D) | contour_3d (isosurfaces 3D) | solid (on the solid members of the line model, 3D) | isolines | diagram | diagram_filled | section_line | section_filled | diagram_avg | contour_avg (averaged) | none (default: diagram for member forces, else contour)
  - `shape` deformed (default) | undeformed
  - `analysis` linear (default) | nonlinear
  - `mode` vibration / buckling: the mode shape to show (with result: vibration or buckling)
  - example: `show result=my of=ULS display=diagram` (My diagrams of ULS in AxisVM)
- **view**: AxisVM's view: the direction (front, top, side, perspective) and how it is drawn (wireframe = lines only, hidden, rendered = solid sections, textured, solid_result = results on the solid model).
  - `direction` front | top | side | perspective
  - `render` wireframe | hidden | rendered | textured | solid_result
  - example: `view direction=top render=wireframe` (top view, lines only)
- **show_selected**: show only the selected elements in AxisVM's window, or everything again.
  - `only` true (default): only the selection · false: every element
  - example: `show_selected only=true` (only the selection is drawn)

### Files: save, import, export

- **save**: save the model as an AxisVM file (.axs).
  - `path` * the file, e.g. C:/Work/frame.axs
  - example: `save path=C:/Work/frame.axs` (the model saved there)
- **export**: export the model to DXF (.dxf) or IFC (.ifc).
  - `path` * the file, e.g. C:/Work/frame.dxf
  - example: `export path=C:/Work/frame.dxf` (a DXF of the model)
- **import**: import a file into the open model: DXF, IFC, AxisVM (.axs) or Rhino geometry (.json from the Rhino exporter); one undo step.
  - `path` * the file
  - example: `import path=C:/Work/plan.dxf` (the DXF's lines in the model)

## For AI apps: the ops tool

The same functions are the `ops` tool of the MCP server (on by default; `NEXTRA_OPS=0` hides it). One function:

```
ops {action:'run', fn:'line_load', args:{case:'Q', qz:-6}, targets:['l1-l4']}
```

`ops {action:'run', calls:[{fn, args, targets}, …]}` runs several functions as ONE undo step. A target `$2` means what
call 2 made, for example beams and then loads on them. A failing call is reported and the others are kept, unless
`atomic: true` is given. `delete`, `intersect`, `mesh`, `analyze`, `design_check`, `structure_check`, `results`, the questions
(`model`, `loads`, `catalog`), the files (`save`, `import`, `export`) and the window functions (`tab`, `show`, `view`,
`show_selected`) run on their own, not in a batch. `ops {action:'list'}` returns this menu as JSON with
the model's cases, combinations, sections and materials.

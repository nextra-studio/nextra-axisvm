# Command line: every function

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


### Members

- **beam**: beams (bending members) between points, or define existing lines as beams. Acts on members/lines (optional).
  - `points` two or more points [[x,y,z], …] in m; a polyline gives one member per segment (when no targets)
  - also `sec`, `mat`, `axis`, `start`, `end`
- **column**: columns: beams, usually vertical. Acts on members/lines (optional).
  - `points` two or more points [[x,y,z], …] in m; a polyline gives one member per segment (when no targets)
  - also `sec`, `mat`, `axis`, `start`, `end`
- **rib**: ribs: beams that stiffen a slab or wall edge. Acts on members/lines (optional).
  - `points` two or more points [[x,y,z], …] in m; a polyline gives one member per segment (when no targets)
  - also `sec`, `mat`, `axis`, `start`, `end`
- **truss**: truss members (axial force only). Acts on members/lines (optional).
  - `points` two or more points [[x,y,z], …] in m; a polyline gives one member per segment (when no targets)
  - also `sec`, `mat`, `axis`, `start`, `end`
- **release**: end releases (hinges) of members. Acts on members/lines.
  - `at` which end (default both): both | start | end
  - `kind` hinge (default) | rigid
- **rigid**: make lines one rigid body: their nodes move together (rotations included), e.g. a rigid floor tying column heads. Acts on members/lines.
- **set**: change the section, material or type of members. Acts on members/lines.
  - `type` member type: beam | rib | truss
  - also `sec`, `mat`, `axis`
- **arc**: a true circle-arc member (one AxisVM line) from a start point through a point on the arc to an end point.
  - `points` * [start, a point on the arc, end] in m
  - `type` beam (default) | rib | truss | line (geometry only)
  - also `sec`, `mat`

### Surfaces

- **slab**: a slab (plate in bending) from corner points or contour lines. Acts on members/lines (optional).
  - `corners` three or more corner points [[x,y,z], …] in m (when no targets: the contour lines)
  - `t` * thickness [m]
  - also `mat`
- **wall**: a wall (shell) from corner points or contour lines. Acts on members/lines (optional).
  - `corners` three or more corner points [[x,y,z], …] in m (when no targets: the contour lines)
  - `t` * thickness [m]
  - also `mat`
- **shell**: a shell (bending and membrane) from corner points or contour lines. Acts on members/lines (optional).
  - `corners` three or more corner points [[x,y,z], …] in m (when no targets: the contour lines)
  - `t` * thickness [m]
  - also `mat`
- **membrane**: a membrane (in-plane only) from corner points or contour lines. Acts on members/lines (optional).
  - `corners` three or more corner points [[x,y,z], …] in m (when no targets: the contour lines)
  - `t` * thickness [m]
  - also `mat`

### Supports

- **support**: supports at nodes or along lines (targets), or at points. Acts on nodes, members/lines (optional).
  - `kind` fixed (default) | pinned | roller (vertical only)
  - `points` points [[x,y,z], …] in m (when no targets)

### Loads and combinations

- **case**: create a load case, optionally with the self-weight of all elements.
  - `name` * case name, one word (G, Q, SNOW)
  - `self_weight` add self-weight
  - `group` the load group it belongs to (made with load_group), for automatic combinations
- **self_weight**: self-weight of all elements into a load case.
  - also `case` *
- **area_load**: uniform area load on slabs, walls or shells [kN/m²] (pz < 0 is downward). Acts on surfaces.
  - `pz` vertical (global z) [kN/m2]
  - `px` x [kN/m2]
  - `py` y [kN/m2]
  - `mode` global (default) | local | projected
  - also `case` *
- **panel**: a two-way load panel on a closed loop of lines: it has no stiffness and hands area loads to the members along its edges (floors and roofs carried by beams). Reply: its number pN. Acts on members/lines.
- **panel_load**: uniform area load on a load panel [kN/m²] (pz < 0 is downward).
  - `panel` * load panel number (pN from 'panel')
  - `pz` vertical (global z) [kN/m2]
  - `px` x [kN/m2]
  - `py` y [kN/m2]
  - `mode` global (default) | local | projected
  - also `case` *
- **line_load**: uniform load along beams or ribs [kN/m] (qz < 0 is downward). Acts on members/lines.
  - `qz` vertical (global z) [kN/m]
  - `qx` x [kN/m]
  - `qy` y [kN/m]
  - `mode` global (default) | local (member axes) | projected (per m of plan length: snow)
  - also `case` *
- **point_load**: force or moment at nodes, or at a point [kN, kNm] (fz < 0 is downward). Acts on nodes (optional).
  - `fz` fz [kN]
  - `fx` fx [kN]
  - `fy` fy [kN]
  - `mx` mx [kNm]
  - `my` my [kNm]
  - `mz` mz [kNm]
  - `point` a point [x,y,z] in m (when no targets)
  - also `case` *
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
- **partial_load**: a distributed load on PART of beams/ribs, or a trapezoid (qz at 'from', qz_end at 'to') [kN/m]. Acts on members/lines.
  - `qz` vertical at the start of the loaded part [kN/m]
  - `qz_end` vertical at the end of the loaded part (trapezoid; default = qz) [kN/m]
  - `qx` x [kN/m]
  - `qy` y [kN/m]
  - `from` start: ratio 0..1 or length '1.2m' (default 0)
  - `to` end: ratio 0..1 or length '4.8m' (default 1)
  - `mode` global (default) | local
  - also `case` *
- **temperature**: a uniform temperature change of members [deg C, + = warmer]. Acts on members/lines.
  - `dt` * temperature change [C]
  - also `case` *
- **load_group**: a load group (permanent / variable actions with psi and gamma factors) for automatic combinations.
  - `name` * group name, one word
  - `type` * permanent | incidental (variable: imposed, snow, wind) | exceptional | seismic
  - `psi0` combination factor
  - `psi1` frequent
  - `psi2` quasi-permanent
  - `gamma` partial factor (unfavourable)
  - `gamma_inf` partial factor (favourable)
  - `exclusive` its cases never act together (e.g. wind directions)
- **auto_combinations**: AxisVM generates the design-code combinations from the load groups.
  - `kinds` which (default all four): uls | sls | freq | quasi | uls_ab
- **combo**: a load combination of existing cases.
  - `name` * combination name, one word (ULS1)
  - `type` * uls | sls (characteristic) | freq | quasi | seismic | acc | other
  - `factors` * {case: factor}, e.g. {G: 1.35, Q: 1.5}

### Move, copy, mirror

- **move**: move members, surfaces or nodes by dx/dy/dz; attached members stretch. Acts on nodes, members/lines, surfaces.
  - `dx` dx [m]
  - `dy` dy [m]
  - `dz` dz [m]
- **copy**: copy members and surfaces by dx/dy/dz (several copies, each further); geometry, type, section, material and thickness are copied, supports and loads are not. Acts on members/lines, surfaces.
  - `dx` dx [m]
  - `dy` dy [m]
  - `dz` dz [m]
  - `copies` how many copies (default 1)
- **mirror**: a mirrored copy of members and surfaces about a plane x=…, y=… or z=…. Acts on members/lines, surfaces.
  - `plane` * the mirror plane: 'x=6' | 'y=0' | 'z=3' (m)

### Design

- **design**: make beams steel (EN 1993) or timber (EN 1995) design members, so the analysis also gives their utilisation (results: of 'design'). Acts on members/lines.
  - `material` * steel | timber
  - `ky` buckling length factor about y (default 1)
  - `kz` about z (default 1)
  - `braced` fully braced: cross-section checks only, no (lateral-torsional) buckling

### Selection

- **select**: select elements in AxisVM (so the user sees them, or for a later 'sel' target). Acts on nodes, members/lines, surfaces.

### Edit

- **delete**: delete elements; AxisVM renumbers the rest (not in a batch). Acts on nodes, members/lines, surfaces.
- **intersect**: intersect lines so crossing members connect (fixes mesh errors; not in a batch). Acts on members/lines (optional).

### Analysis and results

- **analyze**: run an analysis: linear (meshes unmeshed surfaces first), vibration (frequencies) or buckling (critical load factors); not in a batch.
  - `kind` linear (default) | vibration | buckling
  - `case` vibration: the case whose loads give the masses; buckling: the case whose loads buckle
  - `modes` how many modes (vibration 6, buckling 3)
  - `mesh_size` mesh size (default: automatic)
- **results**: answer: maximum displacement, reactions and member forces of a case or combination (changes nothing; not in a batch).
  - `of` * case or combination name, or envelope:uls / envelope:sls (max/min with the governing combination), or design (steel/timber utilisation)

## For AI apps: the ops tool

The same functions are the `ops` tool of the MCP server. It is listed only when `NEXTRA_OPS=1` is set, because every tool
costs tokens in every session. AI apps normally use the shorthand through `edit`.
`ops {action:'run', calls:[{fn, args, targets}, …]}` runs several functions as ONE undo step. A target `$2` means what
call 2 made, for example beams and then loads on them. A failing call is reported and the others are kept, unless
`atomic: true` is given. `delete`, `intersect`, `analyze` and `results` run on their own, not in a batch.

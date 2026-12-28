# NextraAxisVM: all tools and commands

What an AI app (Claude, ChatGPT / Codex, a CLI in the Nexiy panel) can call, and every function of the panel's command
line. The tools run on your computer, on the AxisVM model you have open. Every change is one AxisVM undo step.

## The eight tools

| Tool | What it does |
|---|---|
| `view` | A picture: the model with handle tags (n5, l12, d3) and a grid to zoom into, results as colours, or a screenshot of AxisVM's own window. |
| `query` | Text, cheapest first: the model, loads, results (displacements, reactions, forces, envelopes, steel and timber utilisation), the structure check (loose ends, columns on beams, odd levels, duplicates, loose parts), the catalogue, AxisVM's own API, docs, AxisVM's state and open dialogs, instances. |
| `edit` | Changes the model with short shorthand lines (one undo step); runs analyses (linear, nonlinear, vibration, buckling); imports and exports DXF, IFC, AXS, PDF and Rhino geometry; opens, saves and starts models. |
| `run` | Python on the open model (PyAxisVM, raw COM and verified helpers) for what the shorthand does not cover; one undo step. |
| `undo` | Back to before a checkpoint, or the last N steps, through AxisVM's own undo (refuses if you edited in AxisVM since). |
| `memory` | Your preferences, workflows, learned rules, scripts and the open model's project note, kept outside the plugin. |
| `ops` | The command line's typed functions (geometry, members, surfaces, loads, design, mesh, analysis, checks, questions, files and AxisVM's window: tab, show, view, show_selected); one undo step per call or per batch. |
| `parametric` | A structure with sliders in its own window: the AI writes the logic once, you move the sliders and AxisVM follows (Live) or gets it when you press Send, with no AI. Saved ones are in Nexiy's Saved list. |

### Arguments

**`view`**: Image of the AxisVM model with an 8x8 grid (A-H x 1-8) and handle tags (n5 node, l12 line, d3 domain). Crowded → per-cell counts, then focus:'C3:E5'. focus also takes handles 'l3 d1' or a filter 'type:beam' (isolate hides the rest). Results: case|combo + result:'deformed'|'Nx'|'Vz'|'My'|'Mz'. target:'axisvm' = screenshot of AxisVM's own window (its result displays). For how it looks or is arranged; numbers come from query, and an edit's reply already lists what changed.

- `target` (model | axisvm)
- `view` (string): iso|top|front|back|left|right (axisvm: front|top|side|persp)
- `focus` (string): cells 'C3:E5' of the last image | handles 'l3 d1' | filter 'type:beam'
- `isolate` (boolean)
- `tags` (auto | on | off | nodes)
- `case` (string)
- `combo` (string)
- `result` (string)
- `scale` (number)
- `size` (list): [w,h] px, default 800x600

**`query`**: Text, cheapest first. model: summary → list (filter 'type:beam' 'l3 d1' 'section:IPE*' 'vertical' 'sel' 'bbox:…') → level:'detail'. loads: cases, loads per case (filter 'case:G'), combinations. results: case|combo, kind summary|displacements|reactions|forces (N Vy Vz T My Mz)|surface|stresses (members, von Mises)|surface_stresses|line_supports|surface_supports|edges (edge hinges)|design (steel/timber utilisation); filter 'sel' = AxisVM's selection; combo:'envelope:uls'|'envelope:sls' = max/min with the governing combination. Recipes per question: docs 'results'. structure: the frame checked from its numbers (member ends meeting nothing or lying on a member with no node, columns on beams, beams on a level of their own, members placed twice, loose parts with no support); run it after building or changing a structure. catalog: 'IPE 3*' | 'material C30*'. api: the open AxisVM's COM type library ('families' = the whole API by area with Nextra's route; 'family:design'; 'line load'; 'IAxisVMLoads.AddBeamDistributed'; 'RSurfaceAttr'). context: one call for a task (filter: the task in words) → the matching shorthand lines, library scripts and, if needed, API members, under max_bytes. docs, library, status (works while a call runs; 'this session's own … call' is your own call still working, NOT AxisVM busy; shows AxisVM dialogs with a screenshot; answer:'<button>' presses it), instances.

- `scope` (model | loads | results | structure | catalog | api | context | docs | library | status | instances)
- `instance` (string): bind this session to the AxisVM with this file open (or pid); sticky; accepted by every tool
- `filter` (string)
- `level` (summary | list | detail)
- `case` (string)
- `combo` (string)
- `kind` (string)
- `limit` (integer)
- `offset` (integer)
- `name` (string)
- `analysis` (linear | nonlinear): results: linear (default) or nonlinear (the last load level)
- `answer` (string): status only: press this button in AxisVM's dialog (only if safe / user agreed)

**`edit`**: Change the model with NextraAxisVM shorthand (one action per line, applied independently, per-line errors; grammar: query {scope:'docs', filter:'shorthand'}), e.g. 'column 0,0,0 0,0,3.5 sec=HEB 200 mat=S 235 @ x=0:6:12'. One AxisVM undo step + checkpoint; replies with the model delta. Also analyze:'linear' (meshes unmeshed domains) | 'nonlinear' + analysis_case (geometric, P-delta; results with analysis:'nonlinear') | 'vibration'|'buckling' + analysis_case (frequencies / critical load factors in the reply), import (.dxf .ifc .axs .pdf, Rhino AxisBridge .json), export (.dxf .ifc), open/save/new. Works only in the AxisVM the user opened.

- `ops` (string)
- `atomic` (boolean)
- `dry_run` (boolean)
- `label` (string)
- `analyze` (linear | nonlinear | vibration | buckling)
- `analysis_case` (string): nonlinear/vibration/buckling: the load case (its loads / masses / buckling loads)
- `increments` (integer): nonlinear: load increments (10)
- `geometric` (boolean): nonlinear: geometric nonlinearity (true)
- `modes` (integer)
- `mesh` (string): 'all' | 'd1 d2' | 'all size=0.5'
- `mesh_size` (number)
- `import` (string)
- `import_options` (object)
- `export` (string)
- `open` (string)
- `save` (string)
- `new` (boolean)

**`run`**: Run Python on the bound AxisVM (one undo step + checkpoint + model delta). Names: app, model (raw COM), ax (enums/records), pyax (PyAxisVM), kit (verified helpers), h('l3'), q('type:beam') → (nodes, lines, domains), snap(), args. Errors come back with the failing lines; fix with patch instead of resending.

- `code` (string)
- `patch` (list)
- `lib` (string)
- `file` (string)
- `args` (object)
- `save_as` (string)
- `doc` (string)
- `label` (string)

**`undo`**: Revert to before a checkpoint (from edit/run replies) or the last N steps, through AxisVM's own undo. Refuses if the model was changed in AxisVM after the checkpoint unless force:true.

- `checkpoint` (string)
- `steps` (integer)
- `list` (boolean)
- `force` (boolean)

**`memory`**: User memory outside the plugin. list (call at session start: preferences, workflows, learned rules, script library) | save_pref {text:'key: value'} | set_prefs | save_workflow {name, when, text} | log_mistake {text, fix} | compact (show proposal to user) → set_rules | save_script {name, code, doc} | read_script {name} | delete_script | project (this model's note: codes, loads, decisions, open questions) | save_project {section, text, replace?}.

- `action` (list | save_pref | set_prefs | save_workflow | log_mistake | compact | set_rules | save_script | read_script | delete_script | project | save_project)
- `section` (Assumptions | Loads | Decisions | Open questions)
- `replace` (boolean)
- `text` (string)
- `fix` (string)
- `name` (string)
- `code` (string)
- `doc` (string)
- `when` (string)

**`ops`**: Typed AxisVM functions (the Nexiy command line's 55: geometry incl. rotate / polar copies, members, surfaces and holes, supports, loads, design, mesh, analysis, structure_check, questions (model, loads, catalog, results), files (save, import, export), and AxisVM's window: tab, show (a result as contours / diagrams), view (direction, wireframe / rendered), show_selected). list → functions with typed slots + the model's cases, combinations, sections, materials; elements → targetable handles; run {fn, args, targets} or a batch run {calls:[{fn,args,targets},…]} = ONE undo step ('$2' = what call 2 made; atomic:true = all or nothing). Each call runs as one shorthand line (shown in the reply).

- `action` (list | elements | selection | run)
- `fn` (string)
- `args` (object)
- `targets` (list)
- `calls` (list)
- `atomic` (boolean)
- `label` (string)
- `limit` (integer)

## Every command (the `ops` tool and the command line)

The same 55 functions are typed in the panel's Command mode or called by an AI app with `ops {action:'run', fn, args, targets}`. Each one with its inputs: the Commands page.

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

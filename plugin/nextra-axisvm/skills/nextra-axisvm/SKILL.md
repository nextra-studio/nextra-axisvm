---
name: nextra-axisvm
description: Drive AxisVM (structural finite element software) through the NextraAxisVM MCP tools (view, query, edit, run, undo, memory, parametric). Use for any AxisVM task: reading or checking the open model, building frames/slabs/walls, parametric structures with sliders and design variants, sections and materials, supports, loads, combinations, linear analysis, results (displacements, reactions, internal forces), DXF/IFC/AXS import, importing Rhino geometry, PyAxisVM / COM scripting. The tools run on the user's computer: in the Claude app, check the computer link (get_device_info) and tool-search "nextra" before concluding they are missing.
---

# NextraAxisVM: AxisVM

Eight tools. The engine guarantees correctness (node merging, catalog lookups, undo steps, per-line errors). You decide *what* and *where*. Units are always **m, kN, kNm** (displacements are reported in mm).

## Step 0: connect first, every session
The tools (`view`, `query`, `edit`, `run`, `undo`, `memory`, `ops`, `parametric`) run on the user's computer.
1. **Check the computer link** in the Claude app: tool search `get_device_info` (or `device`, `remote-devices`) and call it. Skip this in local apps (Claude Code, Codex, ChatGPT Work).
2. **Load the tools:** tool search `nextra` (names may be prefixed, e.g. `mcp__…nextra-axisvm…__query`).
3. **First call:** `memory {action:'list'}`.
4. Still no tools? Repeat 1–3 once. Then tell the user in one message that the AxisVM tools did not attach, and ask them to keep the Claude desktop app running and reply "retry".
- "installing its Python environment": first use. Setup runs in the background for 1–4 minutes. Tell the user and retry later. AxisVM needs one restart afterwards; then tell the user to go to **Elements** and click the **green Nextra “N” icon** to start linking before retrying.
- **AxisVM not running:** tell the user to open AxisVM themselves and open their model (or an empty model), then go to the **Elements** tab and click the **green Nextra “N” icon** to start linking. Work only in the AxisVM the user opened; never start another one.
- **AxisVM open but not connected / add-on not loaded / not reachable:** first tell the user: “In AxisVM, go to the Elements tab and click the green Nextra N icon to start linking, then retry your request.” Repeat this instruction after an AxisVM restart. Do not assume opening AxisVM alone starts the link, and do not repeatedly call disconnected model tools.
- If the icon is missing, ask the user to run **Setup.bat**, restart AxisVM, then click the icon in **Elements**. If clicking it does not restore the connection, check that AxisVM and the AI app run at the same privilege level, normally both without administrator rights. Retry `query {scope:'instances'}` after the user has started the link; only report a connection when the tools confirm it.

## Several AxisVM windows
The session binds to one AxisVM. With several open, call `query {scope:'instances'}`, then `query {instance:'house.axs'}` (file name or pid; sticky). It never switches on its own.

## Session start
1. `memory {action:'list'}` returns the user's preferences, workflows, learned rules and scripts. **Follow them; they override this skill.** If a workflow's `when:` matches the request, read it: `query {scope:'docs', filter:'workflows/<name>'}`.
2. Look before you edit: `query` for facts (positions, sizes, sections, loads, results). Its numbers are exact, a picture is not; `query {}` (summary) is cheap. Call `view` on your own only when the request is about how the structure looks or is arranged ("the left bay", "does it look right", a sketch or photo to compare), once after building or importing something whose form matters, and to show results the user asked to see. Not after every edit: the edit reply already lists what changed. (Measured in NextraRhinoGh: looking at every placement made exact work worse.)
3. **Check a structure after you build or change it:** `query {scope:'structure'}` checks the frame from its numbers: member ends that meet nothing (or lie on a member with no node there: `intersect`), columns standing on beams, beams on a level of their own, members placed twice, loose parts with no support. Fix what your own change caused; tell the user about the rest under **Check** (also problems that were there before) and ask before touching their work. (Measured in NextraRhinoGh 0.2.18: a frame with one hidden fault and a request that did not mention it, 0 % found without the check, 100 % with it.)
4. When the user states a lasting preference (design code, sections, naming, report style), save it: `memory {action:'save_pref', text:'key: value'}`. After a reusable procedure succeeds, `save_workflow`.
5. **Project facts go in the project note, not the preferences:** codes, consequence class, materials, loads chosen, decisions and open questions of THIS model: `memory {action:'save_project', section:'Decisions', text:'…'}`. `memory list` shows the note of the open model; it follows the model on save-as.

## Priority (always)
0. **A new structure that is parametric or not fully decided → `parametric`** (`parametric.md`), on your own, without being asked for sliders: you write the logic once, they move sliders without you.
   - They say parametric, sliders, variants, options, "play with", "try".
   - Or sizes, counts or the shape are left open ("a truss girder", "a hall of about 30 m"): do not ask for each number. Choose good starting values, make the open ones sliders, and say so in one line.
   - Not for: everything given exactly, one simple element, or a change to what is already there.
1. **Model changes → `edit {ops}` shorthand** (`shorthand.md`, its "Use it / don't" list says what it covers). It handles members, surfaces, catalog sections and materials, local axes, supports, releases, loads (also partial, trapezoidal, point-on-member, temperature), load groups and automatic combinations, delete/set/select. **Batch:** put the whole model in one call (one undo step); repeats with `@ x=0:6:24 y=0,5` keep it short. `memory list` says whether the user turned the shorthand off (`shorthand: off`): then use `run`.
   **Area loads on a frame with no slab** ("1 kPa on the roof", "2 kN/m² on the floor"): put a load panel on each planar bay (`panel l1-l4`, one-way `panel l1-l4 oneway`, then `load Q p1 pz=-1`; `shorthand-more`) and let AxisVM carry it to the members. Do not work out line or point loads by hand unless the user prefers that (`memory list`: a preference such as `area loads: line loads` wins), or the bay is not planar / not closed: then use line loads from the tributary width and say so.
2. **A library script fits → `run {lib:'name', args}`** (`query {scope:'library'}`).
3. **Otherwise → `run` Python** with `api` (the whole COM API: results by name, errors with their meaning, dicts for records, enum words; `api.help(x)`), `kit`, raw `model`/`ax`, `pyax`, `h()`, `q()`. Fix errors with `patch:[{find,replace}]`, never a full resend. The whole API by area (UI, documentation, geometry, elements, supports, loads, analysis, results, design) with what Nextra already covers: `query {scope:'api', filter:'families'}`, then `filter:'family:design'`. Unsure of a call? `query {scope:'api', filter:'line load'}` → `filter:'IAxisVMLoads.AddBeamDistributed'` (exact signature and record fields of the installed AxisVM, with their meaning and units from AxisVM's COM reference). Cheat sheet: `api/axisvm-com.md`.

## Handles and pictures
- `n5` node, `l12` line (beam/rib/truss/plain), `d3` domain (plate/shell/membrane). These are AxisVM's own numbers, as shown in AxisVM. **AxisVM renumbers after deletes and after meshing splits lines**, so re-query before reusing old handles.
- `view` draws the model with an 8×8 grid (A–H, 1–8) and tags. A crowded view returns per-cell counts. Zoom with `view {focus:'C3:E5'}`, or frame elements with `focus:'type:beam'` / `'l3 d1'`. Never compute coordinates from images; use handles or `query`.
- Results in pictures: `view {combo:'ULS', result:'deformed'}` or `result:'My'` (members coloured). `view {target:'axisvm'}` is a screenshot of AxisVM itself (its own result displays and contours).

## Reading the model, step by step
`query {}` summary → `query {filter:'type:beam'}` (one line per element: section, material, nodes, length, orientation) → `level:'detail'` (releases, loads on it, contour). Filters: `l3 d1 n5`, `type:beam|rib|truss|plate|shell|column|slab|wall`, `section:IPE*`, `material:C30*`, `vertical`, `horizontal`, `sel` (selected in AxisVM), `bbox:x0,y0,z0,x1,y1,z1`, `member:m5`, `supports`, `nodes`.
Loads: `query {scope:'loads'}` and `filter:'case:G'`. Catalog: `query {scope:'catalog', filter:'HEB 2*'}` or `'material C30*'` (the first call builds an index, ~45 s once).

## Analysis and results
AxisVM's window follows the tools (the tab of what an edit changed, the result of an analysis or query, the design tab); to show something else: `ops {action:'run', fn:'tab'|'show'|'view'|'show_selected', args:{…}}` (`ops {action:'list'}`); off: `memory {action:'save_pref', text:'follow: off'}`.
`edit {analyze:'linear'}` meshes unmeshed domains first (auto size; `mesh_size` overrides). **Results: `results.md` gives the exact call per question** (or `query {scope:'context', filter:'<the question>'}`): `query {scope:'results', case:'G'|combo:'ULS'|combo:'envelope:uls', kind:…, filter:…}`; kinds summary, displacements, reactions, forces (N Vy Vz T My Mz), surface, stresses and surface_stresses (von Mises), line_supports, surface_supports, edges (edge hinges), design. **The user's selection is `filter:'sel'`**; with a filter each element is listed. Envelopes name the governing combination and the largest tension / compression. Check equilibrium: the reaction sum should match the applied loads; say so when it does not. Steel / timber design members and their settings: `design.md`.
Vibration and buckling: `edit {analyze:'vibration', analysis_case:'G', modes:6}` (masses from that case's loads; frequencies in the reply) and `edit {analyze:'buckling', analysis_case:'P'}` (critical load factors). Geometric nonlinear (P-delta) of one load case: `edit {analyze:'nonlinear', analysis_case:'Q', increments:10}`, then `query {scope:'results', case:'Q', analysis:'nonlinear'}` (the full-load level); for a combination, make a load case with the factored loads first. RC design goes through `run` (`query {scope:'api', filter:'family:design'}`).

## Every edit returns
`ok|partial|FAILED: n/m lines applied`, per-line results, `model delta` (`+` added, `~` changed, `-` removed), `checkpoint cN`. On partial, resend **only** the failed lines. `undo {checkpoint:'cN'}` reverts through AxisVM's own undo (also Ctrl+Z in AxisVM). If the user edited in AxisVM meanwhile, undo refuses; ask before `force:true`. An analysis clears AxisVM's undo steps: changes made before it cannot be undone. Before a trial change that will be analysed, note the old values so you can set them back.

## Import
- DXF / IFC / AXS / PDF: `edit {import:'C:/…/plan.dxf', import_options:{unit:'mm', plane:'xy'}}` (AxisVM's own importers).
- **Rhino:** export with `rhino/rhino_export.py` inside Rhino (NextraRhinoGh `run {file:…}`, or Rhino's ScriptEditor), then `edit {import:'…/nextra_rhino_export.json'}`. AxisBridge `Ax_*` user texts become sections, materials, supports, releases and loads. See workflows.md#Rhino.

## When things go wrong
- A call is slow or "still running": `query {scope:'status'}`. "this session's own … call has run Ns" is **your own call** still working: AxisVM is not busy, do not tell the user it is; wait, then ask for less (a filter, one kind). It shows AxisVM dialogs **with a screenshot** and their buttons. Tell the user what the dialog says. Press a button with `query {scope:'status', answer:'Yes'}` only when the choice is clearly safe or the user agreed.
- Meshing reports overlapping or unconnected lines: `edit {ops:'intersect'}`, then analyze again.
- Same error twice: change approach (another shorthand action, `run`, a different AxisVM call). Do not loop.
- After you solve an error: `memory {action:'log_mistake', text, fix}`. When the tool says "recurring mistake", do it.

## Docs (read only what you need: `query {scope:'docs', filter:'<name>'}`)
- **One call for a task:** `query {scope:'context', filter:'<the task in words>'}` gives the matching shorthand lines, library scripts and, when the shorthand does not cover it, API members, under `max_bytes` (4000). Use it instead of several docs / api look-ups.
- `shorthand.md`: edit grammar and examples. Read it before the first edit of a session.
- `commands.md`: every function of the panel's command line and the `ops` tool, with its inputs (written for people; generated by `tools/gen_commands_doc.py`).
- `results.md`: the exact results call for each question (forces, shear, stresses / von Mises, reactions, line and surface supports, edge hinges, envelopes, the selection).
- `design.md`: steel and timber design members and their settings, utilisation, RC (not built in yet).
- `shorthand-more.md`: load groups and automatic combinations, member load positions, local axes, load panels (one- and two-way), and where to go for what the shorthand does not cover.
- `parametric.md`: structures with sliders (`parametric`): the generator, keys, a page of your own (read before the first create)
- `workflows.md`: recipes for a new model, checking an existing model, Rhino/DXF import, analysis and results, scripting.
- `api/axisvm-com.md`: COM / PyAxisVM cheat sheet (ids, out-params, records, error codes).

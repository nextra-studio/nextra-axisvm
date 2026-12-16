---
description: AxisVM COM in run: `api` (the whole API, results by name, errors explained), kit helpers, raw COM rules, common calls
---
# AxisVM COM in `run`: cheat sheet

Exact signatures of the **installed** AxisVM: `query {scope:'api', filter:'Interface.Member'}`. Records and enums by name (`'RLoadBeamDistributed'`, `'ELineType'`). Free words search everything (`'support force'`), also by meaning (`'von mises stress'`). Lookups add what AxisVM's own COM reference (`COM_doc*.pdf` in the AxisVM folder) says: what a call does, its error codes, and each record field's meaning and unit.

## `api`: the whole COM API, with the chores done (use it first)
`api.model` / `api.app` reach **every** interface and member (all ~3500, the same API C# sees), driven by the type library:
| you write | you get |
|---|---|
| `api.model.Nodes.Add(0, 0, 0)` | `1` (the new id) |
| `api.model.Results.Forces.GetAllLineSupportForcesByLoadCaseId(cid, 0, 'atLinearStatic')` | `{'SectionCounts': [...], 'Forces': [{'Rx': .., 'Rz': ..}, ...], 'PosX': [...], 'result': 1}`: out-parameters **by name**, records as dicts |
| `api.model.Results.Stresses.GetAllLineStressesByLoadCaseId(cid, 0, 'LinearStatic')` | `r['Stresses'][i]['lsvSo1']` (von Mises); an enum by its name or the unique rest of it |
| `api.model.Nodes.GetNodeCoord(2)` | `{'Value': {'x': .., 'y': .., 'z': ..}, 'result': 1}` (an in/out record left out is the answer) |
| `api.model.NodalSupports.AddNodalGlobal({'x': 1e10, 'y': 1e10, 'z': 1e10, 'xx': 0, 'yy': 0, 'zz': 0}, {}, {}, node)` | the support id: **dicts where records go**; True/False for `ELongBoolean` |
| `api.model.LoadPanels.AddFromLineIDs([1, 2])` | raises `ApiError: lopeLineIndexlListEmpty (-100002): …`: **a negative code raises** with its name and AxisVM's meaning |
| `api.model.Lines.Item[3].Length` · `api.model.LoadCases.Name[cid]` | indexed properties as in COM; interfaces come back wrapped, so the whole tree works |
| `api.help(api.model.LoadPanels)` · `api.help(api.model.LoadPanels.AddFromLineIDs)` · `api.help('von mises')` | the reference: signature, meaning, error codes, record fields with units |
- Mistyped members name the similar ones; a wrong enum word lists the valid ones; `repr(method)` shows its signature.
- Raw COM traps it handles: in/out arrays take a plain list (`api.model.Stages.GetPermLoadCases(1, [1])`); an in/out record after
  out-parameters is passed by name for you (`Lines.Item[3].GetBeamData({'x': 0.1}, {})`); an object AxisVM does not have
  comes back `None` (`api.model.SpectrumH`), or raises ApiError '(NULL)' from a method.
- Raw COM (`model`) cannot do those: a record after an out-parameter only by keyword (`GetBeamData(StartExcentricity=r)`), an
  in/out array only as a SAFEARRAY.
- `except api.ApiError as e:` (e.hint says what to do). The raw objects stay: `model`, `app`, and `.raw` on any wrapped one; `api.to_py(x)` turns raw records into dicts.
- `kit` helpers stay the way for the calls with traps the reference does not mention (load panels, one-way panels, design members, rib loads).

## Rules that prevent most errors (raw COM: `model`, `ax`)
- **1-based ids** everywhere (`model.Nodes.Item`, `Lines.Item[i]`, `LoadCases.Name[i]`). Collections: `.Count`.
- **Units:** m, kN, kNm, kN/m, kN/m². Stiffness kN/m and kNm/rad. AxisVM's "rigid" support stiffness is 1e10.
- **Return values:** most methods return a code or the new id. **> 0 = ok, ≤ 0 = error** (a negative error code). Check it with `kit.check(rc, 'what')`, which raises with the AxisVM error name.
- **Out-parameters come back as a tuple**, the code last: `vals, rc = model.Results.Displacements.GetAllNodalDisplacementsByLoadCaseId(case, 0, ax.atLinearStatic, ax.lbFalse)`.
- **Records** (`R…`) are created empty and filled: `st = ax.RStiffnesses(); st.x = 1e10`. Pass them positionally.
- **Enums** live on `ax`: `ax.ltBeam`, `ax.lbTrue`, `ax.sysGlobal`, `ax.cuiNoUserInteractionWithAutoCorrectNoShow`.
- `_V161`/`_V153` variants are newer versions of a call (more fields). Prefer the plain one unless you need the extras.
- Bulk calls are much faster than loops: `Nodes.BulkGetCoord(ids)`, `Lines.BulkGetLineData(ids)`, `Lines.BulkGetAttr_V161(ids)`, `Domains.BulkGetDomains(ids)`.
- The `run` call is already wrapped in SaveUndo + BeginUpdate/EndUpdate (one undo step). Do not call them yourself.

## Common calls
| task | call |
|---|---|
| node | `model.Nodes.Add(x, y, z)` → id · `kit.NodeIndex(model).get((x,y,z))` reuses existing |
| line | `model.Lines.Add(n1, n2, ax.lgtStraightLine, ax.RLineGeomData())` · `kit.chain(model, ni, n1, n2)` splits at nodes |
| beam / rib / truss | `model.Lines.Item[l].DefineAsBeam(mat, sec, sec, ax.RPoint3d(), ax.RPoint3d())` · `DefineAsRib(...)` · `DefineAsTruss(mat, sec, ax.lnlTensionAndCompression, 0.0)` |
| material | `model.Materials.AddFromCatalog(ax.ndcEuroCode, 'S 235')` · `kit.material(model, 'C30/37')` |
| section | `model.CrossSections.AddFromCatalog_V161(ax.csseI, 'IPE 300')` · `AddRectangular(name, b, h, ax.cspOther)` · `kit.section(model, 'rect 300x500')` |
| domain | `a = ax.RSurfaceAttr(); a.SurfaceType = ax.stPlate; a.Thickness = 0.2; a.MaterialId = m` → `model.Domains.Add([line ids], a)` |
| nodal support | `model.NodalSupports.AddNodalGlobal(kit.stiffness('pinned'), ax.RNonLinearity(), ax.RResistances(), node)` |
| line support | `model.LineSupports.AddEdgeGlobal(stiff, ax.RNonLinearity(), ax.RResistances(), line, 0, 0, 0, 0)` |
| release | `r = ln.GetStartReleases()[0]; r.yy.ReleaseType = ax.rtHinged; ln.SetStartReleases(r)` · `kit.releases(model, l, start='hinge')` |
| load case | `model.LoadCases.Add('G', ax.lctStandard)` |
| loads | `kit.nodal_force(model, case, node, (fx,fy,fz,mx,my,mz))` · `kit.beam_load(model, case, line, (qx,qy,qz))` (rib-aware) · `kit.area_load(model, case, domain, (0,0,-3))` · `kit.self_weight(model, case)` |
| combination | `model.LoadCombinations.Add('ULS', ax.ctULS1, [1.35, 1.5], [g, q])` |
| analysis | `model.Calculation.LinearAnalysis(ax.cuiNoUserInteractionWithAutoCorrectNoShow)` (mesh domains first: `edit {mesh:'all'}`) |
| results valid? | `model.Results.GetResultsValid(ax.atLinearStatic, case)` |
| displacements | `Results.Displacements.GetAllNodalDisplacementsByLoadCaseId / …ByLoadCombinationId(id, 0, ax.atLinearStatic, ax.lbFalse)` → records ex, ey, ez [m] |
| reactions | `Results.Forces.GetAllNodalSupportForcesByLoadCaseId(id, 0, ax.atLinearStatic)` → Rx … Rzz (index = support id) |
| line forces | `Results.Forces.GetAllLineForcesByLoadCaseId(id, 0, ax.atLinearStatic)` → (SectionCounts, Forces, PosX, rc); fields lfvNx lfvVy lfvVz lfvTx lfvMy lfvMz |
| surface forces | `Results.Forces.GetAllSurfaceForcesByLoadCaseId(id, 0, ax.atLinearStatic)` → per element `sfvCenterPoint.sfvMx` … |
| save | `model.SaveToFile(path, ax.lbTrue)` (with results) |
| selection | `model.Lines.GetSelectedItemIds()` · `model.Lines.Selected[i] = ax.lbTrue` |
| new model | `app.Models.New()`. X8 can return **-105** even when it worked: check `model.Nodes.Count == 0` after ~1–3 s. Never call New() twice (X8 then hung in a later design run) |

## Load panels (`model.LoadPanels`)
| task | call |
|---|---|
| two-way panel | `kit.load_panel(model, [l1, l2, l3, l4])` (= `LoadPanels.AddFromLineIDs([ids])`) → panel id |
| one-way panel | `kit.load_panel_oneway(model, [contour ids], [receiving ids])`: AddFromLineIDs, then `lp.Auto = ax.lbFalse`, `lp.SetLines(receiving)` (must return the count), then `lp.SelectedEdge[i]` per contour edge from `GetContourLineIDs` |
| load on a panel | `kit.panel_load(model, case, pid, (0, 0, -5))` (kN/m²) |
| its lines | `kit.panel_lines(lp, 'contour')` · `kit.panel_lines(lp, 'receiving')` (= GetContourLineIDs / GetLines) |
| delete | `model.LoadPanels.Delete(pid)` |
- The lines must form **one closed loop** (every end node shared by exactly 2 lines), or AxisVM raises "Catastrophic failure". `kit.load_panel` checks this first.
- **One panel per outline**: on lines that already have a panel, AxisVM returns the existing panel's id instead of a new one.
- Shorthand does all of this: `panel l1-l4` · `panel l1-l4 oneway` (`span=x|y`, `onto=l1,l3`).

## Results beyond displacements and member forces
Every `GetAll…By{LoadCaseId|LoadCombinationId}(id, 0, ax.atLinearStatic)` returns a tuple, the code last. Check it before reading.
| result | call → records |
|---|---|
| line support reactions | `Results.Forces.GetAllLineSupportForcesByLoadCaseId(…)` → (SectionCounts, values, …): `values` holds `SectionCounts[s-1]` records for support s, in order; fields Rx Ry Rz Rxx Ryy Rzz (kN/m, kNm/m) |
| edge connection (edge hinge) forces | `Results.Forces.GetAllEdgeConnectionForcesByLoadCaseId(…)` → one record per connection, `rec.ecfSection1` … `ecfSection3`, fields ecfvNx ecfvVy ecfvVz ecfvTx ecfvMy ecfvMz (kN/m, kNm/m) |
| surface support (foundation) pressure | `Results.Forces.GetAllSurfaceSupportForcesByLoadCaseId(…)` → per element `rec.ssfvCenterPoint.Rx/Ry/Rz` (kN/m²) |
| member stresses | `Results.Stresses.GetAllLineStressesByLoadCaseId(…)` → (SectionCounts, values): `lsvS1…9` normal, `lsvV1…9` shear, `lsvSo1…9` von Mises, `lsvPointCount` (stress points), in **kN/m²** (/1000 = N/mm²) |
| slab / wall stresses | `Results.Stresses.GetAllSurfaceStressesByLoadCaseId(…)` → `rec.ssvtmbCenterPoint.ssvTop / ssvMiddle / ssvBottom`, fields ssvSxx ssvSyy ssvSxy ssvSVM, in **kN/m²** (RSurfaceStressValuesTMB) |
| envelope of one element | `Forces.EnvelopeLineForce(line, section, …)` → values, PosX, governing combination · `EnvelopeLineSupportForce` · `AllEnvelopeLineForces()` (needs AxisVM's envelope set up) |
| envelope over combinations, any kind | loop `GetAll…ByLoadCombinationId(cid, …)` over the combos (`LoadCombinations.CombinationType[i]` = ULS / SLS), keep min and max with the combination. Or `query {scope:'results', combo:'envelope:uls', kind:…}`, which does this |
- **von Mises of members is `lsvSo1…9`**, not `lsvSeff1…9`: Seff is the *nonlinear* effective stress and reads 0 after a linear analysis (AxisVM COM reference).
- One `GetAll…` call reads the whole model, so on a large model (100k lines) each combination takes seconds. Filter the records, and do not read more kinds than you need.

## Design (steel EN 1993, timber EN 1995)
| task | call |
|---|---|
| steel design members | `kit.steel_design(model, [lids], ky=0.7, kz=1.0, braced=False)` (= `SteelDesignMembers.Add_V181(RSteelDesignParameters_V181, [lid])`; buckling factors in `p.EC_SIA_ITA.Ky/Kz`) |
| timber design members | `kit.timber_design(model, [lids], ky, kz, braced)` (= `TimberDesignMembers.Add_V173(…)`; `p.EC.Ky/Kz`, `CrossSectionIndex` per line) |
| utilisation | `model.SteelDesignResults.GetEfficiencyAndCombinationByLoadCombinationId(member, cid, 0, ax.atLinearStatic)` → (ratio, combination, …, code) · …ByLoadCaseId · same on `TimberDesignResults` |
| a design member's lines | `model.SteelDesignMembers.GetLineIds(member)[0]` |
| timber kmod inputs | `model.LoadCases.LoadDurationClass[case] = ax.ldcMedium` (ldcPermanent … ldcInstant) · `model.Lines.Item[l].Timber_ServiceClass = 2` |
- RC design has no helper: `query {scope:'api', filter:'family:design'}`.
- Shorthand: `design steel l1-l4 ky=0.7` · `design timber type:column` · results: `query {scope:'results', kind:'design'}`.

## Gotchas
- A beam on a domain edge becomes a **rib**. Rib loads need `AddRibDistributed` with `RLoadRibDistributed`; `kit.beam_load` picks the right one.
- **Meshing splits lines** and adds `edge` lines, so ids change. Query again after `analyze`.
- Model changes **invalidate results**. Analyze again before reading results.
- A modal dialog in AxisVM blocks every COM call. `query {scope:'status'}` shows it.
- PyAxisVM (`pyax`) is imported on first use (~30 s cold). Raw `model` calls are enough for most tasks. PyAxisVM adds conveniences such as `pyax.model.Lines[i]`, `pyax.model.coordinates()`, `pyax.model.Domains[i].plot()`.

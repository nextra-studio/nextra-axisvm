# NextraAxisVM: plan, scope and limits

Goal: a reliable AxisVM tool for AI agents with the same structure as NextraRhinoGh. It has a few token-lean tools, one
skill, and plugins for Claude and ChatGPT/Codex. It works on the model the user already has open.

## Architecture

```
AI app ──stdio MCP──> bridge/server/index.js (Node, zero-dependency, same role as NextraRhinoGh's bridge)
                         │ spawns and supervises one worker (timeouts, restart, setup on first use)
                         ▼
                 engine/ (Python 3.11 worker, PyAxisVM + comtypes, venv in %LOCALAPPDATA%\NextraAxisVM\venv)
                         │ COM, cross-process
                         ▼
   AxisVM.exe ◄── addon/NextraAxisVM.dll (C# add-on in AxisVM\AddOns): at AxisVM start-up it registers a host object
                  in the Running Object Table as !NextraAxisVM.Host.<pid>. The host hands out the live
                  IAxisVMApplication and runs C# jobs in-process (the Rhino import).
```

Why the add-on: an AxisVM started by the user is **not** in the Running Object Table, so `GetActiveObject` /
PyAxisVM `start_AxisVM(join=True)` cannot find it. Without the add-on, a COM client can only start a new, empty
AxisVM. This was verified on AxisVM X8 r1o. The add-on registers only its own .NET host, never AxisVM's application object.
AxisVM disconnects its app object when the last COM client leaves, which would kill a weak entry. A strong entry would
count as a connected client and change how AxisVM closes.

## Tools (6, same names and roles as NextraRhinoGh where they apply)

| tool | role |
|---|---|
| `view` | Image with an A–H × 1–8 grid and handle tags (`n12` node, `l4` line, `d2` domain). `target:'model'` is Nextra's own drawing: deterministic, with exact tags, crowded → per-cell counts → `focus`. `target:'axisvm'` captures AxisVM's own window, including result displays. |
| `query` | Text, cheapest first. `model` summary → list (one line per element) → detail. `loads`, `results` (displacements, reactions, member forces, after analysis), `catalog` (materials and sections), `api` (installed type library search), `docs`, `library`, `status`, `instances`. |
| `edit` | A compact model **shorthand** (one line = one action, applied independently with per-line errors) for materials, sections, beams/columns/ribs/trusses, plates/shells/membranes, holes, supports, releases, load cases, loads, and combinations. Also delete/set/select, open/new/save, import (DXF, IFC, AXS, PDF, Rhino AxisBridge JSON), export (DXF, IFC), and analysis. |
| `run` | Python with PyAxisVM and helpers (`model`, `ax`, `h('l4')`, `q('type:beam')`, …). It supports patch edits and a script library, and reports the model delta and a checkpoint. |
| `undo` | Revert to a checkpoint using AxisVM's own undo (each edit/run is one undo step). |
| `memory` | Preferences, workflows, learned rules, mistake log, script library, all in `%APPDATA%\NextraAxisVM\user`. |

The full AxisVM COM API has 204 interfaces and about 5,000 methods. It is not exposed as tools. The skill and
`query {scope:'api'}` lead the model to the right call. `edit` covers the common modelling path in one call, and `run`
covers the rest.

## Possible, and planned (v0.1)

- Work on the **already open** AxisVM, including several instances (bind by file name or pid; sticky, like NextraRhinoGh).
- Start AxisVM, open/new/save `.axs`.
- Read the model compactly from bulk COM calls (nodes, lines with element types, sections, materials, domains, supports, loads, cases, combinations).
- Build and change models through the shorthand: catalog materials and sections (Eurocode catalog names), parametric sections, element definition, domains with holes, supports, end releases, self-weight, nodal/line/area loads, combinations.
- Import DXF / IFC / AXS / PDF through AxisVM's own importers, and export DXF / IFC.
- **Rhino import:** the existing AxisModelBuilder from *plugin dev 02* (the "N. Rhino Import" add-on) runs headless inside the add-on. It reads the AxisBridge JSON (schema 2) without a dialog and returns a JSON report. A Rhino-side exporter script (no AxisBridge plug-in needed for plain geometry) is shipped for NextraRhinoGh `run`.
- Linear static analysis, and also nonlinear, vibration and buckling when the model is set up for them.
- Results as text: nodal displacements, support reactions, line/member internal forces (extremes), domain internal forces (extremes).
- Vision: Nextra drawing with tags, plus captures of AxisVM's window.
- Undo through AxisVM's undo stack. One edit/run is one step.
- Setup without a terminal: `Setup.bat` (or the bridge on first use) installs uv, Python 3.11, PyAxisVM, the add-on, and checks.
- Plugins: Claude Code / Desktop (marketplace + ZIP), ChatGPT/Codex (marketplace + ZIP), an agent kit, and `.mcpb`.

## Not possible, or deliberately out of scope

- **No add-on, no attach.** Attaching to an AxisVM that was already open needs the add-on loaded at AxisVM start. After setup, AxisVM must be restarted once. Without it, the tools can still start their own AxisVM.
- **Elevation mismatch.** If AxisVM runs "as administrator" and the AI app does not (or the reverse), Windows hides the ROT entry. Both must run at the same level.
- **Modal dialogs block COM.** While AxisVM shows a dialog, COM calls wait. The worker reports the dialog title (`query {scope:'status'}`). It does not click dialogs.
- **Only one model per AxisVM.** COM exposes `Models.Item[1]` only. Use separate AxisVM instances for several models.
- **Undo is AxisVM's stack.** Manual edits made after an AI edit sit on top of it. `undo` detects that the model changed since the checkpoint and asks for `force`.
- **Element numbers renumber after deletes** (AxisVM behaviour). Handles are AxisVM's own numbers, as shown in AxisVM. After a delete the reply says so.
- **Design checks** (steel/RC/timber design, reinforcement) are reachable through `run` and `query {scope:'api'}`. They have no shorthand in v0.1.
- **Direct .3dm reading** without Rhino is not included. Rhino geometry goes through the exporter script (Rhino open, NextraRhinoGh or the Rhino script editor) or the AxisBridge plug-in.
- **Result contour images** come from AxisVM's own window (`view {target:'axisvm'}`). Nextra's drawing shows the model, not contours.
- AxisVM licence, modules (DXF/IFC import need the corresponding AxisVM modules) and versions: tested on **AxisVM X8 r1o** (COM type library 18.100). Other versions load their own type library through comtypes. Features that are missing there return an error.

## AxisVM 27, batch operations, Nexiy in AxisVM (December 2026)

See [REPORT_FINAL_2026-12-03.md](REPORT_FINAL_2026-12-03.md): what changed, the checks against hand calculations, and a measured comparison with AxisVM's own AI agent.

## Nexiy's panel: user requests (2026-12-03)

- [x] Slimmer panel: smaller text, slim icon-style buttons, the first explanation cut to one line (also in NextraRhinoGh)
- [x] Replies shown as Markdown (bold, lists, tables, code), equations in LaTeX style (also in NextraRhinoGh)
- [x] An attach button for pictures and files (DXF, IFC, AXS, PDF, CSV…), also paste and drop (also in NextraRhinoGh)
- [x] Nexiy's actions on the AxisVM window as in NextraRhinoGh (eating sushi, onigiri and the other routines)
- [x] Command line: every function the decision API has (the whole `ops` menu), not only the shorthand words
- [x] Command line like Rhino: type a function (e.g. `support`), see the candidates, press Enter, then step by step it asks
      for each input and shows what to type and in which format (points `x,y,z`, elements `n1 n4`, kind `fixed|pinned|roller`,
      numbers with their unit); Enter accepts a default, Esc cancels; the result runs as one undo step
- [x] Every API function reachable from the command line, with its own prompts
- [x] Command line, second round (user, 2026-12-03: "points, places and lines do not really exist; it should be
      comprehensive, like Rhino and StructureWeb"). AxisVM's API cannot take a click in its own view, but it can read and
      set the selection, so:
      - [x] a pick view in the panel while a step wants points or elements: the model drawn (top / front / side / iso),
            nodes, members and surfaces; click a node to use it as a point or a target, click a member or a surface to
            pick it, click empty space to place a point on the grid (snap to nodes, grid step)
      - [x] points one at a time as in Rhino: `x,y,z`, `@dx,dy,dz` from the last point, a node handle `n5`, or AxisVM's
            selected node; a rubber band from the last point; Enter ends a multi-point step; `u` takes the last one back
      - [x] elements: AxisVM's selection is used live (selected there, shown in the prompt, Enter takes it); a selection
            made before the command is used without asking (selection first, as in Rhino)
      - [x] the prompt as in Rhino: `beam › Start point ( Sec=IPE 300  Mat=S 235  Undo ):`, options as clickable chips,
            the default in < >, Enter takes it; Enter or Space on an empty line repeats the last command
      - [x] `ops {action:'selection'}`: AxisVM's selection now, 66 ms, for the prompts to poll
      - [x] functions that take elements OR points (beam, column, support, point load) start with "first point, or pick
            …": a typed or clicked point goes to the points step, a picked element is a target
      - [x] defaults as in Rhino: section and material `<HEB 200>` from the last value used in the panel, else the model's
            newest; Esc in layers (the text, the picks, the command)
      - [x] checked in the harness on AxisVM 27 (NEXIY_HARNESS_JS=test script): 12 of 12 (typed and relative points, a
            node click, a grid click, Undo, preselection, live selection, Enter repeats, Esc)
      - [x] Space as Enter on an empty line, and Up/Down through the typed history, as StructureWeb (harness 14 of 14)
- [x] CLI settings as in NextraRhinoGh: per CLI (Claude Code, Codex, Gemini CLI) its model, whether it is installed and
      signed in, its path and version, and a "test" button; today the panel only picks which CLI LLM mode uses
- [x] give info of these refactor to nextra.rhinogh as well and update or if thats better then hybrid or both consinstat style of ui and settings of connections well plz.
- [x] nexiy mode same as nextra.rhinogh plz caos or size or these things same and actiity.

## Quick (decision API) in AxisVM: measured with a real provider (2026-12-03)

- [x] First real run: 33 of 58 right (57 %), median 0.56 s. The misses were in the AxisVM layer, for example one number copied
      into every load component, "IPE 360" read as "IPE", "200 thick" taken as 200 m, and loads put on members instead of nodes.
- [x] After tuning that layer: tuning set 58 of 58 (OpenAI, median 0.50 s); Gemini 50 of the 51 cases its rate limit let through.
- [x] Fresh held-out set of 28, written before it was run (Gemini, because the OpenAI key ran out of credits): 19 of 28
      (68 %) with the host before tuning, **26 of 28 (93 %)** after it, median 0.65 s. One miss was a rate limit, the other a real
      miss (an SLS combination). The gate (≥ 90 %, ≤ 1 s) is met on this set.
- [x] "Pin the slab corners" uses the slab's own outline nodes: `ops elements` now gives `corners` for surfaces and `ends`
      for members, so a column foot standing on the slab is not supported too.
      Checked live in AxisVM 27: a 6 × 6 m slab with a column at its centre gives corners n1–n4, not the foot n5; undo restored it.
- [x] The first held-out set (3 of 6) joined the tuning pool: "another bay", "columns on top", "a pinned foot" are read now.
      Tuning pool 62 of 65 (95 %, Gemini); fresh set again 26 of 28, both misses rate limits.
- [x] Add credits to the OpenAI key (it ran out on 2026-12-03), then re-measure Quick on OpenAI. The misses are composed requests ("another bay, same as the others", "columns on top of the
      existing ones", "a pinned foot for the left column"). Next: a larger held-out set, written before it is run, then the gate
      (≥ 90 % held out, ≤ 1 s).
- [x] LLM mode: the CLI model is picked from a list, not typed: Codex's own list (its models cache), Claude Code's aliases
      (opus, sonnet, haiku) plus the Anthropic list when a key is saved, the Gemini list when a Gemini key is saved; "Other…"
      for any other id. Changing the CLI clears the model. The panel starts in LLM mode.
- [x] The model name comes live from the CLI (user, 2026-12-03): every run reads the model the CLI reports (Claude Code's
      init line, Gemini CLI's init line; Codex: -m or its config.toml "model"), shows it in the live card and the answer,
      and keeps it per CLI (%APPDATA%\NextraAxisVM\cli-models.txt). The dropdown shows "the CLI's default · <its configured
      model>" and the last reported model as "used last". Checked with real runs: Codex gpt-6.1-terra, Claude Code
      claude-opus-5-5 (its settings only say "opus"). Gemini CLI not run here.
- [x] Chat history in LLM mode (user, 2026-12-03, as chosen for NextraRhinoGh: remember pictures, keep more turns): each run
      gets the chat so far, recent turns verbatim within 24,000 characters (an answer cut at 6,000), older ones one summary
      line each (last 40). Attached files stay in the chat's folder (%TEMP%\nexiy-axisvm-chat-<id>, the run's working
      folder) and later turns get their paths; "+" or a mode change deletes it, folders older than 2 days are cleaned.
      Checked in the harness with Codex (test/harness/history.js): turn 2 named the code word and the colour of the turn-1
      picture without it being attached again. Docs: website Nexiy panel page "Chat history", README.
- [x] From NextraRhinoGh 0.2.17 (user, 2026-12-03): (1) an Undo button under every LLM answer that changed the model, also a
      stopped run; it undoes the run's checkpoints. The checkpoint list is now per AxisVM in instances/checkpoints-<pid>.json
      (the CLI's own bridge/worker and the panel's worker share it; Snapshot.signature is a crc32, not hash(), which differs
      per process). (2) The panel is borderless: the header moves it, a 5 px frame of the window's own sizes it per edge or
      corner (WM_NCHITTEST; page strips through the polled message queue missed quick presses). (3) The reply layout
      (bold result line, table, Check; Markdown with maths) sent with each LLM request, and the matching spacing.
      Checked on AxisVM 27 (test/harness/undo-llm.js: 1 line, the CLI added 2, the panel's Undo back to 1) and by real
      mouse drags (left edge: width only, bottom edge: height only, header: moves).
- [x] LLM mode shows the run live while it works: the CLI's thinking (Codex's reasoning summaries; Claude Code only says that it
      thinks, it keeps the text), each tool call and what the tool answered, and the reply as it is written. The answer card
      then replaces it, with the same steps under ▸. Checked in the harness with Codex and Claude Code.
- [x] ui change as api (tool and also automatic when doing api analysis tool then move the tab or so on so that user can see whats happening now.)
- [x] in instruction say (also allows user preference) by default if user said add 1kpa or so on then frame only exist then try to always use load panel(need to be planar tho.) insted of llm calculated point loard or so on, but if thats difficult then just use calcluated point load line load allows.
- [x] user can seupt but add notification function windows and mac as well so that once finish user knows or if ask back then user knows well. user should be albe to turn on off in setting as well plz.
- [x] make one jurnal of tip of use like add preference md in that ath of folder or ask use vision or these things and remember this or so so that stored there or so on. clearly.
      Done 2026-12-03: journal "Nextra AxisVM tips: make it remember, let it look when it matters" (/journal/nextra-axisvm-tips-remember-look):
      "remember ..." goes to preferences.md; the folder %APPDATA%\NextraAxisVM\user (preferences, workflows, scripts, projects);
      the project note; when to look; the follow/shorthand switches. Also live: "Nexiy in AxisVM, round two", the doc pages
      Commands and The Nexiy panel, and the tool page's Functions.
      Done 2026-12-03: SKILL.md "Priority" says area loads on a frame with no slab go on load panels per planar bay (`panel`
      + `load … pz`), unless the user's preference says line loads or the bay is not planar / closed.
      Notifications: Settings ▸ Nexiy ▸ "Tell me when a run is done or Nexiy asks" (on by default). A Windows notification when
      an LLM run ends, when Quick asks back, and when a command takes longer than 4 s, only while another window is in front;
      a click brings AxisVM and the panel forward. AxisVM is Windows only; the Mac half belongs to NextraRhinoGh (noted in
      RhinoGh/dev/plan/2026-12-03_from-axisvm.md).
      Done 2026-12-03 (engine/nextra_axisvm/follow.py): AxisVM's window follows the tools. An edit opens the tab of what it
      changed (Loads > Mesh > Elements > Geometry), a linear analysis opens Static with eZ on the deformed shape of the newest
      load's case, vibration / buckling open their tabs, nonlinear opens Static, a results query shows its case or combination.
      Preference `follow: off` turns it off. Checked live on AxisVM 27 (MainFormTab and GetStaticDisplayParameters read back).

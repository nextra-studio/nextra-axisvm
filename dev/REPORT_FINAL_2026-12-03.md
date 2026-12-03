# Nextra AxisVM on AxisVM 27: batch operations, design checks, Nexiy in AxisVM, and a measured comparison with AxisVM's own AI

*3 December 2026 · AxisVM 27 R1b · written for engineers who use AxisVM, and as the source for the journal post.*

## In short
- **Same request, same AI model, measured** (a timber freeform pavilion, gpt-6.1-terra on both sides). Compared with AxisVM's own AI agent, Nextra was:
  - **about a third faster:** 46 s against 68 s
  - **35 % lighter on context:** its tools added 9.7k tokens against 15.0k
  - **28 % shorter in output:** the AI wrote 1.6k tokens against 2.2k

  In that time it also added loads and combinations, ran the analysis and read the results. The native agent built the geometry with self-weight only.
- **One call can carry many edits.** A batch is one AxisVM undo step. The AI can then check steel and timber utilisation (EN 1993 / EN 1995) and read surface envelopes. It can also draw arcs, copy, mirror and move, put load panels on beams and tie nodes with rigid bodies.
- **Nexiy now lives inside AxisVM.** The toolbar button opens a panel next to the model, laid out as in NextraRhinoGh. Command mode takes shorthand without AI, with suggestions as you type; LLM mode hands the request to your own Claude Code, Codex or Gemini CLI. Both are verified inside AxisVM 27. Quick, the decision-API mode, comes with the AxisVM decision chain. Nexiy stands on AxisVM's window and roams near its corner while work runs.
- **Every feature is checked against a hand calculation.** The regression suite has 67 steps and passes 67/67 on AxisVM 27.

![Nexiy's panel inside AxisVM 27: two shorthand edits typed into the panel, each one undo step](report-img/panel-axisvm27.png)

*Nexiy's panel inside AxisVM 27 on the showcase model, a two-bay steel frame with load panels on the roof bays. Two lines were typed into the panel: `set l7-l10 sec=IPE 330` and `load Q p1 p2 pz=-0.5`. Each one is an AxisVM undo step with a checkpoint.*

## 1. Measured against AxisVM's own AI
Same request, same AI model (gpt-6.1-terra), AxisVM 27 R1b. Measurement:
- **AxisVM's agent:** its own token records, one run.
- **Nextra:** Codex CLI with only the NextraAxisVM tools, five runs.

![Performance: time, context, output tokens, tool calls](report-img/performance.png)

| | AxisVM's own AI (n=1) | Nextra AxisVM (median of 5, range) |
|---|---|---|
| What got built | timber gridshell, supports, self-weight | freeform timber roof (about 150 beams), supports, 4 load cases, ULS and SLS combinations, **analysis, results, a picture** |
| Time for the build | 67.5 s | **45.8 s** (43.6–47.5) |
| Context the tools added (last request − first) | 15.0k tokens | **9.7k** (9.4k–11.5k) |
| Output tokens the AI wrote | 2,173 | **1,568** (1,484–1,695) |
| Tool calls | 16 | 13 (12–18) |
| Model requests | 8 | 8 (8–11) |

**Reading it fairly:**
- **The client's own prompt is left out.** Codex sends a much longer prompt of its own (about 21k tokens per request against the native chat's 6k). A full Codex bill therefore has more input, mostly at the cheaper cached rate. The figures above are the part the tool layer controls.
- **The sample is small.** One native run and five Nextra runs. Read the result as "clearly not worse, probably better", not as an exact saving.
- **Neither tool built anything from the first sentence alone.** Given only "create a timber freeform parametric pavilion", both proposed a concept and asked how far to go.

## 2. What is different

| | AxisVM's own AI | Nextra AxisVM |
|---|---|---|
| Where you ask | its chat inside AxisVM | the AI app you already use (ChatGPT, Claude, a command line), or Nexiy's panel inside AxisVM |
| What you pay | an AxisVM AI subscription | your own AI plan |
| How it builds | writes a Python script per job | short typed edits first (shorthand / `ops`), many in one call; a script only when nothing else fits |
| Undo | for its add-on drafts | every change is one AxisVM undo step, a batch included; ask to go back |
| Checked against hand calculations | not published | 67 regression steps, each with the hand value |
| Design results | reinforcement, steel, timber (query mode) | steel and timber utilisation with the governing combination; RC through scripts |
| Remembers you | chat history | your preferences, procedures, scripts, and a note per project |
| Sees the model | images you attach | a labelled drawing it can point at, and AxisVM's own result screens |
| Several AxisVM windows | one | as many as are open |
| Rhino | none | Rhino geometry with sections, supports, loads, hinges and load panels |
| Languages, add-on writing | 18 languages; writes and saves AxisVM add-ons | the AI app's languages; no add-on writing |

The two tools sit side by side. Both can be attached to the same model.

## 3. What is new

### Batch operations
- **`edit {ops}`:** many shorthand lines make one undo step. `dry_run` checks the lines first; `atomic` gives all or nothing.
- **`ops`:** typed functions for assistants (the decision API, as in our Rhino plug-in). A batch of calls is one undo step, and `$2` targets what call 2 made. Every function runs as one shorthand line, so both routes build the same model, and a regression step checks it.

### New in the shorthand: every word checked by hand on AxisVM 27

| Word | Test | Hand value | AxisVM |
|---|---|---|---|
| `load Q l3 fz=-10 at=0.25` | point load on a 6 m member | 7.5 / 2.5 kN | 7.5 / 2.5 |
| `load Q l3 qz=-5 from=0.25 to=0.75` | partial load | 7.5 / 7.5 kN | 7.5 / 7.5 |
| `load T l3 dt=20` | restrained IPE 300 | N = E·A·α·ΔT = 271 kN | 271 |
| `arc 0,0,0 3,0,1.5 6,0,0` | true arc | R 3.75 m, L 6.955 m | 3.75 / 6.955 |
| `copy` / `mirror` / `move` | exact coordinates | — | exact |
| `design steel l1 braced` | IPE 300, 6 m, 10 kN/m | M/(Wpl·fy) = 0.305 | 0.305 |
| `design steel l1` | pinned HEB 200, 4 m, 500 kN | curve c, χ 0.637 → 0.428 | 0.428 |
| `design timber l2 braced` | GL 24h 160×360, 4 m | kmod 0.8 → 0.358 | 0.358 |
| `combo auto` + envelope | one-way slab, ULS | 8.7·6²/8 = 39.15 kNm/m | 39.23 |
| `panel l1-l4` + `load Q p1 pz=-5` | load panel 6 × 4 m on beams | ΣRz = 120 kN, 30 per corner | 120 / 30 |
| `rigid l3` | two fixed 3 m columns tied at the top, 10 kN at one | 5 + 5 kN; M = 5·3/2 = 7.5 kNm; Rz = ±2.5 kN | 5 + 5; 7.51; ±2.5 |
| `edit {analyze:'vibration'}` | cantilever | 10.78 Hz | 10.72 |
| `edit {analyze:'buckling'}` | Euler column | 3.476 | 3.476 |

### Results
- **Envelopes:** `query {scope:'results', combo:'envelope:uls'}` gives max and min with the governing combination, for members and for slabs and walls.
- **Utilisation:** `kind:'design'` lists steel and timber utilisation per member, with FAILS above 1.

### AxisVM 27
- **API:** Nextra reads the API of the AxisVM that is open, so 27's newest functions are there. 27 contains all of X8's API (204 → 210 interfaces, 3,501 → 3,675 members, nothing removed).
- **Search:** `query {scope:'api', filter:'families'}` shows the whole API by area, with Nextra's route for each.
- **Setup:** `Setup.bat` finds `C:\AXISVM 27` on its own and installs the add-on there.

### Nexiy inside AxisVM
- **Panel:** the toolbar button opens Nexiy's panel next to the model, in NextraRhinoGh's layout: a chat view and a separate settings view with a "‹ Chat" button. Three modes:
  - **Command:** shorthand without AI, one undo step per send. Suggestions appear as you type: the shorthand words, their options, and the open model's own load cases, sections and materials. Tab takes one.
  - **Quick:** the decision API, as in NextraRhinoGh: a request in your words, one function, one undo step, no chat model. It needs the AxisVM decision chain, which is not in this build yet.
  - **LLM:** your own Claude Code, Codex or Gemini CLI works the open model with your own subscription. Tested inside AxisVM 27: a read-only question went through Claude Code, which called the query tool and answered correctly in 9 s.
- **Settings:** API keys per provider, encrypted with Windows DPAPI for the current user; the page only ever sees the last 4 characters. Voice input (OpenAI or Gemini speech to text). The shorthand switch: on or off for AI apps and the panel alike, saved as the preference `shorthand: on|off`.
- **Figure:** Nexiy stands on AxisVM's window. While anything works on that AxisVM, it roams along curved paths near its corner, with clicks passing through, and walks back home when the work ends. This covers the panel, its CLI, and AI apps working through the tools. Checked: it roamed during a 67-step regression run from outside the panel, and returned to its exact home.
- **Responsiveness:** the panel waits for its engine off AxisVM's UI thread, so AxisVM never waits for the panel. Measured inside AxisVM 27, with the window pinged every 0.25 s while panel edits ran:
  - a one-line load edit: 6 ms longest pause
  - a section change on four members: 0.9 s, the time AxisVM itself takes to apply the change

  Outside AxisVM, the UI thread never paused longer than 47 ms during an analysis.
- **For other AI apps:** an AI app can put the panel up for you (the add-on's `ShowPanel`).

### Quick, after 0.2.1: built and checked offline, accuracy not measured yet
- **What it is:** Quick reads a request in your words, picks and fills one AxisVM function, and runs it as one undo step, using a decision API you choose (OpenAI, Gemini or Jev). It uses the same framework as NextraRhinoGh's Quick, adapted for AxisVM:
  - the model is in metres;
  - a vertical beam counts as a column and a plate as a slab;
  - changes are matched by position, because AxisVM renumbers lines after a delete;
  - nodes and edges created along with a member are not counted as new objects;
  - supports, loads and combinations are checked against AxisVM's reply, because the geometry does not show them.
- **How it ships:** the decision code is closed source and comes as a separate file. The panel uses it only when the install contains it. Otherwise Quick says "not in this build", as in 0.2.1. The public packages never contain it, and the packaging script refuses to build if it gets in.
- **Checked without a key:**
  - 15 tests against a fake AxisVM that behaves like the engine (renumbering, shared nodes, members stretching, checkpoints, undo);
  - the real panel page in a browser in three states: no Quick, Quick without a key, and Quick with a key, where the request reached the provider only through the add-on's key proxy;
  - 64 test requests on a two-bay frame, written before any tuning. Each one's check passes with a hand-written correct answer and fails on the untouched model, and 27 plausible wrong answers (the wrong end, a flipped sign, swapped factors) all fail.
- **Not measured yet:**
  - how often it reads requests right;
  - whether it meets the target of 90 % right in under 1 s;
  - how it behaves inside AxisVM.

  These need a decision API key and come next.

### The showcase model, built through the shorthand
A two-bay steel frame (HEB 200 columns, IPE 300 beams), with load panels on both roof bays carrying 1.5 kN/m² permanent and 3 kN/m² imposed load. It was built with one `edit {ops}` call of 15 lines and one of 5 lines.

| | Hand | AxisVM 27 |
|---|---|---|
| ULS total reaction | 72 m² × (1.35·1.5 + 1.5·3) + 1.35 × 31.8 kN steel self-weight = 512.7 kN | 512.78 kN |
| Middle columns against corner columns | the middle frame carries both bays, so its columns take about twice as much | 135.0 kN against 60.7 kN |

![The showcase model as Nextra draws it for the AI: every element tagged](report-img/model-view.png)

![AxisVM's own window, captured by Nextra: the two load panels in plan](report-img/axisvm-window.png)

![Command mode: suggestions from the open model as you type](report-img/panel-command.png) ![Settings: In use now, keys, voice, command line](report-img/panel-settings.png)

## 4. Found on the way

| Item | Status |
|---|---|
| **The panel's microphone had no access** (found inside AxisVM 27). The built-in page was loaded from a string, which Chromium does not treat as a secure page, so it had no `navigator.mediaDevices`. | Fixed: the page is served from a local folder under a private https name (WebView2 virtual host mapping). Verified: record, stop, and the add-on answers with a plain reason when voice is off. |
| **AxisVM can stay running after a close sent while the panel is in front.** A close message that reaches AxisVM's main window while the panel has the focus (another program closing AxisVM, not the user) leaves the process running with its window gone. It is in 0.2.0 too. | Open. A user closing AxisVM with its X closes it in 2 to 3 s, also right after typing in the panel (checked several times). |
| **The panel could not open inside AxisVM** (it had only been tested in a stand-in window). AxisVM loads add-ons from memory, so the add-on had no file path from which to find its WebView2 folder. AxisVM's UI thread also has no WinForms synchronisation context, so WebView2's start-up failed with CO_E_NOTINITIALIZED. | Fixed: the folder falls back to `<AxisVM>\AddOns\NextraAxisVM.deps`, window work is run on AxisVM's UI thread, and the context is installed before the panel is made. Verified inside AxisVM 27 (picture above). |
| **AxisVM skipped the whole add-on** when one of its types referred to the WebView2 library it could not resolve at start-up. AxisVM reads every type of every add-on DLL. | Fixed: the panel window is now its own DLL in `AddOns\NextraAxisVM.deps`, loaded only when the panel opens. A check loads every type of the add-on the way AxisVM does. |
| **Diaphragms through the API:** `model.Diaphragm.Add` accepts them, but AxisVM 27 R1b then stops the analysis with "I/O Error in reading model data from disk: TModel.Create". This reproduced on two models, and both analyse once the diaphragm is removed. | Not offered. Use `rigid`, or define the diaphragm in AxisVM. |
| **A new model over the edited showcase model:** once, AxisVM 27 showed "List index out of bounds (0). TList is empty" (Exit / Continue) while a new model replaced the showcase model. That model had load panels and unsaved edits from the panel. Continue recovered, and the new model was made. Three more new models with the panel open did not repeat it. Afterwards, with two leftover test runs still driving the same AxisVM at once, AxisVM's window stopped responding and had to be closed. | Open: an AxisVM-side error, seen once. Nextra reports the dialog and its buttons and waits; it never presses Exit. On a fresh AxisVM 27 the full regression then passed twice: 67/67 without the panel and 67/67 with the panel open. |
| **Edge hinges through the API:** `EdgeConnections.Add` and `Add_V172` report success, but a two-span plate gave the same results with and without the hinge, after re-meshing as well. | Not offered in the shorthand. The Rhino import uses the same call, so check edge hinges in AxisVM's own view. |
| **"Model.axs" trap:** AxisVM names a new model `Model.axs` in the last folder used, and an analysis saves there. | Guarded since 2 December: a new model is not analysed until it is saved elsewhere. |

## 5. How it was checked
- **Regression:** `test/regress.py` drives AxisVM through the same tools an AI uses. It has 67 steps, each with a hand value. On the final build (0.2.1) it passed 67/67 on AxisVM 27 with Nexiy's panel open and 67/67 on AxisVM X8; 0.2.0 also passed on AxisVM 27 without the panel. The key store and the proxy's refusals have 18 offline checks (no network calls); the engine has 14 unit tests.
- **Offline unit tests:** 14 tests of parsers, ops translation, arc geometry and project notes, run without AxisVM; 16 after Quick's work (element positions and node lists).
- **Panel harness:** a stand-in window drove the real panel against AxisVM. It built a model, saved it, analysed it and read the reactions, 30 kN as by hand, while timing the UI thread.
- **Panel inside AxisVM 27:** the panel was opened through the add-on, and shorthand was typed into it as a user would. AxisVM's window was pinged throughout.
- **Benchmark:** `test/bench_task.py` runs the same request through Codex with only Nextra's tools, five times. The native agent's numbers come from its own token records.

*Both tools change quickly; this describes them as of 2–3 December 2026.*

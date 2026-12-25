# NextraAxisVM: AxisVM for AI agents

Seven token-lean tools let an LLM read, build, analyse and change AxisVM models, including **the model you already have open**. It works from ChatGPT desktop / Codex, Claude Desktop, Claude Code, or any MCP client. It is built on [PyAxisVM](https://axisvm.github.io/pyaxisvm-docs/) and has the same structure as [NextraRhinoGh](https://github.com/nextra-studio/nextra-rhinogh). Replies state what changed, pictures carry tags the model can point at, and every change is one AxisVM undo step.

**[Install guide (about 5 minutes)](#install)** · **[Download AxisVM setup](https://github.com/nextra-studio/nextra-axisvm/releases/latest/download/NextraAxisVM-Setup.zip)** · **[Download Claude ZIP](https://github.com/nextra-studio/nextra-axisvm/releases/latest/download/nextra-axisvm-plugin.zip)** · **[Download ChatGPT/Codex ZIP](https://github.com/nextra-studio/nextra-axisvm/releases/latest/download/nextra-axisvm-gpt-plugin.zip)**

## Install

**About 5 minutes, no hassle:** add the plugin to your AI app, then double-click one setup file. Nothing to host, no extra subscription: ChatGPT works on any plan, also the free one; Claude needs a paid plan (Pro or higher), because plug-ins run in Cowork.

You need **Windows**, **AxisVM X7 or newer**, an **internet connection for setup**, and your AI desktop app.

There are two parts: **add the plug-in to your AI app**, then **set up the AxisVM connection**. Installing the AI plug-in alone does not finish the AxisVM side.

1. Follow **Your AI app** below. Choose either marketplace installation or its ZIP.
2. Click **Download AxisVM setup**, extract the ZIP and run **Setup.bat**. Setup installs the connection and supporting files for you.
3. Open AxisVM yourself, go to **Elements** and click the **green Nextra “N” icon** to start linking. Then send the example request under **Try it**.

### 1. Your AI app

Choose your AI app below. For ChatGPT/Codex and Claude, **install from this GitHub marketplace** for the easiest update path, or **download the ZIP**. Both install the same plugin; pick one.

```text
https://github.com/nextra-studio/nextra-axisvm
```

The pictures are simplified guides of the app menus. Labels can vary by version.

<details open>
<summary><strong>ChatGPT / Codex desktop</strong></summary>

**Plan:** any ChatGPT plan works, also the free one.

**Find Plugins:** click the **Plugins icon** in the far-left navigation rail, then click **Add** at the top right.

![OpenAI: click the Plugins icon in the far-left rail, then Add](docs/img/install/openai-plugins.svg)

<details open>
<summary><strong>Install from marketplace (recommended)</strong></summary>

1. Open **Add → Create plugin → Add a marketplace** where available.
2. Fill in **Add plugin marketplace** exactly as below, then click **Add marketplace**:

   | Field | Enter |
   |---|---|
   | **Source** | `https://github.com/nextra-studio/nextra-axisvm` |
   | **Git ref** | `main` |
   | **Sparse paths** | Leave empty |

3. Open **NextraAxisVM**, select **NextraAxisVM**, and click **Install** (or **+**).

![ChatGPT Desktop marketplace setup](docs/img/install/openai-marketplace.svg)

**Add marketplace fails or says it cannot clone from Git?** This sometimes happens in ChatGPT. Close ChatGPT completely: open **Task Manager** (type it in the Windows search), search **ChatGPT**, select it and click **End task**. Then start ChatGPT again and add the marketplace again.

</details>

<details>
<summary><strong>Download and upload ZIP</strong></summary>

1. **[Download the ChatGPT/Codex plugin ZIP](https://github.com/nextra-studio/nextra-axisvm/releases/latest/download/nextra-axisvm-gpt-plugin.zip)**. Keep it zipped.
2. From **Add**, open **Create plugin → Upload plugin archive** (or **Upload plugin**).
3. Select `nextra-axisvm-gpt-plugin.zip` and finish the installation.

![OpenAI ZIP installation](docs/img/install/openai-upload.svg)

</details>

Start a new session in **Work** (or Codex) on the desktop app. **Use Work, not Chat**: plugin tools do not run in Chat. Type `@NextraAxisVM` and your request.

![ChatGPT desktop: switch the top toggle from Chat to Work](docs/img/install/openai-work.png)

</details>

<details>
<summary><strong>Claude Desktop</strong></summary>

**Plan:** needs a paid Claude plan (Pro, Max, Team or Enterprise). Plug-ins run in **Cowork**, which the free plan does not have. No paid plan? Use ChatGPT.

**Find Plugins:** **Customize** in the left sidebar → **Plugins** → **+ Add**.

![Claude: Customize, Plugins, Add](docs/img/install/claude-plugins.svg)

<details open>
<summary><strong>Install from marketplace (recommended)</strong></summary>

1. Choose **+ Add → Add marketplace → Add from a repository**.
2. Enter `nextra-studio/nextra-axisvm` in **URL**, then click **Sync**.
3. Open the **NextraAxisVM** marketplace, select **nextra-axisvm**, and click **Install**.

![Claude marketplace installation](docs/img/install/claude-marketplace.svg)

</details>

<details>
<summary><strong>Download and upload ZIP</strong></summary>

1. **[Download the Claude plugin ZIP](https://github.com/nextra-studio/nextra-axisvm/releases/latest/download/nextra-axisvm-plugin.zip)**. Keep it zipped.
2. Choose **+ Add → Upload plugin**, select `nextra-axisvm-plugin.zip`, then **Upload**.

![Claude ZIP installation](docs/img/install/claude-upload.svg)

</details>

Start a new **Cowork** session. In the first message of each session, start with `/nextra-axisvm`.

</details>

<details>
<summary><strong>Claude Code</strong></summary>

**Plan:** Claude Code needs a paid Claude plan (Pro or higher) or an API key.

```text
claude plugin marketplace add nextra-studio/nextra-axisvm
claude plugin install nextra-axisvm@nextra-axisvm
```

Or download the Claude ZIP, extract it, and start `claude --plugin-dir PATH_TO_EXTRACTED_PLUGIN`.

</details>

<details>
<summary><strong>Other AI agents</strong></summary>

**[Download the agent kit ZIP](https://github.com/nextra-studio/nextra-axisvm/releases/latest/download/nextra-axisvm-agent-kit.zip)** (skill, MCP server, Setup.bat, workspace configuration). Extract it, run `Setup.bat`, and open the folder as your agent's workspace. Details are in `AGENTS.md`.

</details>

<details>
<summary><strong>Claude desktop, Antigravity or Mistral Vibe: add it by hand (if the Connect button fails)</strong></summary>

Try **Settings > AI > External AI Apps > Connect** first. If it fails, add the tools yourself:

- Server file: `server\index.js` inside the extracted agent kit ZIP (below), or inside the installed plugin

**Antigravity:** open `~/.gemini/config/mcp_config.json` (Windows: `%USERPROFILE%\.gemini\config\mcp_config.json`). Add the entry inside `mcpServers`, keep your other entries, and restart Antigravity. Use the full path to the server file, with `/`.

```json
{ "mcpServers": { "nextra-axisvm": { "command": "node", "args": ["C:/full/path/to/index.js"] } } }
```

**Mistral Vibe:** open `~/.vibe/config.toml` (Windows: `%USERPROFILE%\.vibe\config.toml`), add this at the end, and restart Vibe. In the Vibe desktop app, choose **Code** at the top left: Nextra does not work under **Work**.

```toml
[[mcp_servers]]
name = "nextra-axisvm"
transport = "stdio"
command = "node"
args = ["C:/full/path/to/index.js"]
```

**Claude desktop:** open `claude_desktop_config.json` (Claude: **Settings > Developer > Edit Config**), add the same entry inside `mcpServers` as for Antigravity, then quit Claude completely and open it again. ChatGPT: follow the steps above.

</details>

### 2. Set up the AxisVM connection

**[Download AxisVM setup (NextraAxisVM-Setup.zip)](https://github.com/nextra-studio/nextra-axisvm/releases/latest/download/NextraAxisVM-Setup.zip)**

[![AxisVM setup: download the ZIP, Extract All, run Setup.bat, then click the green Nextra N icon in Elements](docs/img/install/axisvm-setup.svg)](https://github.com/nextra-studio/nextra-axisvm/releases/latest/download/NextraAxisVM-Setup.zip)

1. **Save your model and close AxisVM.**
2. **Download the setup ZIP** using the link above.
3. Right-click `NextraAxisVM-Setup.zip` → **Extract All**. Open the extracted folder.
4. **Double-click `Setup.bat`**. Setup installs the AxisVM add-on and supporting files for you. Allow **1–4 minutes** with an internet connection. Follow any prompts; administrator approval is only requested if the AxisVM folder needs it.
5. When setup finishes, **open AxisVM yourself** and open your model (or an empty model). Restart your AI app too if setup installed supporting software.
6. In AxisVM, go to the **Elements** tab and click the **green Nextra “N” icon**. This starts linking AxisVM to the AI tools.
7. Keep AxisVM open and send the example request below. **Repeat Elements → Nextra “N” after restarting AxisVM.**

**What does “automatic setup” mean?**

You can also let the AI plug-in start setup. After installing the plug-in, open AxisVM and send the **Try it** message below. The **first tool call** starts the setup script in the background; downloading the plug-in alone does not start it.

Wait **1–4 minutes**, **restart AxisVM once**, go to **Elements** and click the **green Nextra “N” icon**, then **repeat your request**. If setup cannot finish or needs administrator approval, use **Download AxisVM setup** above and run `Setup.bat` to see the progress and follow its prompts.

<details>
<summary>What setup installs</summary>

- A separate Python 3.10 environment with PyAxisVM in `%LOCALAPPDATA%\NextraAxisVM\venv`. Your own Python installation is not changed.
- The NextraAxisVM add-on in AxisVM's `AddOns` folder.
- Checks for the supporting software and AxisVM registration.

Setup installs the add-on. To start linking, open AxisVM yourself, go to **Elements** and click the **green Nextra “N” icon**. Repeat this after restarting AxisVM.

</details>

### Get new versions

**Nextra for AxisVM does not update by itself.** AxisVM has no package manager like Rhino. New features and support for new AI models come with a new version:

1. Look at the newest version and its date on [nextra.studio/tools/axisvm/install](https://nextra.studio/tools/axisvm/install) now and then. The Nextra panel also tells you when a newer version is out.
2. Download the setup again, close AxisVM and run **Setup.bat** again. Your settings stay.
3. New Claude or ChatGPT models: open **Settings > AI > Nextra AI Chat** in the panel and click **Update** if you see it.

### Try it

Open AxisVM yourself (any model, or an empty one), go to **Elements**, and click the **green Nextra “N” icon** to start linking. Keep AxisVM open, then:

| App | Message |
|---|---|
| ChatGPT / Codex desktop (**Work**) | `@NextraAxisVM Build a two-bay steel frame with a concrete slab in AxisVM and analyse it` |
| Claude Desktop (Cowork) / Claude Code | `/nextra-axisvm Check the model I have open in AxisVM and summarise the results` |

<details>
<summary>Troubleshooting</summary>

| Problem | Fix |
|---|---|
| Add marketplace fails in ChatGPT, or it says it cannot clone from Git | Close ChatGPT completely: open **Task Manager** (type it in the Windows search), search **ChatGPT**, click **End task**. Start ChatGPT again and add the marketplace again. |
| "installing its Python environment" | First use. Wait 1–4 minutes, restart AxisVM, then go to **Elements** and click the **green Nextra “N” icon** before asking again. |
| "AxisVM is running but the add-on is not loaded" | Go to **Elements** and click the **green Nextra “N” icon**, then retry. If the icon is missing, run `Setup.bat`, restart AxisVM, and click the icon in **Elements**. |
| "not reachable" although AxisVM is open | First click the **green Nextra “N” icon** in **Elements** and retry. If it still fails, start AxisVM and the AI app at the same privilege level, normally both without administrator rights. |
| A call hangs | AxisVM is showing a dialog. The AI sees it with `query {scope:'status'}` (with a screenshot). Answer the dialog in AxisVM. |
| No tools in the AI app | Confirm the plugin is installed, restart the app, start a new session (ChatGPT: **Work**, not Chat). |
| Several AxisVM windows | Name the file: "Use bridge.axs." |
| Setup failed | Double-click `Setup.bat` and read the message. Log: `%LOCALAPPDATA%\NextraAxisVM\setup.log`. |

</details>

## Tools

| tool | what it does |
|---|---|
| `view` | Picture of the model with an 8×8 grid and short handle tags (`n5` node, `l12` line, `d3` domain). Crowded views return per-cell counts, then `focus:'C3:E5'` zooms in. Results as pictures: deformed shape, members coloured by `Nx/Vz/My/Mz`. `target:'axisvm'` captures AxisVM's own window (its contours and result displays). |
| `query` | Text, cheapest first. **Model:** summary → one line per element (section, material, nodes, length, orientation) → detail (releases, loads, contour). **Loads**, **results** (displacements, reactions with sum, member and surface force extremes), **catalog** (sections/materials), **api** (exact signatures, records and enums of *your* AxisVM's COM type library), docs, library, **status** (dialogs with screenshots, even while AxisVM is busy), instances. |
| `edit` | A compact **shorthand**: one line per action for members, slabs/walls/shells, holes, supports, releases, load cases, loads, combinations, set/delete/select. `@ x=0:6:24` repeats lines. Members are split at shared nodes so the structure connects. Also analysis, DXF/IFC/AXS/PDF import, **Rhino import**, DXF/IFC export, open/save. |
| `run` | Python with PyAxisVM on the open model, with helpers (`kit`, `h('l3')`, `q('type:beam')`). Supports patch edits, reports the model delta, and adds a checkpoint. |
| `ops` | A menu of small AxisVM functions with typed inputs: members, surfaces, supports, loads, design, analysis, questions, files and AxisVM's window (tabs, results, views). Every call is one undo step, and `calls:[…]` runs several as one. |
| `undo` | Revert to a checkpoint through AxisVM's own undo (also Ctrl+Z in AxisVM). It refuses if you changed the model in AxisVM meanwhile. An analysis clears AxisVM's undo steps: changes made before it cannot be undone. |
| `memory` | Your preferences and workflows, learned rules (user-approved), mistake log, script library. |

Example `edit`, a complete frame in 12 lines:

```text
use mat=S 235
sec COL = HEB 200
sec BM = IPE 300
column 0,0,0 0,0,3.5 sec=COL @ x=0:6:12 y=0,5
beam 0,0,3.5 12,0,3.5 sec=BM @ y=0,5
beam 0,0,3.5 0,5,3.5 sec=BM @ x=0:6:12
slab 0,0,3.5 12,0,3.5 12,5,3.5 0,5,3.5 t=0.2 mat=C30/37
support z=0 fixed
case G self
case Q
load Q d1 pz=-3
combo ULS = 1.35 G + 1.5 Q
```

The full AxisVM COM API (204 interfaces, ~5,000 methods) is **not** turned into tools: too many tools confuse a model and cost tokens on every request. The common modelling path is one `edit`. Everything else goes through `run`, guided by `query {scope:'api'}`, which serves exact signatures from the installed version.

### Inside AxisVM: the Nexiy panel

The add-on also has a chat panel of its own inside AxisVM. Click Nexiy on AxisVM's window to open it. The settings button is at
the top right of the panel.

- **The button in the text box** shows who answers and with which model. Its menu has **Chat** and **Quick** (and **Command**
  when you switched it on; **Quick** is not included in the download), your connected accounts and the last key you tested under **Advanced**, and **Connect another AI**.
  The model lists come live from your account or provider.
- **Settings** has six tabs: **AI**, **Quick & keys**, **Voice**, **Nexiy**, **Commands** and **Skills**.
- **Settings > Skills** has a switch for [Nextra Toolbox for AxisVM](https://nextra.studio/tools/axisvm-toolbox), a separate
  program with its own installer (1.1.0 or newer). Switched on, the assistant uses the guides and tools of the toolbox. It reads
  them from the toolbox's own folder, so after an update of the toolbox it has the new ones.
- **AI > Nextra AI Chat:** connect your ChatGPT account (through Codex), your Claude account (through the official Claude
  Code program) or your Google account (through the official Antigravity program). Signing in with a Mistral account is not available yet. Under **Advanced** you can use your own API key: OpenAI, Anthropic, Google, Mistral,
  DeepSeek, Kimi, xAI, OpenRouter, Ollama or a custom server. The first time, Nextra sets up a small helper for these
  providers. This happens once and does not change your own programs.
- **AI > External AI Apps:** install Nextra into ChatGPT desktop, Claude / Cowork, Antigravity or Mistral Vibe, or use
  **Universal integration** for any other app that works with MCP. In the Claude desktop app, Connect adds the tools: quit Claude and
  open it again. For the guidance skills there too, install the plugin
  under **Customize > Plugins** instead of pressing Connect: it brings the tools and the skills.
- Chat needs [Node.js](https://nodejs.org/en/download). Keys are stored by Windows for your user account. Nextra never
  switches from an account to a paid key by itself.

**While Nexiy works**, you see each step, and the thinking of models that show it. The coloured button says **Stop** (or press
**Esc**) while the text box is empty. You can also type or say more: in Chat your words go into the running work. A message
with a file waits until the work ends.

**The answer** starts with the result, then a table with what was made or found. **Check** (amber) is for you to confirm,
**Problem** (red) is what is wrong, and suggestions under **Next** are buttons. A card with **Undo** takes back everything that
request changed.

**Pictures and files.** Attach, paste or drop up to 6 per message, 8 MB each. Pictures need a model that can see them.

**Voice** needs an OpenAI or Gemini API key: a ChatGPT, Claude or Google account cannot do it. Set it up under
**Settings > Voice**. Without it the voice buttons are hidden. The **microphone** button writes what you say into the box. The
round **talk** button, shown when the box is empty, starts a conversation: speak at any time, also while Nexiy works, to add,
correct, say *stop* or *undo*. The provider charges speech to your key.

**Nexiy** has four levels of liveliness under **Settings > Nexiy**. On **Playful** (the default) and **Chaos**, it jumps out of
the chat header while the AI works, and comes back when it is done.

### Inside AxisVM: the command line

**Command** mode runs the same functions without an AI model. It is hidden until you show it under **Settings > Commands**.
Type a name, and the line asks for each input: points typed one at a time or clicked in a small model view, elements picked
there or selected in AxisVM, and options with defaults. Every function and its inputs: [the Commands page](https://nextra.studio/tools/axisvm/docs/commands).

### Inside AxisVM: Chat remembers

**Chat** keeps one conversation: recent turns word for word (about 24,000 characters), older ones as one summary line each,
and the pictures and files attached earlier, so a later turn can open them again. **+** (new chat) forgets it all.

The panel can undo what an account's chat changed, and an AI app can undo the panel's changes. Drag the panel's header to move
it, and any edge or corner to size it.

### Rhino → AxisVM

`plugin/nextra-axisvm/skills/nextra-axisvm/rhino/rhino_export.py` runs inside Rhino 8 (with [NextraRhinoGh](https://github.com/nextra-studio/nextra-rhinogh) or Rhino's ScriptEditor). It writes the AxisBridge JSON. `edit {import:'…json'}` builds the model with the same AxisModelBuilder as the *N. Rhino Import* add-on, now running headless inside the NextraAxisVM add-on (node merging, intersections, catalog lookups, supports, releases and loads from `Ax_*` user texts, one undo step).

### What is possible, and what is not

In short:
- **Possible:** the open model, several instances, modelling, loads, linear, nonlinear, vibration and buckling analysis, results, steel and timber design checks, AxisVM's window (tabs, results, views), import/export, Rhino import, undo, pictures, setup without a terminal.
- **Not possible / out of scope:** attaching without the add-on (AxisVM does not register itself for COM clients), answering AxisVM dialogs silently, more than one model per AxisVM window, and the Timber design tab cannot be opened through AxisVM 27's API (the utilisation still shows; click the tab).

## Your own instructions

The folder `%APPDATA%\NextraAxisVM\user` holds `preferences.md` (read every session), `workflows/*.md` (index at session start, opened when the request matches), and `scripts/` (run by name). The AI saves lasting preferences and verified workflows there. Plugin updates never touch it.

**Config** (`%APPDATA%\NextraAxisVM\config.json`, optional): `python` (interpreter), `user_dir`, `memory_dir`, `library_dirs`, `mesh_size` (default mesh size in m), `api_text` (path to a text export of the AxisVM COM PDF; its paragraphs are appended to API answers), `skill_dir`.

## Source

The downloads here are free. The source code is kept in a private repository; questions and bug reports: open an issue here.

## License

[Apache License 2.0](LICENSE). PyAxisVM is MIT-licensed by InterCAD. AxisVM is a product of InterCAD; NextraAxisVM is an independent project.

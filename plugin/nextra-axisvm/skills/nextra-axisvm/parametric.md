# parametric: a structure with sliders

when: a new structure that the person wants to vary (parametric, sliders, variants, options, "play with") **or has not fully decided** (sizes, counts or the shape are open: "a truss girder", "a hall of about 30 m"). Use it on your own then; do not ask for each number first.
not when: everything is given exactly, it is one simple element, or it is a change to what is already there (then `edit`).

What they gave is the starting value; what they left open gets a sensible start and a slider. A number they fixed ("exactly 12 m") stays fixed in the code.

You write a **module** once: parameters and a generator. A window shows a slider for each parameter and the picture; **Send to AxisVM** writes it into AxisVM as one undo step. With **Live** on, AxisVM follows the slider by itself (one movement is one undo step); click it again to stop. **Hide 3D** leaves only the sliders. None of this needs a call from you. Do not build your own server, page or polling.

```json
{"action":"create","name":"Curved truss girder","about":"Plane girder with a curved top chord",
 "parameters":[
  {"id":"span","label":"Span","value":24,"min":8,"max":60,"step":0.5,"unit":"m","group":"Size"},
  {"id":"height","label":"Height at the ends","value":1.5,"min":0.5,"max":5,"step":0.1,"unit":"m","group":"Size"},
  {"id":"rise","label":"Rise","value":1,"min":0,"max":4,"step":0.1,"unit":"m","group":"Size"},
  {"id":"n","label":"Bays","type":"integer","value":8,"min":2,"max":40,"group":"Grid"},
  {"id":"chord","label":"Chord","options":["SHS 120x120x6","SHS 150x150x8"],"value":"SHS 120x120x6","group":"Sections"},
  {"id":"q","label":"Snow","value":5,"min":0,"max":20,"step":0.5,"unit":"kN/m","group":"Loads"}],
 "code":"def generate(p): ..."}
```

```python
def generate(p):
    n = p.n
    x = lambda i: p.span * i / n
    top = lambda i: p.height + p.rise * (1 - (2 * i / n - 1) ** 2)
    for i in range(n):
        beam('bottom-%d' % i, (x(i), 0, 0), (x(i + 1), 0, 0), sec=p.chord)
        beam('top-%d' % i, (x(i), 0, top(i)), (x(i + 1), 0, top(i + 1)), sec=p.chord)
        left = i < n / 2
        truss('diag-%d' % i, (x(i), 0, top(i)) if left else (x(i), 0, 0), (x(i + 1), 0, 0) if left else (x(i + 1), 0, top(i + 1)), sec='SHS 80x80x5')
        load('snow-%d' % i, 'Q', 'top-%d' % i, qz=-p.q)
    for i in range(n + 1):
        column('post-%d' % i, (x(i), 0, 0), (x(i), 0, top(i)), sec='SHS 80x80x5')
    support('left', (0, 0, 0), 'xyzrxz'); support('right', (p.span, 0, 0), 'yzrxz')
    case('G', self_weight=True); case('Q')
    combo('ULS', '1.35 G + 1.5 Q'); combo('SLS', '1.0 G + 1.0 Q')
    info('Members', 4 * n + 1); info('Span / height', p.span / (p.height + p.rise))
```

## What a generator can call (m, kN)
- `beam | column | rib | truss | line (key, a, b, sec='IPE 300', mat='S 235', start='', end='', axis='')`: `start` / `end` are end releases: `hinge`, `free:yy` or empty for rigid, `line` has no section.
- `slab | plate | wall | shell | membrane (key, [corner points], t=0.2, mat='C30/37')`: no openings.
- `support(key, point, 'pinned')`: `fixed`, `pinned`, `xyz`, `xyzrx` … as in the shorthand.
- `case(name, self_weight=False)`, `load(key, case, on, …)`: `on` is a part's key or a point. Bar: `qx qy qz` [kN/m], or `fx fy fz mx my mz` with `at=0.5` (0 to 1 along it), or `dt` [°C]. Surface: `px py pz` [kN/m²]. Point: `fx … mz`. `local=True`, `projected=True`. No `q` on a truss: load its nodes.
- `combo('ULS', '1.35 G + 1.5 Q')`, `info(label, value, unit)`: a result under the sliders, at most 12. `math` is there; no other imports, no AxisVM calls.

## Rules
- **Keys carry identity.** Build them from the element's own place (`top-3`), not from a running number over everything. A part with the same key keeps its AxisVM element, and with it the loads, supports and settings the person added.
- Parts meet where they share a point; a bar that crosses another without a shared point is not connected to it.
- It must be stable for every value: all 6 directions held, also out of the plane. A plane frame of truss bars only is a mechanism.
- Choose ends that always give a valid form. Guard divisions by 0. Keep it under about 500 parts; the generator is stopped after 20 s.
- Towers, shells and free forms: make one function `at(i, j)` that gives the node of level i and field j, with twist, waist and rise inside it, and build all members, loads and supports from it. Use `at(i, j + 1)` with whole turns, so the last field meets the first.
- Counts (levels, sides, bays) make and remove members and take longest to apply; sizes, twist and rise only move nodes. Start with a moderate count.
- Wind or snow on many bars: one `load` per ring or top bar with a line load from the area it carries, not one on every member.
- Every parameter must change something. 4 to 10 parameters, grouped, with units and labels a person reads. Sections are a `choice` with names from the catalog.

## After create
Say in one line what can be changed, first the things they had left open. The person gets an **Open** button in the Nexiy chat, or the window opens by itself. **Save** in the window puts the module in Nexiy's Saved list; they do this, or `action:'save'` when they ask you to.
- Change the module: `update` with `module` and only what changes (`code`, `parameters`, `name`, `about`, `page`). `get` shows what is there now.
- Change values: `set` with `values:{span:42}`. With results: `analyse` with `values` (applies, runs the linear analysis, returns SLS and ULS results): use it to compare variants. Ask `list` with `search` before making something that may exist.
- `detach`: the elements become ordinary ones, the module makes new ones next time. `delete`: removes the module, its elements stay.
- `analyse` needs a saved model. When it says the new model is still named after an existing file, ask where to save, `edit {save:'C:/…/model.axs'}`, then again.
- An analysis clears AxisVM's undo steps: note the old values, `set` brings them back.

## A page of your own (optional)
The sliders are made for you; send `page` (one HTML file, script and style inside) only when the person asks for a special interface. It takes the sliders' place in a narrow column (about 330 px); the picture stays beside it. The window is dark: leave the background out and keep text light, or set both; plain inputs already match, and `var(--accent)`, `--ink`, `--ink-2`, `--field`, `--line` are there. It runs alone: no network, no libraries from outside. It has:
- `nextra.parameters` (as created), `nextra.values`
- `nextra.set(id, value, final)`: `final` false while dragging, true on release
- `nextra.onChange(values => …)`: called at the start and after every change

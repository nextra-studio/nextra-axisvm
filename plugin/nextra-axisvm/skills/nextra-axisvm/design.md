---
description: design: steel (EN 1993) and timber (EN 1995) design members and their settings, utilisation, RC design (not built in yet), what each setting means
---
# Design: steel, timber, reinforced concrete

## The three steps
1. **Design members** on the beams and columns (shorthand, one undo step):
   ```
   design steel l1-l4                      # EN 1993: cross-section, flexural and lateral-torsional buckling
   design steel type:column ky=0.7 kz=0.7  # a filter works too: type:beam, section:HEB*, material:S*, sel
   design timber section:GL* braced       # EN 1995; braced = cross-section checks only (no buckling)
   ```
2. `edit {analyze:'linear'}`
3. `query {scope:'results', kind:'design'}`: each member's utilisation (> 1 fails), the governing check and combination,
   over every ULS combination (or `case:` / `combo:`). AxisVM shows its Steel / Timber design tab.

## Settings (what each one does)
| setting | meaning | default |
|---|---|---|
| `ky=` `kz=` | buckling length factor about the member's y / z axis: buckling length = k × member length | 1 |
| `braced` | the member is held against buckling: only the cross-section is checked | off (buckling on) |
| steel, set by Nextra | C1 = 1, C2 = 0, C3 = 1, kt = 1, Mcr automatic, axial force considered, web shear buckling on | |
| timber, set by Nextra | Klt = 1, load on the upper edge, grain along the top edge; service class and load duration are AxisVM's settings (kmod 0.8 medium-term by default) | |

Verified by hand (2026-12-03): braced IPE 300 S 235, 6 m, 10 kN/m → 0.305 = M / (Wpl fy); pinned HEB 200, 4 m, 500 kN
with buckling → 0.428; GL 24h 160×360, 4 m, 10 kN/m → 0.358.

Not in the shorthand (use `run`, and check the result by hand before relying on it): other C1 / C2 values, a
different buckling length per segment, timber service class or load duration per member, fire design.
Ask the user for the values; do not guess them.

## Reinforced concrete
Not built in yet. AxisVM's COM API has RC beam design, column checks and surface reinforcement checks
(`query {scope:'api', filter:'family:design'}`), but Nextra has not verified any of them. With `run`, say that it is
unverified and check one value by hand. Planned: surface reinforcement first (see the project's plan).

## Results of a design
- `kind:'design'`, with `filter:'sel'` or `'type:column'`: only those members.
- A member that fails: report it with its governing check; propose a bigger section with `set l3 sec=HEB 240`, then
  analyse and check again.

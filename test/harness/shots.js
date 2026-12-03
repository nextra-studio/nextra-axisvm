// Pictures of the panel's command line for the docs and the journal (addon/harness, NEXIY_HARNESS_JS + NEXIY_HARNESS_SHOTS):
//   NEXTRA_AXISVM_PID=<pid> NEXIY_HARNESS_SHOTS=<folder> NEXIY_HARNESS_JS=<this file> test/out/harness/NexiyHarness.exe <model.axs> <report.json>
// It starts a new model and saves it at window.__save before any analysis (never analyse an unsaved Model.axs).
window.__save = window.__save || 'C:\\Temp\\nexiy-shots.axs';
const $ = (id) => document.getElementById(id), wait = (ms) => new Promise((r) => setTimeout(r, ms));
const send = window.nexiy.send, tool = (name, args) => send('tool', { tool: name, args });
const type = async (v, ms = 600) => { $('t').value = v; $('f').requestSubmit(); await wait(ms); };
const esc = async () => { for (let i = 0; i < 4 && $('wiz').classList.contains('on'); i++) { $('t').dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true })); await wait(200); } };
const shot = async (name) => { document.querySelectorAll('#log .card').forEach((c) => c.remove()); window.__shot = name; for (let i = 0; i < 100 && window.__shot; i++) await wait(100); log('shot ' + name); };
const first = (r) => (r.text || '').split(String.fromCharCode(10))[0];
log('new: ' + first(await tool('edit', { new: true })));
await tool('edit', { ops: 'use mat=S 235 sec=HEB 200\ncolumn 0,0,0 0,0,4 @ x=0:6:12 y=0,5' });
log('save: ' + first(await tool('edit', { save: window.__save })));
log('frame: ' + first(await tool('edit', { ops: 'use mat=S 235 sec=IPE 330\nbeam 0,0,4 12,0,4 @ y=0,5\nbeam 0,0,4 0,5,4 @ x=0:6:12\nsupport z=0 fixed\ncase G self\ncase Q' })));
log('load: ' + first(await send('tool', { tool: 'ops', args: { action: 'run', fn: 'line_load', args: { case: 'Q', qz: -12 }, targets: 'section:IPE*' } })));
window.nexiy.setMode('cmd'); await wait(400);
const iso = async () => { const b = document.querySelector('#pick .bar button[data-v="iso"]'); if (b) { b.click(); await wait(500); } };
// 1. points one at a time: a typed point, then the rubber band to the next
await type('beam', 2500); await iso();
await type('0,0,7'); await type('@6,0,0'); await type('@0,5,0');
$('t').value = '';
await shot('cmd-points');
await esc();
// 2. pick a node in the view
await type('support', 2500); await iso();
const n = [...$('pickSvg').querySelectorAll('.pk-hit')].find((c) => c.dataset.h === 'n3');
if (n) n.dispatchEvent(new MouseEvent('click', { bubbles: true }));
await wait(400);
await shot('cmd-pick');
await esc();
// 3. options as chips with defaults
await type('column', 2500); await iso();
await type('12,5,4'); await type('12,5,7'); await type('', 800);
await shot('cmd-options');
await esc();
// 4. AxisVM's selection used without asking
await tool('ops', { action: 'run', fn: 'select', targets: 'l4' });
await wait(1500);
await type('release', 3000); await iso();
await shot('cmd-selection');
log('ax-capture selection: ' + first(await tool('view', { target: 'axisvm', view: 'persp' })));
await esc();
// 5. AxisVM follows an analysis: Static, deformed shape of the newest load's case
log('analyze: ' + first(await tool('edit', { analyze: 'linear' })));
await wait(4000);
log('ax-capture follow: ' + first(await tool('view', { target: 'axisvm' })));
log('done');

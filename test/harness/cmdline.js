// The panel's command line, checked inside the page by the harness (addon/harness, NEXIY_HARNESS_JS):
//   NEXTRA_AXISVM_PID=<pid> NEXIY_HARNESS_JS=<this file> test/out/harness/NexiyHarness.exe <model.axs> <report.json>
// It starts a new model and saves it at window.__save before any change (never analyse an unsaved Model.axs).
window.__save = window.__save || 'C:\\Temp\\nexiy-cmdline-test.axs';
const $ = (id) => document.getElementById(id), wait = (ms) => new Promise((r) => setTimeout(r, ms));
const send = window.nexiy.send, tool = (name, args) => send('tool', { tool: name, args });
const type = async (v, ms = 600) => { $('t').value = v; $('f').requestSubmit(); await wait(ms); };
const wizText = () => $('wiz').textContent.replace(/\s+/g, ' ').trim();
const lastCard = () => { const cs = [...document.querySelectorAll('#log .card')]; return cs.length ? cs[cs.length - 1].textContent.replace(/\s+/g, ' ').slice(0, 220) : ''; };
const esc = async () => { for (let i = 0; i < 4 && $('wiz').classList.contains('on'); i++) { $('t').dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true })); await wait(200); } };
const check = (ok, what) => log((ok ? 'PASS ' : 'FAIL ') + what);
let r = await tool('edit', { new: true }); log('new: ' + (r.text || '').split(String.fromCharCode(10))[0]);
r = await tool('edit', { save: window.__save }); log('save: ' + (r.text || '').split(String.fromCharCode(10))[0]);
r = await tool('edit', { ops: 'use mat=S 235 sec=HEB 200\ncolumn 0,0,0 0,0,4\ncolumn 6,0,0 6,0,4\nbeam 0,0,4 6,0,4\nsupport n1 fixed' });
log('frame: ' + (r.text || '').split(String.fromCharCode(10))[0]);
window.nexiy.setMode('cmd'); await wait(300);
// 1. beam by typed points: x,y,z then @relative, Enter = done
await type('beam', 2500);
check($('pick').classList.contains('on') && $('pickSvg').querySelectorAll('circle').length >= 4, 'pick view shows the model for a points step');
log('  prompt: ' + wizText());
await type('0,0,8'); await type('@6,0,0');
log('  after 2 points: ' + wizText());
check(/points: \(0, 0, 8\) → \(6, 0, 8\)/.test(wizText()), 'typed point and @relative point');
await type('');                                     // done with points
log('  next: ' + wizText());
for (let i = 0; i < 3 && $('wiz').classList.contains('on'); i++) await type('', 400);   // options: Enter = run
await wait(2500);
log('  card: ' + lastCard());
check(/beam|l4|ok|made/i.test(lastCard()) && !/error|not applied/i.test(lastCard()), 'beam made from the typed points');
// 2. support by clicking a node in the pick view
await type('support', 2500);
log('  prompt: ' + wizText());
const n = [...$('pickSvg').querySelectorAll('.pk-hit')].find((c) => c.dataset.h === 'n3');
check(!!n, 'node n3 clickable in the view');
if (n) n.dispatchEvent(new MouseEvent('click', { bubbles: true }));
await wait(300); log('  after click: ' + wizText());
check(/picked: n3/.test(wizText()), 'click picks the node');
await type('', 500);
for (let i = 0; i < 3 && $('wiz').classList.contains('on'); i++) await type('', 400);
await wait(2500); log('  card: ' + lastCard());
check(/n3/.test(lastCard()) && !/error|not applied/i.test(lastCard()), 'support on the clicked node');
// 3. Enter on an empty line repeats the last command; Esc cancels
await type('', 2500); log('  repeat: ' + wizText());
check(/^support/.test(wizText()), 'Enter repeats the last command');
await esc();
check(!$('wiz').classList.contains('on'), 'Esc cancels');
// 4. a selection made in AxisVM before the command is used (Rhino's preselection)
await tool('run', { code: 'model.Lines.Selected[4] = ax.lbTrue' });
await type('release', 2500); log('  release: ' + wizText());
check(/selected in AxisVM: l4/.test(wizText()), 'AxisVM selection used without asking');
await esc();
await tool('run', { code: 'model.Lines.Selected[4] = ax.lbFalse' });
// 5. selection made while the step waits: shown live, Enter takes it
await type('release', 2500);
await tool('run', { code: 'model.Lines.Selected[3] = ax.lbTrue' }); await wait(2200);
log('  live: ' + wizText());
check(/selected in AxisVM: l3/.test(wizText()), 'AxisVM selection shown live while the step waits');
await esc();
await tool('run', { code: 'model.Lines.Selected[3] = ax.lbFalse' });
// 6. click on the grid (top view) places a point; Undo takes it back
await type('column', 2500);
const svg = $('pickSvg'), b = svg.getBoundingClientRect();
svg.dispatchEvent(new MouseEvent('click', { bubbles: true, clientX: b.left + b.width / 2, clientY: b.top + b.height / 2 }));
await wait(300); log('  grid click: ' + wizText());
check(/points: \(/.test(wizText()), 'a click on empty space places a point');
await type('u', 300); check(!/points: \(/.test(wizText()), 'u takes the last point back');
await esc();
// 7. Space on an empty line is Enter (repeats the last command); Up brings back what was typed
const key = async (k) => { $('t').dispatchEvent(new KeyboardEvent('keydown', { key: k, bubbles: true })); await wait(400); };
$('t').value = ''; await key(' '); await wait(2200);
check(/^column/.test(wizText()), 'Space on an empty line repeats the last command');
await esc();
$('t').value = ''; await key('ArrowUp');
check($('t').value.length > 0, 'Up brings back the last typed line ("' + $('t').value + '")');
$('t').value = '';

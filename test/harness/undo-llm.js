// LLM mode's Undo: a CLI run edits through its own bridge and worker; the panel's Undo button (its own worker) must undo
// that run's checkpoints (shared per AxisVM in instances/checkpoints-<pid>.json). Also takes a picture of the reply layout.
//   NEXTRA_AXISVM_PID=<pid> NEXIY_HARNESS_SHOTS=<folder> NEXIY_HARNESS_JS=<this file> test/out/harness/NexiyHarness.exe <model.axs> <report.json>
// It starts a new model and saves it at window.__save (no analysis).
window.__save = window.__save || 'C:/Temp/nexiy-undo.axs';
const wait = (ms) => new Promise((r) => setTimeout(r, ms));
const send = window.nexiy.send, tool = (name, args) => send('tool', { tool: name, args });
const NL = String.fromCharCode(10);
const first = (r) => (r.text || '').split(NL)[0];
const lines = async () => { const r = await tool('query', {}); return (r.text || '').split(NL).filter((l) => /\b(lines?|members?)\b/i.test(l)).join(' | ').slice(0, 200); };
log('new: ' + first(await tool('edit', { new: true })));
await tool('edit', { ops: 'use mat=S 235 sec=HEB 200' + NL + 'column 0,0,0 0,0,4' });
log('save: ' + first(await tool('edit', { save: window.__save })));
log('model before: ' + await lines());
window.nexiy.setMode('llm'); await wait(1500);
await window.nexiy.ask("Add two IPE 300 beams in S 235 with ONE call of the nextra-axisvm edit tool: ops 'use mat=S 235 sec=IPE 300' then 'beam 0,0,4 6,0,4 12,0,4'. Then say what you made.");
const card = [...document.querySelectorAll('#log .card')].pop();
log('answer: ' + card.innerText.slice(0, 500));
const u = [...card.querySelectorAll('button.chip')].find((b) => b.textContent === 'Undo');
log('undo button: ' + (u ? 'yes · ' + u.title : 'NO'));
log('model after run: ' + await lines());
window.__shot = 'reply-layout'; for (let i = 0; i < 50 && window.__shot; i++) await wait(100);
if (u) { u.click(); await wait(6000); log('undo card: ' + [...document.querySelectorAll('#log .card')].pop().innerText.slice(0, 300)); }
log('model after undo: ' + await lines());

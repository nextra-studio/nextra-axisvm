// LLM-mode chat history: turn 1 sends a red picture and a code word, turn 2 asks for both without attaching anything.
const $ = (id) => document.getElementById(id), wait = (ms) => new Promise((r) => setTimeout(r, ms));
window.nexiy.setMode('llm'); await wait(1500);
const last = () => { const c = [...document.querySelectorAll('#log .card')].pop(); return c ? c.innerText : ''; };
window.nexiy.atts.push({ name: 'swatch.png', data: 'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAEAAAABACAIAAAAlC+aJAAAAeUlEQVR4nO3PQQkAMAzAwIqof2UTMxF7HINABFzm7H7dcEEDWtCAFjSgBQ1oQQNa0IAWNKAFDWhBA1rQgBY0oAUNaEEDWtCAFjSgBQ1oQQNa0IAWNKAFDWhBA1rQgBY0oAUNaEEDWtCAFjSgBQ1oQQNa0IAWNKAFj12qxUDxeFqrFAAAAABJRU5ErkJggg==' });
await window.nexiy.ask('Remember the code word PINEAPPLE-42. Also look at the attached picture. Reply with just: OK. Do not use any tools other than reading the file.');
log('turn1: ' + last().slice(0, 300));
await window.nexiy.ask('Without reading any file again unless needed: what was the code word, and what single colour fills the picture I sent earlier? Answer as: <word>, <colour>.');
log('turn2: ' + last().slice(0, 300));
log('history sent next: ' + window.nexiy.historyText().length + ' chars, turns ' + window.nexiy.chat().turns.length);

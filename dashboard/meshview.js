// The part of the page that shows the mesh: two copies with the same traffic, and links that you can click.
const NAMES = { fixed: 'Always the shortest path', detour: 'Detour: go around a full link', backpressure: 'Backpressure: send where there is most room', random: 'Random choices' };
// The sensors sit where they do on the volcano, but the picture is stretched upwards to leave room for the links.
const N = DRAWN.nodes, UP = y => 1.75 * y - 150, AT = [...SITES.seismic, SITES.gateway].map(([x, y]) => [x, UP(y)]), DOT = 19, SIDES = ['left', 'right'], WINDOW = 60;
const state = DRAWN.speed.map(() => 0), used = () => DRAWN.speed.map((s, i) => state[i] === 2 ? 0 : state[i] ? Math.floor(s / 5) : s);     // 0 good, 1 slow, 2 broken
let visible = false; new IntersectionObserver(e => { visible = e.at(-1).isIntersecting }).observe($('mesh-panel'));
let t = -1, event = false, playing = !matchMedia('(prefers-reduced-motion: reduce)').matches, owed = 0, last = 0;
const nets = {};
for (const [side, router] of [['left', 'fixed'], ['right', 'detour']]) {
  const box = document.createElement('section'); box.className = 'net';
  box.innerHTML = `<div class="head"><label><span class="small">${side === 'left' ? 'Without rerouting' : 'With rerouting'}</span><br><select aria-label="Routing rule">${Object.entries(NAMES).map(([k, v]) => `<option value="${k}">${v}</option>`).join('')}</select></label></div>
  <span class="big"></span> <span class="small">of the seismic data arrived in the last minute</span>
  <svg viewBox="60 -60 860 640" role="group" aria-label="Mesh of ${N} sensors and a gateway">
  <path class="land" d="M0 ${UP(400)}L${Array.from({ length: 101 }, (_, i) => `${i * 10} ${UP(surface(i * 10))}`).join('L')}L1000 ${UP(400)}Z"/><g class="erupts"><circle cx="500" cy="5" r="44"/><circle cx="470" cy="-22" r="30"/><circle cx="535" cy="-28" r="36"/><path d="M462 26Q500 40 538 26L528 74 512 50 500 98 486 52 470 70Z"/><text x="585" y="4">Eruption</text></g>${DRAWN.links.map(([a, b], i) => { const p = `x1="${AT[a][0]}" y1="${AT[a][1]}" x2="${AT[b][0]}" y2="${AT[b][1]}"`; return `<g class="edge" data-i="${i}" tabindex="0" role="button"><line class="base" ${p}/><line class="flow" ${p}/><line class="hit" ${p}/></g>` }).join('')}
  ${AT.slice(0, N).map(([x, y], n) => `<g><clipPath id="${side}${n}"><circle cx="${x}" cy="${y}" r="${DOT}"/></clipPath><circle cx="${x}" cy="${y}" r="${DOT}" fill="var(--bg)" stroke="var(--ink)" stroke-width="2"/><rect class="fill" x="${x - DOT}" width="${2 * DOT}" clip-path="url(#${side}${n})" fill="var(--crit)" opacity=".55"/><text class="n" x="${x}" y="${y + 6}" text-anchor="middle"></text></g>`).join('')}
  <rect x="430" y="${AT[N][1] - 16}" width="140" height="38" rx="8" fill="var(--ink)"/><text x="500" y="${AT[N][1] + 10}" text-anchor="middle" style="fill:var(--bg);font-weight:600">Gateway</text></svg>`;
  $('mesh-nets').append(box);
  const select = box.querySelector('select'), net = nets[side] = { box, rows: [], mesh: new Mesh(N, DRAWN.links, DRAWN.speed, ROUTERS[router]()) };
  select.value = router; select.onchange = () => { net.mesh.router = ROUTERS[select.value](); draw() };
  box.querySelectorAll('.edge').forEach(g => { const turn = () => { state[g.dataset.i] = (state[g.dataset.i] + 1) % 3; draw() }; g.onclick = turn; g.onkeydown = e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); turn() } } });
}
function step() {
  t++; const p = event ? 1 : 1 / 50, speed = used();
  const arrivals = Array.from({ length: N }, () => [event ? DRAWN.seismic : 0, +(Math.random() < p)]);
  for (const s of SIDES) { const { rows, mesh } = nets[s]; rows.push(mesh.step(arrivals, speed)); if (rows.length > WINDOW) rows.shift() }
}
// Of the seismic data made in the last minute. Packets still on the way are not counted as lost, so the last 10 s are left out.
function figures({ rows }) {
  const old = new Set(rows.slice(0, -10).map(r => r.t)), made = Array(N).fill(0), got = Array(N).fill(0); let delay = 0, n = 0, sent = 0, all = 0, dropped = 0;
  for (const r of rows) {
    if (old.has(r.t)) r.offered.forEach((o, a) => { made[a] += o[0] });
    for (const q of r.received) { all++; if (q.kind === 0) { delay += r.t - q.born; n++; if (old.has(q.born)) got[q.from]++ } }
    sent += r.carried.reduce((x, y) => x + y, 0); dropped += r.offered.flat().reduce((x, y) => x + y, 0) - r.admitted.flat().reduce((x, y) => x + y, 0);
  }
  const total = made.reduce((x, y) => x + y, 0), sum = got.reduce((x, y) => x + y, 0);
  return { share: total ? sum / total : null, worst: total ? Math.min(...got.map((g, a) => g / made[a])) : null, delay: n ? delay / n : null, hops: all ? sent / all : null, dropped, highest: Math.max(0, ...rows.map(r => Math.max(...r.waiting))) };
}
const pct = x => x === null ? '–' : Math.floor(x * 100 + 1e-9) + '%', fix = x => x === null ? '–' : x.toFixed(1);
function draw() {
  const f = {}, speed = used(), words = ['works', 'slowed to 20%', 'broken'], name = n => n === N ? 'the gateway' : `sensor ${n + 1}`;
  for (const s of SIDES) {
    const { box, rows } = nets[s], r = rows.at(-1); f[s] = figures(nets[s]); box.querySelector('.big').textContent = pct(f[s].share);
    box.querySelectorAll('.edge').forEach((g, i) => {
      const recent = rows.slice(-5), amount = recent.reduce((a, x) => a + x.carried[i], 0) / (recent.length || 1), line = g.children[1];
      g.setAttribute('class', 'edge' + ['', ' slow', ' cut'][state[i]]); line.style.strokeWidth = amount && speed[i] ? 2.5 + amount / 3 : 0; line.setAttribute('class', 'flow' + (speed[i] && amount >= .95 * speed[i] ? ' full' : ''));
      g.setAttribute('aria-label', `Link from ${name(DRAWN.links[i][0])} to ${name(DRAWN.links[i][1])}, ${words[state[i]]}`);
    });
    box.querySelectorAll('.fill').forEach((e, n) => { const h = 2 * DOT * (r?.waiting[n] ?? 0) / Q; e.setAttribute('height', h); e.setAttribute('y', AT[n][1] + DOT - h) });
    box.querySelector('.erupts').style.display = event ? '' : 'none';
    box.querySelectorAll('.n').forEach((e, n) => { e.textContent = r?.waiting[n] ?? 0 });
  }
  const rows = [['Seismic data that arrived', 'share', pct], ['From the worst-served sensor', 'worst', pct], ['Average time on the way, seconds', 'delay', fix], ['Transmissions per packet (battery)', 'hops', fix], ['Packets dropped at the sensors', 'dropped', String], ['Highest backlog in any node, of 120', 'highest', String]];
  $('mesh-scores').innerHTML = `<tr><th>Last minute</th><th>Left</th><th>Right</th></tr>` + rows.map(([label, k, show]) => `<tr><td>${label}</td><td>${show(f.left[k])}</td><td>${show(f.right[k])}</td></tr>`).join('');
  $('mesh-erupt').textContent = event ? 'Stop the eruption' : 'Start an eruption'; $('mesh-play').textContent = playing ? 'Pause' : 'Play';
  $('mesh-now').textContent = `${Math.floor(t / 60)} min ${t % 60} s, ${event ? 'eruption' : 'calm'}`;
}
$('mesh-erupt').onclick = () => { event = !event; draw() };
$('mesh-play').onclick = () => { playing = !playing; draw() };
$('mesh-repair').onclick = () => { state.fill(0); draw() };
const busiest = () => { const use = DRAWN.links.map((_, i) => nets.left.rows.slice(-20).reduce((a, r) => a + r.carried[i], 0)); return use.indexOf(Math.max(...use)) };
$('mesh-break').onclick = () => { state[busiest()] = 2; draw() };
function frame(now) {
  const dt = Math.min(.1, (now - last) / 1000); last = now;
  if (playing && visible) { owed += dt * $('mesh-speed').value; let moved = false; while (owed >= 1) { step(); owed--; moved = true } if (moved) draw() }
  requestAnimationFrame(frame);
}
for (let i = 0; i < 20; i++) step();
event = true; for (let i = 0; i < 20; i++) step();                 // open in an eruption, with the busiest link slowed
state[busiest()] = 1;
for (let i = 0; i < 80; i++) step();
draw(); requestAnimationFrame(frame);

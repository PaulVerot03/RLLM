// The part of the page that shows the trained agent, one decision at a time. It uses the helpers of app.js.

const WHO = { 3: 'Trained agent 3 (the best of five)', 1: 'Trained agent 1', 2: 'Trained agent 2', 4: 'Trained agent 4', 5: 'Trained agent 5 (the worst)', random: 'Untrained: random choices' };
const TRAFFICS = { 'sudden surge': 'A sudden surge', 'competing classes': 'Traffic that switches on and off', 'shifting load': 'A load that slowly grows', 'node failure': 'A failure, then a flood' };
const COST = { auto: 'Changes every 2.5 minutes', 0.5: 'Cheap (0.5)', 1: 'Normal (1)', 2: 'Expensive (2)' };
const SHOWN = 400, speedText = i => TRAINED.levels[i];
const R = { who: '3', traffic: 'sudden surge', price: 'auto', playing: true, owed: 0, burst: 0 };

function rlBegin() {                                               // open shortly before the traffic changes
  R.mine = new TrainedQueue(); R.script = new TrainedQueue(); R.rows = []; R.t = 1488 - SHOWN;
  for (let i = 0; i < SHOWN; i++) rlStep();
  rlDraw();
}
function rlStep() {
  const list = TRAFFIC[R.traffic], t = ++R.t, price = R.price === 'auto' ? priceAt(t) : +R.price;
  const arrivals = R.burst > 0 ? (R.burst--, TRAINED.limiter) : list[t % list.length];
  R.rows.push({ t, price, a: R.mine.step(R.who, price, arrivals), s: R.script.step('script', price, arrivals) });
  if (R.rows.length > SHOWN) R.rows.shift();
}

function rlDraw() {
  const { a, price } = R.rows.at(-1), { seen } = a, sp = speedText, chosen = sp(a.wanted), trained = !!NETWORKS[R.who];
  const line = (name, value, unit) => h('tr', {}, h('td', {}, name), h('td', {}, h('b', {}, value), ` ${unit}`));
  $('rl-play').textContent = R.playing ? 'Pause' : 'Play';
  fill('rl1', h('table', {}, line('Packets waiting', seen.backlog, ''), line('Arrived in the last step', seen.arrivals, ''), line('Room left under Q', seen.room, ''), line('Its last speed', seen.last, ''), line('Price of capacity', price, '')),
    h('p', { className: 'small', style: 'margin-top:8px' }, 'These five numbers are all it knows. It can\'t see the future.'));
  fill('rl2', h('p', { className: 'verdict' }, `Its choice: ${chosen} per step`),
    h('div', { className: 'ladder chances' }, TRAINED.levels.map((v, i) => h('div', { className: i === a.wanted ? 'on' : '' }, h('span', {}, v), h('i', { style: `width:${Math.max(.7, 100 * a.chances[i])}%` }), h('span', {}, trained ? a.chances[i] < .01 && a.chances[i] > 0 ? '<1%' : pct(a.chances[i]).replace(/\.\d/, '') : i === a.wanted ? 'drawn' : '')))),
    h('p', { className: 'small' }, trained ? 'How sure it is of each speed. It always takes the most likely one.' : 'An agent before any training: it picks a speed at random.'));
  const raised = a.level !== a.wanted;
  fill('rl3', h('p', { className: 'verdict ' + (raised ? 'no' : 'ok') }, raised ? `✗ Raised to ${a.drain}` : '✓ Allowed'),
    h('p', {}, `At least ${a.floor} must leave now, so that the worst burst still fits. ${raised ? `${chosen} is too slow, so the floor takes the next speed that is fast enough: ${a.drain}.` : `${chosen} is enough, so the floor does nothing.`}`),
    h('p', { className: 'small' }, `It aims to stay below ${TRAINED.aim}, not ${TRAINED.Q}: the rest is a margin for the delays of real hardware.`),
    h('p', { className: 'small' }, `The floor stepped in ${R.rows.filter(r => r.a.level !== r.a.wanted).length} times in the last ${R.rows.length} decisions.`));
  fill('rl4', h('p', {}, `${seen.backlog} waiting, ${seen.backlog - a.left} leave, ${a.arrivals} arrive: now `, h('b', {}, `${a.after} waiting`), `. The limit Q is ${TRAINED.Q}.`),
    h('table', {}, h('tr', {}, h('td', {}, 'Cost of waiting'), h('td', {}, a.waiting.toFixed(1))), h('tr', {}, h('td', {}, `Cost of capacity: ${a.drain} × ${price}`), h('td', {}, a.paid.toFixed(1))), h('tr', {}, h('td', {}, h('b', {}, 'Cost of this decision')), h('td', {}, h('b', {}, (a.waiting + a.paid).toFixed(1))))),
    h('p', { className: 'small', style: 'margin-top:8px' }, 'It was trained to make this cost as low as possible over time.'));
  const at = (who, p) => sp(best(decide(who, { ...seen, price: p }, Math.random)));
  fill('rl-why', trained ? [h('p', {}, 'The agent can\'t explain itself: it is ', h('b', {}, `${num(NETWORKS[R.who].size)} numbers`), ', not words. But we can ask it the same question again with one thing changed. With the queue as it is now, it would choose:'),
      h('table', {}, h('tr', {}, h('th', {}, 'Who decides'), h('th', {}, 'Cheap capacity'), h('th', {}, 'Normal'), h('th', {}, 'Expensive')), [['This agent', R.who], ['The script', 'script'], ['The exact table', 'table']].map(([n, w]) => h('tr', {}, h('td', {}, n), [.5, 1, 2].map(p => h('td', {}, p === price ? h('b', {}, at(w, p)) : at(w, p))))))]
    : h('p', {}, 'Random choices have no reason at all. Pick a trained agent to compare.'));
  const mean = f => R.rows.reduce((x, r) => x + f(r), 0) / R.rows.length, two = (name, f, digits = 1) => [name, mean(r => f(r.a)).toFixed(digits), mean(r => f(r.s)).toFixed(digits)];
  fill('rl-scores', h('tr', {}, h('th', {}, `Average of the last ${R.rows.length} decisions`), h('th', {}, trained ? 'Agent' : 'Random'), h('th', {}, 'Script')),
    [two('Cost (lower is better)', o => o.waiting + o.paid), two('Capacity reserved', o => o.drain), two('Packets waiting when it decides', o => o.seen.backlog), ['Highest backlog', ...['a', 's'].map(k => `${Math.max(...R.rows.map(r => r[k].after))} of ${TRAINED.Q}`)]].map(l => h('tr', {}, l.map(x => h('td', {}, x)))));
  const time = r => `decision ${num(r.t)}`;
  plot($('rl-speed'), { window: SHOWN, time, stack: [[r => r.a.drain, '--third', 'agent\'s speed']], lines: [[r => r.s.drain, '--ink', 'script\'s speed'], [r => r.a.floor, '--bad', 'safety floor']], top: 205 }, R.rows);
  plot($('rl-queue'), { window: SHOWN, time, stack: [[r => r.a.after, '--other', 'waiting, agent']], lines: [[r => r.s.after, '--ink', 'waiting, script']], limit: () => TRAINED.Q, limitName: 'limit Q' }, R.rows);
  rlCurve(price, seen);
}

// What the agent would choose for every length of the queue, with everything else as it is now.
function rlCurve(price, seen) {
  const { g, w, h: tall } = surface2d($('rl-curve')); if (!w) return;
  const most = TRAINED.table['1.0'].length - 1, X = q => 44 + q / most * (w - 56), Y = i => tall - 30 - i / (LEVELS - 1) * (tall - 44), ink = paint('--ink'), soft = paint('--soft');
  g.fillStyle = soft; TRAINED.levels.forEach((v, i) => { g.fillText(v, 8, Y(i) + 4); g.globalAlpha = .25; g.fillRect(44, Y(i), w - 56, 1); g.globalAlpha = 1 });
  for (let q = 0; q <= most; q += 20) g.fillText(q, X(q) - 6, tall - 10);
  const line = (who, colour, wide, dash) => { g.strokeStyle = paint(colour); g.lineWidth = wide; g.setLineDash(dash); g.beginPath(); for (let q = 0; q <= most; q++) { const y = Y(best(decide(who, { ...seen, backlog: q, arrivals: Math.min(q, TRAINED.limiter), price }))); g.lineTo(X(q), y); g.lineTo(X(Math.min(most, q + 1)), y) } g.stroke(); g.setLineDash([]) };
  line('table', '--other', 6, []); if (NETWORKS[R.who]) line(R.who, '--third', 3, []); line('script', '--ink', 1.5, [5, 4]);
  g.fillStyle = paint('--crit'); g.strokeStyle = paint('--bg'); g.lineWidth = 2; g.beginPath(); g.arc(X(Math.min(most, seen.backlog)), Y(R.rows.at(-1).a.wanted), 7, 0, 7); g.fill(); g.stroke();
}

{ const choice = (id, options, key, then) => { const s = $(id); fill(s, Object.entries(options).map(([k, v]) => h('option', { value: k }, v))); s.value = R[key]; s.onchange = () => { R[key] = s.value; then() } };
  choice('rl-who', WHO, 'who', rlBegin); choice('rl-traffic', TRAFFICS, 'traffic', rlBegin); choice('rl-price', COST, 'price', () => { rlStep(); rlDraw() });
  $('rl-play').onclick = () => { R.playing = !R.playing; rlDraw() };
  $('rl-step').onclick = () => { R.playing = false; rlStep(); rlDraw() };
  $('rl-burst').onclick = () => { R.burst = 60; R.playing = true; rlDraw() };
  let before = 0, visible = false; new IntersectionObserver(e => { visible = e.at(-1).isIntersecting }).observe($('rl-panel')); new ResizeObserver(rlDraw).observe($('rl-curve'));
  const tick = now => { const dt = Math.min(.1, (now - before) / 1000); before = now;
    if (R.playing && visible) { R.owed = Math.min(R.owed + dt * $('rl-speed-choice').value, 40); let moved = false; while (R.owed >= 1) { rlStep(); R.owed--; moved = true } if (moved) rlDraw() } requestAnimationFrame(tick) };
  R.playing = !matchMedia('(prefers-reduced-motion: reduce)').matches; rlBegin(); requestAnimationFrame(tick);
}

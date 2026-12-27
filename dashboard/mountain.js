// The picture of the volcano: what really happens, where it is, and how strongly each sensor feels it.
// Everything moves with `beat`, in seconds of the visitor's time. Nothing here changes the simulation.
let beat = 0;
const SKY = 85, TALL = 485;                                         // units above the crater's coordinates, and in total
const flank = [[0, 385], ...Array.from({ length: 81 }, (_, i) => i * 10 + 100).map(x => [x, surface(x) - (Math.abs(x - 500) > 42 ? 3 * Math.sin(x * .13) : 0)]), [1000, 385]];
const LAVA = [[[486, 101], [470, 150], [452, 196], [418, 248], [382, 292]], [[508, 101], [520, 160], [512, 214], [540, 280], [566, 345]], [[520, 102], [556, 158], [604, 214], [650, 250]]];
const place = ([x, y]) => `${y - surface(x) < 60 ? 'Close to the surface' : 'Deep'}, ${x < 400 ? 'on the left side' : x > 600 ? 'on the right side' : 'under the middle'}`;

function mountain(dt) {
  if (!volcano()) return;
  beat += dt; const { g, w, h } = surface2d($('mountain')); if (!w) return;
  const u = Math.min(h / TALL, w / 1000), X = x => w / 2 + (x - 500) * u, Y = y => h - (400 - y) * u, { w: world, o } = row('yours'), since = ERUPTION - world.left, hot = world.main, grown = hot ? Math.min(1, .35 + since / 60) : 0;
  const crit = paint('--crit'), ink = paint('--ink'), bg = paint('--bg'), calm = paint('--third'), other = paint('--other');
  const circle = (x, y, r, fill, alpha = 1) => { g.globalAlpha = alpha; g.fillStyle = fill; g.beginPath(); g.arc(X(x), Y(y), r * u, 0, 7); g.fill(); g.globalAlpha = 1 };
  const say = (text, x, y, size, weight = 600) => { g.font = `${weight} ${Math.max(13, size * u)}px system-ui, sans-serif`; const wide = g.measureText(text).width, tall = Math.max(13, size * u), left = Math.max(4, Math.min(w - wide - 14, X(x))); g.fillStyle = bg; g.beginPath(); g.roundRect(left - 6, Y(y) - tall, wide + 12, tall * 1.35, 5); g.fill(); g.fillStyle = ink; g.fillText(text, left, Y(y)) };
  g.fillStyle = paint(hot ? '--ash' : '--sky'); g.fillRect(0, 0, w, h);
  if (hot) {                                                        // glow, ash and glowing rocks
    const glow = g.createRadialGradient(X(500), Y(95), 0, X(500), Y(95), 260 * u); glow.addColorStop(0, crit); glow.addColorStop(1, crit.replace('rgb(', 'rgba(').replace(')', ', 0)')); g.globalAlpha = .55 * grown; g.fillStyle = glow; g.fillRect(0, 0, w, h); g.globalAlpha = 1;
    for (let i = 0; i < 54; i++) { const p = (beat * .16 + i / 54) % 1; circle(500 + Math.sin(i * 7.3) * (12 + 95 * p) + 150 * p * p, 96 - 185 * grown * p, 12 + 40 * p, paint(i % 3 ? '--smoke' : '--smoke2'), .62 * (1 - p)) }
    for (let i = 0; i < 34; i++) { const p = (beat * .55 + i * .618) % 1, side = Math.sin(i * 4.1) * 120; circle(500 + side * p, 98 - 290 * grown * p * (1 - .8 * p) + 60 * p * p, 3.4, crit, 1 - p * p) }
  }
  g.beginPath(); g.moveTo(0, h); g.lineTo(0, Y(385)); for (const [x, y] of flank) g.lineTo(X(x), Y(y)); g.lineTo(w, Y(385)); g.lineTo(w, h); g.closePath(); g.fillStyle = paint('--rock'); g.fill();
  g.save(); g.clip();
  g.fillStyle = paint('--rock2'); g.beginPath(); g.moveTo(X(510), Y(100)); g.quadraticCurveTo(X(545), Y(260), X(700), Y(400)); g.lineTo(w, Y(400)); g.lineTo(w, 0); g.lineTo(X(510), 0); g.fill();
  // Shaking spreads from its source. Really it crosses the mountain within a second.
  for (const { from: [x, y], now } of [...(hot ? [{ from: SITES.vent, now: STRENGTH }] : []), ...world.quakes]) for (let i = 0; i < 4; i++) {
    const p = (beat * .45 + i / 4) % 1; g.globalAlpha = Math.min(1, now / 2.5) * (1 - p); g.strokeStyle = hot ? crit : bg; g.lineWidth = 3.5 * u + 1; g.beginPath(); g.arc(X(x), Y(y), Math.max(0, 400 * p * Math.min(1, .3 + now / 8) * u), 0, 7); g.stroke();
  }
  g.globalAlpha = 1; g.restore();
  if (hot) {
    g.strokeStyle = crit; g.lineCap = 'round'; g.lineJoin = 'round';
    for (const line of LAVA) { const upto = Math.min(1, since / 90) * (line.length - 1); g.lineWidth = 8 * u; g.beginPath(); line.forEach(([x, y], i) => { if (i <= upto) i ? g.lineTo(X(x), Y(y)) : g.moveTo(X(x), Y(y)); else if (i - upto < 1) { const [a, b] = line[i - 1], f = upto - i + 1; g.lineTo(X(a + (x - a) * f), Y(b + (y - b) * f)) } }); g.stroke() }
    circle(500, 101, 30 + 3 * Math.sin(beat * 9), crit, .9);
  }
  const level = world.shaking.map(x => Math.log2(Math.max(1, x)));
  SITES.seismic.forEach(([x, y], n) => { if (level[n] > .8) circle(x, y, 7 + 8 * level[n], hot ? paint('--lamp') : bg, .3) });
  SITES.temperature.forEach(([x, y]) => { circle(x, y, 6.5, bg); circle(x, y, 4.5, other) });
  SITES.seismic.forEach(([x, y], n) => {
    const size = Math.max(9, 5.5 / u), a = X(x), b = Y(y), s = size * u;
    g.beginPath(); g.moveTo(a, b - s * 1.15); g.lineTo(a + s, b + s * .75); g.lineTo(a - s, b + s * .75); g.closePath(); g.fillStyle = o.agree[n] ? crit : calm; g.strokeStyle = bg; g.lineWidth = 2; g.fill(); g.stroke();
    if (world.walking.includes(n)) say('Footsteps', x + 14, y + 5, 13, 400);
  });
  g.fillStyle = ink; g.beginPath(); g.roundRect(X(500) - 42, h - 25, 84, 22, 5); g.fill(); g.fillStyle = bg; g.font = '600 13px system-ui, sans-serif'; g.textAlign = 'center'; g.fillText('Gateway', X(500), h - 9); g.textAlign = 'left';
  if (hot) say('Eruption at the crater', 585, 92, 24);
  for (const { from: [x, y], now } of world.quakes) if (now > .3) { g.strokeStyle = ink; g.lineWidth = 1.5; g.beginPath(); g.moveTo(X(x), Y(y)); g.lineTo(X(x), Y(surface(x) - 24)); g.stroke(); circle(x, y, 7, crit); say('Small earthquake starts here', x < 500 ? x - 225 : x, surface(x) - 28, 17) }
}

// The words above the picture: what, when, where, how strong, and who noticed.
function state() {
  $('ground-part').hidden = !volcano(); if (!volcano()) return;
  const { w, o } = row('yours'), quake = w.quakes.at(-1), since = ERUPTION - w.left, felt = o.agree.filter(Boolean).length, time = s => s < 60 ? `${s} s` : `${Math.floor(s / 60)} min ${s % 60} s`;
  const rows = S.rows.yours, last = rows.findLastIndex(r => r.w.event), ago = rows.length - 1 - last, kind = w.main ? 'erupting' : w.event ? 'quake' : 'calm';
  $('state').className = 'state ' + kind;
  fill('state', h('b', {}, { erupting: 'Eruption', quake: 'Small earthquake', calm: 'Calm' }[kind]),
    [['When', w.main ? `Started ${time(since)} ago, ends in ${time(w.left)}` : w.event ? 'Now, for up to a minute' : last < 0 ? 'Nothing in the last 10 minutes' : `The last ${rows[last].w.main ? 'eruption' : 'small earthquake'} ended ${time(ago)} ago`],
      ['Where', w.main ? 'At the crater' : w.event ? place(quake.from) : 'Nowhere'],
      ['How strong', `${w.ground.toFixed(1)}× normal shaking, on average`],
      ['Who feels it', `${felt} of ${NODES} seismic sensors report unusual shaking`]].map(([k, v]) => h('span', {}, h('small', {}, k), v)),
    w.main && h('i', { style: `width:${100 * since / ERUPTION}%` }));
  plot($('ground'), { stack: [[r => r.w.ground, '--crit', 'times normal']], top: 14, digits: 1 }, rows);
}

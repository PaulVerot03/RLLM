// Compares the engine with the Python version, and attacks the floor and the gate.
import { existsSync, readFileSync } from 'node:fs';
const read = f => readFileSync(new URL(f, import.meta.url), 'utf8');
const E = new Function(`const POLICY = ${read('policy.json')};const TRAINED = ${read('agents.json')};const SITES = ${read('sites.json')};${read('engine.js')};${read('rl.js')};return { TRAINED, TRAFFIC, TrainedQueue, priceAt, waitingCost, NETWORKS, POLICY, TODAY, BUFFER, NODES, BLOCK, defaults, random, Link, WORLDS, SYSTEMS, gate, rehearse, floorFor }`)();
const assert = (ok, what) => { if (!ok) throw Error(what) };
const net = { link: 100 };

let same = 0;
const recorded = process.argv[2];                                  // traffic recorded from the Python version, if you have it
for (const w of recorded && existsSync(recorded) ? JSON.parse(readFileSync(recorded)) : []) {
  const s = new E.SYSTEMS.volcano(E.random(1));
  for (let t = 0; t < w.shaking.length; t++, same++) {
    const o = s.step({ shaking: w.shaking[t], temperature: w.temperature[t], main: w.eruption[t] }, E.defaults('volcano'), net);
    assert(o.offered[0] === w.seismic[t] && o.offered[1] === w.reports[t], `seed ${w.seed}, second ${t} differs from Python`);
  }
}
if (same) console.log(`volcano: identical to Python in ${same} seconds`);

const RUNS = 200, mean = {}, add = (k, v) => { mean[k] = (mean[k] || 0) + v / RUNS };
for (let seed = 1; seed <= RUNS; seed++) {
  const situation = { strength: 4, perDay: 174, walking: 6, link: 100, machines: 20 }, at = 1000 + Math.floor(E.random(seed + 9999).next() * 3500);
  for (const [label, name, p] of [['today', 'volcano', E.TODAY.volcano], ['always, first', 'volcano', { ...E.defaults('volcano'), seismic_sending: 'always' }], ['rules', 'volcano', E.defaults('volcano')],
    ['today', 'factory', E.TODAY.factory], ['share 10', 'factory', { ...E.defaults('factory'), alert_priority: 'fixed_share' }], ['first', 'factory', E.defaults('factory')], ['first, pace 4', 'factory', { ...E.defaults('factory'), upload_pace: 4 }]]) {
    const w = new E.WORLDS[name](seed), s = new E.SYSTEMS[name](E.random(seed)), event = []; let due = 0, got = 0, energy = 0, a = 0, b = 0;
    for (let t = 0; t < (name === 'volcano' ? 6000 : 1800); t++) {
      if (t === (name === 'volcano' ? at : 600)) w.trigger(situation);
      const x = w.step(situation), o = s.step(x, p, net); event.push(x.event);
      assert(o.waiting[0] + o.waiting[1] <= p.Q, 'over Q');
      if (name === 'volcano') { due += x.event * E.NODES * E.BLOCK; energy += o.energy; for (const q of o.sent) got += event[q] * o.admitted[0] / o.sent.length }
      else { due += x.alerts; got += o.admitted[0]; a += o.admitted[1]; b += o.offered[1] }
    }
    add(`${name}, ${label}: lost %`, 100 - 100 * got / due); add(`${name}, ${label}: ${name === 'volcano' ? 'energy' : 'other delivered %'}`, name === 'volcano' ? energy : 100 * a / b);
  }
}
console.log(mean);

// The floor against every agent, random policies, random traffic, and limits that change on the way.
const r = E.random(5); let steps = 0, corrected = 0, highest = 0, full = 0;
for (let run = 0; run < 3000; run++) {
  const link = 40 + Math.floor(r.next() * 160), l = new E.Link(E.random(run)), agent = ['script', 'lazy', 'random'][run % 3];
  let Q = link + Math.floor(r.next() * (E.BUFFER - link)), sMin = 1 + Math.floor(r.next() * link), backlog = 0;
  for (let t = 0; t < 200; t++, steps++) {
    if (r.next() < .05) { const q = link + Math.floor(r.next() * (E.BUFFER - link)); if (backlog <= q) Q = q; sMin = 1 + Math.floor(r.next() * link) }
    const o = l.step(t, [Math.floor(r.next() * 2 * link), Math.floor(r.next() * 2 * link)], { mode: ['blind', 'share', 'first'][run % 7 % 3], share: Math.floor(link / 2), link, sMin, Q, agent });
    backlog = o.waiting[0] + o.waiting[1]; assert(backlog <= Q, `backlog ${backlog} over ${Q}`); assert(o.room === link, 'the limiter had to help the floor');
    corrected += o.level !== o.wanted; highest = Math.max(highest, backlog / Q); full += backlog === Q;
  }
}
console.log(`floor: ${steps} hostile seconds, never over Q (reached Q exactly ${full} times), corrected the agent ${corrected} times`);
const bad = new E.Link(E.random(1)); let peak = 0;
for (let t = 0; t < 100; t++) peak = Math.max(peak, bad.step(t, [100, 100], { mode: 'first', link: 100, sMin: 10, Q: 200, agent: 'lazy', floorOn: false }).waiting.reduce((x, y) => x + y));
assert(peak > 200, 'without the floor, a lazy agent should fail'); console.log(`without the floor: backlog reaches ${peak}`);

// The gate.
const now = E.defaults('volcano'), ask = (p, backlog = 0) => E.gate('volcano', typeof p === 'string' ? p : JSON.stringify({ changes: Object.entries(p).map(([setting, value]) => ({ setting, value })) }), now, { link: 100, backlog });
for (const p of ['', 'null', '[]', '{"a":1}', { Q: '200' }, { Q: 99 }, { Q: 601 }, { Q: 150.5 }, { s_min: 0 }, { s_min: 101 }, { event_votes: 25 }, '{"changes":[{"setting":"event_threshold","value":1e999}]}', '{"changes":{}}', '{"changes":[null]}', '{"changes":[{"setting":["Q"],"value":150}]}', '{"changes":[{"setting":"Q","value":150},{"setting":"Q","value":160}]}', '{"changes":[{"setting":"__proto__","value":1}]}', { Q: null }, { seismic_priority: 'toString' }, { seismic_sending: 3 }, { constructor: 1 }])
  assert(!ask(p).accepted && ask(p).policy === now, `the gate accepted ${JSON.stringify(p)}`);
assert(!ask({ Q: 120 }, 130).accepted, 'backlog too high'); assert(ask({ Q: 120 }, 100).policy.Q === 120, 'a good proposal must pass');
for (const [k, f] of Object.entries(E.POLICY.volcano)) for (const v of f.choices ? Object.keys(f.choices) : f.safety ? [f.default] : [f.min, f.max]) assert(ask({ [k]: v }).policy[k] === v, `the gate refused ${k} ${v}`);
console.log('gate: all good proposals accepted, all bad proposals refused');
for (const n of ['volcano', 'factory']) { const s = { strength: 4, perDay: 174, walking: 6, link: 100, machines: 20 }; console.time(n); console.log(n, E.rehearse(n, s, E.TODAY[n]), E.rehearse(n, s, E.defaults(n))); console.timeEnd(n) }

// The trained agents, against the costs that the Python version gives on the same traffic.
for (const [who, a] of Object.entries(E.TRAINED.agents)) Object.entries(E.TRAFFIC).forEach(([scenario, traffic], n) => {
  const q = new E.TrainedQueue(); let cost = 0;
  traffic.forEach((arrivals, t) => { const o = q.step(who, E.priceAt(t), arrivals); cost += o.waiting + o.paid; assert(o.after <= E.TRAINED.Q, 'over Q') });
  assert(Math.abs(cost / traffic.length - a.check[n]) < 1e-9, `agent ${who}, ${scenario}: ${cost / traffic.length} instead of ${a.check[n]}`);
});
console.log(`trained agents: same average cost as Python for 5 agents in 4 scenarios, ${E.NETWORKS[1].size} numbers each`);
{ const q = new E.TrainedQueue(r.next); let top = 0; for (let t = 0; t < 200000; t++) top = Math.max(top, q.step(['random', '5', '3'][t % 3], [.5, 1, 2][t % 5 % 3], Math.floor(r.next() * 85)).after); assert(top <= E.TRAINED.Q, 'over Q'); console.log('trained queue under hostile traffic: highest', top) }
for (const n of ['volcano', 'factory']) {                           // the trained agent as the live fast loop
  const situation = { strength: 4, perDay: 174, walking: 6, link: 100, machines: 20 }, out = {};
  for (const agent of ['script', 'ppo', 'random']) { const w = new E.WORLDS[n](3), s = new E.SYSTEMS[n](E.random(4)); let drain = 0, wait = 0, top = 0, fix = 0;
    for (let t = 0; t < 4000; t++) { if (t === 1500) w.trigger(situation); const o = s.step(w.step(situation), E.defaults(n), { link: 100, agent }); drain += o.drain; const b = o.waiting[0] + o.waiting[1]; wait += b; top = Math.max(top, b); fix += o.level !== o.wanted }
    assert(top <= 200, 'over Q'); out[agent] = { reserved: drain / 4000, waiting: wait / 4000, highest: top, corrected: fix } }
  console.log(n, 'fast loops', out);
}

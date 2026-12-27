// The simulation, the safety floor and the gate. No page code here, so check.mjs can test it.
// The world and the rules are those of volcano.py and factory.py, one second at a time.

const NODES = SITES.seismic.length, SENSORS = SITES.temperature.length, BLOCK = 3, MEMORY = 1200, PATIENCE = 5, BEFORE = 5, AFTER = 5;
const ERUPTION = 1000, STRENGTH = 10, COPIES = 10, UPSET = 600, ALERTS = 350, MACHINES = 20, RECORDING = 1000;
const LEVELS = 10, BUFFER = 600;                 // BUFFER: packets that the gateway can hold

const defaults = name => Object.fromEntries(Object.entries(POLICY[name]).map(([k, f]) => [k, f.default]));
const TODAY = {
  volcano: { ...defaults('volcano'), seismic_priority: 'none', seismic_sending: 'always', temperature_sending: 'every_second' },
  factory: { ...defaults('factory'), alert_priority: 'none' },
};

function random(seed) {                          // mulberry32, so that a run can be repeated
  const next = () => { seed = seed + 0x6D2B79F5 | 0; let x = Math.imul(seed ^ seed >>> 15, 1 | seed);
    x = x + Math.imul(x ^ x >>> 7, 61 | x) ^ x; return ((x ^ x >>> 14) >>> 0) / 4294967296 };
  const exp = () => -Math.log(1 - next());
  const normal = () => Math.sqrt(2 * exp()) * Math.cos(2 * Math.PI * next());
  return { next, exp, normal, lognormal: median => median * Math.exp(0.6 * normal()),
    chi10: () => 2 * (exp() + exp() + exp() + exp() + exp()) };
}

// ---------- The fast loop and the safety floor

// Ten drain levels from s_min to the link speed, evenly spaced on a log scale.
function drainLevels(sMin, link) {
  const low = Math.min(sMin, link);
  return Array.from({ length: LEVELS }, (_, k) => k === 0 ? low : k === LEVELS - 1 ? link : Math.round(low * (link / low) ** (k / (LEVELS - 1))));
}
const AGENTS = {
  script: levels => backlog => { const i = levels.findIndex(l => l >= backlog); return i < 0 ? LEVELS - 1 : i },
  lazy: () => () => 0,
  random: (levels, rng) => () => Math.floor(rng.next() * LEVELS),
};
// The least that must leave now, so that the worst burst still fits under Q.
const floorFor = (backlog, link, Q) => Math.max(0, backlog + link - Q);

// One link shared by two classes: a limiter, a queue per class, and a drain chosen every second.
// The limiter never admits more than the link speed in one second. That is a_max in the proof.
class Link {
  constructor(rng) { this.rng = rng; this.queues = [[], []]; this.arrivals = this.last = 0 }      // each queue: [second, packets], oldest first
  size(i) { return this.queues[i].reduce((a, x) => a + x[1], 0) }
  step(t, offered, { mode, share, link, sMin, Q, agent = 'script', floorOn = true }) {
    const before = [this.size(0), this.size(1)], backlog = before[0] + before[1];
    // 1. The fast loop wants a level. The floor raises it if it is too low.
    const levels = drainLevels(sMin, link), wanted = AGENTS[agent](levels, this.rng, { link, Q, arrivals: this.arrivals, last: this.last })(backlog), floor = floorFor(backlog, link, Q);
    let level = wanted;
    if (floorOn) while (level < LEVELS - 1 && levels[level] < floor) level++;
    // 2. Packets leave: critical ones first, or in proportion when there is no priority.
    const drain = levels[level], out = Math.min(drain, backlog);
    const first = mode === 'blind' ? Math.min(before[0], Math.round(out * before[0] / (backlog || 1))) : Math.min(before[0], out);
    const waits = [this.leave(0, first, t), this.leave(1, Math.min(before[1], out - first), t)];
    const left = this.size(0) + this.size(1);
    // 3. Packets arrive through the limiter. Only a link that just became slower leaves less room than its speed.
    const room = floorOn ? Math.max(0, Math.min(link, Q - left)) : link;
    const admitted = this.limit(offered, room, mode, share);
    admitted.forEach((n, i) => { if (n) this.queues[i].push([t, n]) });
    this.arrivals = admitted[0] + admitted[1]; this.last = drain;
    return { offered, admitted, room, link, Q, levels, wanted, level, floor, drain, before, waits, waiting: [this.size(0), this.size(1)] };
  }
  leave(i, count, t) {                                              // returns the longest wait among the packets that left
    let wait = 0; const q = this.queues[i];
    while (count > 0) {
      const n = Math.min(count, q[0][1]); wait = Math.max(wait, t - q[0][0]); count -= n; q[0][1] -= n;
      if (!q[0][1]) q.shift();
    }
    return wait;
  }
  limit([critical, other], room, mode, share) {
    if (mode === 'blind') {
      const all = critical + other;
      if (all <= room) return [critical, other];
      let taken = 0;
      for (let i = 0; i < room; i++) if (this.rng.next() < (critical - taken) / (all - i)) taken++;
      return [taken, room - taken];
    }
    const kept = mode === 'share' ? Math.min(share, room) : null;
    const c = Math.min(critical, kept ?? room);
    return [c, Math.min(other, room - (kept ?? c))];
  }
}

// ---------- The volcano

// How strongly each seismic sensor feels a source, by distance. Positions are a side view of the mountain, in sites.json.
const nearness = ([x, y]) => SITES.seismic.map(([a, b]) => 1.8 / (1 + Math.hypot(a - x, b - y) / 250));
const surface = x => 385 - 285 * Math.exp(-Math.max(0, Math.abs(x - 500) - 42) / 170);      // the mountain's outline
const CRATER = nearness(SITES.vent), QUAKE = 60;                                            // a small earthquake fades within 60 s

class VolcanoWorld {
  constructor(seed) {
    this.rng = random(seed); this.t = -1; this.events = []; this.steps = []; this.eruptionEnd = -1;
    this.temperature = Array(SENSORS).fill(0);
  }
  get busy() { return this.t < this.eruptionEnd - 1 }
  trigger() { if (!this.busy) this.eruptionEnd = this.t + 1 + ERUPTION }
  smallEvent(size, at) {                                            // somewhere inside the mountain
    const x = 100 + 800 * this.rng.next(), deep = surface(x) + 20, from = at ?? [x, deep + (390 - deep) * this.rng.next()];
    this.events.push({ start: this.t + 1, size, from, near: nearness(from) });
  }
  step({ strength, perDay, walking }) {
    const r = this.rng, t = ++this.t;
    if (r.next() < perDay / 86400) { this.t--; this.smallEvent(r.lognormal(strength)); this.t++ }
    this.events = this.events.filter(e => t < e.start + QUAKE);
    const eruption = t < this.eruptionEnd;
    for (const e of this.events) e.now = e.size * Math.min((t - e.start) / 5, 1) * Math.exp(-Math.max(t - e.start - 5, 0) / 25);
    for (let n = 0; n < NODES; n++) if (r.next() < walking / 3600) this.steps.push([t, n, r.lognormal(4)]);
    this.steps = this.steps.filter(s => t < s[0] + 10);
    const felt = CRATER.map((near, n) => 1 + (eruption ? STRENGTH * near : 0) + this.events.reduce((a, e) => a + e.now * e.near[n], 0));
    const shaking = felt.map((level, n) => {
      for (const s of this.steps) if (s[1] === n) level += s[2];
      return level * r.chi10() / 10;
    });
    this.temperature = this.temperature.map(x => x + r.normal() * (eruption ? 0.1 : 0.02));
    return { shaking, ground: felt.reduce((a, x) => a + x) / NODES, temperature: this.temperature, main: eruption, quakes: this.events.map(e => ({ from: e.from, now: e.now })), left: this.eruptionEnd - t, event: eruption || this.events.length > 0, walking: this.steps.map(s => s[1]) };
  }
}

class VolcanoSystem {
  constructor(rng) {
    this.link = new Link(rng); this.t = -1;
    this.short = Array(NODES).fill(1); this.long = Array(NODES).fill(1); this.last = Array(NODES).fill(-99);
    this.until = -1; this.asked = new Set(); this.waiting = [];
    this.held = null; this.age = Array(SENSORS).fill(0); this.wrongFor = Array(SENSORS).fill(0);
  }
  detect(shaking, p) {                                              // short average against long average, on each sensor
    const t = this.t;
    shaking.forEach((x, n) => {
      this.short[n] = 0.7 * this.short[n] + 0.3 * x;
      if (this.short[n] > p.event_threshold * this.long[n]) this.last[n] = t;
      else this.long[n] = 0.99 * this.long[n] + 0.01 * x;
    });
    return this.last.map(l => t - l < 10);
  }
  temperatures(now, p) {
    if (!this.held) this.held = [...now];
    let wrong = 0;
    const reports = now.map((x, i) => {
      this.age[i]++;
      const bad = Math.abs(x - this.held[i]) > p.temperature_tolerance || this.age[i] >= p.temperature_max_age;
      this.wrongFor[i] = bad ? this.wrongFor[i] + 1 : 0;
      const send = p.temperature_sending === 'every_second' || this.wrongFor[i] > PATIENCE;
      if (send) { this.held[i] = x; this.age[i] = 0; this.wrongFor[i] = 0 }
      wrong += Math.abs(x - this.held[i]) > 0.5;                    // always judged against half a degree
      return send;
    });
    return { reports, wrong };
  }
  step(world, p, net) {
    const t = ++this.t, share = Math.floor(p.seismic_share * net.link / 100), sent = [], onlyEvents = p.seismic_sending === 'events_only';
    const want = second => { if (!this.asked.has(second)) { this.asked.add(second); for (let n = 0; n < NODES; n++) this.waiting.push(second) } };
    const agree = this.detect(world.shaking, p), detected = agree.filter(Boolean).length >= p.event_votes;
    if (detected) {
      if (onlyEvents) for (let s = Math.max(0, t - BEFORE); s < t; s++) want(s);     // fetch the start from the sensors' memory
      this.until = t + AFTER;
    }
    if (!onlyEvents) { for (let n = 0; n < NODES; n++) sent.push(t); this.asked.add(t) }
    else if (t <= this.until) want(t);
    this.asked.delete(t - 60);
    for (let room = Math.floor(share / BLOCK) - sent.length; room > 0 && this.waiting.length; room--) {
      const second = this.waiting.shift();
      if (t - second <= MEMORY) sent.push(second);
    }
    const { reports, wrong } = this.temperatures(world.temperature, p), count = reports.filter(Boolean).length;
    const other = count * (world.main && p.temperature_sending === 'every_second' ? COPIES : 1), offered = [sent.length * BLOCK, other];
    const o = this.link.step(t, offered, { ...net, mode: p.seismic_priority === 'none' ? 'blind' : 'share', share, sMin: p.s_min, Q: p.Q });
    return { ...o, sent, reports, wrong, agree, detected: t <= this.until, held: this.held[0], backlogInMemory: this.waiting.length, energy: offered[0] + other + sent.length + count };
  }
}

// ---------- The factory

class FactoryWorld {
  constructor(seed) { this.rng = random(seed); this.t = -1; this.alerts = new Map(); this.starts = []; this.end = -1 }
  get busy() { return this.t < this.end - 1 }
  trigger({ machines }) {
    if (this.busy) return;
    const from = this.t + 1; this.end = from + UPSET;
    for (let i = 0; i < ALERTS; i++) { const at = from + Math.floor(Math.min(120 * this.rng.exp(), UPSET - 1)); this.alerts.set(at, (this.alerts.get(at) || 0) + 1) }
    this.starts = Array.from({ length: machines }, () => from + Math.floor(60 * this.rng.next()));
  }
  step() {
    const t = ++this.t, alerts = this.alerts.get(t) || 0;
    this.alerts.delete(t);
    let readings = 0; for (let i = 0; i < 100; i++) readings += this.rng.next() < 1 / 60;
    return { alerts, readings, begin: this.starts.map(s => s === t), event: t < this.end, main: t < this.end };
  }
}

class FactorySystem {
  constructor(rng) { this.link = new Link(rng); this.t = -1; this.left = Array(MACHINES).fill(0) }
  step(world, p, net) {
    const t = ++this.t;
    world.begin.forEach((yes, i) => { if (yes) this.left[i] += RECORDING });
    const uploading = this.left.map(l => l > 0);
    let recordings = 0;
    this.left = this.left.map(l => { const n = Math.min(l, p.upload_pace); recordings += n; return l - n });
    const mode = { first: 'first', fixed_share: 'share', none: 'blind' }[p.alert_priority];
    const o = this.link.step(t, [world.alerts, world.readings + recordings], { ...net, mode, share: Math.min(p.alert_share, net.link), sMin: p.s_min, Q: p.Q });
    return { ...o, uploading };
  }
}

const WORLDS = { volcano: VolcanoWorld, factory: FactoryWorld }, SYSTEMS = { volcano: VolcanoSystem, factory: FactorySystem };

// ---------- The gate: fixed checks, no AI

// Returns every check with its verdict, and the policy in force afterwards.
function gate(name, text, current, { link, backlog }) {
  const fields = POLICY[name], checks = [], problems = [];
  const refuse = () => ({ accepted: false, policy: current, checks });
  let proposal = null;
  try { proposal = JSON.parse(text) } catch { /* reported below */ }
  const list = proposal && Array.isArray(proposal.changes) ? proposal.changes : null, changes = {};
  if (!list) problems.push('The answer is not a list of changes.');
  for (const c of list ?? []) {
    const k = c?.setting, v = c?.value, f = typeof k === 'string' && Object.hasOwn(fields, k) && fields[k];
    if (Object.hasOwn(changes, k)) problems.push(`"${k}" is changed twice.`);
    else if (!f) problems.push(`"${k}" is not a setting.`);
    else if (f.choices ? typeof v !== 'string' || !Object.hasOwn(f.choices, v) : typeof v !== 'number' || !Number.isFinite(v)) problems.push(`${f.label}: "${v}" is not a valid value.`);
    else if ((f.step >= 1) && !Number.isInteger(v)) problems.push(`${f.label}: ${v} is not a whole number.`);
    else if ('min' in f && (v < f.min || v > f.max)) problems.push(`${f.label}: ${v} is outside ${f.min} to ${f.max}.`);
    else changes[k] = v;
  }
  checks.push({ name: 'Are these valid settings?', ok: !problems.length, why: problems.join(' ') || 'Every value is a known setting within its range.' });
  if (problems.length) return refuse();
  const next = { ...current, ...changes };
  const rule = next.s_min < 1 ? `The slowest drain is ${next.s_min}. It must be at least 1.`
    : next.s_min > link ? `The slowest drain is ${next.s_min}, but the link carries only ${link} packets per second.`
    : next.Q < link ? `The backlog limit is ${next.Q}, but ${link} packets can arrive in one second. One burst could overflow an empty queue.`
    : next.Q > BUFFER ? `The backlog limit is ${next.Q}, but the gateway can hold only ${BUFFER} packets.` : null;
  checks.push({ name: 'Does it obey the safety rule?', ok: !rule, why: rule || `The worst burst (${link}) fits under the limit (${next.Q}), and the drain can keep up.` });
  if (rule) return refuse();
  const fits = backlog <= next.Q;
  checks.push({ name: 'Does the current backlog fit?', ok: fits, why: fits ? `${backlog} packets are waiting, and the limit is ${next.Q}.` : `${backlog} packets are waiting, above the new limit of ${next.Q}.` });
  return fits ? { accepted: true, policy: next, checks } : refuse();
}

// ---------- The rehearsal: the same made-up traffic for any policy

const SMALL = { 200: 1, 500: 0.5, 800: 1.5 };     // three small events: when, and how strong compared with the setting
function rehearse(name, situation, policy) {
  const world = new WORLDS[name](7), system = new SYSTEMS[name](random(8)), volcano = name === 'volcano';
  const steps = volcano ? 2400 : 1500, start = volcano ? 1200 : 300, rows = [];
  for (let t = 0; t < steps; t++) {
    if (t === start) world.trigger(situation);
    if (volcano && SMALL[t]) world.smallEvent(SMALL[t] * situation.strength, [380, 330]);
    const w = world.step(situation), o = system.step(w, policy, { link: situation.link });
    rows.push({ w, o, got: volcano ? 0 : o.admitted[0] });
    if (volcano) for (const s of o.sent) rows[s].got += o.admitted[0] / o.sent.length;
  }
  return measure(name, rows);
}

// The figures shown everywhere: live, and in a rehearsal.
function measure(name, rows) {
  const sum = f => rows.reduce((a, r) => a + f(r), 0), part = (a, b) => b ? a / b : null;
  const m = { dropped: sum(r => r.o.offered[0] + r.o.offered[1] - r.o.admitted[0] - r.o.admitted[1]), reserved: sum(r => r.o.drain) / rows.length,
    highest: Math.max(...rows.map(r => r.o.waiting[0] + r.o.waiting[1])), over: sum(r => r.o.waiting[0] + r.o.waiting[1] > r.o.Q),
    corrections: sum(r => r.o.level !== r.o.wanted), wait: Math.max(...rows.map(r => r.o.waits[0])) };
  if (name === 'factory') return { ...m, critical: part(sum(r => r.got), sum(r => r.w.alerts)), other: part(sum(r => r.o.admitted[1]), sum(r => r.o.offered[1])) };
  const events = rows.filter(r => r.w.event), small = events.filter(r => !r.w.main), got = list => part(list.reduce((a, r) => a + r.got, 0), list.length * NODES * BLOCK);
  return { ...m, critical: got(events), small: got(small), energy: sum(r => r.o.energy), wrong: sum(r => r.o.wrong) / rows.length / SENSORS };
}

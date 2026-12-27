const $ = id => document.getElementById(id), SIDES = ['today', 'yours'], WINDOW = 600;
// Builds an element. Text always goes in as text, never as HTML, because some of it comes from the LLM.
function h(tag, props = {}, ...children) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) k in e && k !== 'list' ? e[k] = v : e.setAttribute(k, v);
  e.append(...children.flat().filter(c => c !== null && c !== undefined && c !== false)); return e;
}
const fill = (id, ...children) => (typeof id === 'string' ? $(id) : id).replaceChildren(...children.flat().filter(Boolean));
const num = x => Math.round(x).toLocaleString('en'), pct = x => x === null ? 'none yet' : Math.floor(x * 1000 + 1e-6) / 10 + '%';
const clock = s => `${Math.floor(s / 3600)}:${String(Math.floor(s / 60) % 60).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`;
const probe = h('i', { hidden: true }); document.body.append(probe);
const paint = n => { probe.style.color = `var(${n})`; return getComputedStyle(probe).color };

let name, S, playing = !matchMedia('(prefers-reduced-motion: reduce)').matches, last = 0, owed = 0, asking = false, llm = null, chosen = 'filter';
const volcano = () => name === 'volcano', row = k => S.rows[k].at(-1), policyText = (k, v) => { const f = POLICY[name][k]; return f.choices ? f.choices[v] : `${v} ${f.unit}`.replace('x normal', '× normal') };

// ---------- What differs between the two cases

const CASES = {
volcano: {
  text: 'You run 48 battery-powered sensors on a volcano: 24 measure shaking and 24 measure temperature. They share one slow radio link. When the volcano erupts, they all want to talk at once.',
  start: 'Start an eruption', busy: 'Eruption under way', critical: 'Seismic data', other: 'Temperature data',
  situation: { strength: { label: 'Strength of small earthquakes', min: 1, max: 10, step: .5, value: 4, unit: '× normal shaking', why: 'Weak ones are hard to tell from noise.' },
    perDay: { label: 'Small earthquakes', min: 0, max: 600, step: 6, value: 174, unit: 'per day', why: 'The Reventador sensors saw 174 comparable ones in a day.' },
    walking: { label: 'Footsteps near each sensor', min: 0, max: 120, step: 2, value: 6, unit: 'per hour', why: 'People and animals shake one sensor at a time, and can look like an earthquake.' } },
},
factory: {
  text: 'You run a factory network: 100 devices send readings and alerts, and 20 machines upload large vibration recordings. When something goes wrong, 350 alerts arrive in 10 minutes, just when the machines upload.',
  start: 'Start an upset', busy: 'Upset under way', critical: 'Alerts', other: 'Recordings and readings',
  situation: { machines: { label: 'Machines that upload a recording', min: 0, max: 20, step: 1, value: 20, unit: 'of 20', why: 'Each recording is 1,000 packets.' } },
} };
const LINK = { label: 'Top speed of the shared link', min: 40, max: 200, step: 10, value: 100, unit: 'packets per second', why: 'Moving this means installing another radio, not changing a setting. All sensors share the link. The limiter never lets in more than this per second.' };

const AGENT = { script: 'A script: the slowest level that empties the queue', ppo: 'The trained RL agent (PPO)', lazy: 'A lazy one: always the slowest level', random: 'A random one: any level' };
const packets = n => `${num(n)} packet${Math.round(n) === 1 ? '' : 's'}`;

// Each part of the chain: its live line, what it is for, what it does now, what you can change, and its chart.
const PARTS = {
llm: { group: 'brain', title: 'LLM (slow loop)', line: () => asking ? 'Thinking about your goal…' : llm ? 'Waiting for a goal' : 'Offline',
  what: 'Reads your goal and proposes new settings. It never touches the network itself, and it is not trusted: it can misunderstand you or propose something unsafe.',
  now: () => S.proposals ? `It has made ${S.proposals} proposal${S.proposals > 1 ? 's' : ''} since the last restart.` : 'It has nothing to do until you give it a goal. If it is offline, the last accepted settings simply stay in force.',
  side: 'proposals' },
gate: { group: 'brain', trusted: true, title: 'Gate', line: () => `${S.accepted} accepted, ${S.refused} refused`,
  what: 'Checks every change before it reaches the network, whether it comes from the LLM or from you. If one check fails, nothing changes and the current settings stay in force.',
  now: () => `Right now it would refuse a backlog limit below ${S.situation.link} or above ${BUFFER} packets, and any limit below the ${num(total(row('yours').o))} packets already waiting.`, side: 'proposals' },
settings: { group: 'brain', title: 'Settings in force', line: () => { const n = changed().length; return n ? `${n} changed from our rules` : 'Our rules' },
  what: 'The current settings of the network. Everything below follows them. "Our rules" are the simple rules that did best in our tests.', now: () => changed().length ? `Different from our rules: ${changed().map(k => `${POLICY[name][k].label.toLowerCase()} (${policyText(k, S.policy[k])})`).join(', ')}.` : 'All settings are at our rules.', side: 'settings' },
sensors: { title: () => volcano() ? 'Sensors' : 'Devices', line: () => { const w = row('yours').w; return volcano() ? w.main ? 'Eruption: strong shaking' : w.event ? 'Small earthquake' : 'Quiet' : w.main ? `Upset: ${w.alerts} new alert${w.alerts === 1 ? '' : 's'}` : 'Normal readings' },
  what: () => volcano() ? '24 sensors measure shaking and 24 measure temperature. Each seismic sensor compares the shaking now with its own long-term average, so it can tell an earthquake from its normal noise.' : 'A hundred devices send one reading per minute. During an upset they also send alerts, and the machines record their vibrations.',
  now: () => { const { w, o } = row('yours'), n = volcano() && o.agree.filter(Boolean).length; return volcano() ? `${n} of ${NODES} sensors report${n === 1 ? 's' : ''} unusual shaking.${w.walking.length ? ' Someone is walking near a sensor.' : ''}` : `${w.alerts} alert${w.alerts === 1 ? '' : 's'} and ${w.readings} reading${w.readings === 1 ? '' : 's'} this second.` },
  situation: true, chart: () => volcano() ? { draw: seismogram, tall: true, title: 'Shaking at each sensor, last 10 minutes', key: [['c', 'Sensor reports unusual shaking'], ['t', 'Normal']] }
    : { title: 'Alerts per second, last 10 minutes', stack: [[r => r.w.alerts, '--crit', 'alerts']], top: 8 } },
filter: { title: 'Filter', line: () => { const o = row('yours').o; return volcano() ? o.sent.length ? `Seismic data on, ${o.offered[1]} temperature${o.offered[1] === 1 ? '' : 's'}` : `Seismic data off, ${o.offered[1]} temperature${o.offered[1] === 1 ? '' : 's'}` : `${o.uploading.filter(Boolean).length} machines uploading` },
  what: () => volcano() ? 'Decides what is worth sending. A temperature that hasn\'t changed is not news, so it isn\'t sent. Seismic data is only sent when enough sensors agree that something is happening. This is where battery is saved.' : 'Sets how fast each machine may upload. A slower upload takes longer, but fits on the link, so less is lost.',
  now: () => { const o = row('yours').o, recent = S.rows.yours.reduce((a, r) => a + r.o.offered[1], 0); return volcano() ? `${o.detected ? 'An event is detected, so seismic data is sent.' : S.policy.seismic_sending === 'always' ? 'Seismic data is always sent.' : 'No event is detected, so the seismic sensors stay silent.'} In the last ${Math.ceil(S.rows.yours.length / 60)} minutes, the temperature sensors sent ${num(recent)} packets. Today's network sent ${num(S.rows.today.reduce((a, r) => a + r.o.offered[1], 0))}.`
    : `${o.uploading.filter(Boolean).length} machines are uploading, at up to ${S.policy.upload_pace} packets per second each. The link carries ${S.situation.link}.` },
  fields: () => volcano() ? ['temperature_sending', 'temperature_tolerance', 'temperature_max_age', 'seismic_sending', 'event_threshold', 'event_votes'] : ['upload_pace'],
  chart: () => volcano() ? { title: 'One temperature sensor: the real value and what the gateway believes', lines: [[r => r.w.temperature[0], '--soft', 'real value'], [r => r.o.held, '--other', 'last value sent']], fit: true, digits: 2 }
    : { title: 'Packets that machines and devices want to send, per second', stack: [[r => r.o.offered[1], '--other', 'recordings and readings']], limit: r => r.o.link, limitName: 'link speed' } },
limiter: { trusted: true, title: 'Limiter', line: () => { const o = row('yours').o; return `${num(o.admitted[0] + o.admitted[1])} let in, ${num(dropped(o))} dropped` },
  what: 'Never lets in more packets per second than the link can carry. When there are too many, the settings decide who gets a place. The rest is dropped. This limit is what makes the proof possible.',
  now: () => { const o = row('yours').o, d = dropped(o); return d ? `${num(o.offered[0] + o.offered[1])} packets want to get in, but only ${o.link} fit. ${num(o.offered[0] - o.admitted[0])} ${CASES[name].critical.toLowerCase()} packets and ${num(o.offered[1] - o.admitted[1])} others are dropped.` : `${packets(o.offered[0] + o.offered[1])} want${o.offered[0] + o.offered[1] === 1 ? 's' : ''} to get in, and there is room for ${o.link}. Nothing is dropped.` },
  fields: () => volcano() ? ['seismic_priority', 'seismic_share'] : ['alert_priority', 'alert_share'],
  chart: () => ({ ...LOAD(), title: 'Packets let in and dropped, per second' }) },
queues: { title: 'Queues', line: () => { const o = row('yours').o; return `${num(total(o))} waiting, limit ${o.Q}` },
  what: 'Packets wait here until they leave. Important ones and others wait separately, and the important ones leave first when they have priority. The gateway has a fixed amount of memory. The limit Q says how much of it this queue may use. Without a limit, the memory could run full, and data would be lost without anyone deciding what to lose.',
  now: () => { const o = row('yours').o; return total(o) > o.Q ? `${num(total(o))} packets are waiting. That is above the limit of ${o.Q}: the queue is out of control.` : `${num(o.waiting[0])} ${CASES[name].critical.toLowerCase()} packets and ${num(o.waiting[1])} others are waiting. The limit is ${o.Q}.` },
  fields: () => ['Q'], chart: () => ({ title: 'Packets waiting', stack: [[r => r.o.waiting[0], '--crit', CASES[name].critical.toLowerCase()], [r => r.o.waiting[1], '--other', 'others']], limit: r => r.o.Q, limitName: 'limit Q' }) },
drain: { trusted: true, title: 'Drain and safety floor', line: () => { const o = row('yours').o; return `${o.drain} per second${o.level !== o.wanted ? ', raised by the floor' : S.floorOn ? '' : ', floor removed'}` },
  what: 'Decides how fast packets leave. A fast loop picks one of ten speeds every second. The safety floor then checks that choice: if it is too slow to make room for the next burst, it picks a faster one. The fast loop can be wrong, the floor can\'t.',
  now: () => { const o = row('yours').o; return `The fast loop asked for ${o.levels[o.wanted]} packets per second. ${!S.floorOn ? `The floor is removed. It would have asked for at least ${o.floor}.` : o.level !== o.wanted ? `At least ${o.floor} must leave, so the floor raised it to ${o.drain}.` : `At least ${o.floor} must leave, so that is fine.`}` },
  fields: () => ['s_min'], agent: true, ladder: true, chart: () => ({ title: 'Speed chosen, and the least that is safe', stack: [[r => r.o.drain, '--third', 'chosen speed']], lines: [[r => Math.min(r.o.floor, r.o.link), '--ink', 'safety floor']] }) },
hardware: { group: 'hard', title: 'Hardware limits: fixed, whatever anyone decides', line: () => `The link carries at most ${S.situation.link} packets per second. The gateway's memory holds at most ${BUFFER} packets. No setting, LLM or RL agent can change this.`,
  what: 'These two limits are physical. A radio link has a top speed, and a device has a certain amount of memory. The settings only choose what to do within them: how fast to drain, up to the top speed, and how much of the memory the queue may use, which is the backlog limit Q.',
  now: () => { const o = row('yours').o; return `The drain is set to ${o.drain} of at most ${o.link} packets per second. The queue uses ${num(total(o))} of the ${BUFFER} places in memory, and Q allows it to use ${o.Q}.${total(o) > BUFFER ? ' That is more than the memory holds: real hardware would be losing packets now.' : ''}` },
  link: true, side: 'hardware' },
gateway: { title: 'Gateway', line: () => `${pct(live('yours').critical)} of ${volcano() ? 'event data' : 'alerts'}`,
  what: () => volcano() ? 'Receives the data and passes it to the scientists. What counts is how much of the shaking during real earthquakes arrived.' : 'Receives the data and passes it to the operators. What counts is that every alert arrived.',
  now: () => { const a = live('yours'), b = live('today'); return a.critical === null ? `There was no ${volcano() ? 'event' : 'alert'} in the last 10 minutes.` : `In the last 10 minutes, ${pct(a.critical)} of the ${volcano() ? 'shaking data from events' : 'alerts'} arrived. With today's network it would be ${pct(b.critical)}.` },
  chart: () => volcano() ? { title: 'Shaking data received, per second of a real event', stack: [[r => r.w.event ? r.got : 0, '--crit', 'received'], [r => r.w.event ? NODES * BLOCK - r.got : 0, 'hatch', 'missing']] }
    : { title: 'Alerts received, per second', stack: [[r => r.got, '--crit', 'received'], [r => r.w.alerts - r.got, 'hatch', 'lost']], top: 8 } },
};
const LOAD = () => ({ stack: [[r => r.o.admitted[0], '--crit', CASES[name].critical.toLowerCase()], [r => r.o.admitted[1], '--other', 'others'], [r => dropped(r.o), 'hatch', 'dropped']], limit: r => r.o.link, limitName: 'link speed',
  top: Math.max(130, ...S.rows.today.map(r => r.o.offered[0] + r.o.offered[1])) * 1.05 });
const dropped = o => o.offered[0] + o.offered[1] - o.admitted[0] - o.admitted[1], total = o => o.waiting[0] + o.waiting[1];
const changed = () => Object.keys(S.policy).filter(k => S.policy[k] !== POLICY[name][k].default);
const get = v => typeof v === 'function' ? v() : v;

const EXPERIMENTS = [
  { title: 'Let the RL agent drive', text: 'The trained agent chooses the speed instead of the script. Then give a goal, and both AIs work on the same network. The floor watches the agent, and the gate watches the LLM.', run: () => { S.agent = 'ppo'; S.floorOn = true }, show: 'drain' },
  { title: 'Use a lazy fast loop', text: 'It always asks for the slowest speed. The safety floor corrects it just in time, so the queue fills up but stays within its limit.', run: () => { S.agent = 'lazy'; S.floorOn = true }, show: 'queues' },
  { title: 'Use a random fast loop', text: 'It picks any of the ten speeds. This is how a learning agent starts. The queue is still safe, and some choices get corrected.', run: () => { S.agent = 'random'; S.floorOn = true }, show: 'drain' },
  { title: 'Remove the safety floor', text: 'The same lazy fast loop, but nobody corrects it. Now the queue grows past its limit. This is what the floor protects against.', run: () => { S.agent = 'lazy'; S.floorOn = false }, show: 'queues' },
  { title: 'Remove all priorities', text: 'The link drops the excess blindly, as in today\'s network. The queue is safe, but important data is lost. Safe doesn\'t mean good.', run: () => { S.agent = 'script'; S.floorOn = true; change({ [volcano() ? 'seismic_priority' : 'alert_priority']: 'none', ...(volcano() ? { temperature_sending: 'every_second' } : {}) }, 'The experiment') }, show: 'limiter' },
];

// ---------- The live network

const live = k => S.figures[k];
function note(text, bad) { S.feed.unshift({ t: S.t, text, bad }); S.feed.length = Math.min(S.feed.length, 60); S.newNote = true }

function begin(keep) {                                             // open with an event under way
  const seed = Math.floor(Math.random() * 1e9), C = CASES[name], old = keep ? S : null;
  S = { t: -1, seed, world: new WORLDS[name](seed), system: { today: new SYSTEMS[name](random(seed + 1)), yours: new SYSTEMS[name](random(seed + 1)) },
    rows: { today: [], yours: [] }, figures: {}, feed: [], policy: old?.policy ?? defaults(name), agent: old?.agent ?? 'script', floorOn: old?.floorOn ?? true, before: null,
    situation: old?.situation ?? { link: LINK.value, ...Object.fromEntries(Object.entries(C.situation).map(([k, s]) => [k, s.value])) }, proposals: 0, accepted: 0, refused: 0, offers: [], seen: {} };
  owed = 0;
  for (let i = 0; i < 420; i++) step();
  trigger();
  for (let i = 0; i < 30; i++) step();
  refigure(); buildDetail(); draw();
}
function trigger() { if (!S.world.busy) { S.world.trigger(S.situation); note(volcano() ? 'The eruption starts, at the crater.' : 'The upset starts: alerts come in, and the machines begin to upload.') } }

function step() {
  S.t++;
  const w = S.world.step(S.situation);
  for (const k of SIDES) {
    const mine = k === 'yours', o = S.system[k].step(w, mine ? S.policy : TODAY[name], mine ? { link: S.situation.link, agent: S.agent, floorOn: S.floorOn } : { link: S.situation.link });
    const rows = S.rows[k]; rows.push({ w, o, got: volcano() ? 0 : o.admitted[0] });
    if (rows.length > WINDOW) rows.shift();
    const first = S.t - rows.length + 1;
    if (volcano()) for (const s of o.sent) if (s >= first) rows[s - first].got += o.admitted[0] / o.sent.length;
  }
  watch(w, row('yours').o);
}
function watch(w, o) {                                             // write down what changed since the last second
  const was = S.seen, over = total(o) > o.Q, tell = (key, now, on, off, bad) => { if (now !== (was[key] ?? false)) { const text = now ? on : off; if (text) note(text, now && bad) } was[key] = now };
  const n = volcano() ? o.agree.filter(Boolean).length : 0;
  if (volcano()) {
    tell('event', w.event && !w.main, w.main ? null : 'A small earthquake begins.', null);
    tell('found', o.detected && S.policy.seismic_sending === 'events_only', w.event ? `${n} of ${NODES} sensors agree: event detected. Seismic sensors start to send.` : `False alarm: ${n} of ${NODES} sensors agree, but there is no event. Seismic sensors start to send.`, 'No more unusual shaking. Seismic sensors stop sending.');
  }
  tell('main', w.main, null, volcano() ? 'The eruption is over.' : 'The upset is over.');
  tell('drops', dropped(o) > 0, 'The link is full. The limiter starts to drop packets.', null);
  tell('floor', o.level !== o.wanted, `The fast loop is too slow. The safety floor raises it from ${o.levels[o.wanted]} to ${o.drain} packets per second.`, null);
  tell('over', over, `The backlog passes its limit: ${num(total(o))} packets waiting, limit ${o.Q}.`, 'The backlog is back under its limit.', true);
}
const refigure = () => { for (const k of SIDES) { const rows = S.rows[k]; S.figures[k] = measure(name, rows.length > 20 ? rows.slice(0, -10) : rows) } };

// Every change passes the gate, from the LLM or from a slider.
function judge(text) { return gate(name, text, S.policy, { link: S.situation.link, backlog: total(row('yours').o) }) }
function change(changes, who) {
  const v = judge(JSON.stringify({ changes: Object.entries(changes).map(([setting, value]) => ({ setting, value })) }));
  if (v.accepted) { S.policy = v.policy; S.accepted++ } else { S.refused++; note(`${who} asked for a change. The gate refused: ${v.checks.at(-1).why}`, true) }
  return v;
}
function reset() { S.agent = 'script'; S.floorOn = true; S.policy = { ...defaults(name), Q: Math.max(POLICY[name].Q.default, S.situation.link), s_min: Math.min(POLICY[name].s_min.default, S.situation.link) } }

// ---------- Your goal, the LLM and the gate

const EMPTY = { step1: 'Your goal, the settings in force, the safety rules and the hardware limits.', step2: 'The LLM turns your goal into new settings. It may misunderstand you, so check what it understood.', step3: 'We then ask it why, and it explains its choice step by step.', step4: 'Fixed checks decide if the proposal is safe. No AI is involved.', step5: 'If the gate accepts, the live network changes at once. A rehearsal on fixed traffic shows what to expect.' };
function gets(goal, given) {
  fill('step1', h('p', {}, `“${goal}”`), h('p', {}, `With your goal, it gets the ${Object.keys(S.policy).length} settings in force, the safety rules, and the hardware limits: ${S.situation.link} packets per second and ${BUFFER} in memory.`),
    h('p', { className: 'small' }, 'It does not see the live traffic, and it can\'t touch the network.'), given && h('details', {}, h('summary', {}, 'The exact text'), h('pre', {}, given)));
}
const placeholder = () => { for (const [k, v] of Object.entries(EMPTY)) fill(k, h('p', { className: 'soft' }, v)) };
const ERRORS = { busy: 'Several people are asking the LLM right now. Please try again in a moment.', slow: 'The LLM took too long, so its answer was dropped.', offline: 'The LLM is offline.', length: 'The goal must have between 3 and 300 characters.', limit: 'You have sent several goals in a short time. Please wait a minute.' };

// The proposed changes that differ from the settings in force: [setting, value, reason].
const wanted = (which, p, policy) => (p?.changes ?? []).filter(c => typeof c?.setting === 'string' && Object.hasOwn(POLICY[which], c.setting) && c.value !== policy[c.setting]).map(c => [c.setting, c.value, c.why]);
async function checkLlm() {
  try { const r = await fetch('api/status', { signal: AbortSignal.timeout(5000) }); const d = await r.json(); llm = d.online === true ? String(d.model) : null } catch { llm = null }
  $('llm-status').textContent = llm ? `The LLM is online: ${llm.split('-')[0]}, a small open model on our own server. An answer takes a few seconds, or longer if it has to load first.`
    : `The LLM is offline. The examples still work, with answers that it gave on ${RECORDED.date}.`;
}
async function submit(goal) {
  goal = goal.trim(); if (asking || !goal) return;
  const where = name, S0 = S; asking = true; $('send').disabled = true; placeholder();
  gets(goal); for (const k of ['step3', 'step4', 'step5']) fill(k); fill('step2', h('p', { className: 'soft' }, 'The LLM is reading your goal…')); draw();
  let answer = null, error = 'offline';
  try {
    const r = await fetch('api/intent', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ case: name, intent: goal, link: S.situation.link, policy: S.policy }), signal: AbortSignal.timeout(90000) });
    if (r.ok) answer = await r.json(); else error = r.status === 429 ? 'limit' : (await r.json()).error;
  } catch { /* offline */ }
  asking = false; $('send').disabled = false;
  if (where !== name || S0 !== S) return draw();                  // the visitor moved on while the LLM was thinking
  if (!answer && !['limit', 'length'].includes(error)) { const r = RECORDED.answers.find(x => x.case === name && x.intent === goal); if (r) answer = { ...r, recorded: true } }
  if (!answer) { fill('step2', h('p', { className: 'verdict no' }, 'No answer'), h('p', {}, ERRORS[error] ?? ERRORS.offline), h('p', {}, 'The network keeps working with its current settings.')); for (const k of ['step3', 'step4', 'step5']) fill(k); return draw() }
  consider(goal, answer);
}
// What a change really does, in our own words. The LLM's reason beside it can be wrong. [lower, higher] or one per choice.
const EFFECTS = {
  seismic_priority: { first: 'Shaking data gets through when the link is full.', none: 'Shaking data is dropped blindly with the rest when the link is full.' },
  seismic_share: ['More room for temperatures, less for shaking data when the link is full.', 'More room for shaking data, less for temperatures when the link is full.'],
  seismic_sending: { events_only: 'Saves battery, but the shaking between events is not recorded.', always: 'Every second is recorded, and it costs much more battery.' },
  event_threshold: ['Catches weaker events, with more false alarms.', 'Fewer false alarms, but weak events are missed.'],
  event_votes: ['Catches weaker events, with more false alarms.', 'Fewer false alarms, but weak events are missed.'],
  temperature_sending: { on_change: 'Far fewer temperature packets.', every_second: 'Many more temperature packets, and more battery used.' },
  temperature_tolerance: ['More precise temperatures, more packets.', 'Fewer packets, less precise temperatures.'],
  temperature_max_age: ['A broken sensor is noticed sooner, with more packets.', 'Fewer packets, but a broken sensor is noticed later.'],
  alert_priority: { first: 'Alerts always get the link first.', fixed_share: 'Alerts have their own share. A share that is too small loses alerts, one that is too large blocks recordings.', none: 'Alerts are dropped blindly with the rest when the link is full.' },
  alert_share: ['Less room for alerts, more for recordings.', 'More room for alerts, less for recordings.'],
  upload_pace: ['Recordings take longer, but fewer packets are dropped.', 'Recordings are sent faster, but more packets are dropped when many machines upload.'],
  s_min: ['Less capacity is reserved in quiet times.', 'More capacity is reserved in quiet times.'],
  Q: ['Less waiting, but the drain must run faster.', 'More waiting, but the drain can run slower.'],
};
const took = policy => { const t = 1000 / policy.upload_pace; return t < 90 ? `${num(t)} s` : `${num(t / 60)} min` };   // a recording has 1000 packets
const effect = (k, now, v) => Array.isArray(EFFECTS[k]) ? typeof v === 'number' && EFFECTS[k][+(v > now)] : Object.hasOwn(EFFECTS[k], v) && EFFECTS[k][v];
function consider(goal, answer) {
  let p = null; try { p = JSON.parse(answer.text) } catch { /* the gate reports it */ }
  if (!Array.isArray(p?.changes)) p = null;
  const wants = wanted(name, p, S.policy), show = (k, v) => POLICY[name][k].choices ? POLICY[name][k].choices[v] ?? String(v) : policyText(k, v);
  S.proposals++; gets(goal, answer.told ?? RECORDED.told?.[name].replace('{goal}', () => goal));
  fill('step2', p?.understood && h('p', {}, `It understood: “${p.understood}”`), wants.length ? h('ul', {}, wants.map(([k, v, why]) => h('li', {}, h('b', {}, POLICY[name][k].label), `${show(k, S.policy[k])} → ${show(k, v)}`, h('span', { className: 'small', style: 'display:block' }, `The LLM's reason: “${why}”`), effect(k, S.policy[k], v) && h('span', { style: 'display:block' }, `What it really does: ${effect(k, S.policy[k], v)}`)))) : h('p', {}, !p ? 'Its answer can\'t be read.' : p.changes.length ? 'It asks for settings that are already in force.' : p.cannot ? 'It proposes no change.' : 'It proposes no change, and gives no explanation.'),
    p?.cannot && h('p', {}, `It says it can't do this: “${p.cannot}”`),
    h('p', { className: 'small' }, answer.recorded ? `Recorded on ${RECORDED.date}, because the LLM is offline now. It was asked with our rules in force. It took ${answer.seconds} s.${answer.asExpected ? '' : ' This is one of the answers that we judged wrong.'}` : `Answered live in ${answer.seconds} s.`),
    h('details', {}, h('summary', {}, 'Exact answer'), h('pre', {}, p ? JSON.stringify(p, null, 1) : answer.text)));
  const steps = wants.length && Array.isArray(answer.steps) ? answer.steps : [];
  fill('step3', steps.length ? h('ol', {}, steps.map(x => h('li', {}, String(x)))) : h('p', {}, wants.length ? 'It gave no explanation this time.' : 'Nothing changes, so there is nothing to explain.'),
    steps.length && h('p', { className: 'small' }, 'These are the LLM\'s own words, written right after its choice, when we asked it why. In our tests, 25 of 62 explanations contained a mistake, and it never admitted a wrong choice. Trust “What it really does” in step 2: we wrote that ourselves. ', h('a', { href: '#reasoning' }, 'Why we don\'t let it think aloud first'), '.'));
  if (p && !wants.length) { fill('step4', h('p', { className: 'verdict' }, 'Nothing to decide'), h('p', {}, 'The settings stay as they are.')); fill('step5', h('p', {}, 'No effect.')); S.offers.unshift({ goal, result: 'no change' }); note('The LLM proposed no change.'); return draw() }
  const before = S.policy, v = judge(answer.text);
  fill('step4', h('p', { className: 'verdict ' + (v.accepted ? 'ok' : 'no') }, v.accepted ? '✓ Accepted' : '✗ Refused'),
    h('ul', {}, v.checks.map(c => h('li', {}, h('b', { className: c.ok ? 'ok' : 'no' }, `${c.ok ? '✓' : '✗'} ${c.name}`), c.why))),
    !v.accepted && h('p', {}, 'The network keeps its current settings.'));
  S.offers.unshift({ goal, result: v.accepted ? 'accepted' : 'refused: ' + v.checks.at(-1).why });
  if (!v.accepted) { S.refused++; note(`The LLM made a proposal. The gate refused: ${v.checks.at(-1).why}`, true); fill('step5', h('p', {}, 'No effect: a refused proposal never reaches the network.')); return draw() }
  S.accepted++; S.policy = v.policy; S.before = before;
  note(`The gate accepted the LLM's proposal: ${wants.map(([k, x]) => `${POLICY[name][k].label.toLowerCase()}: ${show(k, x)}`).join('; ')}.`);
  const a = rehearse(name, S.situation, before), b = rehearse(name, S.situation, v.policy);
  const lines = volcano() ? [['Event data received', pct(a.critical), pct(b.critical)], ['From small events', pct(a.small), pct(b.small)], ['Sensor energy', num(a.energy), num(b.energy)], ['Temperature off by over 0.5°', pct(a.wrong), pct(b.wrong)]]
    : [['Alerts received', pct(a.critical), pct(b.critical)], ['Other data received', pct(a.other), pct(b.other)], ['Time to upload one recording', took(before), took(v.policy)]];
  lines.push(['Capacity reserved per second', num(a.reserved), num(b.reserved)], ['Highest backlog', `${a.highest} of ${before.Q}`, `${b.highest} of ${v.policy.Q}`]);
  fill('step5', h('p', {}, 'The live network now uses these settings. In the rehearsal:'),
    h('table', {}, h('tr', {}, h('th', {}, ''), h('th', {}, 'Before'), h('th', {}, 'After')), lines.map(l => h('tr', {}, l.map(x => h('td', {}, x))))),
    h('p', { className: 'small', style: 'margin-top:10px' }, 'The gate guarantees that a change is safe, not that the LLM understood you. Compare the two columns to see if it helps.'),
    h('button', { onclick: () => { change(S.before, 'You'); note('You restored the previous settings.'); buildDetail(); fill('step5', h('p', {}, 'The previous settings are back.')); draw() } }, 'Undo'));
  buildDetail(); draw();
}

// ---------- Drawing: scenes and charts

const dot = (x, y, cls, r) => `<circle class="${cls}" cx="${x}" cy="${y}" r="${r}" stroke-width="2.5"/>`;
const lamps = (title, cls, count, shape) => `<p class="lamps"><span class="${cls}-text"></span></p><svg class="lamps" viewBox="0 0 ${count * 20} 20" role="img" aria-label="${title}">${Array.from({ length: count }, (_, i) => shape(i * 20 + 10)).join('')}</svg>`;
const scene = () => volcano() ? lamps('Seismic sensors. Filled: sending.', 's', NODES, x => `<path class="s" d="M${x} 2.5L${x + 7.5} 16.5H${x - 7.5}Z" stroke-width="2"/>`) + lamps('Temperature sensors. Filled: sending.', 'h', SENSORS, x => dot(x, 10, 'h', 6.5))
: `<svg class="scene" viewBox="0 0 460 205" role="img" aria-label="Factory with 20 machines. A filled light means that the machine is uploading.">
  <rect width="460" height="205" fill="var(--floor)"/><path d="M20 62V34l70-22v22l70-22v22l70-22v22l70-22v22l70-22v22l70-22v50Z" fill="var(--steel)"/>
  ${Array.from({ length: 20 }, (_, i) => { const x = 26 + i % 10 * 41.5, y = 76 + (i / 10 | 0) * 64; return `<rect x="${x}" y="${y}" width="34" height="44" rx="3" fill="var(--steel)"/><rect x="${x + 4}" y="${y + 26}" width="26" height="12" fill="var(--floor)"/>` + dot(x + 17, y + 13, 'h', 6) }).join('')}
  <g class="alarm" transform="translate(410 28)"><path d="M-12 14V2a12 12 0 0 1 24 0V14Z" fill="var(--crit)"/><rect x="-17" y="14" width="34" height="6" fill="var(--ink)"/></g></svg>`;

let hover = null;
function surface2d(c) {
  const w = c.clientWidth, h = c.clientHeight, d = devicePixelRatio || 1, g = c.getContext('2d');
  if (c.width !== Math.round(w * d) || c.height !== Math.round(h * d)) { c.width = Math.round(w * d); c.height = Math.round(h * d) }
  g.setTransform(d, 0, 0, d, 0, 0); g.clearRect(0, 0, w, h); labels.length = 0; g.font = '13px system-ui, sans-serif'; return { g, w, h };
}
function hatch(g) {
  const tile = document.createElement('canvas'); tile.width = tile.height = 6; const q = tile.getContext('2d');
  q.strokeStyle = paint('--ink'); q.lineWidth = 1.2; q.beginPath(); q.moveTo(0, 6); q.lineTo(6, 0); q.stroke(); return g.createPattern(tile, 'repeat');
}
// Marks when something happened, behind every chart.
function bands(g, rows, X, h, ink) {
  if (!rows[0].w) return;
  const kind = r => r.w.main ? volcano() ? 'Eruption' : 'Upset' : r.w.event ? 'Small earthquake' : '';
  for (let i = 0, j; i < rows.length; i = j) {
    for (j = i; j < rows.length && kind(rows[j]) === kind(rows[i]);) j++;
    const text = kind(rows[i]), x = X(i), wide = X(j) - x; if (!text) continue;
    g.globalAlpha = rows[i].w.main ? .2 : .11; g.fillStyle = paint('--crit'); g.fillRect(x, 0, wide, h); g.globalAlpha = 1;
    if (rows[i].w.main) g.fillRect(x, 0, 2, h);
    if (g.measureText(text).width + 12 < wide) labels.push([g, text, x + 7, ink]);
  }
}
const labels = [];
function plot(c, spec, rows) {
  const { g, w, h } = surface2d(c); if (!w) return;
  const n = rows.length, bar = w / (spec.window ?? WINDOW), X = i => w - (n - i) * bar, ink = paint('--ink'), stack = spec.stack ?? [], lines = spec.lines ?? [];
  const highs = rows.map(r => Math.max(stack.reduce((a, s) => a + s[0](r), 0), ...lines.map(l => l[0](r)), spec.limit?.(r) ?? -Infinity)), lows = spec.fit ? rows.map(r => Math.min(...lines.map(l => l[0](r)))) : [0];
  const span = spec.fit ? Math.max(2, Math.max(...highs) - Math.min(...lows)) : 0, low = spec.fit ? Math.min(...lows) - span * .1 : 0, top = spec.top ? Math.max(spec.top, ...highs) : spec.fit ? low + span * 1.35 : Math.max(10, ...highs) * 1.2;
  const y = v => h - 2 - (v - low) / (top - low) * (h - 4), colours = Object.fromEntries([...stack, ...lines].map(s => [s[1], s[1] === 'hatch' ? hatch(g) : paint(s[1])]));
  bands(g, rows, X, h, ink);
  rows.forEach((r, i) => { let base = 0; const x = Math.round(X(i)), wide = Math.round(X(i + 1)) - x; for (const [f, col] of stack) { const v = f(r); if (v) { g.fillStyle = colours[col]; g.fillRect(x, y(base + v), wide, y(base) - y(base + v)); base += v } } });
  const line = (f, colour, dash = []) => { g.strokeStyle = colour; g.lineWidth = 2; g.setLineDash(dash); g.beginPath(); rows.forEach((r, i) => { g.lineTo(X(i), y(f(r))); g.lineTo(X(i + 1), y(f(r))) }); g.stroke(); g.setLineDash([]) };
  for (const [f, col] of lines) line(f, colours[col]);
  if (spec.limit) { line(spec.limit, ink, [6, 4]); const v = spec.limit(rows.at(-1)), text = `${spec.limitName}: ${v}`, tw = g.measureText(text).width; g.fillStyle = paint('--bg'); g.fillRect(2, y(v) - 20, tw + 8, 17); g.fillStyle = ink; g.fillText(text, 6, y(v) - 7) }
  for (const [q, text, x, colour] of labels.splice(0)) { q.fillStyle = paint('--bg'); q.fillRect(x - 4, 2, q.measureText(text).width + 8, 17); q.fillStyle = colour; q.fillText(text, x, 15) }
  if (hover?.c === c) { const i = Math.floor((hover.x - X(0)) / bar); if (i >= 0 && i < n) { g.fillStyle = ink; g.fillRect(X(i), 0, 1, h); tip([spec.time ? spec.time(rows[i]) : clock(S.t - n + 1 + i), ...[...stack, ...lines, ...(spec.limit ? [[spec.limit, , spec.limitName]] : [])].map(s => `${s[0](rows[i]).toFixed(spec.digits ?? 0)} ${s[2]}`)].join('\n')) } else tip() }
}
function seismogram(c, rows) {
  const { g, w, h } = surface2d(c); if (!w) return;
  const lane = h / NODES, crit = paint('--crit'), calm = paint('--third'), ink = paint('--soft'), n = rows.length, bar = w / WINDOW;
  for (let s = 0; s < NODES; s++) rows.forEach((r, i) => { const x = Math.round(w - (n - i) * bar), wide = Math.max(1, Math.round(w - (n - i - 1) * bar) - x), size = Math.min(.47, .06 + .16 * Math.log2(Math.max(1, r.w.shaking[s]))) * lane; g.fillStyle = r.o.agree[s] ? crit : calm; g.fillRect(x, lane * (s + .5) - size, wide, 2 * size) });
  g.fillStyle = ink; for (let s = 0; s < NODES; s++) { if (s % 4) continue; const text = 'Sensor ' + (s + 1); g.fillStyle = paint('--bg'); g.fillRect(0, lane * s + 2, g.measureText(text).width + 6, 15); g.fillStyle = ink; g.fillText(text, 2, lane * s + 14) }
}
function tip(text) { const e = $('tip'); e.hidden = !text; if (!text) return; e.textContent = text; const r = e.getBoundingClientRect(); e.style.left = Math.max(4, Math.min(innerWidth - r.width - 8, hover.cx + 14)) + 'px'; e.style.top = Math.max(4, hover.cy - r.height - 12) + 'px' }
document.addEventListener('pointermove', e => { const c = e.target.closest?.('canvas[data-plot]'); if (c) hover = { c, x: e.clientX - c.getBoundingClientRect().left, cx: e.clientX, cy: e.clientY }; else if (hover) { hover = null; tip() } else return; if (!playing) draw(); if (!R.playing) rlDraw() });

// Packets as moving dots, one for every four real packets. They show proportions, not single packets.
let dots = [], spawn = [0, 0], lost = [0, 0];
function flow(dt) {
  const c = $('flow'), { g, w, h } = surface2d(c); if (!w) return;
  const o = row('yours').o, gap = 28, block = (w - 5 * gap) / 6, at = i => i * (block + gap) + block / 2, colours = [paint('--crit'), paint('--other')], ink = paint('--ink'), soft = paint('--line');
  const mid = h * .42, pile = h * .8; g.fillStyle = soft; g.fillRect(at(0), mid - 1, at(5) - at(0), 2);
  const full = Math.min(1.1, total(o) / BUFFER), box = { x: at(3) - 34, w: 68 }; let base = h - 8;
  g.strokeStyle = ink; g.lineWidth = 1.5; g.strokeRect(box.x, h - 8 - pile, box.w, pile); g.fillStyle = paint('--bg'); g.fillRect(box.x + 1, h - 8 - pile + 1, box.w - 2, pile - 2);
  o.waiting.forEach((n, i) => { const tall = pile * Math.min(1.1, full) * n / (total(o) || 1); g.fillStyle = colours[i]; g.fillRect(box.x + 2, base - tall, box.w - 4, tall); base -= tall });
  g.fillStyle = ink; const yq = h - 8 - pile * o.Q / BUFFER; g.fillRect(box.x - 6, yq - 1, box.w + 12, 2); g.fillText(total(o) > o.Q ? `over the limit Q (${o.Q})!` : `limit Q: ${o.Q}, a choice`, box.x + box.w + 10, yq + 4); g.fillText(`memory: ${BUFFER}, hardware`, box.x + box.w + 10, h - 8 - pile + 10);
  if (playing) for (const i of [0, 1]) {
    spawn[i] = Math.min(spawn[i] + o.offered[i] / 4 * dt, 8);
    while (spawn[i] >= 1) { spawn[i]--; lost[i] += 1 - o.admitted[i] / o.offered[i]; const drop = lost[i] >= 1; if (drop) lost[i]--; dots.push({ i, x: at(0) - Math.random() * 20, y: mid + (Math.random() - .5) * 16, drop, fall: 0 }) }
  }
  dots = dots.filter(p => p.x < at(5) && p.fall < h * .5).slice(-400);
  for (const p of dots) {
    if (playing) { if (p.drop && p.x >= at(2)) p.fall += 90 * dt; else p.x += w / 5 * dt }
    if (p.x > box.x && p.x < box.x + box.w) continue;
    g.globalAlpha = 1 - p.fall / (h * .5); g.fillStyle = colours[p.i]; g.beginPath(); g.arc(p.x, p.y + p.fall, 3, 0, 7); g.fill(); g.globalAlpha = 1;
  }
  if (dropped(o)) { g.fillStyle = ink; g.fillText(`${num(dropped(o))} dropped`, at(2) + 12, h - 10) }
}

// ---------- Drawing: words and figures

function story() {
  const a = row('today').o, b = row('yours').o, w = row('yours').w, link = S.situation.link, sendA = a.offered[0] + a.offered[1], sendB = b.offered[0] + b.offered[1];
  if (total(b) > b.Q) return `The queue is out of control: ${num(total(b))} packets are waiting, and the limit is ${b.Q}. The fast loop drains too slowly and the safety floor is removed. Put it back, and the queue recovers.`;
  if (volcano()) {
    if (w.main) return `The volcano is erupting. In today's network, every sensor sends at once: ${num(sendA)} packets per second for a link that carries ${link}. ${dropped(a) ? `So ${num(dropped(a))} are dropped every second, and nobody chooses which. Only ${num(a.admitted[0])} of ${a.offered[0]} seismic packets get through.` : 'The link is fast enough for all of them.'} With your settings, the sensors send ${num(sendB)}, and ${num(b.admitted[0])} of the ${b.offered[0]} seismic packets get through.`;
    if (w.event) return b.detected ? `A small earthquake. Enough sensors agreed that it is real, so your seismic sensors are sending. They first sent the seconds before the alarm, which they keep in memory.` : `A small earthquake is happening, but too few of your sensors have noticed it. Its data is not being sent. Today's network, which always sends, records it.`;
    if (b.detected) return S.policy.seismic_sending === 'always' ? 'All is quiet. Your seismic sensors send all the time anyway, as in today\'s network.' : 'A false alarm, or the end of an event: your seismic sensors are sending, although nothing is happening now. That costs battery.';
    return `All is quiet. Today's network still sends ${num(sendA)} packets per second, mostly the same news again and again. Yours sends ${num(sendB)}.${S.policy.seismic_sending === 'always' ? '' : ' The seismic sensors listen, but stay silent.'} Start an eruption to see the difference.`;
  }
  const up = b.uploading.filter(Boolean).length;
  if (w.main && dropped(a)) return `Something went wrong in the factory. Alerts come in while machines upload: today's network wants to send ${num(sendA)} packets per second on a link that carries ${link}. It drops ${num(dropped(a))} of them blindly, alerts included. ${b.offered[0] > b.admitted[0] ? 'Your settings lose alerts too.' : S.policy.alert_priority === 'none' ? 'Your settings give alerts no priority either.' : 'With your settings, alerts get their place first.'}`;
  if (up) return `${up} machines are uploading with your settings, at up to ${S.policy.upload_pace} packets per second each. ${dropped(b) ? `The link is too slow for that, so ${num(dropped(b))} packets are dropped every second.` : 'Everything fits on the link.'}`;
  if (w.main) return 'The uploads are over, but alerts still come in. There is room for all of them now.';
  return 'Normal operation: a few readings per second, and plenty of room on the link. Start an upset to see the difference.';
}
function scores() {
  const a = live('today'), b = live('yours'), less = (x, y) => { const p = 100 - 100 * y / x; return Math.abs(p) < .5 || !x ? null : h('span', { className: 'small' }, `${num(Math.abs(p))}% ${p > 0 ? 'less' : 'more'}`) };
  const lines = volcano() ? [['Shaking data received during events', pct(a.critical), pct(b.critical)], ['From small earthquakes only', pct(a.small), pct(b.small)], ['Energy used by the sensors', num(a.energy), [num(b.energy), less(a.energy, b.energy)]], ['Time a temperature is off by over 0.5°', pct(a.wrong), pct(b.wrong)]]
    : [['Alerts received', pct(a.critical), pct(b.critical)], ['Recordings and readings received', pct(a.other), pct(b.other)]];
  lines.push(['Packets dropped', num(a.dropped), num(b.dropped)], ['Capacity reserved, per second', num(a.reserved), num(b.reserved)], ['Highest backlog', `${a.highest} of 200`, [`${num(b.highest)} of ${S.policy.Q}`, b.over ? h('span', { className: 'small no' }, `${b.over} s over the limit`) : null]], ['Times the safety floor stepped in', num(a.corrections), num(b.corrections)]);
  fill('scores', h('tr', {}, h('th', {}, 'Last 10 minutes'), h('th', {}, 'Today\'s network'), h('th', {}, 'Your settings')), lines.map(l => h('tr', {}, l.map(x => h('td', {}, x)))));
}
function draw() {
  const C = CASES[name], w = row('yours').w, busy = S.world.busy;
  $('play').textContent = playing ? 'Pause' : 'Play'; $('start').disabled = busy; $('start').textContent = busy ? C.busy : C.start; $('small').hidden = !volcano(); $('small').disabled = busy;
  $('now').textContent = `${clock(S.t)}, ${volcano() ? w.main ? 'eruption' : w.event ? 'small earthquake' : 'calm' : w.main ? 'upset' : 'normal operation'}`;
  $('story').textContent = story(); state(); mountain(0); scores();
  for (const k of SIDES) {
    const box = $(k), o = row(k).o, on = (e, yes, c) => { e.setAttribute('fill', yes ? c : 'var(--bg)'); e.setAttribute('stroke', c) };
    box.querySelector('.c').style.width = 100 * o.admitted[0] / o.link + '%'; box.querySelector('.o').style.width = 100 * o.admitted[1] / o.link + '%';
    box.querySelector('.use').textContent = `This second: ${num(o.admitted[0] + o.admitted[1])} of ${o.link} places on the link used, ${num(dropped(o))} packets dropped.`;
    if (volcano()) {
      const seismic = Math.min(NODES, o.sent.length); box.querySelectorAll('.s').forEach((e, i) => on(e, i < seismic, 'var(--crit)'));
      const recent = S.rows[k].slice(-5), warm = o.reports.map((_, i) => recent.some(r => r.o.reports[i])); box.querySelectorAll('.h').forEach((e, i) => on(e, warm[i], 'var(--other)'));
      box.querySelector('.s-text').textContent = `${seismic} of ${NODES} seismic sensors are sending`; box.querySelector('.h-text').textContent = `${warm.filter(Boolean).length} of ${SENSORS} temperature sensors sent something in the last 5 seconds`;
    } else { box.querySelectorAll('.h').forEach((e, i) => on(e, o.uploading[i], 'var(--other)')); box.querySelector('.alarm').style.opacity = w.main ? 1 : .15 }
    plot(box.querySelector('canvas'), LOAD(), S.rows[k]);
  }
  for (const [id, p] of Object.entries(PARTS)) { const b = $('part-' + id); b.children[0].textContent = get(p.title); b.children[1].textContent = p.line(); b.setAttribute('aria-pressed', id === chosen) }
  drawDetail(); if (S.newNote) { S.newNote = false; drawFeed() } flow(0);
}
const drawFeed = () => fill('feed', S.feed.map(f => h('li', {}, h('time', {}, clock(f.t)), h('span', { className: f.bad ? 'no' : '' }, f.text))));

// ---------- The part you selected: explanation, controls and chart

function buildDetail() {
  const p = PARTS[chosen], chart = p.chart?.(), fields = p.fields?.() ?? [], controls = [];
  const range = (id, f, value, min, max, set) => { const out = h('output'), show = v => { out.textContent = `${v} ${f.unit}`.replace('x normal', '× normal').replace('degrees', '°') };
    const input = h('input', { type: 'range', id, min, max, step: f.step, value }); show(input.value);
    input.oninput = () => { show(input.value); set(+input.value); refigure(); draw() }; input.onchange = () => { buildDetail(); draw() };
    return h('div', { className: 'field' }, h('label', {}, h('span', {}, f.label), out, input), (f.why ?? f.hint) && h('p', {}, sentence(f.why ?? f.hint))) };
  const choice = (id, label, choices, value, set, why) => { const s = h('select', { id }, Object.entries(choices).map(([k, v]) => h('option', { value: k }, v))); s.value = value; s.onchange = () => { set(s.value); buildDetail(); draw() }; return h('div', { className: 'field' }, h('label', {}, h('span', {}, label), s), why && h('p', {}, why)) };
  if (p.situation) for (const [k, f] of Object.entries(CASES[name].situation)) controls.push(range(k, f, S.situation[k], f.min, f.max, v => { S.situation[k] = v }));
  if (p.link) controls.push(range('link', LINK, S.situation.link, LINK.min, LINK.max, setLink));
  for (const k of fields) {
    const f = POLICY[name][k], set = v => { if (change({ [k]: v }, 'You').accepted) moved(k) };
    controls.push(f.choices ? choice(k, f.label, f.choices, S.policy[k], set) : range(k, f, S.policy[k], f.safety ? k === 'Q' ? S.situation.link : 1 : f.min, f.safety ? k === 'Q' ? BUFFER : S.situation.link : f.max, set));
  }
  if (p.agent) {
    const box = h('input', { type: 'checkbox', id: 'floor-on', checked: S.floorOn }); box.onchange = () => { S.floorOn = box.checked; note(S.floorOn ? 'You put the safety floor back.' : 'You removed the safety floor.', !S.floorOn); draw() };
    controls.push(choice('agent', 'The fast loop', AGENT, S.agent, v => { S.agent = v }, S.agent === 'ppo' ? 'It was trained on another queue, so its choices are scaled to this one. New here: our experiments never combined it with the LLM or this network.' : 'You can also let the trained RL agent decide.'), h('div', { className: 'field' }, h('label', { className: 'tick' }, box, h('span', {}, 'Safety floor on')), h('p', {}, 'In the real system it can\'t be switched off.')));
  }
  if (chosen === 'settings') controls.push(h('p', {}, h('button', { onclick: () => { reset(); note('You went back to our rules.'); buildDetail(); draw() } }, 'Back to our rules')));
  const right = p.side === 'hardware' ? h('table', {}, h('tr', {}, h('th', {}, 'What'), h('th', {}, 'Now'), h('th', {}, 'Who decides')), [
      ['Top speed of the link', `${S.situation.link} per second`, 'The hardware'], ['Memory of the gateway', `${BUFFER} packets`, 'The hardware'],
      ['Backlog limit Q', `${S.policy.Q} packets`, `A choice, from ${S.situation.link} to ${BUFFER}`], ['Slowest drain', `${S.policy.s_min} per second`, `A choice, up to ${S.situation.link}`], ['Drain speed', 'Changes every second', `The fast loop, up to ${S.situation.link}`],
      [volcano() ? 'Share for seismic data' : 'Who goes first', volcano() ? `${S.policy.seismic_share}%` : 'Alerts or everyone', 'A choice']].map(l => h('tr', {}, l.map(x => h('td', {}, x)))))
    : p.side === 'settings' ? h('table', {}, h('tr', {}, h('th', {}, 'Setting'), h('th', {}, 'Now'), h('th', {}, 'Our rules')), Object.keys(S.policy).map(k => h('tr', {}, h('td', {}, POLICY[name][k].label), h('td', {}, policyText(k, S.policy[k])), h('td', {}, policyText(k, POLICY[name][k].default)))))
    : p.side === 'proposals' ? [h('h3', {}, 'Proposals since the last restart'), S.offers.length ? h('table', {}, S.offers.slice(0, 8).map(o => h('tr', {}, h('td', {}, `“${o.goal}”`), h('td', {}, o.result)))) : h('p', {}, 'None yet. ', h('a', { href: '#goal' }, 'Give the network a goal'), '.')] 
    : [p.ladder && h('div', {}, h('h3', {}, 'The ten speeds, now'), h('div', { className: 'ladder', id: 'ladder' })), h('h3', {}, chart.title), h('canvas', { id: 'part-chart', className: chart.tall ? 'tall' : '', 'data-plot': chart.draw ? undefined : '', role: 'img', 'aria-label': chart.title }), h('div', { className: 'key' }, legend(chart))];
  fill('detail', h('section', {}, h('h3', {}, get(p.title)), h('p', {}, get(p.what)), h('h4', {}, 'Right now'), h('p', { id: 'part-now' }), controls.length ? h('h4', {}, chosen === 'sensors' ? 'Change the situation' : chosen === 'hardware' ? 'Which link do you have?' : 'What you can change') : null, controls), h('section', {}, right));
  const c = $('part-chart'); if (c && chart.draw) c.removeAttribute('data-plot');
}
const sentence = s => s[0].toUpperCase() + s.slice(1) + (s.endsWith('.') ? '' : '.');
let movedTimer; const moved = k => { clearTimeout(movedTimer); movedTimer = setTimeout(() => { note(`You changed a setting. ${POLICY[name][k].label}: ${policyText(k, S.policy[k])}.`); if (!playing) draw() }, 500) };
const legend = s => s.key ? s.key.map(([c, t]) => h('span', {}, h('i', { className: c }), t)) : [...(s.stack ?? []), ...(s.lines ?? [])].map(([, c, t]) => h('span', {}, c === 'hatch' ? h('i', { className: 'hatch' }) : h('i', { style: `background:var(${c})` }), sentence(t).slice(0, -1))).concat(s.limit ? h('span', {}, h('i', { className: 'dash' }), sentence(s.limitName).slice(0, -1)) : []);
function setLink(v) {                                              // a faster or slower link can make the settings unsafe
  S.situation.link = v; const p = { ...S.policy };
  if (p.Q < v) { p.Q = v; note(`The link is faster, so larger bursts can arrive. The backlog limit was raised to ${v} to stay safe.`) }
  if (p.s_min > v) { p.s_min = v; note(`The link is slower. The slowest drain was lowered to ${v}.`) }
  S.policy = p;
}
function drawDetail() {
  const p = PARTS[chosen], chart = p.chart?.(), c = $('part-chart'), l = $('ladder'), o = row('yours').o;
  $('part-now').textContent = p.now(); if (c) chart.draw ? chart.draw(c, S.rows.yours) : plot(c, chart, S.rows.yours);
  if (l) fill(l, o.levels.map((v, i) => h('div', { className: (i === o.level ? 'on ' : '') + (v < o.floor ? 'low' : '') }, h('span', {}, v), h('i', { style: `width:${Math.max(1, 100 * v / o.link)}%` }), h('span', {}, i === o.level && i === o.wanted ? 'chosen' : i === o.level ? 'raised to this' : i === o.wanted ? 'asked for, too slow' : v < o.floor ? 'too slow now' : i === LEVELS - 1 ? 'the link\'s top speed' : ''))));
}

// ---------- Fixed content: proof, results, words

function proof() {
  const q = +$('q').value, a = +$('a').value, floor = Math.max(0, q + 100 - 200), left = q - floor, next = left + a;
  $('v-q').textContent = q; $('v-a').textContent = a;
  $('sum').textContent = `${q} waiting − ${floor} must leave + ${a} arrive = ${next}`;
  $('sum-why').textContent = floor ? `The floor is ${q} + 100 − 200 = ${floor}. ${next === 200 ? 'The queue is exactly full, but not over. No other values can give more than 200.' : `The queue ends at ${next}, within its limit of 200.`}` : `With ${q} waiting, even 100 more would fit. The floor asks for nothing, so the fast loop is free to choose.`;
}
const bars = (list, max, limit) => h('div', { className: 'hbar' }, list.flatMap(([label, v, bad, text]) => [h('span', {}, label), h('div', {}, h('i', { className: bad ? 'bad' : '', style: `width:${80 * v / max}%` }), h('span', {}, text ?? String(v)))]));
const table = (head, ...rows) => h('table', {}, h('tr', {}, head.map(x => h('th', {}, x))), rows.map(r => h('tr', {}, r.map(x => h('td', {}, x)))));
const TAGS = { linux: ['measured', 'Measured on real Linux queues'], llm: ['measured', 'Real LLMs, simulated network'], sim: ['', 'Recorded simulation'], agent: ['', 'Trained agents, simulated network'] };
function answers(list) {                                            // recorded goals, and what the LLM changed
  return h('table', {}, h('tr', {}, h('th', {}, 'Goal and proposed changes'), h('th', {}, 'As expected')), list.map(a => {
    const changes = wanted(a.case, JSON.parse(a.text), defaults(a.case)).map(([k, v]) => `${POLICY[a.case][k].label}: ${POLICY[a.case][k].choices?.[v] ?? v}`).join('. ');
    return h('tr', {}, h('td', {}, a.intent, h('div', { className: 'small' }, `${changes || 'No change'}.${a.set === 'test' ? ' Test goal.' : ''}`)), h('td', { className: a.asExpected ? 'ok' : 'no' }, a.asExpected ? '✓ yes' : '✗ no'));
  }));
}
function results() {
  const right = RECORDED.answers.filter(a => a.set === 'test' && a.asExpected).length, all = RECORDED.answers.filter(a => a.set === 'test').length;
  const item = (tag, title, text, ...right) => h('div', { className: 'result', id: title.startsWith('Thinking') ? 'reasoning' : '' }, h('section', {}, h('span', { className: 'tag ' + TAGS[tag][0] }, TAGS[tag][1]), h('h3', {}, title), text.map(t => h('p', {}, t))), h('section', {}, right));
  fill('findings',
    item('linux', 'The first version failed on real queues. With margins, it held.', ['We ran the control loop on real Linux queues with real packets, on one machine with emulated hosts. The first version passed its limit in 145 of 6,384 steps, by up to 82 packets.', 'There were two causes. After a pause, a limiter lets a small burst through at once. And a queue that drains slowly needs up to 151 ms to speed up. We added two margins for this, 31 and 45 packets, calculated before the test.', 'With them, the limit held in all 35 runs and 87,860 steps.'],
      h('h4', {}, 'Highest backlog in packets. The limit is 200.'), bars([['Sudden surge', 94], ['Competing classes', 100], ['Shifting load', 93], ['Node failure', 88], ['Stress: steady', 113], ['Stress: pauses', 114], ['Stress: late start', 115], ['Pauses, no margins', 298, 1], ['Late start, no margins', 303, 1]], 303),
      h('details', {}, h('summary', {}, 'What the proof assumes, and what we measured'), table(['', 'Limit', 'Worst seen'], ['Backlog at any moment', '200 packets', '115'], ['Backlog when a step starts', '169 packets', '113'], ['Arrivals in a step', '100 packets', '94'], ['Step longer or shorter than 150 ms', '10 ms', '5.9 ms'], ['Delay before a new speed is set', '20 ms', '17.1 ms']), h('p', { className: 'small' }, 'The last two are assumptions: an ordinary Linux machine doesn\'t guarantee them. The margins have a price: the limiter must run slower, so it drops 3.6% of the packets on average instead of 1.6%.'))),
    item('llm', 'The LLM was safe, but a simple rule did better.', ['Two LLMs tuned a queue every 30 seconds. The goal was to reserve little capacity and keep the queue short.', 'The gate refused 28 to 37% of their proposals, although the rule they broke was in their instructions. The accepted ones were too cautious. Setting one value by hand once worked better.', 'A faster graphics card made the answers five times faster, but no better.'],
      h('h4', {}, 'Capacity reserved, in packets per step (lower is better)'), bars([['Set once by hand', 39.7], ['Simple script', 41.8], ['Qwen2.5 7B, Radeon', 52.6, 1], ['Qwen2.5 7B, laptop', 54, 1], ['Qwen2.5 3B, laptop', 70.7, 1], ['Fixed, no tuning', 100]], 100),
      h('details', {}, h('summary', {}, 'Speed and accepted proposals'), table(['Model', 'Typical answer', 'Slowest', 'Accepted'], ['7B, Radeon RX 5600', '3.4 s', '4.9 s', '65%'], ['7B, NVIDIA T500', '18.4 s', '29.8 s', '63%'], ['3B, NVIDIA T500', '4.9 s', '7.5 s', '72%']), h('p', { className: 'small' }, '152 answers per model and machine, one run each. Small differences mean nothing.'))),
    item('llm', `Understanding goals: ${right} of ${all} as we expected.`, ['This is a different job: understanding a goal in words, as on this page. We wrote down what a good answer looks like before asking the 7B. Its instructions were improved on 64 other goals, where it now gets 56 right.', 'When it is wrong, it is wrong with confidence. Asked for recordings as fast as possible, it chose the slowest upload. Asked for fewer false alarms, it said it would “increase” the votes from 8 to 5. The gate accepts that, because it is safe. That is why this page shows what a change really does beside the LLM\'s reason.', 'It is a small test with goals that we chose ourselves, so the score is not a general one.'],
      h('h4', {}, 'The test goals and what it changed'), answers(RECORDED.answers.filter(a => a.set === 'test'))),
    item('llm', 'Thinking aloud first made the LLM worse.', ['We wanted to show its reasoning, so we asked it to write down its thinking before it chose. Its choices got worse: it argued itself into the wrong direction, for example “a lower value will reduce false alarms”, which is backwards.', 'Where the two versions disagreed (15 goals), the one that chose directly was right 14 times. So on this page the LLM chooses first, and explains itself afterwards.', 'We measured this when the volcano had 20 sensors. This was one small model and one run per version. Larger models may well gain from thinking first.', 'The explanations are not reliable either: 25 of the 62 that we read contained a false statement, 18 of them beside a right choice. It never admitted a wrong choice. So nothing on this page depends on them: the gate never reads them.'],
      table(['Same 84 goals', 'Chooses directly', 'Thinks aloud first'], ['As expected, all goals', '75 of 84', '62 of 84'], ['As expected, the 20 new goals', '18 of 20', '15 of 20'], ['Typical time', '1.3 s', '2.6 s'])),
    item('agent', 'The trained agent was safe, but didn\'t beat the script.', ['We trained five agents (PPO) to choose the drain speed. A planner that knows all future traffic could save only 1.6% compared with the simple script, so there was almost nothing to learn.', 'One of the five agents beat the script, by 0.2%. A small table did better than all of them, and a person can read it.'],
      table(['Fast loop', 'Cost', 'Against the script'], ['Planner that knows the future', '72.88', '−1.6%'], ['Lookup table', '73.01', '−1.4%'], ['Best fixed setting', '73.45', '−0.9%'], ['Script', '74.09', ''], ['PPO, five agents', '74.69 ± 0.88', '+0.8%'], ['Random choices', '117.74', '+58.9%'])),
    item('sim', 'On the volcano, simple rules save 87% of the energy.', ['Priority for seismic data keeps it all. Sending only news saves the energy.', 'The price: event detection misses 23% of the data from small earthquakes. Sending seismic data all the time loses nothing and still uses 47% less energy than today.', 'This is where AI might help: with only small earthquakes, our rules use about 9% more energy than a planner that knows the future. With an eruption, the gap is about 2%.', 'We first ran this with 20 sensors. With 48, and with sensors that feel a distant earthquake less, the conclusions are the same.'],
      table(['Average of 40 runs', 'Energy', 'Event data lost'], ['Today\'s network', '1,080,000', '45%'], ['Seismic data first, temperatures on change', '578,000', '0%'], ['The same, with event detection', '142,000', '8%'], ['Planner that knows the future', '134,000', '10% (its limit)'])),
    item('sim', 'In the factory, putting alerts first is enough.', ['Today\'s network loses a quarter of the alerts. When alerts go first, none are lost, and the other data arrives as well as with a planner.', 'More than half of the recordings are lost in every case, because the machines upload faster than the link can carry. Slower uploads solve that without any AI: at 4 packets per second for each machine, everything arrived in 200 simulated runs.'],
      table(['Average', 'Alerts lost', 'Other data received'], ['Today\'s network', '24%', '43%'], ['Fixed share for alerts (10)', '0%', '41%'], ['Alerts first', '0%', '43%'], ['Alerts first, slow uploads (4)', '0%', '100%'])),
    item('sim', 'In a mesh, going around a full link works.', ['On the mesh of this page, slowing the busiest link to 20% hits the sensors behind it. With the shortest path, the worst-served sensor gets 39% of its data through. With the detour rule, every sensor gets 99%.', 'In 100 random meshes of 24 sensors, many without a spare link, the data received goes from 45% to 71%, where no routing could pass 84%. The price is 23 to 41% more transmissions, so more battery.', 'If all sensors share one crowded radio channel, going around doesn\'t help.'],
      table(['Seismic data received, 100 random meshes', 'Shortest path', 'Detour', 'At most possible'], ['All links good', '64%', '79%', '85%'], ['Busiest link at 20%', '45%', '71%', '84%'], ['Busiest link breaks', '60%', '73%', '82%'])),
    h('div', { className: 'result' }, h('section', {}, h('h3', {}, 'What we got wrong')), h('section', {}, h('p', { className: 'lead' }, 'Our research question assumed that an AI controller, once made safe, would also be a good one. We didn\'t see that as an assumption. In our tests it was safe, but not smarter than simple rules.'), h('p', {}, 'What the LLM adds on this page is different: it lets a person say what they want in plain language. The gate makes that safe to try.'))));
  fill('glossary', [['Backlog', 'The number of packets waiting in the queue.'], ['Link speed', 'The most packets that the link can carry per second. Hardware: no setting changes it.'], ['Memory', 'The most packets that the device can hold. Hardware: no setting changes it.'], ['Q', 'The most packets that may wait. A choice, never above the memory. The proof guarantees that the backlog never passes it.'], ['a_max', 'The most packets that can arrive in one step. The limiter enforces it.'], ['Drain', 'How many packets leave per second. A choice, never above the link speed.'], ['s_min', 'The slowest drain that the fast loop may choose. A low value reserves less capacity.'], ['Safety floor', 'The least that must leave now so that the next burst still fits.'], ['Gate', 'The fixed checks that accept or refuse new settings.'], ['Fast loop', 'Chooses the drain, again and again. Here: a script or the RL agent, every second.'], ['Slow loop', 'Changes the settings now and then. Here: the LLM, when you ask it.'], ['RL agent', 'A small network that learned by trial and error (reinforcement learning, with a method called PPO).'], ['Zero-touch', 'A network that runs without a person adjusting it.']].map(r => h('tr', {}, r.map((x, i) => h('td', { style: i ? 'text-align:left' : '' }, i ? x : h('b', {}, x))))));
}

// ---------- Start

const sizes = new ResizeObserver(() => draw());
function open(which) {
  sizes.disconnect(); name = which; const C = CASES[name];
  for (const k of ['volcano', 'factory']) $('pick-' + k).setAttribute('aria-pressed', k === which);
  $('case-text').textContent = C.text; $('intent').value = ''; $('intent').placeholder = volcano() ? 'For example: save battery, but never miss an eruption' : 'For example: deliver every recording, even if it takes longer';
  const examples = RECORDED.answers.filter(a => a.case === name && a.example), idle = a => !wanted(name, JSON.parse(a.text), defaults(name)).length;
  fill('chips', [...examples.filter(a => !idle(a)), ...examples.filter(idle)].map(a => h('button', { type: 'button', onclick: () => { $('intent').value = a.intent; submit(a.intent) } }, a.intent)));
  $('sides').innerHTML = SIDES.map(k => `<section id="${k}"><h3>${k === 'today' ? "Today's network" : 'Your settings'}</h3><p class="soft">${k === 'today' ? 'Everyone sends everything. When the link is full, it drops the excess blindly.' : 'The network that follows your goal and the settings below.'}</p>${scene()}
    <div class="link" role="img" aria-label="Use of the link this second"><i class="c"></i><i class="o"></i></div><p class="small use"></p><canvas data-plot role="img" aria-label="Packets per second in the last 10 minutes"></canvas></section>`).join('');
  fill('key', h('span', {}, h('i', { className: 'c' }), `${C.critical} let in`), h('span', {}, h('i', { className: 'o' }), `${C.other} let in`), h('span', {}, h('i', { className: 'hatch' }), 'Dropped'), h('span', { className: 'soft' }, 'The charts show packets per second over the last 10 minutes. The colored bar shows how the link is used this second.'));
  $('scores-note').textContent = volcano() ? 'Energy counts one unit per packet and one per second in which a sensor sends. Real radios use more energy to wake up.' : 'A packet that is dropped is lost: this model doesn\'t send it again.';
  if (!PARTS[chosen]) chosen = 'filter';
  placeholder(); begin(false); document.querySelectorAll('canvas').forEach(c => sizes.observe(c));
}
for (const group of ['brain', 'chain', 'hard']) fill(group, Object.entries(PARTS).filter(([, p]) => (p.group ?? 'chain') === group).map(([id, p]) => h('button', { className: 'node' + (p.trusted ? ' trusted' : ''), id: 'part-' + id, onclick: () => { chosen = id; buildDetail(); draw() } }, h('b'), h('span'))));
fill('experiments', EXPERIMENTS.map(x => h('section', {}, h('h3', {}, x.title), h('p', {}, x.text), h('button', { onclick: () => { note(`Experiment: ${x.title.toLowerCase()}.`); x.run(); if (!S.world.busy) trigger(); chosen = x.show; playing = true; buildDetail(); draw(); $('chain').scrollIntoView({ block: 'start' }) } }, 'Try it'))),
  h('section', {}, h('h3', {}, 'Put everything back'), h('p', {}, 'Returns to our rules, the script and the safety floor.'), h('button', { onclick: () => { reset(); note('Everything is back to our rules.'); buildDetail(); draw() } }, 'Reset')));
results(); $('q').oninput = $('a').oninput = proof; proof();
$('form').onsubmit = e => { e.preventDefault(); submit($('intent').value) };
$('intent').onkeydown = e => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); submit($('intent').value) } };
$('start').onclick = () => { trigger(); playing = true; draw() };
$('small').onclick = () => { S.world.smallEvent(S.situation.strength); playing = true; draw() };
$('play').onclick = () => { playing = !playing; draw() }; $('again').onclick = () => begin(true);
$('pick-volcano').onclick = () => open('volcano'); $('pick-factory').onclick = () => open('factory');
matchMedia('(prefers-color-scheme: dark)').addEventListener('change', () => draw());
let inView = false; new IntersectionObserver(e => { inView = e.at(-1).isIntersecting }).observe($('mountain'));
function frame(now) {
  const dt = Math.min(.1, (now - last) / 1000); last = now;
  if (playing) {
    owed = Math.min(owed + dt * $('speed').value, 60); let moved = false; while (owed >= 1) { step(); owed--; moved = true }
    if (moved) { refigure(); draw() } flow(dt); if (inView) mountain(dt);
  }
  requestAnimationFrame(frame);
}
open(new URLSearchParams(location.search).get('case') === 'factory' ? 'factory' : 'volcano'); requestAnimationFrame(frame);
checkLlm(); setInterval(checkLlm, 60000);

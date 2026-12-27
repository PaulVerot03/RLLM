// The trained agents (PPO), and the queue they were trained on. No page code here, so check.mjs can test it.
// The queue, the price, the cost and the safety floor are those of the RLLM repository: one decision every 150 ms.

const PRICES = [1, 0.5, 1, 2], PHASE = 1000;                        // the price of capacity changes every 1000 decisions
const bytes = text => Uint8Array.from(atob(text), c => c.charCodeAt(0));

// One trained network: five numbers in, two layers of 64, one score per speed out.
class Network {
  constructor(text) {
    const all = new Float32Array(bytes(text).buffer); let at = 0;
    const take = n => all.subarray(at, at += n);
    this.layers = [[5, 64], [64, 64], [64, 10]].map(([from, to]) => ({ from, to, w: take(from * to), b: take(to) }));
    this.size = all.length;
  }
  chances(input) {                                                  // scores, turned into chances that add up to 1
    let x = input;
    this.layers.forEach(({ from, to, w, b }, n) => {
      const y = new Float64Array(to);
      for (let i = 0; i < to; i++) { let sum = b[i]; for (let j = 0; j < from; j++) sum += w[i * from + j] * x[j]; y[i] = n < 2 ? Math.tanh(sum) : sum }
      x = y;
    });
    const top = Math.max(...x), e = [...x].map(v => Math.exp(v - top)), sum = e.reduce((a, b) => a + b);
    return e.map(v => v / sum);
  }
}
const NETWORKS = Object.fromEntries(Object.entries(TRAINED.agents).map(([k, a]) => [k, new Network(a.weights)]));
const best = chances => chances.indexOf(Math.max(...chances));

// Who decides: a trained agent, or one of the simple ones it is compared with. Each gives a chance to every speed.
const only = level => TRAINED.levels.map((_, i) => +(i === level));
function decide(who, seen, dice) {
  if (NETWORKS[who]) return NETWORKS[who].chances([seen.backlog / TRAINED.burst, seen.arrivals / TRAINED.burst, (TRAINED.Q - seen.backlog) / TRAINED.burst, seen.last / TRAINED.burst, seen.price]);
  if (who === 'table') return only(TRAINED.table[seen.price.toFixed(1)][Math.min(seen.backlog, TRAINED.table['1.0'].length - 1)]);
  if (who === 'random') return only(Math.floor(dice() * LEVELS));
  const i = TRAINED.levels.findIndex(l => l >= seen.backlog); return only(i < 0 ? LEVELS - 1 : i);
}

const waitingCost = (backlog, drain) => 2 * (drain >= backlog ? backlog * backlog / (2 * drain) : backlog - drain / 2);
class TrainedQueue {
  constructor(dice = Math.random) { this.dice = dice; this.backlog = this.arrivals = 0; this.last = TRAINED.levels[0] }
  step(who, price, arrivals) {
    const seen = { backlog: this.backlog, arrivals: this.arrivals, room: TRAINED.Q - this.backlog, last: this.last, price };
    const chances = decide(who, seen, this.dice), wanted = best(chances);
    const floor = Math.max(TRAINED.levels[0], seen.backlog + TRAINED.burst - TRAINED.aim);     // aims below Q: the margins for real queues
    let level = wanted; while (TRAINED.levels[level] < floor) level++;
    const drain = TRAINED.levels[level], left = Math.max(0, seen.backlog - drain);
    this.backlog = left + arrivals; this.arrivals = arrivals; this.last = drain;
    return { seen, chances, wanted, floor, level, drain, left, arrivals, after: this.backlog, waiting: waitingCost(seen.backlog, drain), paid: price * drain };
  }
}
const TRAFFIC = Object.fromEntries(Object.entries(TRAINED.traffic).map(([k, t]) => [k, bytes(t)]));
const priceAt = t => PRICES[Math.floor(t / PHASE) % PRICES.length];

// The same network in the live volcano or factory, which it was not trained for. Its inputs are scaled to
// that link, and its chosen speed is translated to the nearest live speed that is at least as fast.
AGENTS.ppo = (levels, _, { link, Q, arrivals, last }) => backlog => {
  const speed = TRAINED.levels[best(NETWORKS[3].chances([backlog / link, arrivals / link, (Q - backlog) / link, last / link, 1]))] * link / TRAINED.burst;
  const i = levels.findIndex(l => l >= speed); return i < 0 ? LEVELS - 1 : i;
};

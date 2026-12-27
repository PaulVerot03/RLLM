// The mesh, its two safety rules and the routing rules, as in mesh.py. No page code here, so check.mjs can compare the two.
// A router says where each node would like to send. Mesh.step moves the packets, and enforces the safety rules whatever it asks:
//   room first     a node is never sent more packets than it had free places at the start of the step
//   only downhill  packets only go to a node of lower rank, so they can never go round in circles
const Q = 120, Q_OTHER = 60, RADIO = 100, NOTICE = 10;       // packets per node, part open to temperatures, packets/s per radio, seconds

class Mesh {                                                // nodes 0 to n-1, and the gateway, which is node n
  constructor(n, links, speed, router) {
    Object.assign(this, { n, links, router, t: -1, history: [], known: '' });
    this.queues = Array.from({ length: n }, () => [[], []]);    // seismic, other
    this.near = Array.from({ length: n + 1 }, () => []);        // [neighbour, link number]
    links.forEach(([a, b], i) => { this.near[a].push([b, i]); this.near[b].push([a, i]) });
    this.learn(speed.map(s => s > 0), speed);
  }
  backlog(a) { return a === this.n ? 0 : this.queues[a][0].length + this.queues[a][1].length }
  lower(b, a) { return this.hops[b] < this.hops[a] || this.hops[b] === this.hops[a] && b < a }
  learn(works, speed) {                                     // hops to the gateway, and the usual next node
    if (String(works) === this.known) return;
    this.known = String(works);
    this.hops = Array(this.n + 1).fill(999); this.hops[this.n] = 0;
    const wave = [this.n];
    for (const a of wave) for (const [b, i] of this.near[a]) if (works[i] && this.hops[b] === 999) { this.hops[b] = this.hops[a] + 1; wave.push(b) }
    this.down = Array.from({ length: this.n }, (_, a) => this.near[a].filter(([b, i]) => works[i] && this.lower(b, a)));
    this.usual = this.down.map(d => sorted(d, x => [this.hops[x[0]], -speed[x[1]], x[0]])[0] ?? null);
  }
  step(arrivals, speed) {                                   // arrivals[node] = [seismic, other], speed[link] = packets this second
    const { n } = this, t = ++this.t;
    this.history.push(speed.map(s => s > 0)); if (this.history.length > NOTICE) this.learn(this.history.shift(), speed);
    const seen = Array.from({ length: n + 1 }, (_, a) => this.backlog(a));
    const wishes = this.router(this, seen, speed).map((w, a) => w.filter(x => this.down[a].includes(x)));       // only downhill
    const radio = Array(n + 1).fill(RADIO), left = [...speed], came = Array(n).fill(0), carried = speed.map(() => 0), inbox = [], received = [];
    // One packet per node in turn, until nobody can send any more. The first turn moves on every second.
    for (let active = Array.from({ length: n }, (_, k) => (t + k) % n); active.length;) active = active.filter(a => {
      const kind = this.queues[a][0].length ? 0 : 1, queue = this.queues[a][kind];
      if (!queue.length || !radio[a]) return false;
      const to = wishes[a].find(([b, i]) => left[i] >= 1 && radio[b] && (b === n || came[b] < Q - seen[b] && (kind === 0 || seen[b] + came[b] < Q_OTHER)));   // room first
      if (!to) return false;
      const [b, i] = to, packet = queue.shift(); left[i]--; radio[a]--; radio[b]--; carried[i]++;
      if (b === n) received.push(packet); else { came[b]++; inbox.push([b, kind, packet]) }
      return true;
    });
    for (const [b, kind, packet] of inbox) this.queues[b][kind].push(packet);
    const admitted = arrivals.map((amounts, a) => amounts.map((offered, kind) => {
      const k = Math.max(0, Math.min(offered, (kind ? Q_OTHER : Q) - this.backlog(a)));
      for (let j = 0; j < k; j++) this.queues[a][kind].push({ from: a, kind, born: t });
      return k;
    }));
    return { t, offered: arrivals, admitted, received, carried, speed: [...speed], waiting: this.queues.map((_, a) => this.backlog(a)) };
  }
}

// Sorts by several keys, the first one first.
const sorted = (list, keys) => list.map(x => [keys(x), x]).sort(([a], [b]) => { const i = a.findIndex((v, k) => v !== b[k]); return i < 0 ? 0 : a[i] - b[i] }).map(x => x[1]);

const ROUTERS = {
  // Always the shortest path.
  fixed: () => mesh => mesh.usual.map(u => u ? [u] : []),
  // The usual link first. What does not fit goes to the next-best neighbour: fewer hops, then less busy.
  detour: () => (mesh, seen) => mesh.down.map((down, a) => [...(mesh.usual[a] ? [mesh.usual[a]] : []), ...sorted(down.filter(x => x !== mesh.usual[a]), ([b]) => [mesh.hops[b], seen[b], b])]),
  // Where the backlog falls most, times the speed of the link.
  backpressure: () => (mesh, seen, speed) => mesh.down.map((down, a) => { const w = ([b, i]) => speed[i] * (seen[a] - seen[b]); return sorted(down.filter(x => w(x) > 0), x => [-w(x), x[0]]) }),
  // Any order, also uphill. Shows that safety does not depend on the router.
  random: () => mesh => Array.from({ length: mesh.n }, (_, a) => mesh.near[a].map(x => [Math.random(), x]).sort((x, y) => x[0] - y[0]).map(x => x[1])),
};

// The mesh in the drawing: the 24 seismic sensors of the volcano (sites.json), each with one temperature sensor. Node 24 is the gateway.
const DRAWN = { nodes: 24, seismic: 3,
  links: [[0,2],[0,3],[1,3],[1,5],[1,7],[2,3],[2,6],[2,8],[3,7],[3,8],[4,5],[4,9],[5,7],[5,11],[5,13],[5,21],[6,8],[6,10],[6,14],[6,16],[7,8],[7,11],[8,15],[8,16],[9,12],[9,13],[10,14],[10,18],[11,15],[11,21],[11,24],[12,17],[12,22],[12,23],[13,21],[13,22],[14,16],[14,18],[15,16],[15,24],[16,24],[17,23],[18,19],[18,20],[19,20],[21,24]],
  speed: [46,49,47,48,45,50,47,46,47,47,49,49,48,46,35,37,47,48,44,43,50,50,46,44,40,49,50,47,49,42,46,50,50,39,48,49,50,50,50,48,36,50,42,30,46,42] };

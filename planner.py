"""COP trip planner: depth-first backtracking with constraint pruning.
(planner.py) is the AI method that implements the COP solver.
Chooses one hotel and up to 3 attractions to maximize
    U = q(h) + sum(p_i) - lam * travel - mu * omitted
subject to budget, time, opening-hour and must-see constraints.
Times are minutes after midnight (09:00 = 540).
"""
import heapq
import json
from dataclasses import dataclass
from itertools import permutations
from pathlib import Path

MAX_STOPS = 3
INF = float("inf")


# Convert minutes-after-midnight to HH:MM (e.g. 570 -> 09:30).
def to_clock(minutes):
    """570 -> '09:30'"""
    return f"{int(minutes) // 60:02d}:{int(minutes) % 60:02d}"


# Load city data, normalize opening hours to minutes, and build an adjacency graph for routing.
def load_city(path=Path(__file__).with_name("city.json")):
    """Load city.json and build the road graph: node -> [(next, minutes, road)]."""
    city = json.loads(Path(path).read_text())
    for a in city["attractions"].values():
        for key in ("opens", "closes"):
            h, m = a[key].split(":")
            a[key] = int(h) * 60 + int(m)
    city["graph"] = {n: [] for n in [*city["hotels"], *city["attractions"]]}
    for u, v, minutes in city["roads"]:
        city["graph"][u].append((v, minutes, f"{u}-{v}"))
        city["graph"][v].append((u, minutes, f"{u}-{v}"))
    return city


# One trip request object: spending/time limits, must-see stops, and weights in the objective function.
@dataclass
class Trip:
    """User request (hard constraints) and objective weights."""
    budget: int = 130         # budget limit
    start: int = 540          # start time (09:00)
    minutes: int = 243        # available time (243 minutes)
    required: tuple = ()      # must-see attractions (empty tuple)
    lam: float = 0.07         # travel-time weight (default 0.07)
    mu: float = 3.5           # change penalty (used only in repair) (default 3.5)

    @property
    def deadline(self):
        return self.start + self.minutes # deadline time (start time + available time)


# ---------------- Shortest paths ----------------

# Dijkstra: shortest drive times from one node, ignoring any roads in blocked.
def dijkstra(city, start, blocked=()):
    """Shortest times from start, skipping blocked roads. Returns (dist, prev)."""
    dist, prev = {start: 0}, {}
    queue = [(0, start)]
    while queue:
        d, node = heapq.heappop(queue)
        if d > dist[node]:
            continue
        for nxt, minutes, road in city["graph"][node]:
            if road not in blocked and d + minutes < dist.get(nxt, INF):
                dist[nxt], prev[nxt] = d + minutes, node
                heapq.heappush(queue, (d + minutes, nxt))
    return dist, prev


# After Dijkstra has found distances, this turns the prev chain into an ordered list of node ids from start to end.
def route(city, start, end, blocked=()):
    """Shortest route start -> end as a list of nodes ([] if cut off)."""
    dist, prev = dijkstra(city, start, blocked)
    if end not in dist:
        return []
    path = [end]
    while path[-1] != start:
        path.append(prev[path[-1]])
    return path[::-1]


# Precompute shortest minutes between every pair of hotels/attractions for the solver.
# This builds one lookup table up front instead of calling Dijkstra inside every branch.
def travel_times(city, blocked=()):
    """All-pairs travel times: times[a][b] (INF if cut off)."""
    dists = {a: dijkstra(city, a, blocked)[0] for a in city["graph"]}
    return {a: {b: d.get(b, INF) for b in city["graph"]} for a, d in dists.items()}


# ---------------- COP solver ----------------

# Initial state: traveller at the hotel at the start time; hotel and pass already paid.
def start_state(city, trip, hotel):
    """Traveller at the hotel at the start time; hotel and pass already paid."""
    return {"hotel": hotel, "pos": hotel, "time": trip.start, "done": [],
            "spent": city["hotels"][hotel]["cost"] + city["transit_pass"]}


# Try one visit order: check constraints, simulate times, and score utility (or return None).
# Is this order in allowed?
def evaluate(city, trip, times, state, seq, original=(), mu=0.0):
    """Schedule `seq` from `state`. Returns the plan, or None if a constraint breaks."""
    hotel, pos, now = state["hotel"], state["pos"], state["time"]
    spent, travel, schedule = state["spent"], 0, []
    for a in seq:
        # s is the attraction data for the current stop
        s = city["attractions"][a]
        # arrive is the time the traveller arrives at the attraction
        arrive = now + times[pos][a]
        # begin is the time the traveller begins the attraction
        begin = max(arrive, s["opens"])                     # wait if early
        now, spent, travel, pos = begin + s["duration"], spent + s["cost"], travel + times[pos][a], a
        if now > s["closes"]:                               # opening hours
            return None
        schedule.append((a, arrive, begin, now))
    back = now + times[pos][hotel]
    if spent > trip.budget or back > trip.deadline:         # budget, time
        return None

    # Travel is only moving time. Waiting for a place to open is not subtracted in U;
    # it only eats the time budget.
    visited = state["done"] + list(seq)
    # U(π)=q(h)+∑p_i - λt(π) - μL(π,π_0)

    pref = city["hotels"][hotel]["pref"] + sum(city["attractions"][a]["pref"] for a in visited)
    omitted = len(set(original) - set(visited))
    travel += times[pos][hotel]
    return {"hotel": hotel, "stops": list(seq), "schedule": schedule, "cost": spent,
            "return": back, "utility": pref - trip.lam * travel - mu * omitted}

# Backtracking search: pick up to MAX_STOPS attractions (high pref first), keep best feasible plan.
def solve(city, trip, state, blocked=(), original=(), mu=0.0):
    """Best remaining itinerary from `state`, or None if nothing is feasible.

    Same solver for the initial plan (mu=0) and for repair mid-trip (mu>0).
    """
    times = travel_times(city, blocked)
    sights = city["attractions"]
    order = sorted(sights, key=lambda a: -sights[a]["pref"])   # best first
    best = None

    def search(seq):
        nonlocal best
        plan = evaluate(city, trip, times, state, seq, original, mu)
        visited = set(state["done"]) | set(seq)
        missing = set(trip.required) - visited
        # Prune: a broken prefix stays broken, and must-sees need free slots.
        if plan is None or len(missing) > MAX_STOPS - len(visited):
            return
        if not missing and (best is None or plan["utility"] > best["utility"] + 1e-9):
            best = plan
        if len(visited) < MAX_STOPS:
            for a in order:
                if a not in visited:
                    search(seq + [a])

    search([])
    return best


# Try every visit order (ground truth); main.py uses this to check solve() is optimal.
def brute_force(city, trip, state, blocked=(), original=(), mu=0.0):
    """Exhaustive enumeration with no pruning; used to validate solve()."""
    times = travel_times(city, blocked)
    free = [a for a in city["attractions"] if a not in state["done"]]
    plans = [evaluate(city, trip, times, state, seq, original, mu)
             for k in range(MAX_STOPS - len(state["done"]) + 1)
             for seq in permutations(free, k)
             if set(trip.required) <= set(state["done"]) | set(seq)]
    return max(filter(None, plans), key=lambda p: p["utility"], default=None)


# Day-one plan: run the solver from each hotel and return the highest-utility feasible trip.
def plan_trip(city, trip, method=solve):
    """Initial plan: best itinerary over all hotels."""
    plans = [method(city, trip, start_state(city, trip, h)) for h in city["hotels"]]
    return max(filter(None, plans), key=lambda p: p["utility"], default=None)

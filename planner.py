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


def to_clock(minutes):
    """570 -> '09:30'"""
    return f"{int(minutes) // 60:02d}:{int(minutes) % 60:02d}"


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


@dataclass
class Trip:
    """User request (hard constraints) and objective weights."""
    budget: int = 130
    start: int = 540          # 09:00
    minutes: int = 243        # available time
    required: tuple = ()      # must-see attractions
    lam: float = 0.07         # travel-time weight
    mu: float = 3.5           # change penalty (used only in repair)

    @property
    def deadline(self):
        return self.start + self.minutes


# ---------------- Shortest paths ----------------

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


def route(city, start, end, blocked=()):
    """Shortest route start -> end as a list of nodes ([] if cut off)."""
    dist, prev = dijkstra(city, start, blocked)
    if end not in dist:
        return []
    path = [end]
    while path[-1] != start:
        path.append(prev[path[-1]])
    return path[::-1]


def travel_times(city, blocked=()):
    """All-pairs travel times: times[a][b] (INF if cut off)."""
    dists = {a: dijkstra(city, a, blocked)[0] for a in city["graph"]}
    return {a: {b: d.get(b, INF) for b in city["graph"]} for a, d in dists.items()}


# ---------------- COP solver ----------------

def start_state(city, trip, hotel):
    """Traveller at the hotel at the start time; hotel and pass already paid."""
    return {"hotel": hotel, "pos": hotel, "time": trip.start, "done": [],
            "spent": city["hotels"][hotel]["cost"] + city["transit_pass"]}


def evaluate(city, trip, times, state, seq, original=(), mu=0.0):
    """Schedule `seq` from `state`. Returns the plan, or None if a constraint breaks."""
    hotel, pos, now = state["hotel"], state["pos"], state["time"]
    spent, travel, schedule = state["spent"], 0, []
    for a in seq:
        s = city["attractions"][a]
        arrive = now + times[pos][a]
        begin = max(arrive, s["opens"])                     # wait if early
        now, spent, travel, pos = begin + s["duration"], spent + s["cost"], travel + times[pos][a], a
        if now > s["closes"]:                               # opening hours
            return None
        schedule.append((a, arrive, begin, now))
    back = now + times[pos][hotel]
    if spent > trip.budget or back > trip.deadline:         # budget, time
        return None
    # Stops already completed plus the stops still being scheduled. 
    # #So the preference sum is the whole day, not just the remaining stops.
    # Travel is only moving time. Waiting for a place to open is not subtracted in U;
    # it only eats the time budget.
    visited = state["done"] + list(seq)
    # U(π)=q(h)+∑p_i - λt(π) - μL(π,π_0)
    # q(h) hotel preference
    # p_i  attraction preference
    # λ    Travel penalty default 0.07
    # μ    Penalty for dropping those stops  0 on the first plan, Trip.mu (3.5) only while repairing
    # π_0  original plan
    # π    current plan
    # t(π) Total travel, including the ride back to the hotel
    # L(π,π_0) Planned stops that the new plan drops
    pref = city["hotels"][hotel]["pref"] + sum(city["attractions"][a]["pref"] for a in visited)
    omitted = len(set(original) - set(visited))
    travel += times[pos][hotel]
    return {"hotel": hotel, "stops": list(seq), "schedule": schedule, "cost": spent,
            "return": back, "utility": pref - trip.lam * travel - mu * omitted}

# The first plan calls solve with an empty original list and mu=0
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


def brute_force(city, trip, state, blocked=(), original=(), mu=0.0):
    """Exhaustive enumeration with no pruning; used to validate solve()."""
    times = travel_times(city, blocked)
    free = [a for a in city["attractions"] if a not in state["done"]]
    plans = [evaluate(city, trip, times, state, seq, original, mu)
             for k in range(MAX_STOPS - len(state["done"]) + 1)
             for seq in permutations(free, k)
             if set(trip.required) <= set(state["done"]) | set(seq)]
    return max(filter(None, plans), key=lambda p: p["utility"], default=None)


def plan_trip(city, trip, method=solve):
    """Initial plan: best itinerary over all hotels."""
    plans = [method(city, trip, start_state(city, trip, h)) for h in city["hotels"]]
    return max(filter(None, plans), key=lambda p: p["utility"], default=None)

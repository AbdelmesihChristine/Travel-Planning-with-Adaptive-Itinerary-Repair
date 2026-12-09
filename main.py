""" (main.py) The day of travel: it builds a plan, walks the roads, and either sticks to that plan 
or repairs it when a closed road appears. It also performs validation and the experiment.

    python main.py demo          two worked examples (fixed vs adaptive)
    python main.py validate      is the solver optimal and are its plans feasible?
    python main.py experiments   fixed vs adaptive over 100 random days -> results/summary.csv

A closed road is only discovered when the traveller reaches one of its ends.
  fixed    - keeps its plan; reroutes, but skips stops that no longer fit.
  adaptive - re-runs the COP solver from the current spot after a closure.
"""
import csv
import random
import statistics
import sys
import time
from pathlib import Path

from planner import (MAX_STOPS, Trip, brute_force, evaluate, load_city, plan_trip,
                     route, solve, start_state, to_clock, travel_times)


def simulate(city, trip, closed, adaptive):
    """Walk one day road by road. Returns a result dict, or None if no plan."""
    t0 = time.perf_counter()
    plan = plan_trip(city, trip)
    if plan is None:
        return None
    state = start_state(city, trip, plan["hotel"])
    queue, known, log, times = list(plan["stops"]), set(), [], travel_times(city)
    travel = repairs = repaired = 0

    def note(msg):
        log.append(f"{to_clock(state['time'])}  {msg}")

    note(f"PLAN   {plan['hotel']} -> {' -> '.join(queue + [plan['hotel']])}")
    while True:
        # Reveal closed roads touching the current node.
        found = {r for _, _, r in city["graph"][state["pos"]] if r in closed} - known
        if found:
            note(f"CLOSED road {', '.join(sorted(found))} seen at {state['pos']}")
            known |= found
            times = travel_times(city, known)
            if adaptive:   # repair with the remaining time, budget and attractions
                repairs += 1
                new = solve(city, trip, state, known, plan["stops"], trip.mu)
                repaired += new is not None
                queue = new["stops"] if new else []
                note(f"REPAIR new stops: {' -> '.join(queue) or 'none'}" if new
                     else "REPAIR FAILED, no feasible plan -> going home")

        if queue and evaluate(city, trip, times, state, queue[:1]) is None:
            note(f"SKIP   {queue.pop(0)} no longer fits")
            continue
        target = queue[0] if queue else state["hotel"]
        if state["pos"] == target and not queue:
            note(f"HOME   back at {target}")
            break
        if state["pos"] == target:
            s = city["attractions"][target]
            end = max(state["time"], s["opens"]) + s["duration"]
            note(f"VISIT  {target} {s['name']} until {to_clock(end)}")
            state["time"], state["spent"] = end, state["spent"] + s["cost"]
            state["done"].append(queue.pop(0))
            continue
        # Drive one road along the shortest known route.
        nxt = route(city, state["pos"], target, known)[1]
        minutes = times[state["pos"]][nxt]
        note(f"MOVE   {state['pos']} -> {nxt} ({minutes} min)")
        state["pos"], state["time"], travel = nxt, state["time"] + minutes, travel + minutes

    visited = state["done"]
    return {"strategy": "adaptive" if adaptive else "fixed", "plan": plan,
            "visited": visited, "spent": state["spent"], "travel": travel,
            "score": sum(city["attractions"][a]["pref"] for a in visited),
            "substitutions": len(set(visited) - set(plan["stops"])),
            "budget_ok": state["spent"] <= trip.budget,
            "time_ok": state["time"] <= trip.deadline,
            "repairs": repairs, "repaired": repaired,
            "runtime_ms": (time.perf_counter() - t0) * 1000, "log": log}


def demo():
    """Proposal example (repair succeeds) and a case where repair fails."""
    city = load_city()
    for trip, closed in [(Trip(), {"A1-A2"}),
                         (Trip(minutes=285, required=("A1", "A7")), {"A4-A7"})]:
        print(f"\n##### budget {trip.budget}, {to_clock(trip.start)}-{to_clock(trip.deadline)},"
              f" must-see {list(trip.required)}, hidden closures {sorted(closed)}")
        for adaptive in (False, True):
            r = simulate(city, trip, closed, adaptive)
            print(f"\n--- {r['strategy']} ---\n" + "\n".join(r["log"]))
            print(f"visited {r['visited']}, score {r['score']}, spent {r['spent']}")

def constraint_checks(city, trip, state, plan):
    """Check each hard constraint separately for validation reporting."""
    visited = state["done"] + plan["stops"]
    return {
        "Budget": plan["cost"] <= trip.budget,
        "Time deadline": plan["return"] <= trip.deadline,
        "Opening hours": all(
            city["attractions"][a]["opens"] <= begin
            and end <= city["attractions"][a]["closes"]
            for a, _, begin, end in plan["schedule"]
        ),
        "Must-see attractions": set(trip.required) <= set(visited),
        f"{MAX_STOPS}-stop limit": len(visited) <= MAX_STOPS,
    }


def obeys_constraints(city, trip, state, plan):
    """True if a plan meets every hard constraint of the trip."""
    return all(constraint_checks(city, trip, state, plan).values())


def validate(cases=100, seed=3106):
    """Two checks on random trips, covering both first plans and mid-trip repairs:
    1. Optimal: the pruned solver finds the same best utility as brute-force search.
    2. Feasible: every plan the solver returns meets all hard constraints.
    """
    t0 = time.perf_counter()
    city, rng = load_city(), random.Random(seed)
    problems = []

    for _ in range(cases):
        trip = Trip(budget=rng.randint(110, 190), minutes=rng.randint(180, 510),
                    required=tuple(rng.sample(sorted(city["attractions"]), rng.randint(0, 2))))
        state = start_state(city, trip, rng.choice(sorted(city["hotels"])))
        problems.append((trip, state, set(), (), 0.0))
        plan = solve(city, trip, state)

        if plan and plan["stops"]:
            first, _, _, end = plan["schedule"][0]
            mid = dict(state, pos=first, time=end, done=[first],
                       spent=state["spent"] + city["attractions"][first]["cost"])
            closed = {r for r in city["uncertain"] if rng.random() < 0.5}
            problems.append((trip, mid, closed, plan["stops"], trip.mu))

    groups = {
        name: {"total": 0, "optimal": 0, "found": 0, "feasible": 0}
        for name in ("Initial planning", "Mid-trip repair")
    }

    constraint_passes = dict.fromkeys(
        ("Budget", "Time deadline", "Opening hours",
         "Must-see attractions", f"{MAX_STOPS}-stop limit"), 0
    )

    optimal = feasible = found = 0

    for i, (trip, state, closed, original, mu) in enumerate(problems, 1):
        kind = "Mid-trip repair" if state["done"] else "Initial planning"
        group = groups[kind]
        group["total"] += 1

        best = solve(city, trip, state, closed, original, mu)
        truth = brute_force(city, trip, state, closed, original, mu)

        if best is None or truth is None:
            matches = best is truth
        else:
            matches = abs(best["utility"] - truth["utility"]) < 1e-9

        optimal += matches
        group["optimal"] += matches

        if not matches:
            print(f"[FAIL] Problem {i} ({kind}): solver does not match brute force")

        if best is not None:
            found += 1
            group["found"] += 1

            checks = constraint_checks(city, trip, state, best)

            for name, passed in checks.items():
                constraint_passes[name] += passed

            valid = all(checks.values())
            feasible += valid
            group["feasible"] += valid

            if not valid:
                failed = ", ".join(name for name, passed in checks.items() if not passed)
                print(f"[FAIL] Problem {i} ({kind}): {failed}")

    print(f"Validation on {len(problems)} random problems "
          f"({cases} first plans + {len(problems) - cases} repairs)")
    print(f"Random seed: {seed}")

    print(f"[{'PASS' if optimal == len(problems) else 'FAIL'}] Optimal: "
          f"{optimal}/{len(problems)} solver results match brute-force search")

    print(f"[{'PASS' if feasible == found else 'FAIL'}] Feasible: "
          f"{feasible}/{found} plans meet all hard constraints")

    print("\n--- Results by problem type ---")

    for name, group in groups.items():
        print(f"{name}: {group['total']} problems")
        print(f"  Optimal: {group['optimal']}/{group['total']}")
        print(f"  Feasible: {group['feasible']}/{group['found']}")
        print(f"  No plan returned: {group['total'] - group['found']}")

    print("\n--- Individual constraint checks ---")

    for name, passed in constraint_passes.items():
        status = "N/A" if not found else ("PASS" if passed == found else "FAIL")
        print(f"[{status}] {name}: {passed}/{found}")

    print("\n--- Summary ---")
    print(f"Plans returned: {found}/{len(problems)}")
    print(f"No plan returned: {len(problems) - found}")
    print(f"Optimality mismatches: {len(problems) - optimal}")
    print(f"Plans violating constraints: {found - feasible}")
    print(f"Validation time: {time.perf_counter() - t0:.2f} seconds")

SCENARIOS = [  # name, chance that each uncertain road is closed
    ("no_closures", 0.0),
    ("random_closures", 0.5),
    ("all_closed", 1.0),
]


def experiments(trials=100, seed=3106, out=Path(__file__).with_name("results")):
    """Fixed vs adaptive on the default trip; both strategies face the same closures."""
    city, trip, rows = load_city(), Trip(), []
    for name, prob in SCENARIOS:
        rngs = [random.Random(seed + i) for i in range(trials)]
        closures = [{r for r in city["uncertain"] if rng.random() < prob} for rng in rngs]
        for adaptive in (False, True):
            runs = [simulate(city, trip, c, adaptive) for c in closures]
            scores = [r["score"] for r in runs]
            attempts = sum(r["repairs"] for r in runs)
            rows.append({
                "scenario": name,
                "strategy": runs[0]["strategy"],
                "score_mean": round(statistics.mean(scores), 2),
                "score_sd": round(statistics.stdev(scores), 2),
                "visits_mean": round(statistics.mean(len(r["visited"]) for r in runs), 2),
                "violations": sum(not (r["budget_ok"] and r["time_ok"]) for r in runs),
                "repair_success": f"{sum(r['repaired'] for r in runs)}/{attempts}" if attempts else "n/a",
            })

    print(f"{'scenario':<16}{'strategy':<10}{'score':>14}{'visits':>8}{'violations':>12}{'repairs ok':>12}")
    for r in rows:
        print(f"{r['scenario']:<16}{r['strategy']:<10}{r['score_mean']:>7.2f} ± {r['score_sd']:<4.2f}"
              f"{r['visits_mean']:>8.2f}{r['violations']:>12}{r['repair_success']:>12}")
    out.mkdir(exist_ok=True)
    with open(out / "summary.csv", "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(f"Saved {out.name}/summary.csv")




if __name__ == "__main__":
    commands = {"demo": demo, "validate": validate, "experiments": experiments}
    if len(sys.argv) != 2 or sys.argv[1] not in commands:
        sys.exit(__doc__)
    commands[sys.argv[1]]()

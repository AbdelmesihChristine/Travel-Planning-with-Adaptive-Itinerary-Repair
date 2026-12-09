# Constraint-Based Travel Planning with Adaptive Itinerary Repair

COMP 3106 A, Fall 2026, Group 125
Fargol Azimi (101312946), Christine Abdelmesih (101323008)

## Overview

We built a one-day trip planner for a small synthetic city. Given a budget, a time limit and optional must-see places, it chooses one hotel and up to 3 attractions, in the order that scores best while following every rule.

Some roads may be closed, and the traveller only finds out on reaching one end of a closed road. When that happens, our planner **repairs** the plan: it re-plans the rest of the day from the traveller's current location, using the time and money left.

To measure whether repair helps, we compare two travellers:

- **Fixed:** keeps its original stops. It reroutes around a closure but skips any stop that no longer fits.
- **Adaptive:** re-plans after each closure, so it can replace a stop that no longer fits.

The city has two hotels (**H1**, **H2**), seven attractions (**A1**–**A7**), and travel times on each road; dashed edges are the roads that may close. On our default budget and time limit, the same closures can leave the fixed traveller with fewer visits, while adaptive repair can substitute stops and finish with a higher preference score.

<p align="center">
  <img src="City%20Graph.png" width="520" alt="City graph and fixed vs adaptive comparison on the default trip" />
</p>

## Method

**Constraints.** A plan is valid only if:

- hotel + transit pass + entry fees ≤ budget,
- the traveller is back at the hotel within the time limit (travel, visits and waiting all count),
- every attraction is visited during its opening hours,
- it has at most 3 attractions,
- it includes every must-see place.

**Objective.** Among valid plans, we maximize

```
U = q(h) + Σ p_i − λ·t − μ·L
```

- `q(h)` and `p_i` are the preference scores of the hotel and of each visited attraction.
- `t` is the total travel time in minutes, including the trip back to the hotel (λ = 0.07).
- `L` is the number of originally planned stops that a repair drops (μ = 3.5 during repair, 0 for the first plan).

The travel penalty discourages long routes. The drop penalty makes a repair keep the original stops unless one no longer fits.

**Search.** We solve this constraint optimization problem with depth-first backtracking. The plan is built one stop at a time, and we prune any partial plan that already breaks a rule or can no longer fit all must-sees. Pruning is safe because adding a stop never lowers the cost or the time used. We run the search once per hotel and keep the best plan. Travel times are shortest paths computed with Dijkstra's algorithm.

**Closures and repair.** Two roads (`A1-A2` and `A4-A7`) may be closed for the whole day. As in a simplified Canadian Traveller Problem, a closure is revealed only when the traveller reaches one end of that road, and unseen roads are assumed to be open. When a closure is found, the adaptive traveller removes the road, recomputes travel times and runs the same solver from its current position. The hotel and the completed visits stay fixed.

## The city (`city.json`)

All city data lives in `city.json`. Costs are in dollars and times are in minutes.

- `hotels`: 2 hotels, each with a cost and a preference score.
- `attractions`: 7 attractions, each with a cost, visit duration, opening hours and preference score.
- `roads`: 15 two-way roads, written as `[from, to, minutes]`.
- `uncertain`: the roads that may be closed (`A1-A2` and `A4-A7`).
- `transit_pass`: the cost of the transit pass (10).
- `positions`: map coordinates, used only to draw the map in `app.py`.

## How to run

We use Python 3.10 or newer. Install the libraries once:

```bash
pip install -r requirements.txt
```

Then run any of these commands from the project folder:

- `python main.py demo` runs our two example days and prints both travellers' timelines. The walkthrough is in `demo-and-defaults.md`.
- `python main.py validate` checks that the solver is optimal and that its plans follow every rule.
- `python main.py experiments` compares the fixed and adaptive travellers over 100 simulated days per setting and saves `results/summary.csv`.
- `streamlit run app.py` opens an interactive page where you can set the budget, time, must-sees and closed roads, and see the map and both timelines.

## Validation and experiments

`python main.py validate` generates 100 random trips, each with a random budget, time limit and up to two must-sees. For most of them it also creates a mid-day repair problem, where the first stop is done and random roads are closed. On every problem it checks two things:

1. **Optimality:** our solver finds the same best score as a brute-force search over every possible plan.
2. **Feasibility:** every plan it returns satisfies all the constraints.

Both checks should print `PASS`.

`python main.py experiments` simulates our default trip (budget 130, 09:00 to 13:03) for 100 days in three settings: no closures, each uncertain road closed with a 50% chance, and both roads closed. On each day, both travellers face the same closures. The results are saved to `results/summary.csv`.

## Files

- `planner.py`: the AI method, with shortest paths, the backtracking solver and the brute-force checker.
- `main.py`: the day simulation (fixed and adaptive), plus the demos, validation and experiments.
- `app.py`: the interactive Streamlit page.
- `city.json`: the city data.
- `requirements.txt`: the Python libraries we use.
- `results/summary.csv`: the experiment results.
- `demo-and-defaults.md`: a step-by-step walkthrough of the two demos and the reasons for our default settings.
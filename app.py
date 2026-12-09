"""Streamlit demo for constraint-based travel planning and adaptive repair.

Run with: streamlit run app.py

The script (below) loads the city, collects trip constraints in the sidebar,
runs fixed vs adaptive simulations, and displays the map, metrics, and logs.
"""
import matplotlib.pyplot as plt
import streamlit as st

from main import simulate
from planner import MAX_STOPS, Trip, load_city, to_clock

LOG_ROW_WIDTH = 1040  # px; the page column is ~736px, so the logs overhang it evenly


def draw_map(city, closed):
    """Render the city road network as a matplotlib figure for the main page.

    Used by ``st.pyplot`` so users can see node layout (hotels vs attractions),
    edge travel times, uncertain roads, and which segments are marked closed
    for the current scenario. Colors: grey = normal road, orange dashed =
    uncertain, red = closed.
    """
    pos = city["positions"]
    fig, ax = plt.subplots(figsize=(7, 4.5))
    for u, v, minutes in city["roads"]:
        road = f"{u}-{v}"
        color = "red" if road in closed else "orange" if road in city["uncertain"] else "grey"
        style = "--" if road in city["uncertain"] else "-"
        ax.plot(*zip(pos[u], pos[v]), style, color=color, zorder=1)
        ax.text((pos[u][0] + pos[v][0]) / 2, (pos[u][1] + pos[v][1]) / 2, minutes, fontsize=8)
    for node, (x, y) in pos.items():
        ax.scatter(x, y, s=500, marker="s" if node in city["hotels"] else "o",
                   color="steelblue" if node in city["hotels"] else "seagreen", zorder=2)
        ax.text(x, y, node, color="white", ha="center", va="center", fontweight="bold", zorder=3)
    ax.axis("off")
    return fig


city = load_city()
st.title("Constraint-Based Travel Planning with Adaptive Repair")
st.caption("COMP 3106 - Group 125")

with st.sidebar:
    st.header("Trip constraints")
    budget = st.slider("Budget", 100, 220, 130)
    minutes = st.slider("Available minutes (from 09:00)", 150, 540, 243)
    required = st.multiselect(
        "Must-see attractions",
        list(city["attractions"]),
        max_selections=MAX_STOPS,
        help=f"At most {MAX_STOPS} per day (same limit as the solver).",
    )
    closed = st.multiselect("Hidden road closures", city["uncertain"], default=["A1-A2"])
    st.markdown("**Attractions**")
    for a, s in city["attractions"].items():
        st.caption(f"{a} {s['name']}: cost {s['cost']}, {s['duration']} min, pref {s['pref']}")

trip = Trip(budget=budget, minutes=minutes, required=tuple(required))
fixed, adaptive = (simulate(city, trip, set(closed), a) for a in (False, True))

st.pyplot(draw_map(city, closed))
if fixed is None:
    st.error("No itinerary satisfies these constraints.")
    st.stop()

plan = fixed["plan"]
st.subheader("Initial plan")
st.write(f"{plan['hotel']} → {' → '.join(plan['stops'] + [plan['hotel']])}  "
         f"(utility {plan['utility']:.2f}, cost {plan['cost']}, home by {to_clock(plan['return'])})")

for col, r in zip(st.columns(2), (fixed, adaptive)):
    with col:
        st.subheader(r["strategy"].title())
        st.metric("Preference score", r["score"])
        st.write(f"Visited: {' → '.join(r['visited']) or 'nothing'}")
        st.write(f"Spent {r['spent']} · substitutions {r['substitutions']} · "
                 f"repairs {r['repaired']}/{r['repairs']}")

# Logs get a row wider than the page column, centred on the same axis as the map.
st.markdown(
    f"""<style>
    .st-key-trip_logs {{
        width: {LOG_ROW_WIDTH}px !important;
        max-width: none !important;
        margin-left: calc((100% - {LOG_ROW_WIDTH}px) / 2);
    }}
    </style>""",
    unsafe_allow_html=True,
)
with st.container(key="trip_logs"):
    for col, r in zip(st.columns(2), (fixed, adaptive)):
        with col:
            st.code("\n".join(r["log"]), language="text")

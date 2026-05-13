import os
import pandas as pd
import numpy as np
from pulp import (LpProblem, LpMaximize, LpVariable, lpSum,
                  LpBinary, LpStatus, value, PULP_CBC_CMD)

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(BASE, "data")
OUT  = os.path.join(BASE, "outputs")

# ── Load data ──────────────────────────────────────────────────────────────────
base      = pd.read_csv(os.path.join(DATA, "base_table.csv"))
rep_df    = pd.read_csv(os.path.join(DATA, "rep_master.csv"))
call_plan = pd.read_csv(os.path.join(OUT, "call_plan.csv"))
calls     = pd.read_csv(os.path.join(DATA, "call_activity.csv"))
hcp_contacts = pd.read_csv(os.path.join(DATA, "hcp_master.csv"))[["npi", "phone", "email"]]

BRANDS = ["AUVELITY", "SUNOSI", "SYMBRAVO"]
REP_CALL_CAP = 200

# ── Rep assignment helpers ─────────────────────────────────────────────────────
def round_robin_assign(npis, reps_for_brand, existing_alloc):
    """Assign reps to HCPs via round-robin, starting from rep with fewest current allocations."""
    alloc = existing_alloc.copy()
    assignments = {}
    for npi in npis:
        rep = min(reps_for_brand, key=lambda r: alloc.get(r, 0))
        assignments[npi] = rep
        alloc[rep] = alloc.get(rep, 0) + 1
    return assignments

# ── LP optimization for a single brand ────────────────────────────────────────
def lp_assign_brand(brand_df, reps):
    """
    Binary LP: x[rep_id, npi] in {0,1}
    Maximize  sum(x * propensity_score * market_potential_usd)
    Subject to:
        sum_rep  x[r,n]  <= 1   for each HCP   (1 rep per HCP)
        sum_npi  x[r,n]  <= 200 for each rep   (call cap)
        sum_rep  x[r,n]  <= 4   for each HCP   (redundant safety)
    """
    brand = brand_df["brand"].iloc[0]
    npis = brand_df["npi"].tolist()
    rep_ids = reps["rep_id"].tolist()

    prop = dict(zip(brand_df["npi"], brand_df["propensity_score"]))
    mkt  = dict(zip(brand_df["npi"], brand_df["market_potential_usd"]))

    prob = LpProblem(f"{brand}_rep_assign", LpMaximize)
    x = {(r, n): LpVariable(f"x_{r}_{n}", cat=LpBinary)
         for r in rep_ids for n in npis}

    prob += lpSum(x[r, n] * prop[n] * mkt[n]
                  for r in rep_ids for n in npis)

    for n in npis:
        prob += lpSum(x[r, n] for r in rep_ids) <= 1    # 1 rep per HCP

    for r in rep_ids:
        prob += lpSum(x[r, n] for n in npis) <= REP_CALL_CAP  # call cap

    prob.solve(PULP_CBC_CMD(msg=0))
    print(f"  {brand} LP status: {LpStatus[prob.status]}")

    selected = {}
    for r in rep_ids:
        for n in npis:
            if value(x[r, n]) and value(x[r, n]) > 0.5:
                selected[n] = r
    return selected

# ── Build rep assignments for all 3 brands ─────────────────────────────────────
assignments = {}   # npi -> {brand: rep_id}

for brand in BRANDS:
    brand_df  = base[base["brand"] == brand].copy().reset_index(drop=True)
    reps      = rep_df[rep_df["brand"] == brand].reset_index(drop=True)
    rep_ids   = reps["rep_id"].tolist()
    npis      = brand_df["npi"].tolist()

    if brand == "AUVELITY":
        # Use existing call_plan to identify priority HCPs; assign reps via round-robin
        selected_npis = set(
            call_plan[call_plan["planned_calls"] > 0]["npi"].tolist()
        )
        initial_alloc = {r: 0 for r in rep_ids}
        # First assign priority HCPs, then fill rest
        priority = [n for n in npis if n in selected_npis]
        remainder = [n for n in npis if n not in selected_npis]
        pri_assign = round_robin_assign(priority, rep_ids, initial_alloc)
        rem_assign = round_robin_assign(
            remainder, rep_ids,
            {r: sum(1 for v in pri_assign.values() if v == r) for r in rep_ids}
        )
        brand_assign = {**pri_assign, **rem_assign}
        print(f"  AUVELITY round-robin: {len(brand_assign)} HCPs assigned")
    else:
        print(f"\nRunning LP for {brand}...")
        lp_selected = lp_assign_brand(brand_df, reps)
        alloc_so_far = {r: sum(1 for v in lp_selected.values() if v == r)
                        for r in rep_ids}
        unselected = [n for n in npis if n not in lp_selected]
        fallback = round_robin_assign(unselected, rep_ids, alloc_so_far)
        brand_assign = {**lp_selected, **fallback}
        print(f"  {brand}: {len(lp_selected)} LP-selected + {len(fallback)} fallback")

    for npi, rep_id in brand_assign.items():
        assignments.setdefault(npi, {})[brand] = rep_id

# ── Build nba_master ───────────────────────────────────────────────────────────
BASE_COLS = [
    "npi", "hcp_name", "specialty", "state", "decile", "brand",
    "propensity_score", "churn_risk", "hcp_segment",
    "trx_recent", "calls_90d", "days_since_last_call",
    "coverage_pct", "formulary_status", "market_potential_usd"
]
nba = base[BASE_COLS].copy()
nba = nba.merge(hcp_contacts, on="npi", how="left")

# Map rep assignments
rep_lookup = rep_df.set_index("rep_id")[["rep_name", "territory", "region"]].to_dict("index")

def get_rep_field(row, field):
    rep_id = assignments.get(row["npi"], {}).get(row["brand"])
    if rep_id and rep_id in rep_lookup:
        return rep_lookup[rep_id][field]
    return None

nba["assigned_rep_id"]   = nba.apply(lambda r: assignments.get(r["npi"], {}).get(r["brand"]), axis=1)
nba["assigned_rep_name"] = nba.apply(lambda r: get_rep_field(r, "rep_name"),  axis=1)
nba["rep_territory"]     = nba.apply(lambda r: get_rep_field(r, "territory"), axis=1)
nba["rep_region"]        = nba.apply(lambda r: get_rep_field(r, "region"),    axis=1)

# ── NBA decision logic ─────────────────────────────────────────────────────────
def decide_nba(row):
    if row.churn_risk > 0.6 and row.trx_recent > 0:
        return ("URGENT CALL", "Retention Risk",
                f"High churn risk ({row.churn_risk:.2f}) on active prescriber. Immediate visit required.")
    if row.hcp_segment == "At-Risk Churners":
        return ("URGENT CALL", "Retention Risk",
                "Segment flag: At-Risk Churner. Schedule retention visit this week.")
    if row.hcp_segment == "Priority Growers" and row.days_since_last_call > 30:
        return ("CALL", "Growth Opportunity",
                f"Priority Grower not contacted in {int(row.days_since_last_call)} days. Re-engage.")
    if row.hcp_segment == "Untapped Potential" and row.propensity_score > 0.5:
        return ("SAMPLE DROP", "Conversion Opportunity",
                f"High propensity ({row.propensity_score:.2f}) untapped HCP. Sample to seed prescribing.")
    if row.calls_90d >= 4:
        return ("EMAIL", "Fatigue Risk",
                f"Already contacted {int(row.calls_90d)}x in 90d. Switch to email channel.")
    if row.hcp_segment == "Sure Things":
        return ("MAINTAIN", "Quarterly Check-in",
                "Stable prescriber. Maintain relationship with light touch.")
    return ("ROUTINE CALL", "Standard Coverage",
            "Standard call cadence based on tier and territory plan.")

actions = nba.apply(decide_nba, axis=1, result_type="expand")
actions.columns = ["nba_action", "nba_category", "nba_reason"]
nba = pd.concat([nba, actions], axis=1)

# ── Color coding ───────────────────────────────────────────────────────────────
ACTION_COLOR = {
    "URGENT CALL":  "#EF4444",
    "CALL":         "#4A90E2",
    "SAMPLE DROP":  "#10B981",
    "EMAIL":        "#F59E0B",
    "MAINTAIN":     "#5A6B7F",
    "ROUTINE CALL": "#1E3A5F",
}
nba["nba_color"] = nba["nba_action"].map(ACTION_COLOR)

# ── Save ───────────────────────────────────────────────────────────────────────
out_path = os.path.join(OUT, "nba_master.csv")
nba.to_csv(out_path, index=False)
print(f"\nSaved: {out_path}")

# ── Print summary ──────────────────────────────────────────────────────────────
print(f"\nTotal rows: {len(nba)}")
print("\nAction counts:")
print(nba["nba_action"].value_counts().to_string())

print("\nTop 5 URGENT CALL rows:")
urgent = (nba[nba["nba_action"] == "URGENT CALL"]
          .sort_values("churn_risk", ascending=False)
          .head(5)[["hcp_name", "brand", "assigned_rep_name", "churn_risk", "nba_reason"]])
pd.set_option("display.max_colwidth", 80)
print(urgent.to_string(index=False))

import os
import pandas as pd
import numpy as np
from pulp import (LpProblem, LpMaximize, LpVariable, lpSum,
                  LpBinary, LpStatus, value, PULP_CBC_CMD)

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(BASE, "data")
OUT  = os.path.join(BASE, "outputs")
os.makedirs(OUT, exist_ok=True)

# ── Load base_table and filter to AUVELITY ────────────────────────────────────
base = pd.read_csv(os.path.join(DATA, "base_table.csv"))
df = base[base["brand"] == "AUVELITY"].copy().reset_index(drop=True)
print(f"AUVELITY HCPs in base_table: {len(df)}")

# Revenue proxy: market_potential_usd scaled by coverage_pct
df["revenue_potential"] = df["market_potential_usd"] * df["coverage_pct"]

# Objective weight: propensity * revenue_potential (normalised to [0,1])
rp_max = df["revenue_potential"].max()
df["obj_weight"] = df["propensity_score"] * (df["revenue_potential"] / rp_max)

# Existing calls per HCP from call_activity (already in base_table as calls_90d)
# Quarter cap = 4 calls per HCP; we allocate the REMAINING budget
df["calls_already"] = df["calls_90d"].clip(upper=4)
df["calls_remaining"] = (4 - df["calls_already"]).clip(lower=0)

# ── PuLP model ────────────────────────────────────────────────────────────────
prob = LpProblem("AUVELITY_Call_Plan", LpMaximize)

# x[i] = number of additional calls to schedule for HCP i (integer 0..remaining)
n = len(df)
x = [LpVariable(f"x_{i}", lowBound=0, upBound=int(df.loc[i, "calls_remaining"]),
                cat="Integer") for i in range(n)]

# Objective: maximise sum(obj_weight * x)
prob += lpSum(df.loc[i, "obj_weight"] * x[i] for i in range(n))

# Constraint 1: total calls <= 200 per quarter (budget)
prob += lpSum(x[i] for i in range(n)) <= 200

# Constraint 2: cap per HCP enforced by variable upper bound (already set above)
# Constraint 3: only call HCPs with propensity_score >= 0.1
for i in range(n):
    if df.loc[i, "propensity_score"] < 0.1:
        prob += x[i] == 0

# Solve
solver = PULP_CBC_CMD(msg=0)
prob.solve(solver)

print(f"Status: {LpStatus[prob.status]}")
print(f"Objective value: {value(prob.objective):.4f}")

# ── Build call plan output ────────────────────────────────────────────────────
df["planned_calls"] = [int(value(x[i]) or 0) for i in range(n)]
df["total_calls_quarter"] = df["calls_already"] + df["planned_calls"]

call_plan = df[[
    "npi", "hcp_name", "specialty", "state",
    "propensity_score", "churn_risk", "hcp_segment",
    "decile", "market_potential_usd", "revenue_potential",
    "coverage_pct", "formulary_status",
    "calls_90d", "calls_already", "calls_remaining",
    "planned_calls", "total_calls_quarter", "obj_weight"
]].copy()

call_plan = call_plan.sort_values("planned_calls", ascending=False)

out_path = os.path.join(OUT, "call_plan.csv")
call_plan.to_csv(out_path, index=False)
print(f"Saved: {out_path}")

# ── Summary ───────────────────────────────────────────────────────────────────
print(f"\nTotal HCPs targeted (planned_calls > 0): {(call_plan['planned_calls'] > 0).sum()}")
print(f"Total planned calls: {call_plan['planned_calls'].sum()}")
print(f"Total calls in quarter (existing + planned): {call_plan['total_calls_quarter'].sum()}")
print(f"\nTop 10 HCPs by planned calls:")
cols = ["npi", "hcp_name", "specialty", "decile", "propensity_score",
        "planned_calls", "total_calls_quarter", "hcp_segment"]
print(call_plan[cols].head(10).to_string(index=False))

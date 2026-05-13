import pandas as pd
import numpy as np
from faker import Faker
import random
import os

fake = Faker()
random.seed(42)
np.random.seed(42)

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(BASE, "data")
os.makedirs(DATA, exist_ok=True)

BRANDS = ["AUVELITY", "SUNOSI", "SYMBRAVO"]
SPECIALTIES = {"AUVELITY": "Psychiatry", "SUNOSI": "Sleep Medicine", "SYMBRAVO": "Neurology"}
N_HCP = 120
N_REP = 12       # 4 per brand
N_WEEKS = 24
OVERLAP_HCPs = 25

# ── HCP Master ────────────────────────────────────────────────────────────────
states = ["NY", "CA", "TX", "FL", "IL", "PA", "OH", "GA", "NC", "MA"]
hcps = []
for i in range(N_HCP):
    brand = BRANDS[i % 3]
    spec = SPECIALTIES[brand]
    hcps.append({
        "npi": 1000000000 + i,
        "hcp_name": fake.name(),
        "specialty": spec,
        "primary_brand": brand,
        "state": random.choice(states),
        "practice_type": random.choice(["Solo", "Group", "Hospital", "Academic"]),
        "years_practice": random.randint(2, 35),
        "is_overlap": 1 if i < OVERLAP_HCPs else 0,
        "phone": fake.phone_number(),
        "email": fake.email(),
    })
hcp_df = pd.DataFrame(hcps)
hcp_df.to_csv(os.path.join(DATA, "hcp_master.csv"), index=False)
print(f"hcp_master: {len(hcp_df)} rows")

# ── Rep Master ─────────────────────────────────────────────────────────────────
reps = []
for i in range(N_REP):
    brand = BRANDS[i // 4]
    reps.append({
        "rep_id": f"REP{i+1:03d}",
        "rep_name": fake.name(),
        "brand": brand,
        "territory": f"{brand[:3]}-T{(i % 4) + 1}",
        "region": random.choice(["Northeast", "Southeast", "Midwest", "West"]),
        "years_exp": random.randint(1, 15),
    })
rep_df = pd.DataFrame(reps)
rep_df.to_csv(os.path.join(DATA, "rep_master.csv"), index=False)
print(f"rep_master: {len(rep_df)} rows")

# ── Rx Data ───────────────────────────────────────────────────────────────────
weeks = pd.date_range("2024-01-01", periods=N_WEEKS, freq="W-MON")
rx_rows = []
for _, hcp in hcp_df.iterrows():
    brand_pool = [hcp["primary_brand"]]
    if hcp["is_overlap"]:
        brand_pool = random.sample(BRANDS, k=random.randint(2, 3))
    for brand in brand_pool:
        base_rx = random.randint(1, 25)
        trend = random.uniform(-0.05, 0.15)
        for w, week in enumerate(weeks):
            rx = max(0, int(base_rx * (1 + trend) ** w + np.random.normal(0, 2)))
            rx_rows.append({
                "npi": hcp["npi"],
                "brand": brand,
                "week": week.strftime("%Y-%m-%d"),
                "rx_count": rx,
                "trx": rx * random.randint(28, 90),
            })
rx_df = pd.DataFrame(rx_rows)
rx_df.to_csv(os.path.join(DATA, "rx_data.csv"), index=False)
print(f"rx_data: {len(rx_df)} rows")

# ── Call Activity ─────────────────────────────────────────────────────────────
call_rows = []
n_calls = 800
for _ in range(n_calls):
    hcp = hcp_df.sample(1).iloc[0]
    brand = hcp["primary_brand"]
    rep = rep_df[rep_df["brand"] == brand].sample(1).iloc[0]
    call_date = fake.date_between(start_date="-24w", end_date="today")
    call_rows.append({
        "call_id": f"CALL{len(call_rows)+1:05d}",
        "npi": hcp["npi"],
        "rep_id": rep["rep_id"],
        "brand": brand,
        "call_date": call_date.strftime("%Y-%m-%d"),
        "call_type": random.choice(["In-Person", "Virtual", "Phone"]),
        "samples_dropped": random.choice([0, 0, 1, 2, 4]),
        "detail_duration_min": random.randint(3, 20),
        "outcome": random.choice(["Interested", "Neutral", "Declined", "Follow-up"]),
    })
call_df = pd.DataFrame(call_rows)
call_df.to_csv(os.path.join(DATA, "call_activity.csv"), index=False)
print(f"call_activity: {len(call_df)} rows")

# ── Payer Coverage ────────────────────────────────────────────────────────────
payers = ["UHC", "Aetna", "BCBS", "Cigna", "Humana", "Medicare", "Medicaid"]
payer_rows = []
for _, hcp in hcp_df.iterrows():
    for brand in BRANDS:
        payer_rows.append({
            "npi": hcp["npi"],
            "brand": brand,
            "payer": random.choice(payers),
            "formulary_status": random.choice(["Preferred", "Non-Preferred", "PA Required", "Not Covered"]),
            "coverage_pct": round(random.uniform(0.3, 0.95), 2),
            "pa_required": random.choice([0, 1]),
        })
payer_df = pd.DataFrame(payer_rows)
payer_df.to_csv(os.path.join(DATA, "payer_coverage.csv"), index=False)
print(f"payer_coverage: {len(payer_df)} rows")

# ── HCP Potential ─────────────────────────────────────────────────────────────
potential_rows = []
for _, hcp in hcp_df.iterrows():
    for brand in BRANDS:
        potential_rows.append({
            "npi": hcp["npi"],
            "brand": brand,
            "decile": random.randint(1, 10),
            "total_patient_volume": random.randint(50, 800),
            "brand_eligible_patients": random.randint(10, 200),
            "competitor_share": round(random.uniform(0.1, 0.7), 2),
            "market_potential_usd": random.randint(10000, 500000),
        })
potential_df = pd.DataFrame(potential_rows)
potential_df.to_csv(os.path.join(DATA, "hcp_potential.csv"), index=False)
print(f"hcp_potential: {len(potential_df)} rows")

# ── Budget Constraints ────────────────────────────────────────────────────────
budget_rows = []
for brand in BRANDS:
    for region in ["Northeast", "Southeast", "Midwest", "West"]:
        budget_rows.append({
            "brand": brand,
            "region": region,
            "quarter": "Q1-2024",
            "call_budget": random.randint(150, 400),
            "sample_budget_units": random.randint(500, 2000),
            "travel_budget_usd": random.randint(20000, 80000),
        })
budget_df = pd.DataFrame(budget_rows)
budget_df.to_csv(os.path.join(DATA, "budget_constraints.csv"), index=False)
print(f"budget_constraints: {len(budget_df)} rows")

print("\nAll CSVs saved to data/")

import os
import pandas as pd
import numpy as np
from sklearn.preprocessing import LabelEncoder, StandardScaler
from sklearn.model_selection import train_test_split
from sklearn.metrics import classification_report
from xgboost import XGBClassifier
from sklearn.cluster import KMeans
import pickle

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(BASE, "data")
OUT  = os.path.join(BASE, "outputs")
os.makedirs(OUT, exist_ok=True)

# -- Load CSVs ----------------------------------------------------------------─
hcp      = pd.read_csv(os.path.join(DATA, "hcp_master.csv"))
rep      = pd.read_csv(os.path.join(DATA, "rep_master.csv"))
rx       = pd.read_csv(os.path.join(DATA, "rx_data.csv"))
calls    = pd.read_csv(os.path.join(DATA, "call_activity.csv"))
payer    = pd.read_csv(os.path.join(DATA, "payer_coverage.csv"))
pot      = pd.read_csv(os.path.join(DATA, "hcp_potential.csv"))
budget   = pd.read_csv(os.path.join(DATA, "budget_constraints.csv"))

BRANDS = ["AUVELITY", "SUNOSI", "SYMBRAVO"]

# -- Build Base Table ----------------------------------------------------------
# Cross hcp_master × 3 brands
brand_df = pd.DataFrame({"brand": BRANDS})
base = hcp.assign(key=1).merge(brand_df.assign(key=1), on="key").drop("key", axis=1)

# Join hcp_potential
base = base.merge(pot, on=["npi", "brand"], how="left")

# Join payer_coverage (first row per npi/brand)
payer_first = payer.drop_duplicates(subset=["npi", "brand"])
base = base.merge(payer_first[["npi", "brand", "formulary_status", "coverage_pct", "pa_required"]],
                  on=["npi", "brand"], how="left")

# Aggregate call_activity
calls["call_date"] = pd.to_datetime(calls["call_date"])
call_agg = (calls.groupby(["npi", "brand"])
            .agg(calls_90d=("call_id", "count"),
                 samples_90d=("samples_dropped", "sum"),
                 last_call_date=("call_date", "max"))
            .reset_index())
base = base.merge(call_agg, on=["npi", "brand"], how="left")

ref_date = pd.Timestamp("2024-06-17")
base["days_since_last_call"] = (ref_date - base["last_call_date"]).dt.days.fillna(999)

# Aggregate rx_data by week index
rx["week"] = pd.to_datetime(rx["week"])
weeks_sorted = sorted(rx["week"].unique())
week_idx = {w: i + 1 for i, w in enumerate(weeks_sorted)}  # 1..24 oldest→newest
rx["week_num"] = rx["week"].map(week_idx)

rx_recent = (rx[rx["week_num"] > 12]
             .groupby(["npi", "brand"])["rx_count"].sum()
             .reset_index().rename(columns={"rx_count": "trx_recent"}))
rx_prior  = (rx[rx["week_num"] <= 12]
             .groupby(["npi", "brand"])["rx_count"].sum()
             .reset_index().rename(columns={"rx_count": "trx_prior"}))

base = base.merge(rx_recent, on=["npi", "brand"], how="left")
base = base.merge(rx_prior,  on=["npi", "brand"], how="left")
base["trx_recent"] = base["trx_recent"].fillna(0)
base["trx_prior"]  = base["trx_prior"].fillna(0)
base["trx_trend"]  = (base["trx_recent"] - base["trx_prior"]) / base["trx_prior"].clip(lower=1)

# Fill remaining NaN
base = base.fillna(0)

# -- Encode Categoricals ------------------------------------------------------─
le_spec = LabelEncoder()
le_form = LabelEncoder()
base["specialty_enc"]  = le_spec.fit_transform(base["specialty"].astype(str))
base["formulary_enc"]  = le_form.fit_transform(base["formulary_status"].astype(str))

encoders = {"specialty": le_spec, "formulary_status": le_form}
with open(os.path.join(OUT, "encoders.pkl"), "wb") as f:
    pickle.dump(encoders, f)

# -- MODEL 1 — Propensity ------------------------------------------------------
print("\n-- PROPENSITY MODEL --")
prop_features = ["decile", "specialty_enc", "years_practice", "coverage_pct",
                 "pa_required", "calls_90d", "samples_90d", "trx_recent",
                 "market_potential_usd", "formulary_enc"]

base["prop_target"] = (base["trx_trend"] > 0).astype(int)

X_prop = base[prop_features]
y_prop = base["prop_target"]
X_tr, X_te, y_tr, y_te = train_test_split(X_prop, y_prop, test_size=0.2,
                                           random_state=42, stratify=y_prop)

prop_model = XGBClassifier(n_estimators=100, max_depth=4, learning_rate=0.1,
                            eval_metric="logloss", random_state=42,
                            use_label_encoder=False)
prop_model.fit(X_tr, y_tr)
y_pred_prop = prop_model.predict(X_te)
print(classification_report(y_te, y_pred_prop))

imp = pd.Series(prop_model.feature_importances_, index=prop_features).nlargest(5)
print("Top 5 feature importances:")
print(imp.to_string())

base["propensity_score"] = prop_model.predict_proba(X_prop)[:, 1]

# -- MODEL 2 — Churn Risk ------------------------------------------------------
print("\n-- CHURN MODEL --")
churn_features = ["trx_trend", "days_since_last_call", "calls_90d",
                  "competitor_share", "decile", "formulary_enc",
                  "coverage_pct", "samples_90d", "specialty_enc"]

base["churn_target"] = ((base["trx_trend"] < -0.2) &
                        (base["days_since_last_call"] > 45)).astype(int)

X_churn = base[churn_features]
y_churn = base["churn_target"]
X_tr2, X_te2, y_tr2, y_te2 = train_test_split(X_churn, y_churn, test_size=0.2,
                                                random_state=42, stratify=y_churn)

churn_model = XGBClassifier(n_estimators=100, max_depth=4, learning_rate=0.1,
                             eval_metric="logloss", scale_pos_weight=3,
                             random_state=42, use_label_encoder=False)
churn_model.fit(X_tr2, y_tr2)
y_pred_churn = churn_model.predict(X_te2)
print(classification_report(y_te2, y_pred_churn))

base["churn_risk"] = churn_model.predict_proba(X_churn)[:, 1]

# -- MODEL 3 — Segmentation ----------------------------------------------------
print("\n-- SEGMENTATION --")
seg_features = ["trx_recent", "competitor_share", "propensity_score",
                "churn_risk", "calls_90d", "market_potential_usd"]

scaler = StandardScaler()
X_seg = scaler.fit_transform(base[seg_features])

km = KMeans(n_clusters=5, random_state=42, n_init=10)
base["cluster"] = km.fit_predict(X_seg)

# Map clusters to business labels using cluster means
cmeans = base.groupby("cluster")[seg_features].mean()
labels = {}
remaining = set(range(5))

# Highest churn_risk → At-Risk Churners
c = cmeans["churn_risk"].idxmax()
labels[c] = "At-Risk Churners"; remaining.discard(c)

# Highest propensity_score → Priority Growers
c = cmeans.loc[list(remaining), "propensity_score"].idxmax()
labels[c] = "Priority Growers"; remaining.discard(c)

# Highest market_potential_usd + low trx_recent → Untapped Potential
scores = cmeans.loc[list(remaining), "market_potential_usd"] - cmeans.loc[list(remaining), "trx_recent"]
c = scores.idxmax()
labels[c] = "Untapped Potential"; remaining.discard(c)

# Highest trx_recent + low churn_risk → Sure Things
scores2 = cmeans.loc[list(remaining), "trx_recent"] - cmeans.loc[list(remaining), "churn_risk"]
c = scores2.idxmax()
labels[c] = "Sure Things"; remaining.discard(c)

# Remaining → Deprioritize
for c in remaining:
    labels[c] = "Deprioritize"

base["hcp_segment"] = base["cluster"].map(labels)

seg_summary = (base.groupby("hcp_segment")
               .agg(count=("npi", "count"),
                    mean_propensity=("propensity_score", "mean"),
                    mean_churn=("churn_risk", "mean"))
               .round(3))
print(seg_summary.to_string())

# -- Save base_table ----------------------------------------------------------─
out_path = os.path.join(DATA, "base_table.csv")
base.drop(columns=["prop_target", "churn_target", "cluster"], errors="ignore").to_csv(out_path, index=False)
print(f"\nSaved: {out_path}")

# -- Final Summary ------------------------------------------------------------─
print(f"\nbase_table shape: {base.shape}")
cols_show = ["npi", "hcp_name", "brand", "specialty", "decile",
             "propensity_score", "churn_risk", "hcp_segment"]
top5 = base.sort_values("propensity_score", ascending=False)[cols_show].head(5)
print("\nTop 5 by propensity_score:")
print(top5.to_string(index=False))

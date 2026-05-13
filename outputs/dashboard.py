import os
import pandas as pd
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.gridspec as gridspec
import seaborn as sns

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(BASE, "data")
OUT  = os.path.join(BASE, "outputs")
os.makedirs(OUT, exist_ok=True)

# ── Load data ─────────────────────────────────────────────────────────────────
base      = pd.read_csv(os.path.join(DATA, "base_table.csv"))
call_plan = pd.read_csv(os.path.join(OUT, "call_plan.csv"))
rx        = pd.read_csv(os.path.join(DATA, "rx_data.csv"))
calls     = pd.read_csv(os.path.join(DATA, "call_activity.csv"))
hcp       = pd.read_csv(os.path.join(DATA, "hcp_master.csv"))

BRANDS = ["AUVELITY", "SUNOSI", "SYMBRAVO"]
PALETTE = {"AUVELITY": "#1f77b4", "SUNOSI": "#ff7f0e", "SYMBRAVO": "#2ca02c"}
SEG_ORDER = ["Priority Growers", "Sure Things", "Untapped Potential",
             "At-Risk Churners", "Deprioritize"]

# ── NBA Feed — top 20 per brand ───────────────────────────────────────────────
nba_frames = []
for brand in BRANDS:
    sub = base[base["brand"] == brand].copy()
    sub["nba_score"] = (0.5 * sub["propensity_score"]
                        + 0.3 * (1 - sub["churn_risk"])
                        + 0.2 * (sub["decile"] / 10))
    top20 = sub.nlargest(20, "nba_score")[[
        "npi", "hcp_name", "brand", "specialty", "state",
        "decile", "propensity_score", "churn_risk", "hcp_segment", "nba_score"
    ]].copy()
    top20["rank"] = range(1, 21)
    nba_frames.append(top20)

nba_df = pd.concat(nba_frames, ignore_index=True)
nba_df.to_csv(os.path.join(OUT, "nba_feed.csv"), index=False)
print(f"Saved nba_feed.csv  ({len(nba_df)} rows)")

# ── Overlap Report ────────────────────────────────────────────────────────────
overlap_hcps = hcp[hcp["is_overlap"] == 1]["npi"].unique()
overlap_base = base[base["npi"].isin(overlap_hcps)].copy()

# Brands prescribed per HCP
brand_counts = (overlap_base.groupby("npi")
                .apply(lambda d: (d["trx_recent"] > 0).sum())
                .reset_index(name="brands_with_rx"))

overlap_report = (overlap_base.groupby("npi")
                  .agg(hcp_name=("hcp_name", "first"),
                       specialty=("specialty", "first"),
                       state=("state", "first"),
                       mean_propensity=("propensity_score", "mean"),
                       mean_churn=("churn_risk", "mean"),
                       total_trx_recent=("trx_recent", "sum"),
                       total_calls=("calls_90d", "sum"))
                  .reset_index()
                  .merge(brand_counts, on="npi"))

# Which brands has each HCP been targeted for
for brand in BRANDS:
    sub = overlap_base[overlap_base["brand"] == brand][["npi", "hcp_segment"]]
    overlap_report = overlap_report.merge(
        sub.rename(columns={"hcp_segment": f"seg_{brand}"}), on="npi", how="left")

overlap_report = overlap_report.sort_values("mean_propensity", ascending=False)
overlap_report.to_csv(os.path.join(OUT, "overlap_report.csv"), index=False)
print(f"Saved overlap_report.csv  ({len(overlap_report)} rows)")

# ── 6-Panel Dashboard ─────────────────────────────────────────────────────────
sns.set_theme(style="whitegrid", font_scale=0.9)
fig = plt.figure(figsize=(18, 14))
fig.suptitle("AXSome Therapeutics — Commercial Analytics Dashboard",
             fontsize=16, fontweight="bold", y=0.98)
gs = gridspec.GridSpec(2, 3, figure=fig, hspace=0.42, wspace=0.35)

# ── Panel 1: Segment distribution per brand (stacked bar) ────────────────────
ax1 = fig.add_subplot(gs[0, 0])
seg_counts = (base.groupby(["brand", "hcp_segment"])
              .size().reset_index(name="count"))
pivot = seg_counts.pivot(index="brand", columns="hcp_segment", values="count").fillna(0)
pivot = pivot.reindex(columns=[c for c in SEG_ORDER if c in pivot.columns])
pivot.plot(kind="bar", stacked=True, ax=ax1,
           colormap="tab10", edgecolor="white", linewidth=0.5)
ax1.set_title("HCP Segments by Brand")
ax1.set_xlabel("")
ax1.set_ylabel("HCP Count")
ax1.tick_params(axis="x", rotation=0)
ax1.legend(loc="upper right", fontsize=6, title="Segment", title_fontsize=7)

# ── Panel 2: Propensity vs Churn scatter (coloured by segment) ───────────────
ax2 = fig.add_subplot(gs[0, 1])
seg_colors = {
    "Priority Growers": "#2ca02c",
    "Sure Things": "#1f77b4",
    "Untapped Potential": "#ff7f0e",
    "At-Risk Churners": "#d62728",
    "Deprioritize": "#aec7e8",
}
for seg, grp in base.groupby("hcp_segment"):
    ax2.scatter(grp["propensity_score"], grp["churn_risk"],
                label=seg, alpha=0.6, s=20,
                color=seg_colors.get(seg, "grey"))
ax2.set_title("Propensity vs Churn Risk")
ax2.set_xlabel("Propensity Score")
ax2.set_ylabel("Churn Risk")
ax2.legend(fontsize=6, markerscale=1.5)

# ── Panel 3: Rx trend over 24 weeks (total TRx per brand) ────────────────────
ax3 = fig.add_subplot(gs[0, 2])
rx["week"] = pd.to_datetime(rx["week"])
rx_weekly = rx.groupby(["week", "brand"])["rx_count"].sum().reset_index()
for brand in BRANDS:
    sub = rx_weekly[rx_weekly["brand"] == brand].sort_values("week")
    ax3.plot(sub["week"], sub["rx_count"], label=brand,
             color=PALETTE[brand], linewidth=1.8)
ax3.set_title("Weekly TRx by Brand (24 Weeks)")
ax3.set_xlabel("")
ax3.set_ylabel("Rx Count")
ax3.legend(fontsize=8)
ax3.tick_params(axis="x", rotation=30)

# ── Panel 4: AUVELITY optimised call plan — calls by segment ─────────────────
ax4 = fig.add_subplot(gs[1, 0])
plan_seg = (call_plan[call_plan["planned_calls"] > 0]
            .groupby("hcp_segment")["planned_calls"].sum()
            .reset_index()
            .sort_values("planned_calls", ascending=False))
bars = ax4.barh(plan_seg["hcp_segment"], plan_seg["planned_calls"],
                color=[seg_colors.get(s, "grey") for s in plan_seg["hcp_segment"]])
ax4.bar_label(bars, padding=3, fontsize=8)
ax4.set_title("AUVELITY Optimised Calls\nby Segment (Quarter)")
ax4.set_xlabel("Planned Calls")

# ── Panel 5: NBA top 10 AUVELITY (horizontal bar by nba_score) ───────────────
ax5 = fig.add_subplot(gs[1, 1])
top10_auv = nba_df[nba_df["brand"] == "AUVELITY"].head(10).sort_values("nba_score")
ax5.barh(top10_auv["hcp_name"], top10_auv["nba_score"],
         color=PALETTE["AUVELITY"], alpha=0.8)
ax5.set_title("NBA Top 10 — AUVELITY")
ax5.set_xlabel("NBA Score")
ax5.tick_params(axis="y", labelsize=7)

# ── Panel 6: Overlap HCP — multi-brand propensity heatmap ────────────────────
ax6 = fig.add_subplot(gs[1, 2])
top_overlap = overlap_report.head(20)
heat_data = (base[base["npi"].isin(top_overlap["npi"])]
             .pivot_table(index="hcp_name", columns="brand",
                          values="propensity_score", aggfunc="mean")
             .fillna(0))
# Trim names
heat_data.index = [n[:20] for n in heat_data.index]
sns.heatmap(heat_data, ax=ax6, cmap="YlOrRd", annot=True, fmt=".2f",
            linewidths=0.4, cbar_kws={"shrink": 0.7}, annot_kws={"size": 6})
ax6.set_title("Multi-Brand Propensity\n(Top 20 Overlap HCPs)")
ax6.set_xlabel("")
ax6.set_ylabel("")
ax6.tick_params(axis="y", labelsize=6)
ax6.tick_params(axis="x", labelsize=8)

out_png = os.path.join(OUT, "dashboard.png")
fig.savefig(out_png, dpi=150, bbox_inches="tight")
plt.close()
print(f"Saved dashboard.png")

print("\nAll outputs saved:")
for f in ["nba_feed.csv", "overlap_report.csv", "dashboard.png"]:
    fp = os.path.join(OUT, f)
    size = os.path.getsize(fp)
    print(f"  {f}  ({size:,} bytes)")

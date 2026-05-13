import os, json, math
import pandas as pd
from datetime import date, timedelta
from urllib.parse import quote as urlquote

BASE     = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE, "data")
OUT_DIR  = os.path.join(BASE, "outputs")

# ── Load CSVs ──────────────────────────────────────────────────────────────────
nba     = pd.read_csv(os.path.join(OUT_DIR, "nba_master.csv")).fillna("")
reps_df = pd.read_csv(os.path.join(DATA_DIR, "rep_master.csv"))
overlap = pd.read_csv(os.path.join(OUT_DIR, "overlap_report.csv"))

ACTION_ORDER = ["URGENT CALL","CALL","SAMPLE DROP","EMAIL","MAINTAIN","ROUTINE CALL"]
ACTION_COLOR = {"URGENT CALL":"#EF4444","CALL":"#4A90E2","SAMPLE DROP":"#10B981",
                "EMAIL":"#F59E0B","MAINTAIN":"#5A6B7F","ROUTINE CALL":"#1E3A5F"}
BRAND_COLOR  = {"AUVELITY":"#4A90E2","SUNOSI":"#10B981","SYMBRAVO":"#F59E0B"}

# ── Rep workload ───────────────────────────────────────────────────────────────
rep_data = {}
for _, r in reps_df.iterrows():
    rid = r["rep_id"]
    rh  = nba[nba["assigned_rep_id"] == rid]
    urgents = (rh[rh["nba_action"] == "URGENT CALL"]
               .sort_values("churn_risk", ascending=False)
               .head(5)[["npi","hcp_name","brand","churn_risk","nba_reason"]]
               .to_dict("records"))
    rep_data[rid] = {
        "name": r["rep_name"], "brand": r["brand"],
        "territory": r["territory"], "region": r["region"],
        "total_hcps": int(len(rh)),
        "action_breakdown": {k: int(v) for k, v in rh["nba_action"].value_counts().to_dict().items()},
        "top_urgent": urgents,
    }

# ── KPIs ───────────────────────────────────────────────────────────────────────
kpis = {
    "total_brand_hcps": int(len(nba)),
    "urgent_count":     int((nba["nba_action"] == "URGENT CALL").sum()),
    "overlap_count":    int(len(overlap)),
    "avg_propensity":   round(float(nba["propensity_score"].mean()), 2),
}

# ── HCP list sorted by action priority ────────────────────────────────────────
nba["_rank"] = nba["nba_action"].map({a: i for i, a in enumerate(ACTION_ORDER)}).fillna(99)
nba_s = nba.sort_values(["_rank", "hcp_name"]).drop("_rank", axis=1)
for c in ["propensity_score","churn_risk","coverage_pct","market_potential_usd",
          "trx_recent","calls_90d","days_since_last_call","decile"]:
    if c in nba_s.columns:
        nba_s[c] = nba_s[c].apply(lambda v: None if (isinstance(v, float) and math.isnan(v)) else v)
hcp_list = nba_s.to_dict("records")

# ── Name → reps mapping ────────────────────────────────────────────────────────
name_to_reps = {}
for _, r in reps_df.iterrows():
    name_to_reps.setdefault(r["rep_name"], []).append(
        {"rep_id": r["rep_id"], "brand": r["brand"]}
    )

rep_names      = sorted(reps_df["rep_name"].tolist())
demo_names_str = " &middot; ".join(rep_names[:3])
datalist_opts  = "\n".join(f'        <option value="{n}">' for n in rep_names)

payload = json.dumps(
    {"hcps": hcp_list, "reps": rep_data, "kpis": kpis, "nameToReps": name_to_reps},
    default=str, ensure_ascii=False
)

today_str = date.today().strftime("%B %d, %Y")

# ── CSS (plain string — normal braces throughout) ──────────────────────────────
CSS = """
*,*::before,*::after{box-sizing:border-box;margin:0;padding:0}
:root{
  --navy:#0A2540;--slate:#1E3A5F;--accent:#4A90E2;
  --bg:#FFFFFF;--surface:#F8FAFC;--border:#E5E7EB;
  --text:#0A2540;--muted:#5A6B7F;
  --success:#10B981;--warn:#F59E0B;--danger:#EF4444;
  --radius:12px;--shadow:0 1px 4px rgba(0,0,0,.08),0 4px 16px rgba(0,0,0,.04);
}
body{font-family:'Inter',system-ui,sans-serif;background:var(--surface);color:var(--text);font-size:14px;line-height:1.5}

/* Screens */
.screen{display:none}

/* Login */
.login-wrap{min-height:100vh;display:flex;align-items:center;justify-content:center;background:var(--surface)}
.login-card{background:var(--bg);border:1px solid var(--border);border-radius:var(--radius);padding:44px 40px;max-width:480px;width:100%;box-shadow:var(--shadow);text-align:center}
.wordmark-lg{font-size:40px;font-weight:700;color:var(--navy);letter-spacing:-2px;margin-bottom:6px}
.login-subtitle{font-size:14px;color:var(--muted);margin-bottom:36px}
.form-group{text-align:left;margin-bottom:18px}
.form-label{display:block;font-size:11px;font-weight:600;color:var(--muted);text-transform:uppercase;letter-spacing:.5px;margin-bottom:6px}
.form-input,.form-select{width:100%;padding:10px 14px;font-family:inherit;font-size:14px;border:1.5px solid var(--border);border-radius:8px;color:var(--text);background:var(--surface);transition:border-color .15s}
.form-input:focus,.form-select:focus{outline:none;border-color:var(--accent);background:var(--bg)}
.form-select:disabled{opacity:.55;cursor:not-allowed}
.login-btn{width:100%;padding:13px;font-family:inherit;font-size:15px;font-weight:600;color:#fff;background:var(--navy);border:none;border-radius:8px;cursor:pointer;transition:background .15s,opacity .15s;margin-top:6px}
.login-btn:hover:not(:disabled){background:var(--slate)}
.login-btn:disabled{opacity:.4;cursor:not-allowed}
.login-error{color:var(--danger);font-size:12px;margin-top:10px;min-height:18px;font-weight:500}
.demo-hint{font-size:11px;color:var(--muted);margin-top:18px;padding-top:18px;border-top:1px solid var(--border)}

/* Sticky header (screens 2+3) */
.header{position:sticky;top:0;z-index:100;background:var(--bg);border-bottom:1px solid var(--border);height:72px;display:flex;align-items:center;padding:0 32px;gap:16px}
.wordmark{font-size:24px;font-weight:700;letter-spacing:-1px;color:var(--navy)}
.header-rep-info{font-size:14px;font-weight:600;color:var(--navy);flex:1;padding-left:8px}
.header-brand-text{font-size:13px;color:var(--muted)}
.switch-link{font-size:12px;font-weight:600;color:var(--accent);text-decoration:none;padding:4px 12px;border:1.5px solid var(--accent);border-radius:6px;margin-left:10px;transition:background .15s,color .15s}
.switch-link:hover{background:var(--accent);color:#fff}

/* Page */
.page{max-width:1400px;margin:0 auto;padding:24px}
.page-title{font-size:22px;font-weight:700;color:var(--navy);margin-bottom:20px}

/* KPI cards */
.kpi-card{background:var(--bg);border:1px solid var(--border);border-radius:var(--radius);padding:20px;box-shadow:var(--shadow)}
.kpi-label{font-size:11px;font-weight:600;color:var(--muted);text-transform:uppercase;letter-spacing:.5px;margin-bottom:6px}
.kpi-value{font-size:32px;font-weight:700;line-height:1}
.kpi-red{color:var(--danger)} .kpi-amber{color:var(--warn)} .kpi-blue{color:var(--accent)}
.list-kpi-strip{display:grid;grid-template-columns:repeat(3,1fr);gap:16px;margin-bottom:28px}

/* Action sections */
.action-section{border-left:4px solid transparent;padding-left:18px;margin-bottom:18px}
.action-section-header{display:flex;align-items:center;gap:10px;cursor:pointer;padding:10px 0;user-select:none}
.section-title{font-size:12px;font-weight:700;text-transform:uppercase;letter-spacing:.6px}
.section-badge{display:inline-block;padding:2px 10px;border-radius:999px;font-size:11px;font-weight:700;color:#fff}
.section-chevron{margin-left:auto;font-size:11px;color:var(--muted)}

/* HCP grid */
.hcp-grid{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;padding-bottom:16px}
.hcp-compact-card{background:var(--bg);border:1px solid var(--border);border-radius:10px;padding:14px 16px;cursor:pointer;transition:border-color .15s,box-shadow .15s}
.hcp-compact-card:hover{border-color:var(--accent);box-shadow:0 2px 10px rgba(74,144,226,.15)}
.hcp-card-name{font-size:13px;font-weight:600;color:var(--navy);margin-bottom:3px}
.hcp-card-meta{font-size:11px;color:var(--muted);margin-bottom:8px}
.hcp-card-stats{display:flex;gap:5px;flex-wrap:wrap}
.stat-chip{font-size:10px;font-weight:600;color:var(--slate);background:var(--surface);border:1px solid var(--border);border-radius:4px;padding:2px 7px}

/* Detail navigation */
.detail-topbar{display:flex;align-items:center;gap:16px;margin-bottom:20px}
.back-btn{padding:8px 16px;font-family:inherit;font-size:13px;font-weight:600;color:var(--slate);background:var(--bg);border:1.5px solid var(--border);border-radius:8px;cursor:pointer;transition:border-color .15s,color .15s}
.back-btn:hover{border-color:var(--accent);color:var(--accent)}
.detail-title-text{font-size:18px;font-weight:700;color:var(--navy)}

/* Take action bar */
.take-action-bar{background:var(--bg);border:1px solid var(--border);border-left:4px solid var(--accent);border-radius:var(--radius);padding:16px 22px;margin-bottom:20px;display:flex;align-items:center;gap:16px;flex-wrap:wrap;box-shadow:var(--shadow)}
.action-bar-label{font-size:11px;font-weight:700;text-transform:uppercase;letter-spacing:.6px;color:var(--muted);white-space:nowrap}
.action-bar-buttons{display:flex;gap:10px;flex-wrap:wrap}
.action-btn{display:inline-block;padding:9px 20px;border-radius:999px;font-size:13px;font-weight:600;color:#fff;text-decoration:none;transition:opacity .15s,transform .1s}
.action-btn:hover{opacity:.85;transform:translateY(-1px)}

/* HCP detail card (reused from original) */
.two-col{display:grid;grid-template-columns:60% 40%;gap:20px}
.card{background:var(--bg);border:1px solid var(--border);border-radius:var(--radius);padding:24px;box-shadow:var(--shadow)}
.card-header{font-size:11px;font-weight:700;color:var(--muted);text-transform:uppercase;letter-spacing:.8px;margin-bottom:16px}
.action-badge{display:inline-block;padding:8px 24px;border-radius:999px;font-size:20px;font-weight:700;color:#fff;margin-bottom:20px}
.info-grid{display:grid;grid-template-columns:1fr 1fr;gap:12px 24px;margin-bottom:18px}
.info-item label{display:block;font-size:10px;font-weight:600;color:var(--muted);text-transform:uppercase;letter-spacing:.5px;margin-bottom:2px}
.info-item span{font-size:14px;font-weight:500}
.reason-box{background:var(--surface);border-left:3px solid var(--accent);border-radius:6px;padding:12px 16px;font-style:italic;color:var(--slate);font-size:13px;margin-bottom:18px}
.rep-block{background:var(--surface);border-radius:8px;padding:14px 16px;margin-bottom:18px}
.rep-name{font-weight:600;font-size:14px;color:var(--navy)}
.rep-meta{font-size:12px;color:var(--muted);margin-top:2px}
.quick-stats{display:grid;grid-template-columns:repeat(3,1fr);gap:12px}
.stat-box{background:var(--surface);border-radius:8px;padding:12px;text-align:center}
.stat-val{font-size:22px;font-weight:700;color:var(--navy)}
.stat-lbl{font-size:10px;font-weight:600;color:var(--muted);text-transform:uppercase;letter-spacing:.4px;margin-top:2px}
.brand-badge{display:inline-block;padding:3px 12px;border-radius:999px;font-size:11px;font-weight:700;color:#fff;margin-bottom:14px}
.rep-total{font-size:40px;font-weight:700;color:var(--navy);line-height:1;margin-bottom:4px}
.rep-total-lbl{font-size:11px;color:var(--muted);text-transform:uppercase;letter-spacing:.5px;margin-bottom:18px}
.bar-chart{margin-bottom:20px}
.bar-row{display:flex;align-items:center;gap:10px;margin-bottom:7px}
.bar-label{width:100px;font-size:11px;font-weight:600;flex-shrink:0;text-align:right}
.bar-track{flex:1;background:#F1F5F9;border-radius:4px;height:16px;overflow:hidden}
.bar-fill{height:100%;border-radius:4px;transition:width .4s ease}
.bar-count{width:28px;font-size:11px;font-weight:600;color:var(--muted);text-align:right;flex-shrink:0}
.urgent-header{font-size:11px;font-weight:700;color:var(--danger);text-transform:uppercase;letter-spacing:.5px;margin-bottom:10px}
.urgent-item{display:flex;align-items:center;justify-content:space-between;padding:8px 10px;background:var(--surface);border-radius:6px;margin-bottom:6px;cursor:pointer;border:1px solid transparent;transition:border-color .15s,background .15s}
.urgent-item:hover{border-color:var(--danger);background:#FEF2F2}
.urgent-left{font-size:12px;font-weight:600}
.urgent-brand{font-size:10px;color:var(--muted)}
.urgent-risk{font-size:12px;font-weight:700;color:var(--danger)}

/* Fade */
.fade{animation:fadeIn .2s ease}
@keyframes fadeIn{from{opacity:.4}to{opacity:1}}

/* Footer */
.footer{text-align:center;padding:24px;font-size:11px;color:var(--muted);margin-top:24px;border-top:1px solid var(--border)}

/* Responsive */
@media(max-width:900px){
  .two-col{grid-template-columns:1fr}
  .hcp-grid{grid-template-columns:1fr}
  .list-kpi-strip{grid-template-columns:1fr}
  .header{padding:0 16px}
}
"""

# ── JavaScript (plain string — normal braces, no Python f-string) ──────────────
JS = r"""
<script>
let currentRepId   = null;
let currentBrand   = null;
let currentRepData = null;

// ── Routing ────────────────────────────────────────────────────────────────────
function showScreen(id) {
  ['screen-login','screen-list','screen-detail'].forEach(s => {
    document.getElementById(s).style.display = 'none';
  });
  document.getElementById(id).style.display = 'block';
  const hdr = document.getElementById('app-header');
  hdr.style.display = (id === 'screen-login') ? 'none' : 'flex';
  if (id !== 'screen-detail') window.scrollTo(0,0);
}

function switchRep() {
  currentRepId = currentBrand = currentRepData = null;
  document.getElementById('login-name').value = '';
  const bs = document.getElementById('login-brand');
  bs.innerHTML = '<option>Type a valid rep name first</option>';
  bs.disabled = true;
  document.getElementById('login-btn').disabled = true;
  document.getElementById('login-error').textContent = '';
  showScreen('screen-login');
}

// ── Login ──────────────────────────────────────────────────────────────────────
function handleNameInput() {
  const name    = document.getElementById('login-name').value.trim();
  const bs      = document.getElementById('login-brand');
  const matches = DATA.nameToReps[name];
  bs.innerHTML  = '';
  if (matches && matches.length > 0) {
    bs.disabled = false;
    matches.forEach(m => {
      const opt = document.createElement('option');
      opt.value = m.rep_id;
      opt.textContent = m.brand;
      bs.appendChild(opt);
    });
  } else {
    bs.disabled = true;
    bs.innerHTML = '<option>Type a valid rep name first</option>';
  }
  document.getElementById('login-error').textContent = '';
  validateLoginBtn();
}

function validateLoginBtn() {
  const name = document.getElementById('login-name').value.trim();
  const bs   = document.getElementById('login-brand');
  document.getElementById('login-btn').disabled = !name || bs.disabled;
}

function handleLogin() {
  const name  = document.getElementById('login-name').value.trim();
  const bs    = document.getElementById('login-brand');
  const repId = bs.value;
  const brand = bs.options[bs.selectedIndex].textContent;
  if (!DATA.reps[repId]) {
    document.getElementById('login-error').textContent = 'Rep not found for that brand';
    return;
  }
  currentRepId   = repId;
  currentBrand   = brand;
  currentRepData = DATA.reps[repId];
  document.getElementById('header-rep-info').textContent  = currentRepData.name;
  document.getElementById('header-brand-text').textContent = '| ' + brand;
  renderList(repId, brand);
  showScreen('screen-list');
}

// ── Screen 2: HCP list grouped by action ──────────────────────────────────────
function renderList(repId, brand) {
  const mine = DATA.hcps.filter(h => h.assigned_rep_id === repId && h.brand === brand);
  const urgN  = mine.filter(h => h.nba_action === 'URGENT CALL').length;
  const avgP  = mine.length ? (mine.reduce((s,h) => s + (Number(h.propensity_score)||0), 0) / mine.length) : 0;
  document.getElementById('list-kpi-total').textContent  = mine.length;
  document.getElementById('list-kpi-urgent').textContent = urgN;
  document.getElementById('list-kpi-prop').textContent   = avgP.toFixed(2);

  const container = document.getElementById('hcp-sections');
  container.innerHTML = '';

  ACTION_ORDER.forEach(action => {
    const group = mine.filter(h => h.nba_action === action);
    if (group.length === 0) return;
    const color   = ACTION_COLOR[action];
    const secId   = 'sec-' + action.replace(/\s+/g,'-');
    const cards   = group.map(hcp => {
      const gIdx = DATA.hcps.findIndex(h => String(h.npi) === String(hcp.npi) && h.brand === hcp.brand);
      return `<div class="hcp-compact-card" onclick="goToDetail(${gIdx})">
        <div class="hcp-card-name">${hcp.hcp_name}</div>
        <div class="hcp-card-meta">${hcp.specialty} &middot; Decile ${Math.round(hcp.decile||0)} &middot; ${hcp.state}</div>
        <div class="hcp-card-stats">
          <span class="stat-chip">Prop ${Number(hcp.propensity_score).toFixed(2)}</span>
          <span class="stat-chip">Churn ${Number(hcp.churn_risk).toFixed(2)}</span>
          <span class="stat-chip">Calls ${Math.round(hcp.calls_90d||0)}</span>
        </div>
      </div>`;
    }).join('');

    container.innerHTML += `
      <div class="action-section" style="border-left-color:${color}">
        <div class="action-section-header" onclick="toggleSection('${secId}')">
          <span class="section-title" style="color:${color}">${action}</span>
          <span class="section-badge" style="background:${color}">${group.length}</span>
          <span class="section-chevron" id="chev-${secId}">&#9660;</span>
        </div>
        <div class="section-body" id="${secId}">
          <div class="hcp-grid">${cards}</div>
        </div>
      </div>`;
  });
}

function toggleSection(id) {
  const body = document.getElementById(id);
  const chev = document.getElementById('chev-' + id);
  const open = body.style.display !== 'none';
  body.style.display = open ? 'none' : 'block';
  chev.innerHTML = open ? '&#9654;' : '&#9660;';
}

// ── Screen 3: HCP detail ───────────────────────────────────────────────────────
function goToDetail(idx) {
  const hcp = DATA.hcps[idx];
  renderHCP(hcp);
  renderRep(hcp.assigned_rep_id);
  renderActionButtons(hcp);
  document.getElementById('detail-title').textContent = hcp.hcp_name + ' — ' + hcp.brand;
  showScreen('screen-detail');
  window.scrollTo(0,0);
}

function renderHCP(hcp) {
  const badge = document.getElementById('action-badge');
  badge.textContent  = hcp.nba_action || '—';
  badge.style.background = ACTION_COLOR[hcp.nba_action] || '#888';
  document.getElementById('f-name').textContent   = hcp.hcp_name    || '—';
  document.getElementById('f-spec').textContent   = hcp.specialty   || '—';
  document.getElementById('f-decile').textContent = hcp.decile      || '—';
  document.getElementById('f-state').textContent  = hcp.state       || '—';
  document.getElementById('f-brand').textContent  = hcp.brand       || '—';
  document.getElementById('f-seg').textContent    = hcp.hcp_segment || '—';
  document.getElementById('f-prop').textContent   = Number(hcp.propensity_score).toFixed(2);
  document.getElementById('f-churn').textContent  = Number(hcp.churn_risk).toFixed(2);
  document.getElementById('f-reason').textContent = hcp.nba_reason  || '—';
  const rep = DATA.reps[hcp.assigned_rep_id];
  if (rep) {
    document.getElementById('f-rep-name').textContent = 'Assigned to: ' + rep.name;
    document.getElementById('f-rep-meta').textContent = 'Territory: ' + rep.territory + ' | Region: ' + rep.region;
  }
  document.getElementById('f-calls').textContent = hcp.calls_90d != null ? Math.round(hcp.calls_90d) : '—';
  document.getElementById('f-days').textContent  = hcp.days_since_last_call != null ? Math.round(hcp.days_since_last_call) : '—';
  document.getElementById('f-cov').textContent   = hcp.coverage_pct ? (Number(hcp.coverage_pct)*100).toFixed(0)+'%' : '—';
  addFade('hcp-card');
}

function renderRep(repId) {
  const rep = DATA.reps[repId];
  if (!rep) return;
  document.getElementById('rep-card-header').textContent = 'Rep Workload: ' + rep.name;
  const bb = document.getElementById('rep-brand-badge');
  bb.textContent = rep.brand;
  bb.style.background = BRAND_COLOR[rep.brand] || '#888';
  document.getElementById('rep-total-num').textContent = rep.total_hcps;
  const maxC = Math.max(...Object.values(rep.action_breakdown).concat([1]));
  const bars = document.getElementById('rep-bars');
  bars.innerHTML = '';
  ACTION_ORDER.forEach(action => {
    const cnt = rep.action_breakdown[action] || 0;
    const w   = Math.round((cnt / maxC) * 100);
    bars.innerHTML += `<div class="bar-row">
      <div class="bar-label">${action}</div>
      <div class="bar-track"><div class="bar-fill" style="width:${w}%;background:${ACTION_COLOR[action]}"></div></div>
      <div class="bar-count">${cnt}</div>
    </div>`;
  });
  const urgEl = document.getElementById('rep-urgent-list');
  urgEl.innerHTML = '';
  if (!rep.top_urgent || !rep.top_urgent.length) {
    urgEl.innerHTML = '<div style="font-size:12px;color:var(--muted);padding:6px 0">No urgent items.</div>';
  } else {
    rep.top_urgent.forEach(u => {
      const idx = DATA.hcps.findIndex(h => String(h.npi) === String(u.npi) && h.brand === u.brand);
      urgEl.innerHTML += `<div class="urgent-item" onclick="goToDetail(${idx})">
        <div><div class="urgent-left">${u.hcp_name}</div><div class="urgent-brand">${u.brand}</div></div>
        <div class="urgent-risk">Risk: ${Number(u.churn_risk).toFixed(2)}</div>
      </div>`;
    });
  }
  addFade('rep-card');
}

// ── Action buttons ─────────────────────────────────────────────────────────────
function calStr(d) {
  return d.toISOString().replace(/[-:]/g,'').split('.')[0]+'Z';
}
function buildCalLink(hcp, rep) {
  const s = new Date(); s.setDate(s.getDate()+90); s.setHours(14,0,0,0);
  const e = new Date(s); e.setMinutes(e.getMinutes()+30);
  const text    = encodeURIComponent('Follow-up: Dr. '+hcp.hcp_name+' ('+hcp.brand+')');
  const details = encodeURIComponent('Scheduled follow-up per NBA recommendation. Reason: '+hcp.nba_reason);
  const loc     = encodeURIComponent('Phone: '+hcp.phone);
  return 'https://calendar.google.com/calendar/render?action=TEMPLATE'
    +'&text='+text+'&dates='+calStr(s)+'/'+calStr(e)+'&details='+details+'&location='+loc;
}

function renderActionButtons(hcp) {
  const rep   = DATA.reps[hcp.assigned_rep_id] || {name:'Rep'};
  const color = ACTION_COLOR[hcp.nba_action] || '#888';
  const ln    = hcp.hcp_name.trim().split(' ').pop();
  const bar   = document.getElementById('take-action-bar');
  let btns    = '';

  if (hcp.nba_action === 'URGENT CALL' || hcp.nba_action === 'CALL') {
    const tel  = 'tel:'+hcp.phone;
    const subj = encodeURIComponent('Following up on our conversation — '+hcp.brand);
    const body = encodeURIComponent(
      'Dear Dr. '+ln+',\n\n'
      +'Thank you for your time today. As discussed, I wanted to follow up regarding '
      +hcp.brand+' and how it may benefit your patients with [condition].\n\n'
      +'Please let me know if you would like additional clinical information or samples.\n\n'
      +'Best regards,\n'+rep.name+'\nAxsome Therapeutics');
    btns = `<a href="${tel}" class="action-btn" style="background:${color}">&#128222; Call now</a>`
         + `<a href="mailto:${hcp.email}?subject=${subj}&body=${body}" class="action-btn" style="background:${color}">&#128231; Send follow-up email</a>`;

  } else if (hcp.nba_action === 'EMAIL') {
    const subj = encodeURIComponent(hcp.brand+' clinical update for your practice');
    const body = encodeURIComponent(
      'Dear Dr. '+ln+',\n\n'
      +'I wanted to share a brief clinical update on '+hcp.brand
      +' that may be relevant for your practice. I’d be happy to schedule '
      +'a brief virtual conversation at your convenience.\n\nBest regards,\n'+rep.name);
    btns = `<a href="mailto:${hcp.email}?subject=${subj}&body=${body}" class="action-btn" style="background:${color}">&#128231; Open email draft</a>`;

  } else if (hcp.nba_action === 'SAMPLE DROP') {
    const cs = encodeURIComponent('Sample request — '+hcp.brand+' — NPI '+hcp.npi);
    const cb = encodeURIComponent(
      'Please arrange sample delivery for:\nHCP: Dr. '+hcp.hcp_name
      +'\nSpecialty: '+hcp.specialty+'\nNPI: '+hcp.npi
      +'\nBrand: '+hcp.brand+'\nRequested by: '+rep.name);
    btns = `<a href="mailto:samples@axsome.com?subject=${cs}&body=${cb}" class="action-btn" style="background:${color}">&#128230; Request sample drop</a>`
         + `<a href="mailto:${hcp.email}" class="action-btn" style="background:${color}">&#128231; Notify HCP</a>`;

  } else if (hcp.nba_action === 'MAINTAIN') {
    btns = `<a href="${buildCalLink(hcp,rep)}" target="_blank" class="action-btn" style="background:${color}">&#128197; Schedule next contact (90 days)</a>`;

  } else {
    const tel  = 'tel:'+hcp.phone;
    const subj = encodeURIComponent('Following up — '+hcp.brand);
    const body = encodeURIComponent(
      'Dear Dr. '+ln+',\n\n'
      +'I hope this finds you well. I wanted to reach out about '
      +hcp.brand+' and its potential for your patients.\n\nBest regards,\n'+rep.name);
    btns = `<a href="${tel}" class="action-btn" style="background:${color}">&#128222; Call</a>`
         + `<a href="mailto:${hcp.email}?subject=${subj}&body=${body}" class="action-btn" style="background:${color}">&#128231; Email</a>`;
  }
  bar.innerHTML = `<div class="action-bar-label">Take Action</div><div class="action-bar-buttons">${btns}</div>`;
  bar.style.borderLeftColor = color;
}

function addFade(id) {
  const el = document.getElementById(id);
  el.classList.remove('fade'); void el.offsetWidth; el.classList.add('fade');
}
</script>
"""

# ── Assemble HTML ──────────────────────────────────────────────────────────────
data_block = f"""<script>
const DATA         = {payload};
const ACTION_ORDER = {json.dumps(ACTION_ORDER)};
const ACTION_COLOR = {json.dumps(ACTION_COLOR)};
const BRAND_COLOR  = {json.dumps(BRAND_COLOR)};
</script>"""

html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Axsome NBA Portal</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet">
<style>{CSS}</style>
</head>
<body>

<!-- ═══ SCREEN 1: LOGIN ═══ -->
<div id="screen-login" class="screen" style="display:block">
  <div class="login-wrap">
    <div class="login-card">
      <div class="wordmark-lg">axsome</div>
      <div class="login-subtitle">Next Best Action &mdash; Rep Portal</div>
      <div class="form-group">
        <label class="form-label">Enter your name</label>
        <input type="text" id="login-name" class="form-input"
               placeholder="Start typing your name&hellip;"
               list="rep-names-list" oninput="handleNameInput()" autocomplete="off">
        <datalist id="rep-names-list">
{datalist_opts}
        </datalist>
      </div>
      <div class="form-group">
        <label class="form-label">Select Brand</label>
        <select id="login-brand" class="form-select" disabled onchange="validateLoginBtn()">
          <option>Type a valid rep name first</option>
        </select>
      </div>
      <button id="login-btn" class="login-btn" disabled onclick="handleLogin()">View My HCPs</button>
      <div id="login-error" class="login-error"></div>
      <div class="demo-hint">Demo names: {demo_names_str}</div>
    </div>
  </div>
</div>

<!-- ═══ SHARED STICKY HEADER (screens 2 + 3) ═══ -->
<div class="header" id="app-header" style="display:none">
  <div class="wordmark">axsome</div>
  <div class="header-rep-info" id="header-rep-info"></div>
  <span class="header-brand-text" id="header-brand-text"></span>
  <a href="#" class="switch-link" onclick="switchRep();return false;">Switch</a>
</div>

<!-- ═══ SCREEN 2: HCP LIST ═══ -->
<div id="screen-list" class="screen">
  <div class="page">
    <h1 class="page-title">Your HCPs &mdash; Grouped by Next Best Action</h1>
    <div class="list-kpi-strip">
      <div class="kpi-card"><div class="kpi-label">Total HCPs Assigned</div><div class="kpi-value kpi-blue" id="list-kpi-total">&mdash;</div></div>
      <div class="kpi-card"><div class="kpi-label">Urgent Calls</div><div class="kpi-value kpi-red" id="list-kpi-urgent">&mdash;</div></div>
      <div class="kpi-card"><div class="kpi-label">Avg Propensity</div><div class="kpi-value" id="list-kpi-prop">&mdash;</div></div>
    </div>
    <div id="hcp-sections"></div>
  </div>
</div>

<!-- ═══ SCREEN 3: HCP DETAIL ═══ -->
<div id="screen-detail" class="screen">
  <div class="page">
    <div class="detail-topbar">
      <button class="back-btn" onclick="showScreen('screen-list')">&#8592; Back to my list</button>
      <span id="detail-title" class="detail-title-text"></span>
    </div>
    <div id="take-action-bar" class="take-action-bar"></div>
    <div class="two-col">
      <div class="card fade" id="hcp-card">
        <div class="card-header">Recommended Action</div>
        <div id="action-badge" class="action-badge">&mdash;</div>
        <div class="info-grid">
          <div class="info-item"><label>HCP Name</label><span id="f-name">&mdash;</span></div>
          <div class="info-item"><label>Specialty</label><span id="f-spec">&mdash;</span></div>
          <div class="info-item"><label>Decile</label><span id="f-decile">&mdash;</span></div>
          <div class="info-item"><label>State</label><span id="f-state">&mdash;</span></div>
          <div class="info-item"><label>Brand</label><span id="f-brand">&mdash;</span></div>
          <div class="info-item"><label>Segment</label><span id="f-seg">&mdash;</span></div>
          <div class="info-item"><label>Propensity Score</label><span id="f-prop">&mdash;</span></div>
          <div class="info-item"><label>Churn Risk</label><span id="f-churn">&mdash;</span></div>
        </div>
        <div class="reason-box" id="f-reason">&mdash;</div>
        <div class="rep-block">
          <div class="rep-name" id="f-rep-name">&mdash;</div>
          <div class="rep-meta" id="f-rep-meta">&mdash;</div>
        </div>
        <div class="quick-stats">
          <div class="stat-box"><div class="stat-val" id="f-calls">&mdash;</div><div class="stat-lbl">Calls (90d)</div></div>
          <div class="stat-box"><div class="stat-val" id="f-days">&mdash;</div><div class="stat-lbl">Days Since Call</div></div>
          <div class="stat-box"><div class="stat-val" id="f-cov">&mdash;</div><div class="stat-lbl">Coverage %</div></div>
        </div>
      </div>
      <div class="card fade" id="rep-card">
        <div class="card-header" id="rep-card-header">Rep Workload</div>
        <div id="rep-brand-badge" class="brand-badge">&mdash;</div>
        <div class="rep-total" id="rep-total-num">&mdash;</div>
        <div class="rep-total-lbl">Total HCPs Assigned</div>
        <div class="bar-chart" id="rep-bars"></div>
        <div class="urgent-header">Top Urgent Items</div>
        <div id="rep-urgent-list"></div>
      </div>
    </div>
  </div>
</div>

<footer class="footer">Generated {today_str} &nbsp;|&nbsp; Axsome Therapeutics Commercial Analytics &nbsp;|&nbsp; Demo / MVP</footer>

{data_block}
""" + JS + "</body></html>"

# ── Save ───────────────────────────────────────────────────────────────────────
out_path = os.path.join(OUT_DIR, "dashboard.html")
with open(out_path, "w", encoding="utf-8") as f:
    f.write(html)

size_kb = os.path.getsize(out_path) / 1024
print(f"Saved:   {out_path}")
print(f"Size:    {size_kb:.1f} KB")
print(f"Records: {len(hcp_list)} HCP entries embedded")

# ── Sample links ───────────────────────────────────────────────────────────────
print("\nSample links generated:")
for action, label in [("URGENT CALL", "URGENT CALL"), ("EMAIL", "EMAIL"), ("MAINTAIN", "MAINTAIN")]:
    row = nba_s[nba_s["nba_action"] == action]
    if len(row) == 0:
        continue
    h   = row.iloc[0]
    rid = str(h["assigned_rep_id"])
    rd  = rep_data.get(rid, {})
    rn  = rd.get("name", "Rep")
    ln  = str(h["hcp_name"]).strip().split()[-1]
    br  = h["brand"]

    if action == "URGENT CALL":
        tel = f"tel:{h['phone']}"
        subj = urlquote(f"Following up on our conversation — {br}")
        body = urlquote(f"Dear Dr. {ln},\n\nThank you for your time. Best regards,\n{rn}\nAxsome Therapeutics")
        mailto = f"mailto:{h['email']}?subject={subj}&body={body}"
        print(f"\n  [URGENT CALL] tel:   {tel}")
        print(f"  [URGENT CALL] mailto: {mailto[:90]}...")
    elif action == "EMAIL":
        subj = urlquote(f"{br} clinical update for your practice")
        body = urlquote(f"Dear Dr. {ln},\n\nBrief update on {br}.\n\nBest regards,\n{rn}")
        mailto = f"mailto:{h['email']}?subject={subj}&body={body}"
        print(f"\n  [EMAIL] mailto: {mailto[:90]}...")
    elif action == "MAINTAIN":
        future = date.today() + timedelta(days=90)
        ds = future.strftime("%Y%m%d") + "T140000Z"
        de = future.strftime("%Y%m%d") + "T143000Z"
        text    = urlquote(f"Follow-up: Dr. {h['hcp_name']} ({br})")
        details = urlquote(f"NBA: {h['nba_reason']}")
        cal = f"https://calendar.google.com/calendar/render?action=TEMPLATE&text={text}&dates={ds}/{de}&details={details}"
        print(f"\n  [MAINTAIN] calendar: {cal[:90]}...")

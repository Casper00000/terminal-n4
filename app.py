# Mon terminal de trading v2 - 100 % gratuit
# Installation : pip install streamlit yfinance plotly pandas numpy scipy feedparser requests
# Lancement    : streamlit run app.py

import io
import re
import json
import math
import html as H
import datetime as dt
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import requests
import feedparser
import streamlit as st
import streamlit.components.v1 as components
import yfinance as yf
import plotly.graph_objects as go
from scipy.stats import norm

st.set_page_config(page_title="Mon terminal", layout="wide")
UA = {"User-Agent": "Mozilla/5.0"}
TZ = ZoneInfo("Europe/Paris")
NY = ZoneInfo("America/New_York")

JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
        "septembre", "octobre", "novembre", "décembre"]
MOIS_C = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août",
          "sept.", "oct.", "nov.", "déc."]


# =====================================================================
# Utilitaires
# =====================================================================
def fr(x, d=2):
    return f"{x:,.{d}f}".replace(",", "\u202f").replace(".", ",")


def fr_signed(x, d=2):
    return ("+" if x >= 0 else "\u2212") + fr(abs(x), d)


def auto(sec):
    """Rafraîchit un bloc toutes les `sec` secondes (si Streamlit récent)."""
    f = getattr(st, "fragment", None)
    return f(run_every=sec) if f else (lambda fn: fn)


@st.cache_data(ttl=60, show_spinner=False)
def quotes(tickers):
    df = yf.download(list(tickers), period="10d", interval="1d",
                     auto_adjust=True, progress=False)["Close"]
    out = {}
    for t in tickers:
        if t in df.columns:
            s = df[t].dropna()
            if len(s) >= 2:
                out[t] = (float(s.iloc[-1]), float(s.iloc[-2]))
    return out


# =====================================================================
# 1. Bandeau défilant
# =====================================================================
TICKER = [
    ("DXY", "DX-Y.NYB", 2), ("Euro Stoxx 50", "^STOXX50E", 2), ("US 100", "^NDX", 1),
    ("S&P 500", "^GSPC", 1), ("Dow Jones", "^DJI", 1), ("EUR/USD", "EURUSD=X", 5),
    ("GBP/USD", "GBPUSD=X", 5), ("Bitcoin", "BTC-USD", 0), ("Ethereum", "ETH-USD", 1),
    ("Gold", "GC=F", 1), ("Silver", "SI=F", 3),
]

TICKER_TPL = """
<style>
body{margin:0;font-family:-apple-system,Segoe UI,Roboto,Arial,sans-serif}
.wrap{position:relative;overflow:hidden;white-space:nowrap;border-radius:10px;background:#131722;border:1px solid #2a2e39}
.tag{position:absolute;left:0;top:0;bottom:0;z-index:2;display:flex;align-items:center;padding:0 14px;background:#131722;color:#8d93a6;font-weight:700;font-size:13px;border-right:1px solid #2a2e39}
.track{display:inline-flex;animation:sc 75s linear infinite}
.wrap:hover .track{animation-play-state:paused}
.it{display:inline-flex;flex-direction:column;padding:9px 24px 9px 24px;border-right:1px solid #2a2e39;min-width:140px}
.n{color:#d1d4dc;font-size:13px;font-weight:600}
.p{color:#fff;font-size:18px;font-weight:700;margin-top:2px}
.c{font-size:13px;font-weight:600;margin-top:1px}
@keyframes sc{from{transform:translateX(0)}to{transform:translateX(-50%)}}
</style>
<div class="wrap"><div class="tag" title="Variation sur 1 jour">1D</div><div class="track">__ITEMS____ITEMS__</div></div>
"""


def ticker_html(q):
    items = ""
    for nom, tk, dec in TICKER:
        if tk not in q:
            continue
        last, prev = q[tk]
        ch = last - prev
        pct = ch / prev * 100
        col = "#26a69a" if ch >= 0 else "#ef5350"
        items += (f'<div class="it"><span class="n">{H.escape(nom)}</span>'
                  f'<span class="p">{fr(last, dec)}</span>'
                  f'<span class="c" style="color:{col}">{fr_signed(ch, dec)} ({fr_signed(pct, 2)}%)</span></div>')
    return TICKER_TPL.replace("__ITEMS__", items)


# =====================================================================
# 2. Horloges + séances (style ForexFactory / capture)
# =====================================================================
CLOCKS = [("NEW YORK", "America/New_York"), ("LONDON", "Europe/London"),
          ("TOKYO", "Asia/Tokyo"), ("SYDNEY", "Australia/Sydney")]
# Heures d'ouverture des bourses locales
SESS = [
    ("Sydney", "Australia/Sydney", dt.time(10, 0), dt.time(16, 0)),
    ("Tokyo", "Asia/Tokyo", dt.time(9, 0), dt.time(15, 30)),
    ("Londres", "Europe/London", dt.time(8, 0), dt.time(16, 30)),
    ("New York", "America/New_York", dt.time(9, 30), dt.time(16, 0)),
]
SESS_COL = {"Sydney": "#1f7a6e", "Tokyo": "#8e2f5c", "Londres": "#3d4c94", "New York": "#8f5a12"}


def segments():
    today = dt.datetime.now(TZ).date()
    midnight = dt.datetime.combine(today, dt.time(0), tzinfo=TZ)
    res = {}
    for nom, tz, o, c in SESS:
        z = ZoneInfo(tz)
        segs = []
        for k in (-1, 0, 1):
            d = today + dt.timedelta(days=k)
            if d.weekday() >= 5:
                continue
            a = dt.datetime.combine(d, o, tzinfo=z).astimezone(TZ)
            b = dt.datetime.combine(d, c, tzinfo=z).astimezone(TZ)
            s = (a - midnight).total_seconds() / 60
            e = (b - midnight).total_seconds() / 60
            s2, e2 = max(s, 0), min(e, 1440)
            if e2 > s2:
                segs.append([round(s2), round(e2)])
        res[nom] = segs
    return res


SESS_TPL = """
<style>
body{margin:0;font-family:Arial,Helvetica,sans-serif;color:#eee}
.clocks{background:#1c1c1c;border-top:1px solid #666;border-bottom:1px solid #c8c8c8;display:flex;justify-content:space-around;padding:12px 6px;margin-bottom:12px}
.cl{text-align:center}
.cl .t{color:#d0d6dc;font-weight:700;font-size:15px}
.cl .h{color:#ff2a2a;font-weight:700;font-size:25px;margin-top:6px}
.card{background:#1b1b1d;border-radius:20px;padding:16px 18px;border:1px solid #2a2a2e}
.hd{display:flex;justify-content:space-between;color:#9a9aa2;font-size:14px;margin-bottom:10px}
.row{display:flex;align-items:center;gap:10px;margin:11px 0}
.lab{width:78px;font-weight:700;font-size:14px}
.tr{position:relative;flex:1;height:14px;background:#2b2b2e;border-radius:7px}
.sg{position:absolute;top:0;height:14px;border-radius:7px}
.now{position:absolute;top:-6px;width:2px;height:26px;background:#fff}
.st{width:56px;text-align:right;font-size:13px;font-weight:700}
.ax{position:relative;height:18px;margin-left:88px;margin-right:66px;color:#9a9aa2;font-size:12px}
.ax span{position:absolute;transform:translateX(-50%)}
</style>
<div class="clocks" id="clocks"></div>
<div class="card"><div class="hd"><span>Séances du jour</span><span>heure de Paris</span></div>
<div id="rows"></div><div class="ax" id="ax"></div></div>
<script>
const SEGS = __SEGS__, CLOCKS = __CLOCKS__, COL = __COLS__;
const hm = tz => new Date().toLocaleTimeString('fr-FR',{timeZone:tz,hour:'2-digit',minute:'2-digit',hourCycle:'h23'});
function drawClocks(){
  document.getElementById('clocks').innerHTML = CLOCKS.map(c =>
    `<div class="cl"><div class="t">${c[0]}</div><div class="h">${hm(c[1])}</div></div>`).join('');
}
function nowMin(){ const p = hm('Europe/Paris').split(':').map(Number); return p[0]*60+p[1]; }
function drawRows(){
  const n = nowMin(); let h = '';
  for (const name in SEGS){
    const segs = SEGS[name]; const open = segs.some(s => n >= s[0] && n < s[1]);
    h += `<div class="row"><div class="lab">${name}</div><div class="tr">` +
      segs.map(s => `<div class="sg" style="left:${s[0]/14.4}%;width:${(s[1]-s[0])/14.4}%;background:${COL[name]}"></div>`).join('') +
      `<div class="now" style="left:${n/14.4}%"></div></div>` +
      `<div class="st" style="color:${open ? '#3ddc84' : '#9a9aa2'}">${open ? 'ouverte' : 'fermée'}</div></div>`;
  }
  document.getElementById('rows').innerHTML = h;
}
document.getElementById('ax').innerHTML = [0,6,12,18,24].map(x =>
  `<span style="left:${x/24*100}%">${String(x).padStart(2,'0')}:00</span>`).join('');
function tick(){ drawClocks(); drawRows(); }
tick(); setInterval(tick, 15000);
</script>
"""


def sessions_html():
    return (SESS_TPL.replace("__SEGS__", json.dumps(segments()))
            .replace("__CLOCKS__", json.dumps(CLOCKS))
            .replace("__COLS__", json.dumps(SESS_COL)))


# =====================================================================
# 3. Carte VIX (style capture, source FRED)
# =====================================================================
@st.cache_data(ttl=900, show_spinner=False)
def vix_series():
    try:
        r = requests.get("https://fred.stlouisfed.org/graph/fredgraph.csv?id=VIXCLS",
                         headers=UA, timeout=12)
        r.raise_for_status()
        df = pd.read_csv(io.StringIO(r.text))
        df.columns = ["date", "v"]
        df["date"] = pd.to_datetime(df["date"])
        df["v"] = pd.to_numeric(df["v"], errors="coerce")
        s = df.dropna().set_index("date")["v"]
        s = s[s.index >= s.index[-1] - pd.Timedelta(days=365)]
        if len(s) > 30:
            return s, "FRED"
    except Exception:
        pass
    h = yf.Ticker("^VIX").history(period="1y")["Close"].dropna()
    if len(h) < 30:
        raise ValueError("Données VIX indisponibles.")
    if getattr(h.index, "tz", None) is not None:
        h.index = h.index.tz_localize(None)
    return h, "Yahoo"


VIX_TPL = """
<style>
body{margin:0;font-family:Arial,Helvetica,sans-serif;color:#fff}
.card{background:#1b1b1d;border-radius:20px;padding:18px 20px;border:1px solid #2a2a2e}
.top{display:flex;justify-content:space-between;align-items:center}
.ttl{display:flex;align-items:center;gap:10px;color:#a8a8b0;font-size:16px}
.ic{width:30px;height:30px;border-radius:8px;background:#3a1620;display:flex;align-items:center;justify-content:center}
.badge{font-size:14px;font-weight:700;padding:5px 12px;border-radius:10px}
.big{font-size:46px;font-weight:700;margin:12px 0 4px}
.bar{position:relative;height:9px;border-radius:5px;background:linear-gradient(90deg,#34c759,#ffd60a 50%,#ff453a);margin:16px 0 10px}
.dot{position:absolute;top:-4px;width:16px;height:16px;border-radius:50%;background:#f5f5f7;transform:translateX(-50%);box-shadow:0 0 0 2px #1b1b1d}
.lg{display:flex;justify-content:space-between;color:#9a9aa2;font-size:13px}
.src{color:#9a9aa2;font-size:13px;margin-top:10px}
</style>
<div class="card">
 <div class="top"><div class="ttl"><div class="ic"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#ff4d6a" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><polyline points="2,12 7,12 10,4 14,20 17,12 22,12"/></svg></div>VIX · volatilité</div>
 <div class="badge" style="background:__BBG__;color:__BFG__">__BADGE__</div></div>
 <div class="big">__LAST__</div>
 <svg viewBox="0 0 500 70" width="100%" style="display:block"><defs><linearGradient id="g" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ff3b5c" stop-opacity=".25"/><stop offset="1" stop-color="#ff3b5c" stop-opacity="0"/></linearGradient></defs>
 <path d="__AREA__" fill="url(#g)"/><polyline points="__LINE__" fill="none" stroke="#ff3b5c" stroke-width="2" stroke-linejoin="round"/><circle cx="__CX__" cy="__CY__" r="5" fill="#ff3b5c"/></svg>
 <div class="bar"><div class="dot" style="left:__POS__%"></div></div>
 <div class="lg"><span>min 1 an __MIN__</span><span>max __MAX__</span></div>
 <div class="src">__SRC__ · __DATE__</div>
</div>
"""


def vix_html():
    s, src = vix_series()
    vals = s.values.astype(float)
    last, prev = float(vals[-1]), float(vals[-2])
    mn, mx = float(vals.min()), float(vals.max())
    W, Hh = 500, 70
    n = len(vals)
    xs = [i / (n - 1) * W for i in range(n)]
    ys = [Hh - 6 - (v - mn) / (mx - mn + 1e-9) * (Hh - 12) for v in vals]
    line = " ".join(f"{x:.1f},{y:.1f}" for x, y in zip(xs, ys))
    area = f"M0,{Hh} L" + " L".join(f"{x:.1f},{y:.1f}" for x, y in zip(xs, ys)) + f" L{W},{Hh} Z"
    pos = min(max((last - mn) / (mx - mn + 1e-9) * 100, 0), 100)
    d = float(last - prev)
    up = d >= 0
    badge = ("\u25b2 " if up else "\u25bc ") + fr_signed(d, 2) + " pt"
    dd = s.index[-1]
    return (VIX_TPL.replace("__BBG__", "#12351f" if up else "#3a1616")
            .replace("__BFG__", "#34c759" if up else "#ff6961")
            .replace("__BADGE__", badge).replace("__LAST__", fr(last, 2))
            .replace("__AREA__", area).replace("__LINE__", line)
            .replace("__CX__", f"{xs[-1]:.1f}").replace("__CY__", f"{ys[-1]:.1f}")
            .replace("__POS__", f"{pos:.1f}").replace("__MIN__", fr(mn, 2))
            .replace("__MAX__", fr(mx, 2)).replace("__SRC__", src)
            .replace("__DATE__", f"{dd.day} {MOIS_C[dd.month - 1]}"))


# =====================================================================
# 4. GEX (SPX / NDX)
# =====================================================================
YH_OPT = {"SPX": "^SPX", "NDX": "^NDX"}
YH_SPOT = {"SPX": "^GSPC", "NDX": "^NDX"}
YH_FUT = {"SPX": "ES=F", "NDX": "NQ=F"}


@st.cache_data(ttl=120, show_spinner=False)
def spot_price(sym):
    h = yf.Ticker(YH_SPOT[sym]).history(period="5d")["Close"].dropna()
    return float(h.iloc[-1]) if len(h) else None


@st.cache_data(ttl=300, show_spinner=False)
def basis_auto(sym):
    d = yf.download([YH_FUT[sym], YH_SPOT[sym]], period="5d", interval="1d",
                    auto_adjust=True, progress=False)["Close"]
    return float(d[YH_FUT[sym]].dropna().iloc[-1] - d[YH_SPOT[sym]].dropna().iloc[-1])


@st.cache_data(ttl=600, show_spinner=False)
def options_yahoo(sym, n=12):
    t = yf.Ticker(sym)
    rows = []
    for exp in t.options[:n]:
        ch = t.option_chain(exp)
        e = dt.date.fromisoformat(exp)
        for cp, d in (("C", ch.calls), ("P", ch.puts)):
            rows.append(pd.DataFrame({
                "expiry": e, "strike": d["strike"].values, "cp": cp,
                "iv": d["impliedVolatility"].values,
                "oi": d["openInterest"].fillna(0).values}))
    if not rows:
        raise ValueError("Yahoo n'a renvoyé aucune option.")
    return pd.concat(rows, ignore_index=True)


@st.cache_data(show_spinner=False)
def parse_cboe_csv(raw):
    """Lit le CSV téléchargé à la main sur cboe.com (page options, Options Range = All)."""
    lines = raw.decode("utf-8", errors="ignore").splitlines()
    spot = None
    for l in lines[:3]:
        parts = l.split(",")
        if len(parts) > 1:
            try:
                v = float(parts[1])
                if v > 100:
                    spot = v
                    break
            except ValueError:
                pass
    h = next((i for i, l in enumerate(lines)
              if "strike" in l.lower() and "open interest" in l.lower()), None)
    if h is None:
        raise ValueError("Ce fichier ne ressemble pas à un export d'options Cboe.")
    df = pd.read_csv(io.StringIO("\n".join(lines[h:])))
    cols = list(df.columns)
    si = next(i for i, c in enumerate(cols) if str(c).strip().lower() == "strike")
    left, right = df.iloc[:, :si], df.iloc[:, si + 1:]

    def pick(block, name):
        for c in block.columns:
            if str(c).strip().lower().startswith(name):
                return c
        return None

    strike = pd.to_numeric(df.iloc[:, si], errors="coerce")
    ecol = pick(left, "expiration")
    exp = pd.to_datetime(left[ecol], errors="coerce") if ecol else pd.Series(pd.NaT, index=df.index)
    scol = pick(left, "calls") or left.columns[0]
    sym_exp = pd.to_datetime("20" + left[scol].astype(str).str.extract(r"[A-Za-z]+(\d{6})[CP]\d+")[0],
                             format="%Y%m%d", errors="coerce")
    exp = exp.fillna(sym_exp)
    parts = []
    for block, cp in ((left, "C"), (right, "P")):
        ivc, oic = pick(block, "iv"), pick(block, "open")
        if ivc is None or oic is None:
            continue
        parts.append(pd.DataFrame({
            "expiry": exp, "strike": strike, "cp": cp,
            "iv": pd.to_numeric(block[ivc], errors="coerce"),
            "oi": pd.to_numeric(block[oic], errors="coerce")}))
    out = pd.concat(parts, ignore_index=True).dropna(subset=["expiry", "strike", "oi"])
    out["expiry"] = out["expiry"].dt.date
    if out["iv"].median() > 3:
        out["iv"] = out["iv"] / 100
    return out, spot


def _T(expiry, now_utc):
    close = dt.datetime.combine(expiry, dt.time(16, 0), tzinfo=NY)
    return max((close - now_utc).total_seconds(), 7200) / (365 * 86400)


def _gamma(S, K, iv, T):
    sq = iv * np.sqrt(T)
    d1 = (np.log(S / K) + 0.5 * iv ** 2 * T) / sq
    return norm.pdf(d1) / (S * sq)


def gex_calc(opts, spot, mode):
    now = dt.datetime.now(dt.timezone.utc)
    today = dt.datetime.now(NY).date()
    o = opts[opts["expiry"] >= today].copy()
    if o.empty:
        raise ValueError("Aucune échéance à venir dans les données.")
    exps = sorted(o["expiry"].unique())
    if mode == "0DTE":
        o = o[o["expiry"] == exps[0]]
        label = "0DTE (aujourd'hui)" if exps[0] == today else f"Prochaine échéance ({exps[0]:%d/%m})"
    else:
        label = f"ALL ({len(exps)} échéances)"
    o = o[(o["strike"] > spot * 0.75) & (o["strike"] < spot * 1.25) & (o["oi"] > 0)].copy()
    if o.empty:
        raise ValueError("Pas d'open interest exploitable.")
    o["iv"] = o["iv"].where(o["iv"] > 0.02)
    o["iv"] = o.groupby("expiry")["iv"].transform(lambda s: s.fillna(s.median())).fillna(0.2)

    Tmap = {e: _T(e, now) for e in o["expiry"].unique()}
    T = o["expiry"].map(Tmap).values.astype(float)
    K = o["strike"].values.astype(float)
    iv = o["iv"].values.astype(float)
    oi = o["oi"].values.astype(float)
    sign = np.where(o["cp"].values == "C", 1.0, -1.0)

    def total(S):
        return float(np.sum(sign * _gamma(S, K, iv, T) * oi * 100 * S * S * 0.01) / 1e9)

    g0 = sign * _gamma(spot, K, iv, T) * oi * 100 * spot * spot * 0.01 / 1e9
    o["gex"] = g0
    per = o.groupby(["strike", "cp"])["gex"].sum().unstack(fill_value=0.0)
    for c in ("C", "P"):
        if c not in per.columns:
            per[c] = 0.0
    per = per.sort_index()
    win = per[(per.index > spot * 0.88) & (per.index < spot * 1.12)]
    if win.empty:
        raise ValueError("Pas assez de strikes autour du prix.")
    call_wall, put_wall = float(win["C"].idxmax()), float(win["P"].idxmin())

    grid = spot * np.linspace(0.90, 1.10, 81)
    prof = np.array([total(s) for s in grid])
    flip = None
    sg = np.sign(prof)
    idx = np.where(sg[:-1] * sg[1:] < 0)[0]
    if len(idx):
        c = [grid[i] - prof[i] * (grid[i + 1] - grid[i]) / (prof[i + 1] - prof[i]) for i in idx]
        flip = float(min(c, key=lambda x: abs(x - spot)))

    near_e = sorted(o["expiry"].unique())[0]
    near = o[o["expiry"] == near_e]
    max_pain = None
    cs = np.sort(near["strike"].unique())
    cs = cs[(cs > spot * 0.9) & (cs < spot * 1.1)]
    if len(cs):
        kk, oo, isc = near["strike"].values, near["oi"].values, (near["cp"].values == "C")
        pain = [np.sum(oo[isc] * np.maximum(c - kk[isc], 0)) +
                np.sum(oo[~isc] * np.maximum(kk[~isc] - c, 0)) for c in cs]
        max_pain = float(cs[int(np.argmin(pain))])
    atm_k = near["strike"].values[np.argmin(np.abs(near["strike"].values - spot))]
    atm_iv = float(near[near["strike"] == atm_k]["iv"].mean())
    em = spot * atm_iv * math.sqrt(Tmap[near_e])

    oi_c, oi_p = oi[sign > 0].sum(), oi[sign < 0].sum()
    return {
        "label": label, "spot": spot, "net": float(g0.sum()),
        "call_gex": float(g0[sign > 0].sum()), "put_gex": float(g0[sign < 0].sum()),
        "call_wall": call_wall, "put_wall": put_wall, "flip": flip,
        "top_calls": win["C"].nlargest(3), "top_puts": win["P"].nsmallest(3),
        "per": per, "grid": grid, "prof": prof, "max_pain": max_pain,
        "atm_iv": atm_iv, "em": em, "near": near_e,
        "pc": float(oi_p / oi_c) if oi_c else float("nan"),
    }


# =====================================================================
# 5. Calendrier ForexFactory : rouge + jours fériés, USD/EUR/GBP/JPY
# =====================================================================
FF_URLS = ["https://nfs.faireconomy.media/ff_calendar_thisweek.json",
           "https://nfs.faireconomy.media/ff_calendar_nextweek.json"]
DEVISES = ["USD", "EUR", "GBP", "JPY"]


@st.cache_data(ttl=1800, show_spinner=False)
def calendrier():
    frames = []
    for u in FF_URLS:
        try:
            r = requests.get(u, headers=UA, timeout=10)
            r.raise_for_status()
            frames.append(pd.DataFrame(r.json()))
        except Exception:
            continue
    if not frames:
        raise RuntimeError("ForexFactory n'a pas répondu (limite de requêtes ?). Réessayez dans quelques minutes.")
    df = pd.concat(frames, ignore_index=True)
    df["date"] = pd.to_datetime(df["date"], utc=True).dt.tz_convert(TZ)
    df = df[df["country"].isin(DEVISES) & df["impact"].isin(["High", "Holiday"])]
    return df.sort_values("date").reset_index(drop=True)


CAL_CSS = """
<style>
body{margin:0;font-family:Arial,Helvetica,sans-serif;color:#e6e6e6;background:#161618}
.day{background:#232326;padding:8px 12px;font-weight:700;font-size:14px;border-top:1px solid #333}
.r,.h{display:grid;grid-template-columns:64px 52px 20px 1fr 80px 80px;gap:8px;align-items:center;padding:8px 12px;border-top:1px solid #262628;font-size:13px}
.h{color:#8d8d95;font-size:12px;border-top:none}
.past{opacity:.45}
.cur{background:#241c1c}
.dot{display:inline-block;width:11px;height:11px;border-radius:3px}
.red{background:#e5383b}.hol{background:#8d8d95}
.ccy{font-weight:700;color:#cfd3da}
.num{text-align:right;color:#bdbdc4}
</style>
"""


def cal_html(df):
    now = dt.datetime.now(TZ)
    body = '<div class="h"><span>Heure</span><span>Devise</span><span></span><span>Événement</span><span class="num">Prévu</span><span class="num">Précédent</span></div>'
    last_day = None
    prochain = False
    for _, r in df.iterrows():
        d = r["date"]
        if d.date() != last_day:
            last_day = d.date()
            suffix = " · aujourd'hui" if last_day == now.date() else ""
            body += f'<div class="day">{JOURS[d.weekday()].capitalize()} {d.day} {MOIS[d.month - 1]}{suffix}</div>'
        hol = r["impact"] == "Holiday"
        heure = "Férié" if hol else d.strftime("%H:%M")
        dot = "hol" if hol else "red"
        cls = "r"
        if d < now:
            cls += " past"
        elif not prochain:
            cls += " cur"
            prochain = True
        fc = H.escape(str(r.get("forecast", "") or ""))
        pv = H.escape(str(r.get("previous", "") or ""))
        body += (f'<div class="{cls}"><span>{heure}</span><span class="ccy">{H.escape(r["country"])}</span>'
                 f'<span class="dot {dot}"></span><span>{H.escape(str(r["title"]))}</span>'
                 f'<span class="num">{fc}</span><span class="num">{pv}</span></div>')
    return CAL_CSS + body


# =====================================================================
# 6. News (FinancialJuice, sinon autres sources) avec détection du « rouge »
# =====================================================================
import textwrap

NEWS_SOURCES = {
    "FinancialJuice": "https://www.financialjuice.com/feed.ashx?xy=rss",
    "investingLive (ex-ForexLive)": "https://investinglive.com/feed/news/",
    "FXStreet": "https://www.fxstreet.com/rss/news",
    "CNBC Markets": "https://www.cnbc.com/id/100003114/device/rss/rss.html",
}

# Le flux RSS ne donne pas toujours la couleur : on lit les étiquettes du flux si elles existent,
# sinon on repère les titres à fort impact avec ces motifs (modifiables).
RED_TAGS = ("red", "important", "breaking", "high", "urgent")
RED_PATTERNS = [
    r"\b(breaking|urgent|flash)\b",
    r"\b(fomc|fed|ecb|boe|boj|rba|snb|boc|pboc)\b.*\b(raise[sd]?|hike[sd]?|cut[s]?|hold[s]?|decision|decide[sd]?)\b",
    r"\b(cpi|pce|nfp|non-?farm|payrolls?|gdp|unemployment)\b.*(\d|%)",
    r"\b(ceasefire|missile|explosion|blockade|hormuz|invasion|airstrike|strikes? on)\b",
    r"\b(rate (hike|cut|decision)|emergency|default|halted?|circuit breaker|intervention)\b",
]


def is_red(titre, entry):
    tags = " ".join(str(t.get("term", "")) for t in (entry.get("tags") or [])).lower()
    if any(k in tags for k in RED_TAGS):
        return True
    if titre.startswith("*") or "BREAKING" in titre:
        return True
    low = titre.lower()
    return any(re.search(p, low) for p in RED_PATTERNS)


@st.cache_data(ttl=120, show_spinner=False)
def news(choix):
    noms = list(NEWS_SOURCES) if choix == "Auto" else [choix]
    for nom in noms:
        try:
            r = requests.get(NEWS_SOURCES[nom], headers=UA, timeout=10)
            f = feedparser.parse(r.content)
            if not f.entries:
                continue
            items = []
            for e in f.entries[:80]:
                t = e.get("published_parsed") or e.get("updated_parsed")
                heure = ""
                if t:
                    heure = (dt.datetime(*t[:6], tzinfo=dt.timezone.utc).astimezone(TZ)
                             .strftime("%d/%m %H:%M"))
                titre = re.sub(r"^FinancialJuice:\s*", "", e.get("title", "")).strip()
                items.append((heure, titre, e.get("link", ""), is_red(titre, e)))
            return nom, items
        except Exception:
            continue
    return None, []


NEWS_CSS = """<style>
body{margin:0;font-family:Arial,Helvetica,sans-serif;background:#161618;color:#dcdce0}
.n{padding:9px 14px;border-top:1px solid #262628;font-size:14px;display:flex;gap:12px}
.n a{color:inherit;text-decoration:none}.n a:hover{text-decoration:underline}
.t{color:#8d8d95;min-width:80px;font-size:12px;padding-top:2px}
.red{background:#2a1416;border-left:4px solid #e5383b;color:#ff6b6b;font-weight:700}
.red .t{color:#ff9a9a;font-weight:400}
</style>"""


def news_html(items, mot=""):
    rows = ""
    for heure, titre, lien, red in items:
        if mot and mot.lower() not in titre.lower():
            continue
        cls = "n red" if red else "n"
        txt = H.escape(titre)
        if lien:
            txt = f'<a href="{H.escape(lien, quote=True)}" target="_blank" rel="noopener">{txt}</a>'
        rows += f'<div class="{cls}"><span class="t">{H.escape(heure)}</span><span>{txt}</span></div>'
    return NEWS_CSS + (rows or '<div class="n">Aucune news pour ce filtre.</div>')


# =====================================================================
# 7. Carte du monde : bourses + macro par pays, conflits, climat
# =====================================================================
MACRO_DATE = "14/12/2026"
# (pays, inflation, taux directeur, chômage) : valeurs saisies à la main, à actualiser
MACRO = {
    "US": ("États-Unis", "3,7 % (CPI, nov.)", "4,00–4,25 % (Fed, hausse le 9 déc.)", "≈ 4,0 % (nov.)"),
    "DE": ("Allemagne", "2,7 % (nov.)", "2,50 % (BCE, dépôt ; réunion le 17 déc.)", "4,1 % (oct.)"),
    "UK": ("Royaume-Uni", "3,6 % (CPI, oct.)", "4,00 % (BoE ; réunion le 17 déc.)", "n/d"),
    "FR": ("France", "3,2 % (nov.)", "2,50 % (BCE, dépôt ; réunion le 17 déc.)", "8,3 % (oct.)"),
    "CN": ("Chine", "0,6 % (CPI, nov.)", "3,00 % (LPR 1 an)", "n/d"),
    "RU": ("Russie", "≈ 7,3 % (fin nov.)", "14,00 % (Banque de Russie)", "proche des plus bas historiques"),
    "JP": ("Japon", "2,3 % (oct.)", "1,25 % (BoJ ; réunion les 17-18 déc.)", "2,4 % (sept.)"),
    "KR": ("Corée du Sud", "2,7 % (nov.)", "3,25 % (BoK)", "n/d"),
    "AU": ("Australie", "4,9 % (oct.)", "4,85 % (RBA)", "4,9 % (oct.)"),
    "IT": ("Italie", "5,6 % (nov.)", "2,50 % (BCE, dépôt)", "6,5 % (oct.)"),
}
# (code pays, ville, indice, ticker Yahoo, latitude, longitude)
EXCHANGES = [
    ("US", "New York", "S&P 500", "^GSPC", 40.71, -74.01),
    ("DE", "Francfort", "DAX", "^GDAXI", 50.11, 8.68),
    ("UK", "Londres", "FTSE 100", "^FTSE", 51.51, -0.13),
    ("FR", "Paris", "CAC 40", "^FCHI", 48.86, 2.35),
    ("CN", "Shanghai", "SSE Composite", "000001.SS", 31.23, 121.47),
    ("RU", "Moscou", "MOEX", "IMOEX.ME", 55.75, 37.62),
    ("JP", "Tokyo", "Nikkei 225", "^N225", 35.68, 139.69),
    ("KR", "Séoul", "KOSPI", "^KS11", 37.57, 126.98),
    ("AU", "Sydney", "ASX 200", "^AXJO", -33.87, 151.21),
    ("IT", "Milan", "FTSE MIB", "FTSEMIB.MI", 45.46, 9.19),
]

CONFLITS_DATE = "14/12/2026"
# (nom, latitude, longitude, situation, signification pour les marchés)
CONFLITS = [
    ("Guerre Iran / détroit d'Ormuz", 26.6, 56.3,
     "Conflit États-Unis/Israël contre l'Iran depuis le 28 févr. 2026. Blocus naval américain, "
     "détroit d'Ormuz perturbé, négociations au point mort. Brent autour de 85 $ le 11 déc., "
     "au plus bas depuis août, après le vote de la Chambre américaine contre la guerre.",
     "Pétrole, gaz (GNL du Golfe), engrais, fret et assurance maritime. Principal moteur de "
     "l'inflation 2026 et des hausses de taux. Les espoirs de désescalade font baisser le brut."),
    ("Israël, Liban, Gaza", 32.0, 35.0,
     "Frappes israéliennes au Liban, pourparlers israélo-libanais au point mort. Changement de "
     "Premier ministre en Israël (Netanyahu évincé).",
     "Prime de risque sur le pétrole ; une désescalade pèse sur le brut et soutient les actions."),
    ("Yémen / mer Rouge", 14.5, 43.5,
     "Offensives houthies (menace sur Aden), blocus houthi de l'Arabie saoudite, crise du Bab-el-Mandeb.",
     "Transit par Suez, fret conteneurs et pétrole, primes d'assurance."),
    ("Russie – Ukraine", 49.0, 33.0,
     "Quatrième année de guerre. Frappes russes massives sur l'énergie ukrainienne, frappes ukrainiennes "
     "sur les raffineries russes. Pourparlers menés par les États-Unis sans accord.",
     "Blé et maïs (mer Noire), gaz et pétrole russes, sanctions, dépenses de défense européennes."),
    ("Soudan", 15.5, 32.5,
     "Guerre civile entre l'armée et les FSR, avec risque d'extension à la mer Rouge.",
     "Or, gomme arabique ; sécurité de la mer Rouge."),
    ("Éthiopie – Érythrée (Tigré)", 13.5, 39.5,
     "Combats au Tigré jusqu'à la frontière érythréenne, risque de conflit régional dans la Corne de l'Afrique.",
     "Café ; sécurité de la mer Rouge."),
    ("Sahel (Mali, Burkina Faso)", 14.5, -1.5,
     "Groupes jihadistes (JNIM) contre les armées et l'Africa Corps russe.",
     "Or, uranium ; instabilité régionale."),
    ("RDC (Est du Congo)", -1.5, 29.0,
     "Situation en dégradation selon CrisisWatch (novembre 2026).",
     "Cobalt, coltan, cuivre : batteries et électronique."),
    ("Myanmar", 21.0, 96.0,
     "Guerres de la junte contre des groupes armés ethniques et la résistance.",
     "Terres rares, jade, chaînes d'approvisionnement."),
    ("Afghanistan – Pakistan", 33.0, 69.5,
     "Escalade frontalière, frappes pakistanaises contre les talibans.",
     "Risque régional, peu d'effet direct sur les marchés."),
]

# (nom, latitude, longitude, phénomène typique, effet sur les marchés) : indicatif, pas une prévision
RISQUES = [
    ("Froid extrême, Amérique du Nord", 43.0, -90.0,
     "Vortex polaire et gel des puits possibles de décembre à février.",
     "Gaz naturel (Henry Hub), électricité, mazout."),
    ("Froid et faible vent, Europe", 51.0, 12.0,
     "Vagues de froid sur fond de stocks de gaz à surveiller.",
     "Gaz TTF, électricité, charbon."),
    ("Cyclones, Australie du Nord", -20.0, 118.0,
     "Saison des cyclones de novembre à avril.",
     "Minerai de fer (Pilbara), GNL, charbon."),
    ("Saison des pluies, Brésil / Argentine", -14.0, -55.0,
     "Pluies ou sécheresse selon l'ENSO pendant la croissance du soja et du maïs.",
     "Soja, maïs, café, sucre."),
    ("Mousson du nord-est, Asie du Sud-Est", 4.0, 108.0,
     "Inondations fréquentes en Malaisie et en Indonésie.",
     "Huile de palme, caoutchouc."),
    ("Cyclones, nord de l'océan Indien", 12.0, 80.0,
     "Cyclones possibles jusqu'en décembre.",
     "Riz, coton, activité portuaire."),
]

COUCHES = ["Bourses (indices + macro)", "Conflits", "Climat en direct (NASA)",
           "Risques saisonniers", "Séismes M4.5+"]

CAT_FR = {"severeStorms": "Tempête / cyclone", "wildfires": "Feu de forêt", "floods": "Inondation",
          "volcanoes": "Volcan", "drought": "Sécheresse", "dustHaze": "Poussière / brume",
          "snow": "Neige", "tempExtremes": "Températures extrêmes", "landslides": "Glissement de terrain",
          "earthquakes": "Séisme", "seaLakeIce": "Glace mer / lac"}
CAT_COL = {"Tempête / cyclone": "#4fc3f7", "Feu de forêt": "#ff7043", "Inondation": "#1e88e5",
           "Volcan": "#ab47bc", "Sécheresse": "#d4a017", "Neige": "#e0e0e0",
           "Températures extrêmes": "#ef5350", "Poussière / brume": "#bcaaa4"}


def wrap(txt, n=58):
    return "<br>".join(textwrap.wrap(txt, n))


@st.cache_data(ttl=1800, show_spinner=False)
def eonet():
    r = requests.get("https://eonet.gsfc.nasa.gov/api/v3/events?status=open&limit=200",
                     headers=UA, timeout=15)
    r.raise_for_status()
    out = []
    for ev in r.json().get("events", []):
        geo = ev.get("geometry") or []
        cats = ev.get("categories") or [{}]
        cat = CAT_FR.get(cats[0].get("id", ""))
        if not geo or not cat:
            continue
        g = geo[-1]
        c = g.get("coordinates")
        while isinstance(c, list) and c and isinstance(c[0], list):
            c = c[0]
        if not c or len(c) < 2:
            continue
        out.append((ev.get("title", ""), cat, float(c[1]), float(c[0]), (g.get("date") or "")[:10]))
    return out


@st.cache_data(ttl=900, show_spinner=False)
def seismes():
    r = requests.get("https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/4.5_week.geojson",
                     headers=UA, timeout=15)
    r.raise_for_status()
    out = []
    for f in r.json().get("features", []):
        p, c = f["properties"], f["geometry"]["coordinates"]
        if p.get("mag") is not None:
            out.append((float(p["mag"]), p.get("place", ""), float(c[1]), float(c[0])))
    return out


@st.cache_data(ttl=21600, show_spinner=False)
def enso():
    r = requests.get("https://www.cpc.ncep.noaa.gov/data/indices/oni.ascii.txt", headers=UA, timeout=10)
    r.raise_for_status()
    rows = [l.split() for l in r.text.splitlines() if l.strip()]
    rows = [x for x in rows if len(x) >= 4 and x[0] != "SEAS"]
    seas, yr, _, anom = rows[-1][:4]
    a = float(anom)
    phase = "El Niño" if a >= 0.5 else "La Niña" if a <= -0.5 else "Neutre"
    return phase, a, f"{seas} {yr}"


def carte_fig(proj, couches):
    fig = go.Figure()
    avert = []
    if COUCHES[0] in couches:
        q = {}
        try:
            q = quotes(tuple(b[3] for b in EXCHANGES))
        except Exception as e:
            avert.append(f"Cours indisponibles : {e}")
        lat, lon, col, txt = [], [], [], []
        for code, ville, ind, tk, la, lo in EXCHANGES:
            pays, infl, taux, chom = MACRO[code]
            if tk in q:
                last, prev = q[tk]
                pct = (last / prev - 1) * 100
                tete = f"{ind} : {fr(last, 1)} ({fr_signed(pct)} % sur 1J)"
            else:
                pct, tete = 0.0, f"{ind} : cours indisponible"
            lat.append(la)
            lon.append(lo)
            col.append(pct)
            txt.append(f"<b>{pays}</b> · {ville}<br>{tete}<br>Inflation : {infl}<br>"
                       f"Taux directeur : {taux}<br>Chômage : {chom}")
        fig.add_trace(go.Scattergeo(
            lat=lat, lon=lon, text=txt, hoverinfo="text", name="Bourses (variation 1J)",
            marker=dict(size=18, color=col, cmin=-2, cmax=2,
                        colorscale=[[0, "#ef5350"], [0.5, "#4a4f5c"], [1, "#26a69a"]],
                        line=dict(width=1, color="#0b0e14"),
                        colorbar=dict(title="% 1J", thickness=12, len=0.5, x=0.02))))
    if COUCHES[1] in couches:
        fig.add_trace(go.Scattergeo(
            lat=[c[1] for c in CONFLITS], lon=[c[2] for c in CONFLITS], name="Conflits",
            hoverinfo="text",
            text=[f"<b>{c[0]}</b><br>{wrap(c[3])}<br><i>Marchés :</i> {wrap(c[4])}" for c in CONFLITS],
            marker=dict(symbol="x", size=15, color="#ff3b3b", line=dict(width=3, color="#ff3b3b"))))
    if COUCHES[3] in couches:
        fig.add_trace(go.Scattergeo(
            lat=[c[1] for c in RISQUES], lon=[c[2] for c in RISQUES], name="Risques saisonniers",
            hoverinfo="text",
            text=[f"<b>{c[0]}</b><br>{wrap(c[3])}<br><i>Marchés :</i> {wrap(c[4])}" for c in RISQUES],
            marker=dict(symbol="triangle-up", size=14, color="#4dd0e1", line=dict(width=1, color="#0b0e14"))))
    if COUCHES[2] in couches:
        try:
            ev = eonet()
            for cat in sorted({e[1] for e in ev}):
                sel = [e for e in ev if e[1] == cat]
                fig.add_trace(go.Scattergeo(
                    lat=[e[2] for e in sel], lon=[e[3] for e in sel], name=f"{cat} ({len(sel)})",
                    hoverinfo="text", text=[f"<b>{cat}</b><br>{e[0]}<br>{e[4]}" for e in sel],
                    marker=dict(size=9, color=CAT_COL.get(cat, "#9e9e9e"), opacity=0.9,
                                line=dict(width=0.5, color="#0b0e14"))))
        except Exception as e:
            avert.append(f"Événements climatiques NASA indisponibles : {e}")
    if COUCHES[4] in couches:
        try:
            sm = seismes()
            fig.add_trace(go.Scattergeo(
                lat=[s[2] for s in sm], lon=[s[3] for s in sm], name=f"Séismes M4.5+ ({len(sm)})",
                hoverinfo="text", text=[f"<b>M {s[0]:.1f}</b><br>{s[1]}" for s in sm],
                marker=dict(size=[max(5, s[0] * 2.2) for s in sm], color="#fdd835", opacity=0.55,
                            line=dict(width=0.5, color="#0b0e14"))))
        except Exception as e:
            avert.append(f"Séismes USGS indisponibles : {e}")
    fig.update_geos(projection_type=proj, showland=True, landcolor="#2a2e39", showocean=True,
                    oceancolor="#131722", showcountries=True, countrycolor="#3d4250",
                    showframe=False, bgcolor="#131722",
                    projection_rotation=dict(lon=20, lat=30) if proj == "orthographic" else None)
    fig.update_layout(height=600, margin=dict(l=0, r=0, t=0, b=0), paper_bgcolor="#131722",
                      font=dict(color="#d1d4dc"), hoverlabel=dict(align="left"),
                      legend=dict(bgcolor="rgba(19,23,34,.7)", x=0.85, y=0.02))
    return fig, avert


# =====================================================================
# 8. Fear & Greed (CoinMarketCap), lune
# =====================================================================
FNG_BANDS = [(24, "Peur extrême"), (44, "Peur"), (55, "Neutre"), (75, "Cupidité"), (100, "Cupidité extrême")]


@st.cache_data(ttl=900, show_spinner=False)
def fear_greed():
    try:
        r = requests.get("https://pro-api.coinmarketcap.com/public-api/v3/fear-and-greed/latest",
                         headers={**UA, "Accept": "application/json"}, timeout=10)
        r.raise_for_status()
        return int(round(float(r.json()["data"]["value"]))), "CoinMarketCap"
    except Exception:
        d = requests.get("https://api.alternative.me/fng/", timeout=10).json()["data"][0]
        return int(d["value"]), "Alternative.me (CoinMarketCap indisponible)"


def _arc(cx, cy, r, a0, a1):
    x0, y0 = cx + r * math.cos(math.radians(a0)), cy - r * math.sin(math.radians(a0))
    x1, y1 = cx + r * math.cos(math.radians(a1)), cy - r * math.sin(math.radians(a1))
    return f"M{x0:.1f},{y0:.1f} A{r},{r} 0 0 1 {x1:.1f},{y1:.1f}"


FNG_TPL = """
<style>
body{margin:0;font-family:Arial,Helvetica,sans-serif;color:#fff}
.card{background:#1b1b1d;border-radius:20px;padding:18px 20px 12px;border:1px solid #2a2a2e}
.ttl{font-size:19px;font-weight:700}
.src{color:#9a9aa2;font-size:12px;text-align:right;margin-top:2px}
</style>
<div class="card"><div class="ttl">Indice CMC Crypto Fear &amp; Greed</div>
<svg viewBox="0 0 300 160" width="100%" style="display:block;margin-top:6px">
__SEGS__
<circle cx="__DX__" cy="__DY__" r="8" fill="#fff" stroke="#1b1b1d" stroke-width="3"/>
<text x="150" y="112" text-anchor="middle" font-size="54" font-weight="700" fill="#fff">__V__</text>
<text x="150" y="136" text-anchor="middle" font-size="15" fill="#9a9aa2">__LAB__</text>
</svg><div class="src">Source : __SRC__</div></div>
"""


def fng_html(v, src):
    cols = ["#ea3943", "#ea8c00", "#f3d42f", "#93d900", "#16c784"]
    segs = ""
    for i, c in enumerate(cols):
        a0 = 180 - 36 * i - (3 if i > 0 else 0)
        a1 = 180 - 36 * (i + 1) + (3 if i < 4 else 0)
        segs += (f'<path d="{_arc(150, 140, 100, a0, a1)}" fill="none" stroke="{c}" '
                 f'stroke-width="13" stroke-linecap="round"/>')
    a = math.radians(180 - v * 1.8)
    lab = next(l for lim, l in FNG_BANDS if v <= lim)
    return (FNG_TPL.replace("__SEGS__", segs).replace("__DX__", f"{150 + 100 * math.cos(a):.1f}")
            .replace("__DY__", f"{140 - 100 * math.sin(a):.1f}").replace("__V__", str(v))
            .replace("__LAB__", lab).replace("__SRC__", H.escape(src)))


CYCLE = 29.530588853


def lune():
    ref = dt.datetime(2000, 1, 6, 18, 14, tzinfo=dt.timezone.utc)
    age = ((dt.datetime.now(dt.timezone.utc) - ref).total_seconds() / 86400) % CYCLE
    illum = (1 - math.cos(2 * math.pi * age / CYCLE)) / 2 * 100
    ph = [(1.85, "Nouvelle lune"), (5.54, "Premier croissant"), (9.23, "Premier quartier"),
          (12.92, "Gibbeuse croissante"), (16.61, "Pleine lune"), (20.30, "Gibbeuse décroissante"),
          (23.99, "Dernier quartier"), (27.68, "Dernier croissant"), (99, "Nouvelle lune")]
    nom = next(n for lim, n in ph if age < lim)
    now = dt.datetime.now(TZ)
    return (nom, illum, age, now + dt.timedelta(days=(CYCLE / 2 - age) % CYCLE),
            now + dt.timedelta(days=(CYCLE - age) % CYCLE))


# =====================================================================
# 9. Compte à rebours du NY open + changements d'heure
# =====================================================================
# Jours fériés NYSE (liste partielle 2026-2027, à compléter)
NYSE_HOLIDAYS = {dt.date(2026, 12, 25), dt.date(2027, 1, 1), dt.date(2027, 1, 18),
                 dt.date(2027, 2, 15), dt.date(2027, 3, 26)}


def ny_schedule(n=12):
    d = dt.datetime.now(NY).date() - dt.timedelta(days=1)
    out = []
    while len(out) < n:
        if d.weekday() < 5 and d not in NYSE_HOLIDAYS:
            o = dt.datetime.combine(d, dt.time(9, 30), tzinfo=NY)
            c = dt.datetime.combine(d, dt.time(16, 0), tzinfo=NY)
            out.append([int(o.timestamp() * 1000), int(c.timestamp() * 1000)])
        d += dt.timedelta(days=1)
    return out


NYOPEN_TPL = """
<style>
body{margin:0;font-family:Arial,Helvetica,sans-serif}
.card{background:#1b1b1d;border:1px solid #2a2a2e;border-radius:20px;padding:14px 18px;text-align:center}
.lab{color:#9a9aa2;font-size:13px;letter-spacing:.5px}
.big{font-size:44px;font-weight:700;color:#fff;margin:4px 0 2px;font-variant-numeric:tabular-nums}
.live{color:#26d07c;font-weight:800;letter-spacing:5px;text-shadow:0 0 18px rgba(38,208,124,.55)}
.sub{color:#9a9aa2;font-size:13px;min-height:16px}
</style>
<div class="card"><div class="lab">OUVERTURE NEW YORK · 9:30 ET</div>
<div class="big" id="big">--:--:--</div><div class="sub" id="sub"></div></div>
<script>
const S = __SCHED__;
const pad = n => String(n).padStart(2, '0');
function tick(){
  const now = Date.now(); let live = false, target = null;
  for (const s of S){ if (now >= s[0] && now < s[1]) { live = true; break; } if (now < s[0]) { target = s[0]; break; } }
  const big = document.getElementById('big'), sub = document.getElementById('sub');
  if (live){ big.innerHTML = '<span class="live">LIVE</span>'; sub.textContent = ''; }
  else if (target){
    const s = Math.floor(Math.max(0, target - now) / 1000);
    const dd = Math.floor(s / 86400), hh = Math.floor((s % 86400) / 3600), mm = Math.floor((s % 3600) / 60), ss = s % 60;
    big.textContent = (dd > 0 ? dd + 'j ' : '') + pad(hh) + ':' + pad(mm) + ':' + pad(ss);
    sub.textContent = 'Ouverture : ' + new Date(target).toLocaleString('fr-FR', {timeZone: 'Europe/Paris', weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit', hourCycle: 'h23'}) + ' (heure de Paris)';
  }
}
tick(); setInterval(tick, 1000);
</script>
"""


def ny_open_html():
    return NYOPEN_TPL.replace("__SCHED__", json.dumps(ny_schedule()))


ZONES_DST = [("New York", "America/New_York"), ("Paris", "Europe/Paris"),
             ("Londres", "Europe/London"), ("Sydney", "Australia/Sydney")]


def _off_txt(off):
    h = off.total_seconds() / 3600
    sign = "+" if h >= 0 else "\u2212"
    return f"UTC{sign}{abs(h):g}"


def _date_fr(d):
    return f"{JOURS[d.weekday()][:3].capitalize()}. {d.day} {MOIS[d.month - 1]} {d.year}"


def dst_events(limit=7):
    today = dt.datetime.now(TZ).date()
    ev = []
    for nom, tz in ZONES_DST:
        z = ZoneInfo(tz)
        prev = dt.datetime.combine(today, dt.time(12), tzinfo=z).utcoffset()
        for k in range(1, 420):
            d = today + dt.timedelta(days=k)
            off = dt.datetime.combine(d, dt.time(12), tzinfo=z).utcoffset()
            if off != prev:
                ev.append((d, nom, off, prev))
                prev = off
    return sorted(ev, key=lambda x: x[0])[:limit]


def ny_to_paris(h, m, d=None):
    d = d or dt.datetime.now(NY).date()
    return dt.datetime.combine(d, dt.time(h, m), tzinfo=NY).astimezone(TZ)


def open_windows():
    """Périodes où l'open 9:30 ET ne tombe pas à l'heure de Paris habituelle."""
    today = dt.datetime.now(NY).date()
    base = ny_to_paris(9, 30, today).strftime("%H:%M")
    segs, cur = [], None
    for k in range(0, 420):
        d = today + dt.timedelta(days=k)
        t = ny_to_paris(9, 30, d).strftime("%H:%M")
        if t != base:
            cur = [d, d, t] if cur is None else [cur[0], d, cur[2]]
        elif cur is not None:
            segs.append(tuple(cur))
            cur = None
    if cur is not None:
        segs.append(tuple(cur))
    return base, segs


def dst_panel():
    st.markdown("**Prochains changements d'heure**")
    for d, nom, off, prev in dst_events():
        sens = "passe à l'heure d'été" if off > prev else "repasse à l'heure d'hiver"
        st.markdown(f"- {_date_fr(d)} : {nom} {sens} ({_off_txt(off)})")
    st.caption("Tokyo ne change jamais d'heure.")

    base, segs = open_windows()
    o, n, c = ny_to_paris(9, 30), ny_to_paris(8, 30), ny_to_paris(16, 0)
    gap = (dt.datetime.now(TZ).utcoffset() - dt.datetime.now(NY).utcoffset()).total_seconds() / 3600
    eu_close = dt.datetime.combine(o.date(), dt.time(17, 30), tzinfo=TZ)
    chevauche = (eu_close - o).total_seconds() / 3600
    st.markdown(f"**Trader l'open de New York (9:30 ET) depuis la France** : {o:%H:%M} à Paris "
                f"(décalage de {gap:g} h aujourd'hui)")
    pts = [
        f"Les chiffres US de 8:30 ET (emploi, CPI) sortent à {n:%H:%M} Paris, soit 1 h avant l'open.",
        f"La clôture des Bourses européennes (17:30 Paris) tombe {chevauche:g} h après l'open : "
        f"la liquidité Europe + États-Unis se concentre de {o:%H:%M} à 17:30.",
        f"La clôture de New York (16:00 ET) est à {c:%H:%M} Paris : une séance qui se termine tard en soirée.",
    ]
    for s in segs[:2]:
        pts.append(f"Du {_date_fr(s[0])} au {_date_fr(s[1])}, l'open tombe à {s[2]} Paris au lieu de {base} "
                   f"(les États-Unis et l'Europe ne changent pas d'heure le même jour) : alertes, scripts et "
                   f"indicateurs réglés sur l'heure de Paris sont à décaler.")
    for p in pts:
        st.markdown(f"- {p}")


# =====================================================================
# INTERFACE
# =====================================================================
now_p = dt.datetime.now(TZ)
t_l, t_m, t_r = st.columns([1, 3, 1])
t_m.markdown(
    "<h1 style='text-align:center;margin:0;padding:0'>Trading Terminal</h1>"
    f"<div style='text-align:center;color:#8d8d95;font-size:0.9rem;margin-bottom:8px'>"
    f"{JOURS[now_p.weekday()].capitalize()} {now_p.day} {MOIS[now_p.month - 1]} {now_p.year}</div>",
    unsafe_allow_html=True)
if t_r.button("Rafraîchir"):
    st.cache_data.clear()
    st.rerun()


@auto(60)
def bandeau():
    try:
        q = quotes(tuple(t[1] for t in TICKER))
        components.html(ticker_html(q), height=84)
    except Exception as e:
        st.warning(f"Bandeau indisponible : {e}")


bandeau()

left, right = st.columns([1.15, 1])
with left:
    components.html(sessions_html(), height=370)
    components.html(ny_open_html(), height=128)
    with st.container(border=True):
        dst_panel()
with right:
    try:
        components.html(vix_html(), height=370)
    except Exception as e:
        st.warning(f"VIX indisponible : {e}")
    try:
        fv, fsrc = fear_greed()
        components.html(fng_html(fv, fsrc), height=285)
    except Exception as e:
        st.warning(f"Fear & Greed indisponible : {e}")

tabs = st.tabs(["GEX (SPX / NDX)", "Calendrier rouge", "News", "Carte du monde", "Divers"])

# ---------------------------- GEX ----------------------------
with tabs[0]:
    c1, c2, c3 = st.columns([1, 1, 1.4])
    sym = c1.radio("Indice", ["SPX", "NDX"], horizontal=True)
    mode = c2.radio("Échéances", ["ALL", "0DTE"], horizontal=True)
    niveau = c3.radio("Niveaux affichés en", ["Indice", "Futures (ES / NQ)"], horizontal=True)

    with st.expander("Source fiable : importer le fichier Cboe (recommandé)"):
        st.markdown(
            "Cboe n'autorise le téléchargement de ses données gratuites qu'à la main. "
            "1) Ouvrez la page options Cboe de l'indice : "
            "[NDX](https://www.cboe.com/data/quotes/ndx/options) (pour SPX, même adresse avec `spx` à la place de `ndx`). "
            "2) Mettez **Options Range = All**, cliquez **View Chain** puis **Download CSV**. "
            "3) Importez le fichier ici. Les niveaux sont alors calculés sur les vraies données Cboe. "
            "Une fois par jour suffit (l'open interest ne change qu'une fois par jour).")
        up = st.file_uploader("Fichier CSV Cboe", type=["csv"], key=f"up_{sym}")

    res, source, err = None, "", None
    try:
        spot = spot_price(sym)
        if up is not None:
            opts, spot_csv = parse_cboe_csv(up.getvalue())
            source = "Cboe (fichier importé)"
            spot = spot or spot_csv
        else:
            opts = options_yahoo(YH_OPT[sym])
            source = "Yahoo Finance (automatique, approximatif, 12 premières échéances)"
        if not spot:
            raise ValueError("Prix de l'indice indisponible.")
        res = gex_calc(opts, spot, mode)
    except Exception as e:
        err = e

    if err is not None:
        st.warning(f"GEX indisponible : {err}")
    else:
        shift = 0.0
        if niveau.startswith("Futures"):
            try:
                auto_b = basis_auto(sym)
            except Exception:
                auto_b = 0.0
            shift = st.number_input("Basis futures − indice (points, modifiable)",
                                    value=round(auto_b, 1), step=0.5)
        sf = lambda x: None if x is None else x + shift

        st.caption(f"{res['label']} · Source : {source}")
        a, b, c, d = st.columns(4)
        a.metric("Prix", fr(sf(res["spot"]), 1))
        b.metric("Gamma flip", fr(sf(res["flip"]), 1) if res["flip"] else "n/a",
                 f"{fr_signed((res['spot'] / res['flip'] - 1) * 100)} % du prix" if res["flip"] else None,
                 delta_color="off")
        c.metric("Call wall", fr(sf(res["call_wall"]), 0))
        d.metric("Put wall", fr(sf(res["put_wall"]), 0))

        e, f, g, h = st.columns(4)
        regime = "Gamma positif (volatilité amortie)" if res["net"] > 0 else "Gamma négatif (mouvements amplifiés)"
        e.metric("GEX net (Md$ / 1 %)", fr_signed(res["net"], 2), regime,
                 delta_color="normal" if res["net"] > 0 else "inverse")
        f.metric("Ratio put / call (OI)", fr(res["pc"], 2))
        g.metric(f"Max pain ({res['near']:%d/%m})", fr(sf(res["max_pain"]), 0) if res["max_pain"] else "n/a")
        h.metric("Mouvement attendu ±1σ", f"±{fr(res['em'], 0)} pts",
                 f"IV ATM {fr(res['atm_iv'] * 100, 1)} %", delta_color="off")

        per = res["per"]
        vue = per[(per.index > res["spot"] * 0.94) & (per.index < res["spot"] * 1.06)]
        fig = go.Figure()
        fig.add_bar(x=vue.index + shift, y=vue["C"], name="Calls", marker_color="#26a69a")
        fig.add_bar(x=vue.index + shift, y=vue["P"], name="Puts", marker_color="#ef5350")
        fig.add_vline(x=res["spot"] + shift, line_dash="dot", line_color="#ffffff", annotation_text="Prix")
        if res["flip"]:
            fig.add_vline(x=res["flip"] + shift, line_dash="dash", line_color="#ffa726", annotation_text="Flip")
        fig.add_vline(x=res["call_wall"] + shift, line_color="#26a69a", annotation_text="Call wall")
        fig.add_vline(x=res["put_wall"] + shift, line_color="#ef5350", annotation_text="Put wall")
        fig.update_layout(template="plotly_dark", barmode="relative", height=430,
                          xaxis_title="Strike", yaxis_title="GEX (Md$ / 1 %)",
                          margin=dict(l=10, r=10, t=30, b=10), legend=dict(orientation="h"))
        st.plotly_chart(fig, width="stretch")

        t1, t2 = st.columns(2)
        t1.markdown("**Top 3 call walls**")
        t1.dataframe(pd.DataFrame({"Strike": [fr(sf(k), 0) for k in res["top_calls"].index],
                                   "GEX (Md$)": [fr(v, 2) for v in res["top_calls"].values]}),
                     hide_index=True, width="stretch")
        t2.markdown("**Top 3 put walls**")
        t2.dataframe(pd.DataFrame({"Strike": [fr(sf(k), 0) for k in res["top_puts"].index],
                                   "GEX (Md$)": [fr(v, 2) for v in res["top_puts"].values]}),
                     hide_index=True, width="stretch")

        with st.expander("Profil du GEX selon le prix (d'où vient le gamma flip)"):
            pf = go.Figure(go.Scatter(x=res["grid"] + shift, y=res["prof"], mode="lines",
                                      line=dict(color="#ffa726")))
            pf.add_hline(y=0, line_color="#888")
            pf.add_vline(x=res["spot"] + shift, line_dash="dot", line_color="#fff")
            pf.update_layout(template="plotly_dark", height=320, xaxis_title="Prix",
                             yaxis_title="GEX net (Md$ / 1 %)", margin=dict(l=10, r=10, t=10, b=10))
            st.plotly_chart(pf, width="stretch")
        st.caption("Convention classique : les dealers sont longs gamma sur les calls et courts sur les puts. "
                   "Ce sont des niveaux de contexte, pas des signaux. Avec Yahoo, l'open interest est celui de la veille "
                   "et les chiffres sont approximatifs : importez le fichier Cboe pour plus de fiabilité.")

# ---------------------------- Calendrier ----------------------------
with tabs[1]:
    st.caption("ForexFactory : impact rouge et jours fériés (bank holidays), devises USD, EUR, GBP, JPY. Heure de Paris.")
    try:
        cal = calendrier()
        if cal.empty:
            st.info("Aucun événement rouge ou férié pour ces devises sur la période.")
        else:
            futur = cal[(cal["date"] >= dt.datetime.now(TZ)) & (cal["impact"] == "High")]
            if len(futur):
                r0 = futur.iloc[0]
                delta = r0["date"] - dt.datetime.now(TZ)
                hh, mm = divmod(int(delta.total_seconds() // 60), 60)
                st.info(f"Prochain événement rouge : {r0['country']} {r0['title']} "
                        f"({r0['date']:%a %d/%m %H:%M}), dans {hh // 24} j {hh % 24} h {mm} min")
            hauteur = min(120 + 38 * len(cal), 640)
            components.html(cal_html(cal), height=hauteur, scrolling=True)
    except Exception as e:
        st.warning(f"Calendrier indisponible : {e}")

# ---------------------------- News ----------------------------
with tabs[2]:
    n1, n2 = st.columns([1, 1])
    choix = n1.selectbox("Source", ["Auto"] + list(NEWS_SOURCES))
    mot = n2.text_input("Filtrer par mot-clé", placeholder="Fed, BCE, pétrole")
    nom, items = news(choix)
    if not items:
        st.warning("Aucune source n'a répondu pour le moment. Réessayez dans une minute.")
    else:
        if choix == "Auto" and nom != "FinancialJuice":
            st.info(f"FinancialJuice n'a rien renvoyé : affichage de {nom} à la place.")
        else:
            st.caption(f"Source : {nom}")
        st.caption("En rouge : les news à fort impact (étiquette du flux quand elle existe, sinon détection par mots-clés).")
        components.html(news_html(items, mot), height=640, scrolling=True)

# ---------------------------- Carte ----------------------------
with tabs[3]:
    m1, m2 = st.columns([1, 3])
    p = m1.radio("Vue", ["Carte plane", "Globe 3D"])
    couches = m2.multiselect("Couches", COUCHES, default=COUCHES[:3])
    try:
        fig_m, avert = carte_fig("natural earth" if p == "Carte plane" else "orthographic", couches)
        st.plotly_chart(fig_m, width="stretch")
        for a_ in avert:
            st.caption(a_)
    except Exception as e:
        st.warning(f"Carte indisponible : {e}")
    st.caption("Survolez une bourse pour voir l'indice, l'inflation, le taux directeur et le chômage du pays. "
               "Croix rouges : conflits. Triangles : risques climatiques saisonniers. Points colorés : événements "
               "climatiques en cours (NASA EONET).")

    with st.expander(f"Conflits en cours et ce qu'ils signifient pour les marchés (au {CONFLITS_DATE})"):
        for nm, _, _, sit, imp in CONFLITS:
            st.markdown(f"**{nm}** : {sit}  \n*Marchés :* {imp}")
        st.caption("Sources : Crisis Group (CrisisWatch, novembre 2026), CNBC, Reuters, Wikipédia. "
                   "Liste saisie à la main, à actualiser.")
    with st.expander("Climat : ENSO et risques saisonniers"):
        try:
            ph, an, per_ = enso()
            st.markdown(f"**ENSO (NOAA, indice ONI)** : {ph}, valeur {an:+.1f} °C sur la période {per_}.")
        except Exception as e:
            st.caption(f"ENSO indisponible : {e}")
        for nm, _, _, txt_, imp in RISQUES:
            st.markdown(f"**{nm}** : {txt_}  \n*Marchés :* {imp}")
        st.caption("Risques saisonniers typiques de décembre à mars : indicatifs, ce ne sont pas des prévisions.")
    with st.expander(f"Inflation, taux directeur et chômage par pays (valeurs au {MACRO_DATE})"):
        st.dataframe(pd.DataFrame([{"Pays": v[0], "Inflation": v[1], "Taux directeur": v[2], "Chômage": v[3]}
                                   for v in MACRO.values()]), hide_index=True, width="stretch")
        st.caption("Valeurs saisies à la main d'après les publications officielles et la presse financière. "
                   "Elles ne se mettent pas à jour toutes seules.")
    with st.expander("Essayer d'afficher World Monitor ici (peut rester vide si le site refuse l'intégration)"):
        st.link_button("Ouvrir finance.worldmonitor.app", "https://finance.worldmonitor.app")
        components.iframe("https://finance.worldmonitor.app", height=620)

# ---------------------------- Divers ----------------------------
with tabs[4]:
    nom_l, illum, age, pleine, nouvelle = lune()
    st.subheader("Lune")
    st.write(f"**{nom_l}**, {illum:.0f} % éclairée, âge du cycle : {age:.1f} j")
    st.write(f"Prochaine pleine lune : {pleine:%d/%m/%Y} · prochaine nouvelle lune : {nouvelle:%d/%m/%Y}")

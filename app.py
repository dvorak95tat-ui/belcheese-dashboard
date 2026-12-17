# app.py — Беловежские сыры · Аналитика (Финальная версия)
import os
import re
import datetime
import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st
import streamlit.components.v1 as components
from streamlit_echarts import st_echarts, JsCode

st.set_page_config(page_title="Беловежские сыры · Аналитика", page_icon="🌿", layout="wide")

PINE, PANEL, CREAM, MUTED = "#0d1f18", "#132a21", "#f2ede3", "#93a69b"
GOLD, AMBER, SAGE, TERRA, SKY = "#d8b45a", "#e0a43c", "#7fa88f", "#c4574e", "#8fb6c9"
PLOTLY_CONFIG = {"displayModeBar": False, "displaylogo": False, "scrollZoom": False,
                 "doubleClick": False, "editable": False, "staticPlot": False}
GRID, PAL = "rgba(242,237,227,.06)", ["#d8b45a", "#7fa88f", "#e0a43c", "#8fb6c9", "#c4574e", "#93a69b"]

st.markdown("""<style>
@import url('https://fonts.googleapis.com/css2?family=Manrope:wght@400;600;800&family=Playfair+Display:ital,wght@0,600;0,800;1,500&display=swap');
html,body,[class*="css"]{font-family:'Manrope',sans-serif}
header[data-testid="stHeader"],#MainMenu,footer{display:none}
.block-container{padding-top:1.6rem;max-width:1500px}
.stApp{background:radial-gradient(1200px 500px at 85% -10%,rgba(216,180,90,.07),transparent 60%),
  radial-gradient(900px 420px at -10% 110%,rgba(127,168,143,.06),transparent 60%),#0d1f18}
.brand{font-family:'Playfair Display',serif;font-weight:800;letter-spacing:.22em;font-size:26px;
  color:#f2ede3;text-transform:uppercase;line-height:1.1}
.brand em{color:#d8b45a;font-style:normal}
.tag{font-family:'Playfair Display',serif;font-style:italic;color:#93a69b;font-size:14px;margin-top:2px}
.rule{height:1px;background:linear-gradient(90deg,#d8b45a,rgba(216,180,90,0));margin:10px 0 18px}
.chip{display:inline-block;padding:6px 14px;border:1px solid rgba(216,180,90,.35);border-radius:999px;
  color:#d8b45a;font-size:12px;letter-spacing:.08em}
section[data-testid="stSidebar"]{background:#0a1a14;border-right:1px solid rgba(216,180,90,.15)}
section[data-testid="stSidebar"] .stButton>button{border-radius:999px;border:1px solid rgba(242,237,227,.14);
  background:rgba(242,237,227,.04);color:#cfd8cf;font-weight:600;letter-spacing:.05em;padding:10px 18px}
section[data-testid="stSidebar"] button[kind="primary"]{background:linear-gradient(135deg,#e6c476,#b98f2e);
  color:#10231b;border-color:transparent;box-shadow:0 8px 28px rgba(216,180,90,.25)}
.card{background:linear-gradient(160deg,rgba(242,237,227,.055),rgba(242,237,227,.015));
  border:1px solid rgba(216,180,90,.16);border-radius:18px;padding:16px 18px;transition:transform .25s,box-shadow .25s}
.card:hover{transform:translateY(-4px);border-color:rgba(216,180,90,.45);box-shadow:0 14px 44px rgba(0,0,0,.35)}
.kt{font-size:11px;color:#93a69b;text-transform:uppercase;letter-spacing:.14em;white-space:nowrap}
.kv{font-size:36px;font-weight:800;color:#f2ede3;line-height:1.15;margin-top:2px}
.ku{font-family:'Playfair Display',serif;font-style:italic;font-size:16px;color:#d8b45a;margin-left:4px}
.pos{color:#7fa88f;font-weight:700;font-size:12px}.neg{color:#c4574e;font-weight:700;font-size:12px}
.src{color:#6d8074;font-size:10px;margin-top:6px}
.hd{min-height:0}
.sec{font-family:'Playfair Display',serif;font-weight:600;font-size:20px;color:#f2ede3;margin:0}
.sub{color:#93a69b;font-size:12.5px;margin:2px 0 10px}
.ins{border-left:2px solid #d8b45a;padding:6px 12px;margin:6px 0;color:#cfd8cf;font-size:13px;
  background:rgba(216,180,90,.05);border-radius:0 10px 10px 0}
.js-plotly-plot,.js-plotly-plot .plotly,.js-plotly-plot .plotly .main-svg,
.js-plotly-plot .plotly .draglayer{touch-action:pan-y !important}
</style>""", unsafe_allow_html=True)


def gate():
    if st.session_state.get("bc_auth"):
        return
    st.markdown('<div class="brand" style="margin-top:10vh">Беловежские <em>сыры</em></div>'
                '<div class="tag">закрытая аналитика · введите пароль доступа</div>'
                '<div class="rule"></div>', unsafe_allow_html=True)
    pwd = st.text_input("Пароль доступа", type="password", placeholder="Пароль выдаёт владелец дашборда")
    if pwd:
        try:
            expected = st.secrets.get("APP_PASSWORD", "belcheese-2026")
        except Exception:
            expected = "belcheese-2026"
        if pwd == expected:
            st.session_state["bc_auth"] = True
            st.rerun()
        st.error("Неверный пароль.")
    st.stop()


gate()

DATE_RE = re.compile(r"\d{2}\.\d{2}\.\d{4}")


def norm(s):
    return re.sub(r"\s+", " ", str(s).replace("\xa0", " ")).strip().lower().replace(", ", ",")


def clean_num(v):
    if pd.isna(v):
        return 0.0
    s = re.sub(r"[^\d,.\-]", "", str(v).replace("\xa0", " ")).replace(",", ".")
    try:
        return float(s)
    except Exception:
        return 0.0


def fmt(x, d=0):
    return f"{float(x):,.{d}f}".replace(",", " ")


def to_py(obj):
    if isinstance(obj, np.generic):
        return obj.item()
    if isinstance(obj, np.ndarray):
        return [to_py(v) for v in obj.tolist()]
    if isinstance(obj, (pd.Timestamp, datetime.datetime, datetime.date)):
        return obj.isoformat()
    if isinstance(obj, dict):
        return {k: to_py(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [to_py(v) for v in obj]
    return obj


def parse_date_cell(v):
    if pd.isna(v):
        return None
    if isinstance(v, (pd.Timestamp, datetime.datetime, datetime.date)):
        return pd.to_datetime(v)
    s = str(v).strip()
    if DATE_RE.fullmatch(s):
        return pd.to_datetime(s, format="%d.%m.%Y")
    try:
        return pd.to_datetime(s)
    except Exception:
        return None


def plan_key(name):
    k = re.sub(r",?\s*тн\b", "", name)
    k = re.sub(r",?\s*руб\b", "", k)
    k = k.replace("в т.ч.", "").strip()
    return re.sub(r"\s+", " ", k).strip(" ,")


def norm_day(plan):
    """Норма выпуска/продаж в день: план месяца / календарных дней в месяце."""
    return plan / last.days_in_month if last.days_in_month > 0 else 0.0


@st.cache_data
def load_daily_data(path, mtime):
    raw = pd.read_excel(path, header=None, engine='xlrd')

    date_row_idx = None
    for i in range(len(raw)):
        cell_val = str(raw.iloc[i, 1]).strip().lower() if pd.notna(raw.iloc[i, 1]) else ""
        if "план" in cell_val:
            date_row_idx = i
            break
    if date_row_idx is None:
        raise ValueError("Не найдена строка 'План' в файле.")

    cols, dates_list = [], []
    for j in range(2, len(raw.columns)):
        d = parse_date_cell(raw.iloc[date_row_idx, j])
        if d is not None:
            cols.append(j)
            dates_list.append(d)
    if not cols:
        raise ValueError("Не найдены даты в строке плана.")

    section = "сырье"
    recs = []
    plans = {"сырье": {}, "производство": {}, "продажи": {}, "остатки": {}, "финансы": {}}

    for i in range(date_row_idx + 1, len(raw)):
        name = norm(raw.iloc[i, 0])
        plan_val = clean_num(raw.iloc[i, 1])
        if not name or name == "nan":
            continue

        # Якорные строки переключают секцию
        if "произведено" in name:
            section = "производство"
        elif "остатки на конец дня" in name:
            section = "остатки"
        elif "выручка" in name:
            section = "продажи"
        elif "рентабельность" in name or "прибыль" in name:
            section = "финансы"
        elif any(k in name for k in ["молоко", "цена", "% экстра", "% первый",
                                     "% высший", "белок", "на твердые",
                                     "на мягкие", "на масло"]):
            section = "сырье"

        # Планы — в текущую секцию
        if any(k in name for k in ["сыр,", "сыр фасованный", "фета,",
                                   "масло,", "масло гхи", "выручка",
                                   "в т.ч. фасованный", "в т.ч. масло гхи"]):
            plans[section][plan_key(name)] = plan_val

        for j, d in zip(cols, dates_list):
            val = clean_num(raw.iloc[i, j])
            if val != 0.0 or name in ["молоко: зачетный вес,тн", "цена"]:
                recs.append((d, section, name, val))

    df = pd.DataFrame(recs, columns=["date", "section", "metric", "value"])
    return df, pd.DatetimeIndex(dates_list), plans


# Все ключи M — БЕЗ пробела после запятой (как после norm())
M = {
    "milk": ("сырье", "молоко: зачетный вес,тн"),
    "price": ("сырье", "цена"),
    "extra": ("сырье", "% экстра"),
    "first": ("сырье", "% первый сорт"),
    "high": ("сырье", "% высший сорт"),
    "protein": ("сырье", "белок"),

    "milk_cheese_kg": ("сырье", "на твердые сыры"),
    "milk_soft_kg": ("сырье", "на мягкие сыры"),
    "milk_butter_kg": ("сырье", "на масло"),

    "p_rub": ("производство", "произведено,руб"),
    "p_cheese": ("производство", "сыр,тн"),
    "p_pack": ("производство", "сыр фасованный,тн"),
    "p_feta": ("производство", "фета,тн"),
    "p_butter": ("производство", "масло,тн"),
    "p_ghi": ("производство", "масло гхи,тн"),
    "p_whey": ("производство", "сыворотка подсырная,тн"),
    "p_cwhey": ("производство", "сыворотка концентрированная,тн"),
    "p_buth": ("производство", "пахта,тн"),
    "p_skim": ("производство", "обрат,тн"),

    "s_cheese": ("остатки", "сыр весовой,тн"),
    "s_pack": ("остатки", "сыр фасованный,тн"),
    "s_feta": ("остатки", "фета,тн"),
    "s_butter": ("остатки", "масло,тн"),
    "s_ghi": ("остатки", "масло гхи,тн"),

    "rev": ("продажи", "выручка,руб"),
    "v_cheese": ("продажи", "сыр,тн"),
    "v_pack": ("продажи", "в т.ч. фасованный,тн"),
    "v_feta": ("продажи", "фета,тн"),
    "v_butter": ("продажи", "масло,тн"),
    "v_ghi": ("продажи", "в т.ч. масло гхи,тн"),

    "profit": ("финансы", "прибыль от продаж,руб"),
    "margin": ("финансы", "рентабельность продаж,%"),
}


def ser(tidy, dates, k):
    sec, met = M[k]
    return (tidy[(tidy.section == sec) & (tidy.metric == met)]
            .groupby("date")["value"].sum()
            .reindex(dates, fill_value=0.0))


FILE_NAME = "Ежедневные данные.xls"

try:
    tidy, dates, PLANS_RAW = load_daily_data(FILE_NAME, os.path.getmtime(FILE_NAME))
except Exception as e:
    st.error(f"Ошибка загрузки '{FILE_NAME}': {e}")
    st.stop()


# ── Кэшируем расчёт серий по метрикам (привязано к mtime файла) ──
@st.cache_data
def compute_series(tidy, dates_iso, mtime):
    dates_ = pd.DatetimeIndex(pd.to_datetime(dates_iso))
    S_ = {k: ser(tidy, dates_, k) for k in M}
    S_["p_weighed"] = (S_["p_cheese"] - S_["p_pack"]).clip(lower=0)
    S_["v_weighed"] = (S_["v_cheese"] - S_["v_pack"]).clip(lower=0)
    return S_


dates_iso = [d.isoformat() for d in dates]
S = compute_series(tidy, dates_iso, os.path.getmtime(FILE_NAME))

PLAN = {
    "cheese": PLANS_RAW["производство"].get("сыр", 0),
    "pack": PLANS_RAW["производство"].get("сыр фасованный", 0),
    "feta": PLANS_RAW["производство"].get("фета", 0),
    "butter": PLANS_RAW["производство"].get("масло", 0),
    "ghi": PLANS_RAW["производство"].get("масло гхи", 0),
    "v_cheese": PLANS_RAW["продажи"].get("сыр", 0),
    "v_pack": PLANS_RAW["продажи"].get("фасованный", 0),
    "v_feta": PLANS_RAW["продажи"].get("фета", 0),
    "v_butter": PLANS_RAW["продажи"].get("масло", 0),
    "v_ghi": PLANS_RAW["продажи"].get("масло гхи", 0),
}


def typical(s):
    pos = s[s > 0]
    return float(pos.median()) if len(pos) else 0.0


full = (S["milk"] > 0.5 * typical(S["milk"])) & (S["p_cheese"] > 0.25 * typical(S["p_cheese"]))

with st.sidebar:
    st.markdown('<div class="brand" style="font-size:17px">Беловежские <em>сыры</em></div>'
                '<div class="tag" style="font-size:12px">панель аналитики</div>', unsafe_allow_html=True)
    st.markdown('<div class="rule"></div>', unsafe_allow_html=True)
    if "nav" not in st.session_state:
        st.session_state.nav = "Производство"
    for name in ["Производство", "Продажи", "Сырье"]:
        if st.button(name, use_container_width=True,
                     type="primary" if st.session_state.nav == name else "secondary"):
            st.session_state.nav = name
            st.rerun()
    st.markdown('<div class="rule"></div>', unsafe_allow_html=True)
    lo, hi = st.slider("Дни периода", 1, len(dates), (1, len(dates)))
    use_partial = st.checkbox("Учитывать неполный последний день", False)
    st.download_button("Экспорт CSV", tidy.to_csv(index=False).encode("utf-8-sig"), "data.csv")
    if st.button("Выйти", use_container_width=True):
        st.session_state.pop("bc_auth", None)
        st.rerun()

nav = st.session_state.nav
sel = dates[lo - 1:hi]
if not use_partial:
    sel = sel[full.reindex(sel, fill_value=True)]
if len(sel) == 0:
    st.warning("Нет данных за выбранный период.")
    st.stop()

W = {k: v.reindex(sel, fill_value=0.0) for k, v in S.items()}
lbl = [str(d.day) for d in sel]
lbl_tip = [f"{d.day}.{d.month}" for d in sel]

rate_days = max(1, int(full.reindex(sel, fill_value=False).sum()))
last = sel[-1]
days_left = max(last.days_in_month - last.day, 0)


def plan_note(fact, plan, unit, dec):
    rem = plan - fact
    if rem <= 0:
        return f"план выполнен · +{fmt(-rem, dec)} {unit}"
    if days_left:
        return f"осталось {fmt(rem, dec)} {unit} · нужно {fmt(rem / days_left, dec)} {unit}/день"
    return f"осталось {fmt(rem, dec)} {unit}"


def gauge_fig(v, plan, title):
    if plan == 0:
        return go.Figure()
    fact = float(v.sum())
    pct = 100 * fact / plan
    fill = 180 * min(pct, 120) / 120
    n = max(len(v), 1)
    step = fill / n
    cum = v.cumsum()
    fig = go.Figure()

    left = plan - fact
    if left > 0:
        summary = (f"<b>{title}</b><br>план месяца: {fmt(plan, 0)} тн<br>"
                   f"факт: {fmt(fact, 1)} тн · {pct:.0f}%<br>"
                   f"осталось: {fmt(left, 1)} тн")
    else:
        summary = (f"<b>{title}</b><br>план месяца: {fmt(plan, 0)} тн<br>"
                   f"факт: {fmt(fact, 1)} тн · {pct:.0f}%<br>"
                   f"план выполнен: +{fmt(-left, 1)} тн")

    # Невидимая подложка внутри шкалы (r < 0.7): при касании центра спидометра
    # показываем общую сводку. Кольцо и дневные сектора остаются сверху, поэтому
    # их собственные подсказки продолжают работать.
    fig.add_trace(go.Barpolar(
        theta=[90], width=[180], r=[0.7], base=[0],
        marker=dict(color="rgba(0,0,0,0.001)", line=dict(width=0)),
        hovertext=[summary], hoverinfo="text", showlegend=False))

    for a, b, col in [(0, 80, "rgba(210,98,90,.25)"),
                      (80, 100, "rgba(233,162,59,.25)"),
                      (100, 120, "rgba(134,181,150,.25)")]:
        fig.add_trace(go.Barpolar(
            theta=[0.75 * (a + b)], width=[1.5 * (b - a)],
            r=[1], base=[0.7],
            marker=dict(color=col, line=dict(width=0)),
            hoverinfo="skip"))

    colors, tips = [], []
    for i, (d, x) in enumerate(v.items()):
        done = float(cum.iloc[i])
        share = 100 * done / plan
        colors.append(TERRA if share < 80 else AMBER if share < 100 else SAGE)
        left = plan - done
        tail = (f"до плана: {fmt(left, 1)} т ({100 * left / plan:.0f}%)"
                if left > 0 else f"план выполнен, +{fmt(-left, 1)} т")
        tips.append(
            f"<b>{d:%d.%m}</b><br>за день: {x:.1f} т<br>"
            f"с начала месяца: {fmt(done, 1)} т · {share:.0f}%<br>{tail}")

    fig.add_trace(go.Barpolar(
        theta=[step * (i + 0.5) for i in range(n)],
        width=[step] * n, r=[1] * n, base=[0.7] * n,
        marker=dict(color=colors, line=dict(color=PINE, width=1)),
        hovertext=tips, hoverinfo="text"))

    # Незаполненная часть кольца: подсказка с общей сводкой по плану.
    rem = max(0.0, 180.0 - fill)
    if rem > 0.5:
        fig.add_trace(go.Barpolar(
            theta=[fill + rem / 2], width=[rem], r=[1], base=[0.7],
            marker=dict(color="rgba(0,0,0,0.001)", line=dict(width=0)),
            hovertext=[summary], hoverinfo="text", showlegend=False))

    fill_clamped = max(0.0, min(fill, 180.0))
    fig.add_trace(go.Scatterpolar(
        theta=[fill_clamped, fill_clamped], r=[0, 0.95],
        mode="lines", line=dict(color=CREAM, width=3),
        hoverinfo="skip"))
    fig.add_trace(go.Scatterpolar(
        theta=[0], r=[0], mode="markers",
        marker=dict(size=12, color=GOLD), hoverinfo="skip"))

    fig.update_layout(
        polar=dict(
            bgcolor="rgba(0,0,0,0)", sector=[0, 180],
            domain=dict(x=[0.04, 0.96], y=[0.02, 0.78]),
            radialaxis=dict(visible=False, range=[0, 1]),
            angularaxis=dict(visible=False, rotation=180, direction="clockwise")),
        showlegend=False,
        dragmode=False,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        margin=dict(l=4, r=4, t=36, b=28),
        height=220,
        xaxis=dict(visible=False),
        yaxis=dict(visible=False),
        hoverlabel=dict(bgcolor=PANEL, bordercolor=GOLD,
                        font=dict(color=CREAM, size=12)),
        annotations=[
            dict(x=0.5, y=0.96, xref="paper", yref="paper",
                 yanchor="bottom", showarrow=False,
                 text=f"<b>{title}</b>", font=dict(size=14, color=GOLD)),
            dict(x=0.5, y=0.42, xref="paper", yref="paper",
                 showarrow=False, yanchor="middle",
                 text=f"<b>{pct:.0f}%</b>", font=dict(size=25, color=CREAM),
                 hovertext=summary, hoverlabel=dict(bgcolor=PANEL, bordercolor=GOLD,
                                                    font=dict(color=CREAM, size=12)),
                 captureevents=True),
            dict(x=0.5, y= -0.06, xref="paper", yref="paper",
                 yanchor="top", showarrow=False,
                 text=f"{fmt(fact, 1)} / {fmt(plan, 0)} тн",
                 font=dict(size=13, color=MUTED),
                 hovertext=summary, hoverlabel=dict(bgcolor=PANEL, bordercolor=GOLD,
                                                    font=dict(color=CREAM, size=12)),
                 captureevents=True),
        ])
    return fig


def delta(k):
    v = S[k][full.reindex(S[k].index, fill_value=False)]
    v = v[v.index.isin(sel)]
    if len(v) < 2 or v.iloc[-2] == 0:
        return 0.0
    return float(100 * (v.iloc[-1] - v.iloc[-2]) / abs(v.iloc[-2]))


def card(col, title, val, unit, src, dkey=None, dec=0, plan=None,
         extra_html="", hide_period=False):
    with col:
        d = delta(dkey) if dkey and not plan else None
        if plan:
            pct = 100 * val / plan if plan > 0 else 0
            dh = (f'<div class="{"pos" if pct >= 100 else "neg"}">{pct:.0f}% плана · '
                  f'план {fmt(plan, dec)} {unit}</div>')
        elif d is not None:
            dh = (f'<div class="{"pos" if d >= 0 else "neg"}">'
                  f'{"+" if d >= 0 else ""}{d:.1f}% к пред. полному дню</div>')
        elif hide_period:
            dh = ""
        else:
            dh = '<div class="src">за период</div>'
        st.markdown(
            f'<div class="card"><div class="kt">{title}</div>'
            f'<div class="kv">{fmt(val, dec)}<span class="ku">{unit}</span></div>'
            f'{dh}{extra_html}</div>',
            unsafe_allow_html=True)
        if dkey:
            sp = go.Figure(go.Scatter(
                x=lbl, y=W[dkey], mode="lines+markers",
                line=dict(color=GOLD, width=2), fill="tozeroy",
                fillcolor="rgba(216,180,90,.12)",
                marker=dict(size=4, color=GOLD),
                customdata=lbl_tip,
                hovertemplate="%{customdata}: %{y}<extra></extra>"))
            sp.update_layout(height=44, margin=dict(l=0, r=0, t=4, b=0),
                             paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                             xaxis=dict(type='category', visible=False,
                                        categoryorder='array', categoryarray=lbl,
                                        fixedrange=True),
                             yaxis=dict(visible=False, fixedrange=True), hovermode="x",
                             showlegend=False, dragmode=False)
            st.plotly_chart(sp, use_container_width=True, config=PLOTLY_CONFIG)


def head(t, s):
    st.markdown(f'<div class="hd"><p class="sec">{t}</p><p class="sub">{s}</p></div>',
                unsafe_allow_html=True)


def ins(items):
    st.markdown("".join(f'<div class="ins">{t}</div>' for t in items), unsafe_allow_html=True)


def base(h=300, **over):
    d = dict(height=h, margin=dict(l=8, r=8, t=8, b=8),
             paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
             font=dict(family="Manrope", color=CREAM, size=12),
             hoverlabel=dict(bgcolor=PANEL, bordercolor=GOLD, font=dict(color=CREAM)),
             xaxis=dict(gridcolor=GRID, zeroline=False, type='category',
                        categoryorder='array', categoryarray=lbl, fixedrange=True),
             yaxis=dict(gridcolor=GRID, zeroline=False, fixedrange=True),
             dragmode=False,
             legend=dict(orientation="h", y=-0.18, font=dict(size=11)))
    for k, v in over.items():
        d[k] = {**d[k], **v} if isinstance(v, dict) and isinstance(d.get(k), dict) else v
    return d


def ech(o, h="320px"):
    st_echarts(options=to_py(o), height=h)


def calendar_opt(vals, mx, label):
    cells, hover = [], []
    for d, v in vals.items():
        d = pd.to_datetime(d)
        q = round(float(v), 1)
        iso = d.strftime("%Y-%m-%d")
        cells.append({"name": str(d.day), "value": [iso, q]})
        hover.append({"name": f"{d.day}.{d.month} - {q:.1f} {label}", "value": [iso, q]})

    if sel[0].month == sel[-1].month and sel[0].year == sel[-1].year:
        cal_range = sel[0].strftime("%Y-%m")
    else:
        cal_range = [sel[0].strftime("%Y-%m"), sel[-1].strftime("%Y-%m")]

    return {
        "backgroundColor": "transparent",
        "tooltip": {"trigger": "item", "confine": True, "backgroundColor": PANEL,
                    "borderColor": GOLD, "textStyle": {"color": CREAM, "fontSize": 12}},
        "visualMap": {"min": 0, "max": max(float(mx), 1.0), "dimension": 1, "seriesIndex": 0,
                      "calculable": False, "orient": "horizontal", "left": "center", "bottom": 10,
                      "inRange": {"color": ["#132a21", SAGE, GOLD]},
                      "textStyle": {"color": MUTED}},
        "calendar": {"top": 40, "left": 60, "right": 20, "bottom": 60,
                     "cellSize": ["auto", 32], "range": cal_range, "firstDay": 1,
                     "itemStyle": {"borderWidth": 2, "borderColor": PINE, "color": "#132a21"},
                     "dayLabel": {"color": MUTED,
                                  "nameMap": ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"],
                                  "fontSize": 11},
                     "monthLabel": {"color": GOLD, "nameMap": "ru", "fontSize": 13, "margin": 6},
                     "yearLabel": {"show": False}},
        "series": [
            {"type": "heatmap", "coordinateSystem": "calendar", "data": cells,
             "tooltip": {"show": False},
             "label": {"show": True, "formatter": "{b}", "fontSize": 10, "fontWeight": 700,
                       "color": CREAM, "textBorderColor": PINE, "textBorderWidth": 2},
             "itemStyle": {"borderRadius": 4},
             "emphasis": {"itemStyle": {"shadowBlur": 12,
                                        "shadowColor": "rgba(216,180,90,.5)"}}},
            {"type": "heatmap", "coordinateSystem": "calendar", "data": hover,
             "tooltip": {"show": True, "formatter": "{b}"}, "label": {"show": False},
             "itemStyle": {"color": "rgba(0,0,0,0)", "borderWidth": 0},
             "emphasis": {"itemStyle": {"color": "rgba(216,180,90,.18)", "borderWidth": 0}},
             "z": 3},
        ],
    }


h1, h2 = st.columns([0.72, 0.28])
with h1:
    st.markdown(
        '<div class="brand">Беловежские <em>сыры</em></div>'
        '<div class="tag">мастерство, проверенное временем · ежедневная аналитика</div>',
        unsafe_allow_html=True)
with h2:
    st.markdown(
        f'<div style="text-align:right"><span class="chip">'
        f'{sel[0]:%d.%m} – {sel[-1]:%d.%m.%Y}</span></div>',
        unsafe_allow_html=True)
st.markdown('<div class="rule"></div>', unsafe_allow_html=True)

# ================= ПРОИЗВОДСТВО =================
if nav == "Производство":
    cheese = W["p_cheese"]
    days_m = last.days_in_month
    milk_cheese_kg = W["milk_cheese_kg"]
    milk_soft_kg = W["milk_soft_kg"]
    milk_butter_kg = W["milk_butter_kg"]

    prods = [
        ("Выпуск сыра", cheese, PLAN["cheese"], GOLD),
        ("Сыр фасованный", W["p_pack"], PLAN["pack"], AMBER),
        ("Фета", W["p_feta"], PLAN["feta"], SAGE),
        ("Масло сливочное", W["p_butter"], PLAN["butter"], SKY),
        ("Масло ГХИ", W["p_ghi"], PLAN["ghi"], "#b98f2e"),
    ]
    c = st.columns(5)
    card(c[0], "Выпуск сыра, всего", cheese.sum(), "тн",
         "сыр, тн (включая фасованный)", dec=1, plan=PLAN["cheese"])
    card(c[1], "Сыр фасованный", W["p_pack"].sum(), "тн",
         "в т.ч. в выпуске сыра", dec=1, plan=PLAN["pack"])
    card(c[2], "Фета", W["p_feta"].sum(), "тн",
         "фета, тн (пр-во)", dec=1, plan=PLAN["feta"])
    card(c[3], "Масло сливочное", W["p_butter"].sum(), "тн",
         "масло, тн (пр-во, без ГХИ)", dec=1, plan=PLAN["butter"])
    card(c[4], "Масло ГХИ", W["p_ghi"].sum(), "тн",
         "масло гхи, тн (пр-во)", dec=1, plan=PLAN["ghi"])

    dnames = ["сыр весовой", "сыр фасованный", "фета", "масло сливочное", "ГХИ"]
    dc = st.columns(5)
    for col, (nm, v, plan, cl), title in zip(dc, prods, dnames):
        with col:
            nd = norm_day(plan)
            fig = go.Figure()
            fig.add_trace(go.Bar(
                x=lbl, y=v, marker_color=cl, showlegend=False,
                customdata=lbl_tip,
                hovertemplate="%{customdata}: %{y:.1f} тн<extra></extra>"))
            fig.add_trace(go.Scatter(
                x=lbl, y=[nd] * len(lbl), mode="lines+markers",
                line=dict(color=CREAM, width=2, dash="dot"),
                marker=dict(size=4, color=CREAM),
                showlegend=False,
                hovertemplate="норма %{y:.1f} тн/день<extra></extra>"))
            fig.update_layout(**base(
                240, hovermode="x unified",
                margin=dict(l=8, r=8, t=10, b=22),
                xaxis=dict(tickfont=dict(size=10), nticks=10)))
            st.plotly_chart(fig, use_container_width=True,
                            config=PLOTLY_CONFIG)
            st.markdown(
                f'<div style="font-size:12px; color:#93a69b; margin-top:0px; '
                f'text-align:center;">рекорд '
                f'<span style="color:{cl}; font-weight:bold;">{v.max():.1f} тн</span> '
                f'<span style="color:#6d8074">({v.idxmax():%d.%m})</span></div>',
                unsafe_allow_html=True)

    st.markdown("<div style='margin-top: 40px;'></div>", unsafe_allow_html=True)
    head("План месяца: факт к плану", "")
    gc = st.columns(5)
    for col, (nm, v, plan, cl) in zip(gc, prods):
        with col:
            st.plotly_chart(gauge_fig(v, plan, nm), use_container_width=True,
                            config=PLOTLY_CONFIG)

    st.markdown("<div style='margin-top: 20px;'></div>", unsafe_allow_html=True)
    a, b = st.columns([1.5, 1])
    with a:
        head("Баланс молока, тн", "")
        flows = [
            ("Твердые сыры", float(W["milk_cheese_kg"].sum()) / 1000, GOLD),
            ("Мягкие сыры", float(W["milk_soft_kg"].sum()) / 1000, SAGE),
            ("Масло", float(W["milk_butter_kg"].sum()) / 1000, SKY),
        ]
        milk_total = float(W["milk"].sum())
        used = sum(v for _, v, _ in flows)
        gap = milk_total - used
        if gap > 0:
            flows.append(("Потери / невязка", gap, "#41564c"))
        elif gap < 0:
            flows.append(("Расхождение (перерасход)", abs(gap), TERRA))

        sankey_data = [{"name": "Молоко", "itemStyle": {"color": GOLD}}]
        for n, _, cl in flows:
            node = {"name": n, "itemStyle": {"color": cl}}
            if n == "Потери / невязка":
                node["label"] = {"formatter": "Потери /\nневязка"}
            elif n == "Расхождение (перерасход)":
                node["label"] = {"formatter": "Расхождение\n(перерасход)"}
            sankey_data.append(node)

        ech({
            "backgroundColor": "transparent",
            "tooltip": {"trigger": "item"},
            "series": [{
                "type": "sankey", "emphasis": {"focus": "adjacency"},
                "left": 10, "right": 110, "top": 10, "bottom": 10,
                "nodeGap": 12, "nodeWidth": 15,
                "data": sankey_data,
                "links": [{"source": "Молоко", "target": n, "value": round(float(v), 1)}
                          for n, v, _ in flows if v > 0],
                "lineStyle": {"color": "gradient", "curveness": .5, "opacity": .45},
                "label": {"color": CREAM, "fontSize": 11, "position": "right", "lineHeight": 14},
                "itemStyle": {"borderWidth": 0},
            }],
        }, "340px")
    with b:
        head("Календарь выпуска сыра", "")
        ech(calendar_opt(cheese, cheese.max(), "тн"), "340px")

    head("Жидкая продукция, тн по дням", "")
    c1, c2, c3 = st.columns(3)
    liq_mini = [("Сыворотка конц.", "p_cwhey", GOLD, c1),
                ("Пахта", "p_buth", SAGE, c2),
                ("Обрат", "p_skim", TERRA, c3)]
    for nm, k, cl, col in liq_mini:
        with col:
            st.markdown(
                f'<div style="text-align:center;margin-bottom:5px;">'
                f'<span style="color:{cl};font-size:13px;font-weight:600;">{nm}</span></div>',
                unsafe_allow_html=True)

            r, g, b = int(cl[1:3], 16), int(cl[3:5], 16), int(cl[5:7], 16)

            fig_mini = go.Figure()
            fig_mini.add_trace(go.Scatter(
                x=lbl, y=W[k], mode="markers",
                marker=dict(size=13, color=f"rgba({r},{g},{b},0.22)"),
                hoverinfo="skip", showlegend=False))
            fig_mini.add_trace(go.Scatter(
                x=lbl, y=W[k], mode="lines+markers",
                line=dict(color=cl, width=2),
                marker=dict(size=5, color=cl,
                            line=dict(color=CREAM, width=1)),
                fill="tozeroy",
                fillcolor=f"rgba({r},{g},{b},0.12)",
                customdata=lbl_tip,
                hovertemplate="%{customdata}: %{y:.1f} тн<extra></extra>"))
            fig_mini.update_layout(
                **base(120, margin=dict(l=0, r=0, t=5, b=0),
                       xaxis=dict(visible=False), yaxis=dict(visible=False),
                       hovermode="x", showlegend=False))
            st.plotly_chart(fig_mini, use_container_width=True,
                            config=PLOTLY_CONFIG)
            st.markdown(
                f'<div style="text-align:center;margin-top:-10px;margin-bottom:10px;">'
                f'<span style="color:{cl};font-size:15px;font-weight:800;">'
                f'{fmt(W[k].sum())} тн</span></div>',
                unsafe_allow_html=True)

    partial = [d.strftime('%d.%m') for d in dates[lo - 1:hi] if not full[d]]
    wn, wv, wp, _ = max(prods, key=lambda g: (g[2] - g[1].sum()) / g[2] if g[2] else 0)
    ins([
        f"Больше всего отстаёт: {wn.lower()} — не хватает {fmt(wp - wv.sum(), 1)} тн "
        f"({100 * (wp - wv.sum()) / wp:.1f}% плана)." if wp else "План не задан.",
        f"Выпуск сыра {100 * cheese.sum() / PLAN['cheese']:.0f}% месячного плана за "
        f"{len(sel)} дн. ({100 * len(sel) / days_m:.0f}% месяца).",
        (f"Неполный день {', '.join(partial)}: выпуск сыра не выгружен полностью — " +
         ("учтён в расчёте." if use_partial else "исключён из расчёта.")) if partial
        else "Все дни периода полные.",
    ])

# ================= ПРОДАЖИ =================
elif nav == "Продажи":
    def card_sale(col, title, val, unit, dkey=None, dec=0, plan=None,
                  extra_html="", hide_period=False, analysis="", accent=None):
        with col:
            d = delta(dkey) if dkey and not plan else None
            if plan:
                pct = 100 * val / plan if plan > 0 else 0
                dh = (f'<div class="{"pos" if pct >= 100 else "neg"}">{pct:.0f}% плана · '
                      f'план {fmt(plan, dec)} {unit}</div>')
            elif d is not None:
                dh = (f'<div class="{"pos" if d >= 0 else "neg"}">'
                      f'{"+" if d >= 0 else ""}{d:.1f}% к пред. полному дню</div>')
            elif hide_period:
                dh = ""
            else:
                dh = '<div class="src">за период</div>'

            an_html = ""
            if analysis:
                an_cls = "pos" if accent == "pos" else "neg" if accent == "neg" else "src"
                an_html = (f'<div class="{an_cls}" style="font-size:10.5px; '
                           f'line-height:1.3; margin-top:6px;">{analysis}</div>')

            st.markdown(
                f'<div class="card" style="display:flex; flex-direction:column; '
                f'justify-content:space-between; min-height:132px;">'
                f'<div><div class="kt">{title}</div>'
                f'<div class="kv">{fmt(val, dec)}<span class="ku">{unit}</span></div>'
                f'{dh}{extra_html}</div>'
                f'{an_html}</div>',
                unsafe_allow_html=True)
            if dkey:
                sp = go.Figure(go.Scatter(
                    x=lbl, y=W[dkey], mode="lines+markers",
                    line=dict(color=GOLD, width=2), fill="tozeroy",
                    fillcolor="rgba(216,180,90,.12)",
                    marker=dict(size=4, color=GOLD),
                    customdata=lbl_tip,
                    hovertemplate="%{customdata}: %{y}<extra></extra>"))
                sp.update_layout(height=44, margin=dict(l=0, r=0, t=4, b=0),
                                 paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                                 xaxis=dict(type='category', visible=False,
                                            categoryorder='array', categoryarray=lbl,
                                            fixedrange=True),
                                 yaxis=dict(visible=False, fixedrange=True), hovermode="x",
                                 showlegend=False, dragmode=False)
                st.plotly_chart(sp, use_container_width=True,
                                config=PLOTLY_CONFIG)

    v_cheese = W["v_cheese"]
    v_weighed = W["v_weighed"]
    v_feta = W["v_feta"]
    v_ghi = W["v_ghi"]
    v_butter_pure = (W["v_butter"] - W["v_ghi"]).clip(lower=0)

    prods_sale = [
        ("Отгружено сыра, всего", v_cheese, PLAN["v_cheese"], GOLD),
        ("Сыр фасованный", W["v_pack"], PLAN["v_pack"], AMBER),
        ("Фета", v_feta, PLAN["v_feta"], SAGE),
        ("Масло сливочное", v_butter_pure, PLAN["v_butter"], SKY),
        ("Масло ГХИ", v_ghi, PLAN["v_ghi"], "#b98f2e"),
    ]
    src_sale = [
        "сыр (всего), тн",
        "в т.ч. в отгрузке сыра",
        "фета, тн (продажи)",
        "масло, тн (продажи, без ГХИ)",
        "масло гхи, тн (продажи)",
    ]

    # 1) Карточки отгрузки
    c = st.columns(5)
    card(c[0],
         'Отгружено сыра <span style="font-size:9px;color:#6d8074;'
         'font-weight:400;letter-spacing:.08em;">всего</span>',
         v_cheese.sum(), "тн", src_sale[0], dec=1, plan=PLAN["v_cheese"])
    card(c[1], "Сыр фасованный", W["v_pack"].sum(), "тн", src_sale[1],
         dec=1, plan=PLAN["v_pack"])
    card(c[2], "Фета", v_feta.sum(), "тн", src_sale[2],
         dec=1, plan=PLAN["v_feta"])
    card(c[3], "Масло сливочное", v_butter_pure.sum(), "тн", src_sale[3],
         dec=1, plan=PLAN["v_butter"])
    card(c[4], "Масло ГХИ", v_ghi.sum(), "тн", src_sale[4],
         dec=1, plan=PLAN["v_ghi"])

    # 2) Верхние графики по дням (факт + норма)
    dnames_sale = ["сыр (всего)", "сыр фасованный", "фета", "масло сливочное", "ГХИ"]
    dc = st.columns(5)
    for col, (nm, v, plan, cl), title in zip(dc, prods_sale, dnames_sale):
        with col:
            nd = norm_day(plan)
            fig = go.Figure()
            fig.add_trace(go.Bar(
                x=lbl, y=v, marker_color=cl, showlegend=False,
                customdata=lbl_tip,
                hovertemplate="%{customdata}: %{y:.1f} тн<extra></extra>"))
            fig.add_trace(go.Scatter(
                x=lbl, y=[nd] * len(lbl), mode="lines+markers",
                line=dict(color=CREAM, width=2, dash="dot"),
                marker=dict(size=4, color=CREAM),
                showlegend=False,
                hovertemplate="норма %{y:.1f} тн/день<extra></extra>"))
            fig.update_layout(**base(
                240, hovermode="x unified",
                margin=dict(l=8, r=8, t=10, b=22),
                xaxis=dict(tickfont=dict(size=10), nticks=10)))
            st.plotly_chart(fig, use_container_width=True,
                            config=PLOTLY_CONFIG)
            st.markdown(
                f'<div style="font-size:12px;color:#93a69b;margin-top:0px;'
                f'text-align:center;">рекорд '
                f'<span style="color:{cl};font-weight:bold;">{v.max():.1f} тн</span> '
                f'<span style="color:#6d8074">({v.idxmax():%d.%m})</span></div>',
                unsafe_allow_html=True)

    # 3) Gauge: план месяца
    st.markdown("<div style='margin-top: 16px;'></div>", unsafe_allow_html=True)
    head("План месяца по продажам: факт к плану", "")
    gc = st.columns(5)
    for col, (nm, v, plan, cl) in zip(gc, prods_sale):
        with col:
            st.plotly_chart(gauge_fig(v, plan, nm), use_container_width=True,
                            config=PLOTLY_CONFIG)

    # ── ОСТАТКИ ──────────────────────────────────────────────────────────
    st.markdown("<div style='margin-top: 28px;'></div>", unsafe_allow_html=True)
    head("Остатки на конец дня, тн", "")
    st.markdown("<div style='margin-top: 12px;'></div>", unsafe_allow_html=True)

    st_keys = [
        ("Сыр весовой", "s_cheese", GOLD),
        ("Сыр фасованный", "s_pack", AMBER),
        ("Фета", "s_feta", SAGE),
        ("Масло сливочное", "s_butter", SKY),
        ("Масло ГХИ", "s_ghi", "#b98f2e"),
    ]
    sale_for = {
        "s_cheese": v_weighed,
        "s_pack": W["v_pack"],
        "s_feta": v_feta,
        "s_butter": v_butter_pure,
        "s_ghi": v_ghi,
    }

    # 3.1) Карточка + спарклайн-одуванчик + запас в днях
    oc = st.columns(5)
    for col, (nm, k, cl) in zip(oc, st_keys):
        with col:
            val_end = float(W[k].iloc[-1])
            val_start = float(W[k].iloc[0])
            chg = val_end - val_start
            chg_pct = (100 * chg / val_start) if val_start else 0.0

            chg_cls = "pos" if chg <= 0 else "neg"
            sign = "+" if chg >= 0 else ""
            delta_html = (
                f'<div class="{chg_cls}" style="margin-top:4px; white-space:nowrap;">'
                f'{sign}{fmt(chg, 1)} тн ({sign}{chg_pct:.1f}%) к началу</div>'
                if len(sel) > 1 else
                '<div class="src">за один день</div>'
            )

            r, g, b = int(cl[1:3], 16), int(cl[3:5], 16), int(cl[5:7], 16)
            y_vals = W[k].values.astype(float)
            y_min, y_max = float(y_vals.min()), float(y_vals.max())

            fig_k = go.Figure()
            fig_k.add_trace(go.Scatter(
                x=lbl, y=W[k], mode="markers",
                marker=dict(size=13, color=y_vals,
                            colorscale=[[0, SAGE], [0.5, AMBER], [1, TERRA]],
                            cmin=y_min, cmax=y_max, opacity=0.22),
                hoverinfo="skip", showlegend=False))
            fig_k.add_trace(go.Scatter(
                x=lbl, y=W[k], mode="lines+markers",
                line=dict(color=cl, width=2),
                marker=dict(size=5, color=y_vals,
                            colorscale=[[0, SAGE], [0.5, AMBER], [1, TERRA]],
                            cmin=y_min, cmax=y_max,
                            line=dict(color=CREAM, width=1)),
                fill="tozeroy",
                fillcolor=f"rgba({r},{g},{b},0.12)",
                customdata=lbl_tip,
                hovertemplate="%{customdata}: %{y:.1f} тн<extra></extra>"))
            fig_k.update_layout(**base(
                70, margin=dict(l=0, r=0, t=2, b=0),
                xaxis=dict(visible=False),
                yaxis=dict(visible=False),
                hovermode="x", showlegend=False))

            st.markdown(
                f'<div class="card" style="padding:14px 16px;">'
                f'<div class="kt">{nm}</div>'
                f'<div class="kv" style="font-size:28px;">{fmt(val_end, 1)}'
                f'<span class="ku">тн</span></div>'
                f'{delta_html}'
                f'</div>',
                unsafe_allow_html=True)
            st.markdown("<div style='margin-top: 10px;'></div>", unsafe_allow_html=True)
            st.plotly_chart(fig_k, use_container_width=True,
                            config=PLOTLY_CONFIG)

            sales = sale_for[k]
            pos_days = sales[sales > 0]
            avg_day = float(pos_days.mean()) if len(pos_days) else 0.0
            if avg_day > 0:
                cover = val_end / avg_day
                cover_int = int(round(cover))
                if cover < 3:
                    c_txt, c_col = f"запас {cover_int} дн · дефицит", AMBER
                elif cover > 10:
                    c_txt, c_col = f"запас {cover_int} дн · затоваривание", TERRA
                else:
                    c_txt, c_col = f"запас {cover_int} дн · норма", SAGE
            else:
                c_txt, c_col = "нет продаж за период", MUTED

            st.markdown(
                f'<div style="font-size:11px; text-align:center; '
                f'margin-top:-6px; white-space:nowrap; '
                f'color:{c_col}; font-weight:700;">{c_txt}</div>',
                unsafe_allow_html=True)

    # 4) Финансы: заголовок → карточки (с анализом) → графики
    st.markdown("<div style='margin-top: 28px;'></div>", unsafe_allow_html=True)
    head("Прибыль и рентабельность", "за период")
    st.markdown("<div style='margin-top: 8px;'></div>", unsafe_allow_html=True)

    loss = [d for d in sel if W["profit"].loc[d] < 0]
    loss_sum = float(W["profit"][W["profit"] < 0].sum())

    rev_sum = float(W["rev"].sum())
    profit_sum = float(W["profit"].sum())
    margin_avg = 100 * profit_sum / rev_sum if rev_sum else 0.0
    margin_series = W["margin"][W["rev"] > 0]
    margin_min = float(margin_series.min()) if len(margin_series) else 0.0
    margin_max = float(margin_series.max()) if len(margin_series) else 0.0
    best_rev_day = W["rev"].idxmax()
    best_profit_day = W["profit"].idxmax()
    best_profit_share = (100 * W["profit"].loc[best_profit_day] / profit_sum
                         if profit_sum else 0.0)
    rev_avg_day = rev_sum / max(len(sel), 1)

    c = st.columns(4)
    card_sale(
        c[0], "Выручка", rev_sum / 1e6, "млн ₽", dec=2, hide_period=True,
        analysis=(f"лучший день {best_rev_day:%d.%m} — "
                  f"{fmt(W['rev'].loc[best_rev_day] / 1000, 1)} тыс ₽<br>"
                  f"в среднем {fmt(rev_avg_day / 1000, 0)} тыс ₽/день"),
        accent="pos")

    card_sale(
        c[1], "Прибыль", profit_sum / 1e6, "млн ₽", dec=2, hide_period=True,
        analysis=(f"лучший день {best_profit_day:%d.%m} — "
                  f"{fmt(W['profit'].loc[best_profit_day] / 1000, 1)} тыс ₽<br>"
                  f"это {best_profit_share:.0f}% всей прибыли за период"),
        accent="pos")

    card_sale(
        c[2], "Рентабельность", margin_avg, "%", hide_period=True,
        analysis=(f"разброс по дням: {margin_min:.1f}% … {margin_max:.1f}%<br>"
                  f"по дням с выручкой"),
        accent="pos" if margin_avg >= 0 else "neg")

    loss_extra = (
        f'<div class="neg" style="margin-top:4px;">сумма убытка: '
        f'{fmt(loss_sum / 1000, 1)} тыс ₽</div>' if loss_sum < 0
        else '<div class="pos" style="margin-top:4px;">убыточных дней нет</div>'
    )
    avg_loss = loss_sum / len(loss) if loss else 0.0
    card_sale(
        c[3], "Убыточных дней", len(loss), "дн.",
        extra_html=loss_extra, hide_period=True,
        analysis=(f"в среднем {fmt(avg_loss / 1000, 1)} тыс ₽ на убыточный день"
                  if loss else "убыточных дней нет"),
        accent="neg" if loss else "pos")

    # 5) Графики: выручка, прибыль, рентабельность
    st.markdown("<div style='margin-top: 36px;'></div>", unsafe_allow_html=True)
    g1, g2, g3 = st.columns([1.4, 1.4, 1])

    with g1:
        head("Выручка по дням, тыс ₽", "")
        fig_rev = go.Figure()
        fig_rev.add_trace(go.Bar(
            x=lbl, y=W["rev"] / 1000, name="Выручка",
            marker_color=GOLD, customdata=lbl_tip,
            hovertemplate="%{customdata}: %{y:.1f} тыс ₽<extra></extra>"))
        fig_rev.update_layout(**base(
            320, hovermode="x unified",
            margin=dict(l=8, r=8, t=24, b=46),
            yaxis=dict(title="тыс ₽", gridcolor=GRID),
            showlegend=False,
            xaxis=dict(type='category', categoryorder='array',
                       categoryarray=lbl)))
        st.plotly_chart(fig_rev, use_container_width=True,
                        config=PLOTLY_CONFIG)

    with g2:
        head("Прибыль по дням, тыс ₽", "")
        fig1 = go.Figure()
        pos_profit = W["profit"].copy()
        neg_profit = W["profit"].copy()
        pos_profit[pos_profit < 0] = 0
        neg_profit[neg_profit >= 0] = 0
        fig1.add_trace(go.Bar(
            x=lbl, y=pos_profit / 1000, name="Прибыль",
            marker_color=SAGE, customdata=lbl_tip,
            hovertemplate="%{customdata}: %{y:.1f} тыс ₽<extra></extra>"))
        fig1.add_trace(go.Bar(
            x=lbl, y=neg_profit / 1000, name="Убыток",
            marker_color=TERRA, customdata=lbl_tip,
            hovertemplate="%{customdata}: %{y:.1f} тыс ₽<extra></extra>"))
        for d in loss:
            fig1.add_vrect(x0=str(d.day), x1=str(d.day),
                           fillcolor=TERRA, opacity=0.08, line_width=0)
        fig1.update_layout(**base(
            320, hovermode="x unified", barmode="relative",
            margin=dict(l=8, r=8, t=24, b=46),
            yaxis=dict(title="тыс ₽", gridcolor=GRID),
            legend=dict(orientation="h", yanchor="top", y=-0.16,
                        xanchor="center", x=0.5,
                        font=dict(size=11, color=CREAM)),
            xaxis=dict(type='category', categoryorder='array',
                       categoryarray=lbl)))
        st.plotly_chart(fig1, use_container_width=True,
                        config=PLOTLY_CONFIG)

    with g3:
        head("Рентабельность, %", "")
        fig2 = go.Figure()
        fig2.add_trace(go.Scatter(
            x=lbl, y=W["margin"], name="Рентабельность, %",
            mode="lines+markers",
            line=dict(color=GOLD, width=2),
            marker=dict(size=5, color=GOLD),
            customdata=lbl_tip,
            hovertemplate="%{customdata}: %{y:.1f}%<extra></extra>"))
        fig2.add_hline(y=0, line=dict(color=MUTED, width=1, dash="dot"))
        fig2.update_layout(**base(
            320, hovermode="x unified",
            margin=dict(l=8, r=8, t=24, b=46),
            yaxis=dict(title="%", gridcolor=GRID, ticksuffix="%"),
            showlegend=False,
            xaxis=dict(type='category', categoryorder='array',
                       categoryarray=lbl)))
        st.plotly_chart(fig2, use_container_width=True,
                        config=PLOTLY_CONFIG)

    # 6) Выводы по продажам + макс/мин остатка
    def lag(p):
        return (p[2] - p[1].sum()) / p[2] if p[2] else 0

    cheese_stock = W["s_cheese"] + W["s_pack"]
    wn, wv, wp, _ = max(prods_sale, key=lag)
    ins([
        f"Больше всего отстаёт от плана продаж: {wn.lower()} — не хватает "
        f"{fmt(wp - wv.sum(), 1)} тн ({100 * lag((wn, wv, wp, None)):.1f}% плана)."
        if wp else "План продаж не задан.",
        f"Отгрузка сыра {100 * v_cheese.sum() / PLAN['v_cheese']:.0f}% месячного плана за "
        f"{len(sel)} дн. ({100 * len(sel) / last.days_in_month:.0f}% месяца).",
        f"Максимальный остаток сыра за период: "
        f"{fmt(float(cheese_stock.max()), 1)} тн "
        f"({cheese_stock.idxmax():%d.%m}).",
        f"Минимальный остаток сыра за период: "
        f"{fmt(float(cheese_stock.min()), 1)} тн "
        f"({cheese_stock.idxmin():%d.%m}).",
    ])

# ================= СЫРЬЕ =================
else:
    wprice = (W["price"] * W["milk"]).sum() / W["milk"].sum() if W["milk"].sum() else 0.0
    wprot = (W["protein"] * W["milk"]).sum() / W["milk"].sum() if W["milk"].sum() else 0.0
    extra_t = W["milk"] * W["extra"] / 100
    high_t = W["milk"] * W["high"] / 100
    first_t = W["milk"] * W["first"] / 100
    days_m = last.days_in_month

    milk_sum = float(W["milk"].sum())
    milk_avg = milk_sum / max(len(sel), 1)
    milk_plan = 9300.0
    milk_pct = 100 * milk_sum / milk_plan if milk_plan else 0.0

    # 1) 4 карточки
    c = st.columns(4)
    card(c[0], "Приёмка молока", milk_sum, "тн",
         "", dec=1, plan=milk_plan,
         extra_html=(f'<div class="src" style="margin-top:4px;">'
                     f'в среднем {fmt(milk_avg, 0)} тн/день</div>'))
    card(c[1], "Доля Экстра", 100 * float(extra_t.sum()) / milk_sum if milk_sum else 0, "%",
         "", dec=2,
         extra_html=(f'<div class="src" style="margin-top:4px;">'
                     f'средний {W["extra"].mean():.1f}% · '
                     f'мин {W["extra"].min():.1f}% · макс {W["extra"].max():.1f}%</div>'))
    card(c[2], "Цена (средняя взвеш.)", wprice, "₽/тн",
         "", dec=2,
         extra_html=(f'<div class="src" style="margin-top:4px;">'
                     f'<span style="color:{SAGE}; font-weight:700;">мин '
                     f'{W["price"].min():.0f}</span> ({W["price"].idxmin():%d.%m}) · '
                     f'<span style="color:{TERRA}; font-weight:700;">макс '
                     f'{W["price"].max():.0f}</span> ({W["price"].idxmax():%d.%m})</div>'))
    card(c[3], "Белок (средний взвеш.)", wprot, "%",
         "", dec=2,
         extra_html=(f'<div class="src" style="margin-top:4px;">'
                     f'мин {W["protein"].min():.2f}% · '
                     f'макс {W["protein"].max():.2f}%</div>'))

    # 2) Приёмка молока: столбцы сортности (стек, тн) + норма + спидометр
    st.markdown("<div style='margin-top: 20px;'></div>", unsafe_allow_html=True)
    head("Приёмка молока: динамика и выполнение плана", "")
    a, b = st.columns([1.5, 1])
    with a:
        nd_milk = norm_day(milk_plan)
        fig_m = go.Figure()

        cd = np.stack(
            [lbl_tip,
             extra_t.values.astype(float),
             high_t.values.astype(float),
             first_t.values.astype(float),
             W["milk"].values.astype(float)],
            axis=-1)

        ht = (
            "<b>%{customdata[0]}</b> — %{customdata[4]:.1f} тн<br>"
            "Экстра: %{customdata[1]:.1f} тн<br>"
            "Высший: %{customdata[2]:.1f} тн<br>"
            "Первый: %{customdata[3]:.1f} тн"
            "<extra></extra>"
        )

        fig_m.add_trace(go.Bar(
            x=lbl, y=extra_t, name="Экстра",
            marker_color=GOLD, customdata=cd,
            hovertemplate=ht))
        fig_m.add_trace(go.Bar(
            x=lbl, y=high_t, name="Высший",
            marker_color=SAGE, customdata=cd,
            hovertemplate=ht))
        fig_m.add_trace(go.Bar(
            x=lbl, y=first_t, name="Первый",
            marker_color=TERRA, customdata=cd,
            hovertemplate=ht))

        fig_m.add_trace(go.Scatter(
            x=lbl, y=[nd_milk] * len(lbl), mode="lines+markers",
            line=dict(color=CREAM, width=2, dash="dot"),
            marker=dict(size=4, color=CREAM),
            name="Норма", showlegend=True,
            hoverinfo="skip"))

        fig_m.update_layout(**base(
            320, barmode="stack", hovermode="closest",
            margin=dict(l=8, r=8, t=10, b=24),
            xaxis=dict(tickfont=dict(size=10), nticks=20,
                       tickmode='array', tickvals=lbl, ticktext=lbl),
            yaxis=dict(title="тн", gridcolor=GRID),
            legend=dict(orientation="h", yanchor="top", y=-0.18,
                        xanchor="center", x=0.5,
                        font=dict(size=11, color=CREAM))))
        st.plotly_chart(fig_m, use_container_width=True,
                        config=PLOTLY_CONFIG)
    with b:
        st.plotly_chart(gauge_fig(W["milk"], milk_plan, "Приёмка молока"),
                        use_container_width=True,
                        config=PLOTLY_CONFIG)

    # 3) Цена приёмки — «одуванчик»: min зелёный, max красный
    st.markdown("<div style='margin-top: 20px;'></div>", unsafe_allow_html=True)
    head("Цена приёмки молока, ₽/тн", "")
    y_vals = W["price"].values.astype(float)
    y_min, y_max = float(y_vals.min()), float(y_vals.max())
    mn, mx = W["price"].idxmin(), W["price"].idxmax()
    mn_pos = int(W["price"].index.get_loc(mn))
    mx_pos = int(W["price"].index.get_loc(mx))
    p_lo, p_hi = y_min, y_max
    spread = (p_hi - p_lo) or 1.0

    fig_p = go.Figure()

    fig_p.add_trace(go.Scatter(
        x=lbl, y=W["price"], mode="markers",
        marker=dict(size=13, color=y_vals,
                    colorscale=[[0, SAGE], [0.5, AMBER], [1, TERRA]],
                    cmin=y_min, cmax=y_max, opacity=0.22),
        hoverinfo="skip", showlegend=False))

    fig_p.add_trace(go.Scatter(
        x=lbl, y=W["price"], mode="lines+markers",
        line=dict(color=GOLD, width=2), name="Цена",
        marker=dict(size=5, color=y_vals,
                    colorscale=[[0, SAGE], [0.5, AMBER], [1, TERRA]],
                    cmin=y_min, cmax=y_max,
                    line=dict(color=CREAM, width=1)),
        fill="tozeroy",
        fillcolor="rgba(216,180,90,0.10)",
        customdata=lbl_tip,
        hovertemplate="%{customdata}: %{y:.2f} ₽<extra></extra>"))

    fig_p.add_hline(y=wprice, line=dict(color=SAGE, width=1.5, dash="dot"),
                    annotation_text=f"средняя {wprice:.0f} ₽",
                    annotation_font_color=SAGE,
                    annotation_position="top right")

    fig_p.add_trace(go.Scatter(
        x=[lbl[mn_pos]], y=[W["price"].loc[mn]], mode="markers+text",
        marker=dict(size=10, color=SAGE, line=dict(color=CREAM, width=1)),
        text=[f"<b>мин {W['price'].loc[mn]:.0f}</b>"],
        textposition="bottom center",
        textfont=dict(color=SAGE, size=11),
        cliponaxis=False, showlegend=False,
        hovertemplate="Мин: %{y:.2f} ₽<extra></extra>"))

    fig_p.add_trace(go.Scatter(
        x=[lbl[mx_pos]], y=[W["price"].loc[mx]], mode="markers+text",
        marker=dict(size=10, color=TERRA, line=dict(color=CREAM, width=1)),
        text=[f"<b>макс {W['price'].loc[mx]:.0f}</b>"],
        textposition="top center",
        textfont=dict(color=TERRA, size=11),
        cliponaxis=False, showlegend=False,
        hovertemplate="Макс: %{y:.2f} ₽<extra></extra>"))

    fig_p.update_layout(**base(
        300, hovermode="closest",
        margin=dict(l=8, r=8, t=10, b=24),
        xaxis=dict(tickfont=dict(size=10), nticks=20,
                   tickmode='array', tickvals=lbl, ticktext=lbl),
        yaxis=dict(title="₽/тн", gridcolor=GRID,
                   range=[p_lo - spread * 0.55, p_hi + spread * 0.55]),
        showlegend=False))
    st.plotly_chart(fig_p, use_container_width=True,
                    config=PLOTLY_CONFIG)

    # 4) Выводы
    ins([
        f"План приёмки молока: {fmt(milk_sum, 0)} / {fmt(milk_plan, 0)} тн "
        f"({milk_pct:.0f}% плана).",
        f"Средняя взвешенная цена: {wprice:.2f} ₽/тн.",
        f"Доля Экстра взвешенно по весу: {100 * float(extra_t.sum()) / milk_sum:.2f}% "
        f"(сумма процентов ≠ тонны).",
    ])


# Подсказки спидометров на сенсорных экранах: Plotly с dragmode=False не
# показывает hover при касании, поэтому рисуем свою подсказку по касанию.
# Скрипт выполняется в служебном iframe и слушает документ приложения.
GAUGE_TAP_HTML = """<script>
(function () {
  var W = window.parent, D = W.document;
  if (W.__bcGaugeTapCleanup) { try { W.__bcGaugeTapCleanup(); } catch (e) {} }
  var oldTip = D.getElementById('bc-gauge-tip');
  if (oldTip && oldTip.parentNode) oldTip.parentNode.removeChild(oldTip);
  var tip = null, hideTimer = null, start = null;

  function ensureTip() {
    if (!tip || !tip.parentNode) {
      tip = D.createElement('div');
      tip.id = 'bc-gauge-tip';
      tip.style.cssText = 'position:fixed;z-index:100000;display:none;pointer-events:none;' +
        'background:#132a21;border:1px solid #d8b45a;border-radius:4px;padding:8px 11px;' +
        'color:#f2ede3;font:12px/1.45 Manrope,Arial,sans-serif;' +
        'box-shadow:0 6px 24px rgba(0,0,0,.45);max-width:280px;';
      D.body.appendChild(tip);
    }
    return tip;
  }
  function hideTip() {
    if (tip) tip.style.display = 'none';
    if (hideTimer) { clearTimeout(hideTimer); hideTimer = null; }
  }
  function showTip(html, x, y) {
    var t = ensureTip(), vw = W.innerWidth, vh = W.innerHeight;
    t.innerHTML = html;
    t.style.display = 'block';
    t.style.left = '0px'; t.style.top = '0px';
    var r = t.getBoundingClientRect();
    var left = x - r.width / 2;
    if (left + r.width > vw - 8) left = vw - r.width - 8;
    if (left < 8) left = 8;
    var top = y - r.height - 16;
    if (top < 8) top = y + 20;
    if (top + r.height > vh - 8) top = vh - r.height - 8;
    t.style.left = Math.round(left) + 'px';
    t.style.top = Math.round(top) + 'px';
    if (hideTimer) clearTimeout(hideTimer);
    hideTimer = setTimeout(hideTip, 6000);
  }
  function isGauge(gd) {
    if (!gd || !gd.data || !gd._fullLayout || !gd._fullLayout.polar ||
        !gd._fullLayout.polar._subplot) return false;
    for (var i = 0; i < gd.data.length; i++) {
      var t = gd.data[i];
      if (t && t.type === 'barpolar' && Array.isArray(t.hovertext) && t.hovertext.length) return true;
    }
    return false;
  }
  function gaugeFor(target) {
    var el = target;
    while (el && el !== D) {
      if (el.classList && el.classList.contains('js-plotly-plot')) {
        return isGauge(el) ? el : null;
      }
      el = el.parentNode;
    }
    return null;
  }
  function hasClass(target, cls) {
    var el = target;
    while (el && el !== D) {
      if (el.classList && el.classList.contains(cls)) return true;
      el = el.parentNode;
    }
    return false;
  }
  function tipFor(gd, x, y) {
    var s = gd._fullLayout.polar._subplot;
    var b = gd.getBoundingClientRect();
    var dx = x - (b.left + s.cx), dy = y - (b.top + s.cy);
    var rr = Math.sqrt(dx * dx + dy * dy) / s.radius;
    var theta = Math.atan2(-dy, -dx) * 180 / Math.PI;
    if (theta < 0) theta += 360;
    if (rr > 1.06 || theta > 182) return null;
    var summary = null, day = null;
    for (var i = 0; i < gd.data.length; i++) {
      var t = gd.data[i];
      if (!t || t.type !== 'barpolar' || t.hoverinfo !== 'text' || !Array.isArray(t.hovertext)) continue;
      if (t.hovertext.length === 1) {
        if (!summary) summary = t.hovertext[0];
      } else if (rr >= 0.68 && rr <= 1.04) {
        var th = t.theta || [], wd = t.width || [];
        for (var k = 0; k < t.hovertext.length; k++) {
          if (theta >= th[k] - wd[k] / 2 && theta <= th[k] + wd[k] / 2) { day = t.hovertext[k]; break; }
        }
      }
    }
    return day || summary || null;
  }
  function onTouchStart(e) {
    hideTip();
    var t = e.changedTouches && e.changedTouches[0];
    if (t) start = {x: t.clientX, y: t.clientY};
  }
  function onTouchMove(e) {
    if (!start) return;
    var t = e.changedTouches && e.changedTouches[0];
    if (t && ((t.clientX - start.x) * (t.clientX - start.x) +
              (t.clientY - start.y) * (t.clientY - start.y)) > 144) { start = null; hideTip(); }
  }
  function onTouchEnd(e) {
    var t = e.changedTouches && e.changedTouches[0];
    if (!t || !start) { start = null; return; }
    var moved = (t.clientX - start.x) * (t.clientX - start.x) +
                (t.clientY - start.y) * (t.clientY - start.y);
    start = null;
    if (moved > 144) return;
    var gd = gaugeFor(e.target);
    if (!gd) { hideTip(); return; }
    if (hasClass(e.target, 'annotation-text')) { hideTip(); return; }
    var html = tipFor(gd, t.clientX, t.clientY);
    if (html) showTip(html, t.clientX, t.clientY); else hideTip();
  }
  D.addEventListener('touchstart', onTouchStart, {passive: true, capture: true});
  D.addEventListener('touchmove', onTouchMove, {passive: true, capture: true});
  D.addEventListener('touchend', onTouchEnd, {passive: true, capture: true});
  W.addEventListener('scroll', hideTip, {passive: true, capture: true});
  W.__bcGaugeTapCleanup = function () {
    D.removeEventListener('touchstart', onTouchStart, true);
    D.removeEventListener('touchmove', onTouchMove, true);
    D.removeEventListener('touchend', onTouchEnd, true);
    W.removeEventListener('scroll', hideTip, true);
    if (tip && tip.parentNode) tip.parentNode.removeChild(tip);
    tip = null;
    if (hideTimer) { clearTimeout(hideTimer); hideTimer = null; }
  };
})();
</script>"""
components.html(GAUGE_TAP_HTML, height=0, scrolling=False)
from __future__ import annotations

from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st

ROOT = Path(__file__).resolve().parent
DEFAULT_DATA_DIR = ROOT / "data" / "prices"

# Taiwan market convention: up = red, down = green.
UP = "#ff5263"
DOWN = "#18b892"
BG = "#0b111b"
PANEL = "#111a27"
GRID = "#243247"
TEXT = "#dce5f2"
MUTED = "#8291a6"
BLUE = "#58a6ff"
GOLD = "#e6b85c"

st.set_page_config(
    page_title="HTRADE｜專業行情終端",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500;600&family=Noto+Sans+TC:wght@400;500;600;700&display=swap');
    :root { color-scheme: dark; }
    html, body, [class*="css"] { font-family: 'Noto Sans TC', sans-serif; }
    .stApp { background: #0b111b; color: #dce5f2; }
    [data-testid="stHeader"] { background: rgba(11,17,27,.96); }
    [data-testid="stSidebar"] { background: #0e1724; border-right: 1px solid #243247; }
    [data-testid="stSidebar"] * { color: #dce5f2; }
    .block-container { padding-top: 1.15rem; padding-bottom: 2rem; max-width: 1800px; }
    h1, h2, h3 { letter-spacing: .2px; }
    .terminal-brand { display:flex; align-items:center; gap:12px; margin: 0 0 14px 0; }
    .brand-mark { width:38px; height:38px; display:flex; align-items:center; justify-content:center;
        border-radius:10px; background:linear-gradient(135deg,#1b5d70,#17334d); color:#71e0c1;
        font-size:21px; border:1px solid #2d6173; }
    .brand-name { font-size:20px; font-weight:700; color:#f2f6fc; letter-spacing:1.2px; }
    .brand-sub { font-size:10px; color:#8291a6; letter-spacing:2px; margin-top:2px; }
    .status-pill { display:inline-block; padding:4px 9px; border:1px solid #285d52; border-radius:20px;
        color:#6fe0b7; background:#102a29; font-size:11px; letter-spacing:.5px; }
    .quote-card { background:linear-gradient(135deg,#121e2d,#101925); border:1px solid #243247;
        border-radius:12px; padding:13px 16px; min-height:88px; }
    .quote-label { color:#8291a6; font-size:11px; margin-bottom:7px; }
    .quote-value { color:#f1f5fb; font-family:'IBM Plex Mono',monospace; font-size:23px; font-weight:600; }
    .quote-sub { color:#8291a6; font-size:11px; margin-top:4px; }
    .section-kicker { color:#8291a6; font-size:10px; letter-spacing:1.7px; font-weight:600; margin:8px 0 6px; }
    div[data-testid="stMetric"] { background:#111a27; border:1px solid #243247; padding:12px 14px; border-radius:10px; }
    div[data-testid="stMetricLabel"] { color:#8291a6; }
    div[data-testid="stMetricValue"] { color:#eaf0f8; font-family:'IBM Plex Mono',monospace; }
    div[data-testid="stTabs"] button { color:#9eacc0; }
    div[data-testid="stTabs"] button[aria-selected="true"] { color:#72d9c0; border-bottom-color:#36b99a; }
    .stButton button, .stDownloadButton button { border-radius:8px; }
    hr { border-color:#243247; }
    </style>
    """,
    unsafe_allow_html=True,
)


@st.cache_data(show_spinner=False)
def discover_files(data_dir: str, price_type: str) -> dict[str, str]:
    folder = Path(data_dir)
    suffix = f"_{price_type}.parquet"
    if not folder.exists():
        return {}
    return {
        p.name[:-len(suffix)]: str(p)
        for p in sorted(folder.glob(f"*{suffix}"))
        if p.is_file()
    }


@st.cache_data(show_spinner="載入歷史行情…")
def load_prices(path: str) -> pd.DataFrame:
    df = pd.read_parquet(path)
    required = ["date", "open", "high", "low", "close"]
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise ValueError(f"資料缺少必要欄位：{', '.join(missing)}")

    df = df.copy()
    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    for col in ["open", "high", "low", "close", "volume", "turnover", "change"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    df = (
        df.dropna(subset=["date", "open", "high", "low", "close"])
        .sort_values("date")
        .drop_duplicates("date", keep="last")
        .reset_index(drop=True)
    )
    return df


def add_indicators(frame: pd.DataFrame) -> pd.DataFrame:
    out = frame.copy()
    close = out["close"]
    out["MA5"] = close.rolling(5).mean()
    out["MA20"] = close.rolling(20).mean()
    out["MA60"] = close.rolling(60).mean()
    out["BB_MID"] = close.rolling(20).mean()
    bb_std = close.rolling(20).std()
    out["BB_UPPER"] = out["BB_MID"] + 2 * bb_std
    out["BB_LOWER"] = out["BB_MID"] - 2 * bb_std
    ema12 = close.ewm(span=12, adjust=False).mean()
    ema26 = close.ewm(span=26, adjust=False).mean()
    out["MACD"] = ema12 - ema26
    out["SIGNAL"] = out["MACD"].ewm(span=9, adjust=False).mean()
    out["HIST"] = out["MACD"] - out["SIGNAL"]
    delta = close.diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean()
    rs = gain / loss.replace(0, pd.NA)
    out["RSI"] = 100 - (100 / (1 + rs))
    out["RSI"] = out["RSI"].fillna(50)
    return out


def make_chart(
    frame: pd.DataFrame,
    symbol: str,
    show_ma: list[str],
    show_bollinger: bool,
    show_macd: bool,
    show_rsi: bool,
) -> go.Figure:
    row_titles = ["PRICE ACTION", "VOLUME"]
    if show_macd:
        row_titles.append("MACD")
    if show_rsi:
        row_titles.append("RSI")
    rows = len(row_titles)
    heights = [0.58, 0.18]
    if show_macd:
        heights.append(0.14)
    if show_rsi:
        heights.append(0.14)
    heights = [h / sum(heights) for h in heights]

    fig = make_subplots(
        rows=rows,
        cols=1,
        shared_xaxes=True,
        vertical_spacing=0.025,
        row_heights=heights,
        subplot_titles=row_titles,
    )
    fig.add_trace(
        go.Candlestick(
            x=frame["date"], open=frame["open"], high=frame["high"],
            low=frame["low"], close=frame["close"], name="OHLC",
            increasing=dict(line=dict(color=UP, width=1), fillcolor=UP),
            decreasing=dict(line=dict(color=DOWN, width=1), fillcolor=DOWN),
            whiskerwidth=0.35,
        ),
        row=1, col=1,
    )

    ma_colors = {"MA5": "#f6c85f", "MA20": "#58a6ff", "MA60": "#bd93f9"}
    for ma in show_ma:
        fig.add_trace(
            go.Scatter(
                x=frame["date"], y=frame[ma], name=ma, mode="lines",
                line=dict(color=ma_colors[ma], width=1.25),
                hovertemplate=f"{ma}: %{{y:,.2f}}<extra></extra>",
            ),
            row=1, col=1,
        )

    if show_bollinger:
        fig.add_trace(go.Scatter(
            x=frame["date"], y=frame["BB_UPPER"], name="BB Upper",
            line=dict(color="#8b9bb0", width=1, dash="dot"),
            hoverinfo="skip",
        ), row=1, col=1)
        fig.add_trace(go.Scatter(
            x=frame["date"], y=frame["BB_LOWER"], name="BB Lower",
            line=dict(color="#8b9bb0", width=1, dash="dot"),
            fill="tonexty", fillcolor="rgba(139,155,176,.07)",
            hoverinfo="skip",
        ), row=1, col=1)

    if "volume" in frame.columns:
        # 原始成交量以「股」為單位；圖表改以「百萬股 (M shares)」呈現。
        volume_m = pd.to_numeric(frame["volume"], errors="coerce") / 1_000_000
        volume_colors = [UP if c >= o else DOWN for o, c in zip(frame["open"], frame["close"])]
        fig.add_trace(go.Bar(
            x=frame["date"], y=volume_m, name="Volume",
            marker=dict(color=volume_colors, line=dict(width=0)),
            opacity=0.9,
            hovertemplate="Volume: %{y:.2f}M shares<extra></extra>",
        ), row=2, col=1)

    next_row = 3
    if show_macd:
        hist_colors = [UP if x >= 0 else DOWN for x in frame["HIST"].fillna(0)]
        fig.add_trace(go.Bar(
            x=frame["date"], y=frame["HIST"], name="MACD Histogram",
            marker_color=hist_colors, opacity=0.65,
        ), row=next_row, col=1)
        fig.add_trace(go.Scatter(
            x=frame["date"], y=frame["MACD"], name="DIF",
            line=dict(color=BLUE, width=1.2),
        ), row=next_row, col=1)
        fig.add_trace(go.Scatter(
            x=frame["date"], y=frame["SIGNAL"], name="DEA",
            line=dict(color=GOLD, width=1.2),
        ), row=next_row, col=1)
        next_row += 1

    if show_rsi:
        fig.add_trace(go.Scatter(
            x=frame["date"], y=frame["RSI"], name="RSI(14)",
            line=dict(color="#c792ea", width=1.4),
        ), row=next_row, col=1)
        fig.add_hline(y=70, line_dash="dot", line_color="#a65d68", opacity=0.7, row=next_row, col=1)
        fig.add_hline(y=30, line_dash="dot", line_color="#438f7c", opacity=0.7, row=next_row, col=1)
        fig.update_yaxes(range=[0, 100], row=next_row, col=1)

    fig.update_layout(
        template="plotly_dark",
        paper_bgcolor=BG,
        plot_bgcolor=BG,
        height=790 if rows >= 3 else 680,
        margin=dict(l=12, r=55, t=48, b=10),
        hovermode="x unified",
        dragmode="pan",
        font=dict(family="IBM Plex Mono, Noto Sans TC, sans-serif", color=TEXT, size=11),
        legend=dict(
            orientation="h", yanchor="bottom", y=1.015,
            xanchor="left", x=0, bgcolor="rgba(0,0,0,0)",
        ),
        xaxis_rangeslider_visible=False,
        bargap=0.18,
    )
    fig.update_annotations(font=dict(color=MUTED, size=10))
    fig.update_xaxes(
        showgrid=True, gridcolor=GRID, gridwidth=0.5,
        showspikes=True, spikemode="across", spikesnap="cursor",
        spikecolor="#ffffff", spikethickness=1, spikedash="dash",
        rangeslider_visible=False, zeroline=False,
    )
    fig.update_yaxes(
        showgrid=True, gridcolor=GRID, gridwidth=0.5,
        showspikes=True, spikemode="across", spikesnap="cursor",
        spikecolor="#ffffff", spikethickness=1, spikedash="dash",
        side="right", zeroline=False,
    )
    fig.update_xaxes(title_text="DATE", row=rows, col=1)
    fig.update_yaxes(title_text="PRICE", row=1, col=1)
    if "volume" in frame.columns:
        volume_max_m = pd.to_numeric(frame["volume"], errors="coerce").max() / 1_000_000
        fig.update_yaxes(
            title_text="VOL (M SHARES)",
            range=[0, float(volume_max_m) * 1.10],
            tickformat=".1f",
            rangemode="tozero",
            row=2, col=1,
        )
    else:
        fig.update_yaxes(title_text="VOL", row=2, col=1)
    return fig


with st.sidebar:
    st.markdown(
        '<div class="terminal-brand"><div class="brand-mark">⌁</div>'
        '<div><div class="brand-name">HTRADE</div><div class="brand-sub">MARKET ANALYTICS TERMINAL</div></div></div>',
        unsafe_allow_html=True,
    )
    st.markdown('<div class="section-kicker">DATA SOURCE</div>', unsafe_allow_html=True)
    data_dir = st.text_input("Parquet 資料夾", value=str(DEFAULT_DATA_DIR), label_visibility="collapsed")
    price_type_label = st.radio("價格類型", ["還原價格", "原始價格"], horizontal=True)
    price_type = "adjusted" if price_type_label == "還原價格" else "raw"
    if st.button("↻ 重新掃描資料", use_container_width=True):
        discover_files.clear()
        load_prices.clear()
        st.rerun()

files = discover_files(data_dir, price_type)
if not files:
    st.markdown("## HTRADE")
    st.warning(f"找不到{price_type_label} Parquet 檔案。")
    st.code(f"{data_dir}/*_{price_type}.parquet")
    st.info("請確認歷史資料已下載至 data/prices，或在左側指定正確資料夾。")
    st.stop()

symbols = sorted(files.keys())
with st.sidebar:
    st.markdown('<div class="section-kicker">INSTRUMENT</div>', unsafe_allow_html=True)
    symbol = st.selectbox("商品 / 股票代號", symbols, label_visibility="collapsed")
    st.caption(f"資料庫涵蓋 {len(symbols):,} 個商品")
    st.markdown('<div class="section-kicker">CHART SETTINGS</div>', unsafe_allow_html=True)
    show_ma = st.multiselect("移動平均線", ["MA5", "MA20", "MA60"], default=["MA5", "MA20", "MA60"])
    show_bollinger = st.checkbox("布林通道 BB(20,2)", value=False)
    show_macd = st.checkbox("顯示 MACD", value=True)
    show_rsi = st.checkbox("顯示 RSI(14)", value=False)
    st.markdown('<div class="section-kicker">DISPLAY</div>', unsafe_allow_html=True)
    show_table = st.checkbox("顯示完整歷史資料", value=False)

try:
    raw = load_prices(files[symbol])
except Exception as exc:
    st.error(f"讀取資料失敗：{exc}")
    st.stop()

if raw.empty:
    st.warning(f"{symbol} 沒有可繪製的有效 K 線資料。")
    st.stop()

min_date = raw["date"].min().date()
max_date = raw["date"].max().date()
with st.sidebar:
    date_range = st.date_input(
        "日期區間", value=(min_date, max_date),
        min_value=min_date, max_value=max_date,
    )

if isinstance(date_range, (tuple, list)) and len(date_range) == 2:
    start_date, end_date = date_range
else:
    start_date, end_date = min_date, max_date

view = raw[
    (raw["date"].dt.date >= start_date)
    & (raw["date"].dt.date <= end_date)
].copy()
if view.empty:
    st.warning("所選日期區間沒有資料，請調整日期範圍。")
    st.stop()

# Calculate indicators with full history first so moving averages at the
# beginning of the selected window are not artificially truncated.
view = add_indicators(raw).loc[
    (raw["date"].dt.date >= start_date)
    & (raw["date"].dt.date <= end_date)
].copy()

latest = view.iloc[-1]
previous = raw.loc[raw["date"] < latest["date"], "close"]
prev_close = previous.iloc[-1] if not previous.empty else None
day_change = latest["close"] - prev_close if prev_close is not None else None
day_change_pct = (day_change / prev_close * 100) if prev_close not in (None, 0) else None
range_first = view.iloc[0]["close"]
range_return = (latest["close"] / range_first - 1) * 100 if range_first else None
range_high = view["high"].max()
range_low = view["low"].min()
volume_total = view["volume"].sum() if "volume" in view.columns else None

st.markdown(
    '<div class="terminal-brand"><div class="brand-mark">⌁</div>'
    '<div><div class="brand-name">HTRADE <span style="color:#8291a6;font-weight:400">/ MARKET TERMINAL</span></div>'
    '<div class="brand-sub">HISTORICAL MARKET DATA · DAILY TIMEFRAME</div></div>'
    '<div style="margin-left:auto"><span class="status-pill">● HISTORICAL DATA</span></div></div>',
    unsafe_allow_html=True,
)

change_color = UP if day_change is not None and day_change >= 0 else DOWN
change_text = f"{day_change:+,.2f} ({day_change_pct:+.2f}%)" if day_change is not None else "—"
q1, q2, q3, q4, q5 = st.columns([1.45, 1, 1, 1, 1])
with q1:
    st.markdown(
        f'<div class="quote-card"><div class="quote-label">{symbol} · LAST CLOSE</div>'
        f'<div class="quote-value">{latest["close"]:,.2f}</div>'
        f'<div class="quote-sub">資料日期 {latest["date"].date()}</div></div>',
        unsafe_allow_html=True,
    )
with q2:
    st.markdown(
        f'<div class="quote-card"><div class="quote-label">PREVIOUS CLOSE CHANGE</div>'
        f'<div class="quote-value" style="font-size:18px;color:{change_color}">{change_text}</div>'
        f'<div class="quote-sub">相較前一筆交易日</div></div>',
        unsafe_allow_html=True,
    )
with q3:
    st.markdown(
        f'<div class="quote-card"><div class="quote-label">PERIOD RETURN</div>'
        f'<div class="quote-value" style="font-size:20px;color:{UP if (range_return or 0) >= 0 else DOWN}">'
        f'{range_return:+.2f}%</div><div class="quote-sub">所選區間報酬</div></div>',
        unsafe_allow_html=True,
    )
with q4:
    st.markdown(
        f'<div class="quote-card"><div class="quote-label">PERIOD HIGH / LOW</div>'
        f'<div class="quote-value" style="font-size:17px">{range_high:,.2f}</div>'
        f'<div class="quote-sub">LOW {range_low:,.2f}</div></div>',
        unsafe_allow_html=True,
    )
with q5:
    volume_text = f"{volume_total:,.0f}" if volume_total is not None else "—"
    st.markdown(
        f'<div class="quote-card"><div class="quote-label">TOTAL VOLUME</div>'
        f'<div class="quote-value" style="font-size:20px">{volume_text}</div>'
        f'<div class="quote-sub">{len(view):,} 根日 K</div></div>',
        unsafe_allow_html=True,
    )

st.markdown(
    f'<div style="display:flex;gap:18px;flex-wrap:wrap;color:#8291a6;font-size:11px;margin:13px 2px 8px">'
    f'<span>市場資料：{price_type_label}</span><span>區間：{start_date} — {end_date}</span>'
    f'<span>頻率：日 K</span><span>來源：本機 Parquet</span></div>',
    unsafe_allow_html=True,
)

tab_chart, tab_data, tab_info = st.tabs(["📊  技術圖表", "▤  歷史資料", "ⓘ  資料資訊"])
with tab_chart:
    st.markdown('<div class="section-kicker">PRICE ACTION / TECHNICAL STUDIES</div>', unsafe_allow_html=True)
    chart = make_chart(view, symbol, show_ma, show_bollinger, show_macd, show_rsi)
    st.plotly_chart(
        chart,
        use_container_width=True,
        config={
            "scrollZoom": True,
            "displaylogo": False,
            "responsive": True,
            "modeBarButtonsToRemove": ["lasso2d", "select2d", "autoScale2d"],
        },
    )
    st.caption("台股漲跌配色：紅色代表上漲、綠色代表下跌。可使用滑鼠滾輪縮放、拖曳平移及工具列重設視圖。")

with tab_data:
    st.markdown('<div class="section-kicker">OHLCV DATA TAPE</div>', unsafe_allow_html=True)
    detail_cols = [
        c for c in ["date", "open", "high", "low", "close", "change", "volume", "turnover"]
        if c in view.columns
    ]
    display = view[detail_cols].sort_values("date", ascending=False).copy()
    display["date"] = display["date"].dt.strftime("%Y-%m-%d")
    st.dataframe(display, use_container_width=True, hide_index=True, height=560)
    csv = view.to_csv(index=False).encode("utf-8-sig")
    st.download_button(
        "⬇ 下載目前篩選資料 CSV",
        data=csv,
        file_name=f"{symbol}_{price_type}_{start_date}_{end_date}.csv",
        mime="text/csv",
    )

with tab_info:
    st.markdown('<div class="section-kicker">DATASET PROFILE</div>', unsafe_allow_html=True)
    info1, info2, info3 = st.columns(3)
    info1.metric("資料筆數", f"{len(raw):,}")
    info2.metric("起始日期", str(min_date))
    info3.metric("最後日期", str(max_date))
    st.write("**資料檔案**")
    st.code(files[symbol])
    st.write("**欄位**")
    st.write(", ".join(str(c) for c in raw.columns))
    st.info("此介面讀取專案既有 Parquet 歷史資料，不呼叫即時行情 API。還原價格適合歷史報酬分析，不代表當時實際可成交價格。")

st.markdown(
    '<hr><div style="display:flex;justify-content:space-between;flex-wrap:wrap;color:#66768c;font-size:10px;letter-spacing:.6px">'
    '<span>HTRADE MARKET ANALYTICS TERMINAL</span><span>HISTORICAL DATA ONLY · NOT LIVE QUOTES</span></div>',
    unsafe_allow_html=True,
)

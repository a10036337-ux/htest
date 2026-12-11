from __future__ import annotations

from pathlib import Path
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

ROOT = Path(__file__).resolve().parent
DEFAULT_DATA_DIR = ROOT / "data" / "prices"

st.set_page_config(
    page_title="台股歷史 K 線檢視器",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.title("📈 台股歷史 K 線檢視器")
st.caption("讀取本機／GitHub 專案已下載的 Parquet 歷史日 K，不呼叫行情 API。")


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


@st.cache_data(show_spinner="讀取歷史資料中…")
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


with st.sidebar:
    st.header("資料設定")
    data_dir = st.text_input("Parquet 資料夾", value=str(DEFAULT_DATA_DIR))
    price_type_label = st.radio("價格類型", ["還原價格", "原始價格"], horizontal=True)
    price_type = "adjusted" if price_type_label == "還原價格" else "raw"
    if st.button("🔄 重新載入資料", use_container_width=True):
        discover_files.clear()
        load_prices.clear()
        st.rerun()

files = discover_files(data_dir, price_type)
if not files:
    st.warning(f"找不到 {price_type_label} Parquet 檔案。")
    st.code(f"{data_dir}/*_{price_type}.parquet")
    st.info("請先執行歷史資料下載流程，或在左側指定正確的 data/prices 資料夾。")
    st.stop()

symbols = sorted(files.keys())
with st.sidebar:
    symbol = st.selectbox("股票代號", symbols)
    st.caption(f"目前找到 {len(symbols):,} 檔股票")

try:
    df = load_prices(files[symbol])
except Exception as exc:
    st.error(f"讀取資料失敗：{exc}")
    st.stop()

if df.empty:
    st.warning(f"{symbol} 沒有可繪製的有效 K 線資料。")
    st.stop()

min_date = df["date"].min().date()
max_date = df["date"].max().date()
with st.sidebar:
    date_range = st.date_input(
        "日期區間",
        value=(min_date, max_date),
        min_value=min_date,
        max_value=max_date,
    )
    show_table = st.checkbox("顯示歷史資料表", value=False)

if isinstance(date_range, (tuple, list)) and len(date_range) == 2:
    start_date, end_date = date_range
else:
    start_date, end_date = min_date, max_date

view = df[
    (df["date"].dt.date >= start_date)
    & (df["date"].dt.date <= end_date)
].copy()

if view.empty:
    st.warning("此日期區間沒有資料。")
    st.stop()

latest = view.iloc[-1]
prev_close = view.iloc[-2]["close"] if len(view) > 1 else None
change_pct = (
    (latest["close"] / prev_close - 1) * 100
    if prev_close is not None and prev_close != 0
    else None
)

m1, m2, m3, m4, m5 = st.columns(5)
m1.metric("股票代號", symbol)
m2.metric("最新收盤價", f"{latest['close']:,.2f}")
m3.metric("區間漲跌幅", f"{change_pct:+.2f}%" if change_pct is not None else "—")
m4.metric("資料筆數", f"{len(view):,}")
m5.metric("累計成交量", f"{view['volume'].sum():,.0f}" if "volume" in view else "—")

st.caption(
    f"資料類型：{price_type_label}　｜　"
    f"資料期間：{start_date} 至 {end_date}　｜　"
    f"最後資料日期：{latest['date'].date()}"
)

fig = go.Figure()
fig.add_trace(go.Candlestick(
    x=view["date"],
    open=view["open"],
    high=view["high"],
    low=view["low"],
    close=view["close"],
    name="日 K",
    increasing_line_color="#ef5350",
    decreasing_line_color="#26a69a",
    increasing_fillcolor="#ef5350",
    decreasing_fillcolor="#26a69a",
))
fig.update_layout(
    title=f"{symbol}｜{price_type_label} 日 K",
    height=570,
    xaxis_title="日期",
    yaxis_title="價格",
    hovermode="x unified",
    xaxis_rangeslider_visible=False,
    margin=dict(l=20, r=20, t=65, b=20),
    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
)
fig.update_xaxes(
    showspikes=True, spikemode="across", spikesnap="cursor",
    showline=True, rangeslider_visible=False,
)
fig.update_yaxes(showspikes=True, spikemode="across", spikesnap="cursor")
st.plotly_chart(fig, use_container_width=True, config={
    "scrollZoom": True,
    "displaylogo": False,
    "responsive": True,
})

if "volume" in view.columns:
    volume_colors = [
        "#ef5350" if c >= o else "#26a69a"
        for o, c in zip(view["open"], view["close"])
    ]
    volume_fig = go.Figure(go.Bar(
        x=view["date"], y=view["volume"], name="成交量",
        marker_color=volume_colors,
        hovertemplate="日期：%{x|%Y-%m-%d}<br>成交量：%{y:,.0f}<extra></extra>",
    ))
    volume_fig.update_layout(
        title="成交量", height=230, showlegend=False,
        margin=dict(l=20, r=20, t=45, b=20),
        xaxis_rangeslider_visible=False,
    )
    st.plotly_chart(volume_fig, use_container_width=True, config={
        "scrollZoom": True, "displaylogo": False, "responsive": True,
    })

with st.expander("最新 K 線明細", expanded=True):
    detail_cols = [c for c in [
        "date", "open", "high", "low", "close", "change", "volume", "turnover"
    ] if c in view.columns]
    st.dataframe(
        view[detail_cols].tail(10).sort_values("date", ascending=False),
        use_container_width=True,
        hide_index=True,
    )

if show_table:
    st.subheader("歷史資料")
    st.dataframe(
        view.sort_values("date", ascending=False),
        use_container_width=True,
        hide_index=True,
    )
    csv = view.to_csv(index=False).encode("utf-8-sig")
    st.download_button(
        "下載目前篩選資料 CSV",
        data=csv,
        file_name=f"{symbol}_{price_type}_{start_date}_{end_date}.csv",
        mime="text/csv",
    )

st.caption("資料來源：本專案 data/prices Parquet。還原價格僅供歷史分析，不代表實際可成交價格。")

from __future__ import annotations

import os
from pathlib import Path
from typing import Literal

import pandas as pd
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = Path(os.getenv("DATA_DIR", str(ROOT / "data"))) / "prices"

app = FastAPI(title="HTRADE Market Data API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=False,
    allow_methods=["GET"],
    allow_headers=["*"],
)


def available_symbols(price_type: str) -> list[str]:
    suffix = f"_{price_type}.parquet"
    if not DATA_DIR.exists():
        return []
    return sorted(p.name[:-len(suffix)] for p in DATA_DIR.glob(f"*{suffix}") if p.is_file())


def read_frame(symbol: str, price_type: str) -> pd.DataFrame:
    if not symbol.isalnum():
        raise HTTPException(status_code=400, detail="股票代號格式不正確")
    path = DATA_DIR / f"{symbol}_{price_type}.parquet"
    if not path.is_file():
        raise HTTPException(status_code=404, detail=f"找不到 {symbol} 的 {price_type} 資料")
    try:
        frame = pd.read_parquet(path)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Parquet 讀取失敗：{exc}") from exc

    required = ["date", "open", "high", "low", "close"]
    missing = [column for column in required if column not in frame.columns]
    if missing:
        raise HTTPException(status_code=500, detail=f"資料缺少欄位：{', '.join(missing)}")

    frame = frame.copy()
    frame["date"] = pd.to_datetime(frame["date"], errors="coerce")
    numeric = ["open", "high", "low", "close", "volume", "turnover", "change"]
    for column in numeric:
        if column in frame.columns:
            frame[column] = pd.to_numeric(frame[column], errors="coerce")
    frame = (
        frame.dropna(subset=["date", "open", "high", "low", "close"])
        .sort_values("date")
        .drop_duplicates("date", keep="last")
        .reset_index(drop=True)
    )
    return frame


@app.get("/api/health")
def health():
    return {"status": "ok", "data_dir": str(DATA_DIR), "data_dir_exists": DATA_DIR.exists()}


@app.get("/api/symbols")
def symbols(price_type: Literal["adjusted", "raw"] = "adjusted"):
    return {"price_type": price_type, "symbols": available_symbols(price_type)}


@app.get("/api/bars")
def bars(
    symbol: str = Query(..., min_length=1, max_length=12),
    price_type: Literal["adjusted", "raw"] = "adjusted",
    start: str | None = None,
    end: str | None = None,
):
    frame = read_frame(symbol, price_type)
    # Calculate moving averages on the full history before applying the view window.
    frame["MA5"] = frame["close"].rolling(5).mean()
    frame["MA20"] = frame["close"].rolling(20).mean()
    frame["MA60"] = frame["close"].rolling(60).mean()
    if start:
        frame = frame[frame["date"] >= pd.Timestamp(start)]
    if end:
        frame = frame[frame["date"] <= pd.Timestamp(end) + pd.Timedelta(days=1) - pd.Timedelta(microseconds=1)]
    if frame.empty:
        return {"symbol": symbol, "price_type": price_type, "bars": [], "count": 0}

    frame = frame.copy()
    frame["date"] = frame["date"].dt.strftime("%Y-%m-%d")
    frame = frame.astype(object).where(pd.notna(frame), None)
    columns = ["date", "open", "high", "low", "close", "volume", "turnover", "change", "MA5", "MA20", "MA60"]
    selected = [column for column in columns if column in frame.columns]
    return {
        "symbol": symbol,
        "price_type": price_type,
        "count": len(frame),
        "bars": frame[selected].to_dict(orient="records"),
    }

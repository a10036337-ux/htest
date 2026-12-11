import { useEffect, useMemo, useRef, useState } from "react";
import { CandlestickSeries, createChart, HistogramSeries, LineSeries, CrosshairMode, type IChartApi, type Time } from "lightweight-charts";

type Bar = { date:string; open:number; high:number; low:number; close:number; volume?:number|null; MA5?:number|null; MA20?:number|null; MA60?:number|null };
type Payload = { symbol:string; price_type:string; count:number; bars:Bar[] };
const API = import.meta.env.VITE_API_URL ?? "";
const fmt = (v?:number|null) => v == null || !Number.isFinite(v) ? "—" : v.toLocaleString("zh-TW",{minimumFractionDigits:2,maximumFractionDigits:2});

function ChartPanel({bars,ma}:{bars:Bar[];ma:string[]}) {
  const host=useRef<HTMLDivElement>(null);
  const chartRef=useRef<IChartApi|null>(null);
  useEffect(()=>{
    if(!host.current) return;
    const chart=createChart(host.current,{
      autoSize:true,
      layout:{background:{color:"#0b1220"},textColor:"#91a2b8",fontFamily:"IBM Plex Mono, monospace",fontSize:11},
      grid:{vertLines:{color:"#172438"},horzLines:{color:"#172438"}},
      crosshair:{mode:CrosshairMode.Normal,vertLine:{color:"#e7edf7",style:2,width:1,labelBackgroundColor:"#27364b"},horzLine:{color:"#e7edf7",style:2,width:1,labelBackgroundColor:"#27364b"}},
      rightPriceScale:{borderColor:"#26364b",scaleMargins:{top:.08,bottom:.24}},
      timeScale:{borderColor:"#26364b",rightOffset:8,barSpacing:9,minBarSpacing:3},
      handleScroll:{mouseWheel:true,pressedMouseMove:true,horzTouchDrag:true,vertTouchDrag:false},
      handleScale:{axisPressedMouseMove:true,mouseWheel:true,pinch:true}
    });
    chartRef.current=chart;
    const candle=chart.addSeries(CandlestickSeries,{upColor:"#ef5364",downColor:"#19b88a",borderUpColor:"#ef5364",borderDownColor:"#19b88a",wickUpColor:"#ef5364",wickDownColor:"#19b88a"});
    candle.setData(bars.map(b=>({time:b.date as Time,open:b.open,high:b.high,low:b.low,close:b.close})));
    const colors:Record<string,string>={MA5:"#f5c45e",MA20:"#55a6ff",MA60:"#bd91f7"};
    ma.forEach(key=>{
      const line=chart.addSeries(LineSeries,{color:colors[key],lineWidth:(key==="MA20"?2:1) as 1|2,priceLineVisible:false,lastValueVisible:false,crosshairMarkerVisible:false});
      line.setData(bars.filter(b=>b[key as keyof Bar]!=null).map(b=>({time:b.date as Time,value:Number(b[key as keyof Bar])})));
    });
    const volume=chart.addSeries(HistogramSeries,{priceScaleId:"volume",priceFormat:{type:"volume"},lastValueVisible:false,priceLineVisible:false});
    volume.setData(bars.filter(b=>b.volume!=null).map(b=>({time:b.date as Time,value:Number(b.volume),color:b.close>=b.open?"rgba(239,83,100,.58)":"rgba(25,184,138,.58)"})));
    chart.priceScale("volume").applyOptions({scaleMargins:{top:.82,bottom:0},visible:false});
    chart.timeScale().fitContent();
    const resize=new ResizeObserver(()=>chart.timeScale().fitContent());
    resize.observe(host.current);
    return ()=>{resize.disconnect();chart.remove();chartRef.current=null;};
  },[bars,ma]);
  return <div className="chart-host" ref={host}/>;
}

export default function App(){
  const [priceType,setPriceType]=useState<"adjusted"|"raw">("adjusted");
  const [symbols,setSymbols]=useState<string[]>([]);
  const [symbol,setSymbol]=useState("");
  const [payload,setPayload]=useState<Payload|null>(null);
  const [ma,setMa]=useState<string[]>(["MA5","MA20","MA60"]);
  const [start,setStart]=useState("");
  const [end,setEnd]=useState("");
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  const [reload,setReload]=useState(0);
  useEffect(()=>{
    fetch(API+"/api/symbols?price_type="+priceType).then(r=>{if(!r.ok)throw new Error("股票清單載入失敗");return r.json();})
      .then(d=>{setSymbols(d.symbols);setSymbol(old=>d.symbols.includes(old)?old:(d.symbols.includes("2330")?"2330":d.symbols[0]||""));})
      .catch(e=>setError(e.message));
  },[priceType]);
  useEffect(()=>{
    if(!symbol)return;
    let cancelled=false;setBusy(true);setError("");
    const p=new URLSearchParams({symbol:symbol,price_type:priceType});
    if(start)p.set("start",start);if(end)p.set("end",end);
    fetch(API+"/api/bars?"+p.toString()).then(async r=>{if(!r.ok){const d=await r.json();throw new Error(d.detail||"行情載入失敗");}return r.json();})
      .then((d:Payload)=>{if(!cancelled)setPayload(d);})
      .catch(e=>{if(!cancelled){setPayload(null);setError(e.message);}})
      .finally(()=>{if(!cancelled)setBusy(false);});
    return ()=>{cancelled=true;};
  },[symbol,priceType,start,end,reload]);
  const bars=payload?.bars||[];
  const latest=bars[bars.length-1];
  const previous=bars.length>1?bars[bars.length-2]:undefined;
  const change=latest&&previous?latest.close-previous.close:null;
  const pct=change!=null&&previous?.close?change/previous.close*100:null;
  const volumeTotal=useMemo(()=>bars.reduce((s,b)=>s+(Number(b.volume)||0),0),[bars]);
  const toggle=(key:string)=>setMa(old=>old.includes(key)?old.filter(x=>x!==key):[...old,key]);
  return <div className="app-shell">
    <aside className="sidebar">
      <div className="brand"><div className="brand-icon">H</div><div><b>HTRADE</b><small>MARKET WORKSTATION</small></div></div>
      <div className="side-label">MARKET</div><label className="field-label">價格序列</label>
      <div className="segmented"><button className={priceType==="adjusted"?"active":""} onClick={()=>setPriceType("adjusted")}>還原價格</button><button className={priceType==="raw"?"active":""} onClick={()=>setPriceType("raw")}>原始價格</button></div>
      <label className="field-label" htmlFor="symbol">股票代號</label><select id="symbol" value={symbol} onChange={e=>setSymbol(e.target.value)}>{symbols.map(s=><option key={s}>{s}</option>)}</select>
      <div className="side-label spaced">CHART SETTINGS</div><label className="field-label">移動平均線</label>
      {["MA5","MA20","MA60"].map(k=><label className="check-row" key={k}><input type="checkbox" checked={ma.includes(k)} onChange={()=>toggle(k)}/><span className={k.toLowerCase()}>{k}</span></label>)}
      <div className="side-label spaced">DATE RANGE</div><label className="field-label" htmlFor="start">開始日期</label><input id="start" type="date" value={start} onChange={e=>setStart(e.target.value)}/>
      <label className="field-label" htmlFor="end">結束日期</label><input id="end" type="date" value={end} onChange={e=>setEnd(e.target.value)}/>
      <button className="reset-button" onClick={()=>{setStart("");setEnd("");}}>重設日期區間</button>
      <div className="sidebar-foot"><span className="status-dot"/> HISTORICAL DATA<br/><small>PARQUET · DAILY BARS</small></div>
    </aside>
    <main className="main">
      <header className="topbar"><div><span className="crumb">MARKETS</span><span className="slash">/</span><b>{symbol||"—"}</b><span className="tag">日 K</span></div><div className="top-right"><span className="live-dot"/>歷史資料模式 <button className="icon-button" title="重新載入" onClick={()=>setReload(x=>x+1)}>↻</button></div></header>
      <section className="instrument-head"><div><div className="eyebrow">TAIWAN EQUITY · DAILY</div><h1>{symbol||"選擇股票"} <span>{priceType==="adjusted"?"還原價格":"原始價格"}</span></h1><div className="subline">{payload?"共 "+payload.count.toLocaleString()+" 根日 K":"等待行情資料"} · 本機 Parquet 資料庫</div></div><div className="quote"><strong>{fmt(latest?.close)}</strong><span className={change==null?"":change>=0?"positive":"negative"}>{change==null?"—":(change>=0?"+":"")+fmt(change)+" ("+pct?.toFixed(2)+"%)"}</span></div></section>
      <section className="metrics"><div><label>OPEN</label><b>{fmt(latest?.open)}</b></div><div><label>HIGH</label><b className="positive">{fmt(latest?.high)}</b></div><div><label>LOW</label><b className="negative">{fmt(latest?.low)}</b></div><div><label>VOLUME</label><b>{latest?.volume==null?"—":Number(latest.volume).toLocaleString()}</b></div><div><label>PERIOD VOLUME</label><b>{volumeTotal.toLocaleString()}</b></div></section>
      <section className="chart-card"><div className="chart-toolbar"><div><b>價格走勢</b><span>PRICE ACTION</span></div><div className="legend"><i className="up-key"/>上漲 <i className="down-key"/>下跌 <i className="ma5-key"/>MA5 <i className="ma20-key"/>MA20 <i className="ma60-key"/>MA60</div></div>
        {busy&&<div className="loading">正在載入歷史行情…</div>}{error&&<div className="error">{error}</div>}
        {!busy&&!error&&bars.length>0&&<ChartPanel bars={bars} ma={ma}/>}
        {!busy&&!error&&bars.length===0&&<div className="empty">選擇股票以載入歷史 K 線</div>}
        <div className="chart-foot"><span>紅漲綠跌 · 滑鼠滾輪縮放 · 拖曳平移 · 十字游標</span><span>{bars.length.toLocaleString()} BARS</span></div>
      </section>
      <footer>HTRADE MARKET ANALYTICS <span>DATA SOURCE: LOCAL PARQUET · NOT REAL-TIME QUOTES · CHARTING BY <a href="https://www.tradingview.com/" target="_blank" rel="noreferrer">TRADINGVIEW LIGHTWEIGHT CHARTS</a></span></footer>
    </main>
  </div>;
}

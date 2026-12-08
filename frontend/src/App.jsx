import { useEffect, useMemo, useState } from "react";
import Search from "./Search.jsx";
import { ComposedChart, Line, Area, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, ReferenceLine, CartesianGrid } from "recharts";

const api = (p) => fetch("/api" + p).then(async (r) => { if (!r.ok) { let m = "API error " + r.status; try { m = (await r.json()).detail || m; } catch (e) {} throw new Error(m); } return r.json(); });
const inr = (v) => (v == null ? "–" : "₹" + Number(v).toLocaleString("en-IN", { maximumFractionDigits: 2 }));
const COL = { tf: "#5ad1ff", pt: "#ffb454", en: "#e8ecf8" };
const NAME = { tf: "TensorFlow", pt: "PyTorch", en: "Ensemble" };
const HZ = [1, 5, 10, 30, 60];
const grid = <CartesianGrid stroke="#1a2240" vertical={false} />;
const axis = { stroke: "#8791b3", fontSize: 11, tickLine: false, axisLine: false };

const Candle = ({ x, y, width, height, payload: p }) => {
  if (!p || p.h == null) return null;
  const k = height / (p.h - p.l || 1e-9), col = p.c >= p.o ? "#3de0b0" : "#ff6b81";
  return (<g><line x1={x + width / 2} x2={x + width / 2} y1={y} y2={y + height} stroke={col} />
    <rect x={x + 1} width={Math.max(1, width - 2)} y={y + (p.h - Math.max(p.o, p.c)) * k} height={Math.max(1, Math.abs(p.o - p.c) * k)} fill={col} /></g>);
};

export default function App() {
  const [stocks, setStocks] = useState([]);
  const [sym, setSym] = useState("RELIANCE.NS");
  const [model, setModel] = useState("en");
  const [h, setH] = useState(30);
  const [hist, setHist] = useState(null), [ind, setInd] = useState([]), [cmp, setCmp] = useState(null);
  const [err, setErr] = useState("");
  const [none, setNone] = useState(false);

  useEffect(() => { api("/stocks").then(setStocks).catch((e) => setErr(e.message + ". Is the backend running on port 8000?")); }, []);
  useEffect(() => {
    let live = true; setHist(null); setCmp(null); setErr(""); setNone(false);
    Promise.all([api(`/history/${encodeURIComponent(sym)}`), api(`/indicators/${encodeURIComponent(sym)}`)])
      .then(([a, b]) => live && (setHist(a), setInd(b))).catch((e) => live && setErr(e.message));
    let timer;
    const go = () => api(`/compare/${encodeURIComponent(sym)}?horizon=60`).then((c) => { if (!live) return; if (c.status === "unavailable") setNone(true); else setCmp(c); }).catch((e) => live && setErr(e.message));
    go();
    return () => { live = false; clearTimeout(timer); };
  }, [sym]);

  const rows = useMemo(() => {
    if (!hist) return [];
    const im = Object.fromEntries(ind.map((r) => [r.date, r]));
    const base = hist.slice(-130).map((x) => { const i = im[x.date] || {};
      return { ...x, hl: [x.l, x.h], bb: i.bb_lo != null ? [i.bb_lo, i.bb_up] : null, rsi: i.rsi, macd: i.macd, signal: i.signal, hist: i.hist }; });
    if (!cmp) return base;
    const last = base[base.length - 1];
    last.tf = last.pt = last.en = last.c;
    const pts = cmp[model].points.slice(0, h);
    const fut = cmp.en.points.slice(0, h).map((_, t) => ({
      date: cmp.en.points[t].date, tf: cmp.tf.points[t].price, pt: cmp.pt.points[t].price, en: cmp.en.points[t].price,
      c1: [pts[t].lo1, pts[t].hi1], c2: [pts[t].lo2, pts[t].hi2] }));
    return [...base, ...fut];
  }, [hist, ind, cmp, model, h]);

  const last = hist?.[hist.length - 1], prev = hist?.[hist.length - 2];
  const chg = last && prev ? (last.c / prev.c - 1) * 100 : 0;
  const pt = cmp?.[model]?.points[h - 1];
  const tgt = (k) => cmp?.[k]?.points[h - 1]?.price;
  const rel = (v) => (v && last ? ((v / last.c - 1) * 100).toFixed(2) + "%" : "");
  const pUp = pt && last ? 1 / (1 + Math.exp(-1.702 * ((pt.price / last.c - 1) / (((pt.hi1 - pt.lo1) / 2) / last.c || 1)))) : null;
  const lastRsi = [...ind].reverse().find((r) => r.rsi != null)?.rsi;

  return (<>
    <header>
      <div className="brand">QuantLens<small>NSE price forecasts with dual LSTM models and ATR intervals</small></div>
      <div className="ctl">
        <Search current={sym} onPick={(s) => setSym(s.symbol)} />
        <div className="seg" role="group" aria-label="Model">
          {Object.keys(NAME).map((k) => <button key={k} className={model === k ? "on" : ""} onClick={() => setModel(k)}>{NAME[k]}</button>)}
        </div>
        <div className="seg" role="group" aria-label="Horizon">
          {HZ.map((x) => <button key={x} className={h === x ? "on" : ""} onClick={() => setH(x)}>{x}d</button>)}
        </div>
      </div>
    </header>
    <main>
      <section className="col">
        <div className="panel">
          {err && <div className="msg">{err}</div>}
          {!err && !hist && <div className="msg"><div className="spin" />Loading market data…</div>}
          {hist && <>
            <div><span className="price num">{inr(last.c)}</span><span className={"num " + (chg >= 0 ? "up" : "dn")}>{chg >= 0 ? "+" : ""}{chg.toFixed(2)}%</span></div>
            <div style={{ height: 420 }}><ResponsiveContainer>
              <ComposedChart data={rows} margin={{ right: 8 }}>{grid}
                <XAxis dataKey="date" {...axis} minTickGap={50} tickFormatter={(d) => d.slice(5)} />
                <YAxis {...axis} domain={["auto", "auto"]} orientation="right" width={62} tickFormatter={(v) => Math.round(v)} />
                <Tooltip contentStyle={{ background: "#0d1224", border: "1px solid #1f2845", borderRadius: 10 }} formatter={(v) => Array.isArray(v) ? v.map((n) => n.toFixed(1)).join(" – ") : Number(v).toFixed(2)} />
                <Area dataKey="bb" stroke="#9a8cff55" fill="#9a8cff14" isAnimationActive={false} name="Bollinger" />
                <Area dataKey="c2" stroke="none" fill={COL[model]} fillOpacity={.1} isAnimationActive={false} name="±2 ATR" />
                <Area dataKey="c1" stroke="none" fill={COL[model]} fillOpacity={.2} isAnimationActive={false} name="±1 ATR" />
                <Bar dataKey="hl" shape={<Candle />} isAnimationActive={false} name="Range" />
                {["tf", "pt"].map((k) => <Line key={k} dataKey={k} stroke={COL[k]} strokeWidth={model === k || model === "en" ? 2.4 : 1.2} strokeOpacity={model === k || model === "en" ? 1 : .45} dot={false} isAnimationActive={false} name={NAME[k]} />)}
              </ComposedChart></ResponsiveContainer></div>
            <div className="legend"><span><i className="dot" style={{ background: COL.tf }} />TensorFlow</span><span><i className="dot" style={{ background: COL.pt }} />PyTorch</span><span><i className="dot" style={{ background: "#9a8cff" }} />Bollinger (20, 2)</span><span>Shaded cone: ±1 and ±2 ATR</span></div>
          </>}
        </div>
        {hist && <>
          <div className="panel"><h2><span>RSI (14)</span><span className="num">{lastRsi?.toFixed(1)}</span></h2>
            <div style={{ height: 120 }}><ResponsiveContainer><ComposedChart data={rows.slice(0, rows.length - (cmp ? h : 0))}>{grid}<XAxis dataKey="date" hide /><YAxis {...axis} domain={[0, 100]} ticks={[30, 70]} orientation="right" width={30} />
              <ReferenceLine y={70} stroke="#ff6b8188" /><ReferenceLine y={30} stroke="#3de0b088" /><Line dataKey="rsi" stroke="#9a8cff" dot={false} strokeWidth={1.8} isAnimationActive={false} /></ComposedChart></ResponsiveContainer></div></div>
          <div className="panel"><h2><span>MACD (12, 26, 9)</span></h2>
            <div style={{ height: 140 }}><ResponsiveContainer><ComposedChart data={rows.slice(0, rows.length - (cmp ? h : 0))}>{grid}<XAxis dataKey="date" hide /><YAxis {...axis} orientation="right" width={40} tickFormatter={(v) => v.toFixed(0)} />
              <Bar dataKey="hist" isAnimationActive={false} fill="#9a8cff" /><Line dataKey="macd" stroke="#5ad1ff" dot={false} isAnimationActive={false} /><Line dataKey="signal" stroke="#ffb454" dot={false} isAnimationActive={false} /></ComposedChart></ResponsiveContainer></div></div>
        </>}
      </section>
      <aside className="col">
        <div className="panel">
          <h2><span>Forecast at {h} {h === 1 ? "day" : "days"}</span></h2>
          {!cmp && !err && !none && <div className="msg"><div className="spin" />Loading forecast…</div>}
          {none && <div className="msg">No trained model for this stock yet. Charts and indicators still work. Stocks marked “AI” in search have forecasts.</div>}
          {cmp && <><div className="cards">
            {["tf", "pt"].map((k) => <div className="card" key={k}><span style={{ color: COL[k] }}>{NAME[k]}</span><b className="num">{inr(tgt(k))}</b><span className="num">{rel(tgt(k))}</span></div>)}
            <div className="card wide"><span>{NAME[model]} target, 1 ATR range</span><b className="num">{inr(pt?.price)}</b><span className="num">{inr(pt?.lo1)} to {inr(pt?.hi1)}</span></div></div>
            <div className="note">Probability of closing higher at the horizon: {(pUp * 100).toFixed(0)}%</div>
            <div className="bar"><i style={{ width: pUp * 100 + "%", background: "linear-gradient(90deg,#ff6b81,#3de0b0)" }} /></div></>}
        </div>
        {cmp && <div className="panel"><h2><span>Model comparison</span><span>Held-out 15%</span></h2>
          {["tf", "pt"].map((k) => <div key={k}>
            <div className="row"><span style={{ color: COL[k] }}>{NAME[k]} MAPE</span><span className="num">{cmp[k].metrics.mape.toFixed(2)}%</span></div>
            <div className="row"><span style={{ color: COL[k] }}>{NAME[k]} R²</span><span className="num">{cmp[k].metrics.r2.toFixed(3)}</span></div>
            <div className="row"><span style={{ color: COL[k] }}>{NAME[k]} up/down hit rate</span><span className="num">{cmp[k].metrics.dir_acc != null ? cmp[k].metrics.dir_acc.toFixed(1) + "%" : "–"}</span></div></div>)}
          <div className="note">Next-day close error on the final {cmp.tf.metrics.test_days} unseen trading days. Trained through {cmp.tf.metrics.trained_on}.{cmp.tf.metrics.base_mape != null && <> Naive “tomorrow = today” MAPE: {cmp.tf.metrics.base_mape.toFixed(2)}%.</>}</div></div>}
        <div className="panel"><h2><span>How it works</span></h2>
          <div className="note" style={{ marginTop: 0 }}>Two LSTMs read 60 days of returns, RSI, MACD, Bollinger %B, ATR and volume to predict the next-day return. Multi-day forecasts roll forward one step at a time, and the cone widens with ATR × √t. Educational tool, not investment advice.</div></div>
      </aside>
    </main></>);
}

import { useEffect, useRef, useState } from "react";

export default function Search({ current, onPick }) {
  const [q, setQ] = useState(""), [items, setItems] = useState([]), [open, setOpen] = useState(false), [i, setI] = useState(-1);
  const box = useRef();
  useEffect(() => {
    if (!open) return;
    const t = setTimeout(() => {
      fetch("/api/search?q=" + encodeURIComponent(q))
        .then((r) => (r.ok ? r.json() : [])).then((r) => { setItems(r); setI(-1); }).catch(() => {});
    }, 150);
    return () => clearTimeout(t);
  }, [q, open]);
  useEffect(() => {
    const f = (e) => { if (box.current && !box.current.contains(e.target)) setOpen(false); };
    document.addEventListener("mousedown", f);
    return () => document.removeEventListener("mousedown", f);
  }, []);
  const pick = (s) => { if (!s) return; onPick(s); setQ(""); setOpen(false); };
  const key = (e) => {
    if (e.key === "ArrowDown") { e.preventDefault(); setOpen(true); setI((x) => Math.min(x + 1, items.length - 1)); }
    else if (e.key === "ArrowUp") { e.preventDefault(); setI((x) => Math.max(x - 1, 0)); }
    else if (e.key === "Enter") pick(items[i >= 0 ? i : 0]);
    else if (e.key === "Escape") setOpen(false);
  };
  return (
    <div className="search" ref={box}>
      <input role="combobox" aria-expanded={open} aria-controls="sug" aria-autocomplete="list" aria-activedescendant={i >= 0 ? "sug" + i : undefined}
        placeholder={"Search any NSE stock (now: " + current.replace(".NS", "") + ")"} value={q}
        onChange={(e) => { setQ(e.target.value); setOpen(true); }} onFocus={() => setOpen(true)} onKeyDown={key} />
      {open && (
        <ul id="sug" role="listbox" className="dd">
          {!q && <li className="hd">Stocks with AI forecasts</li>}
          {items.map((s, n) => (
            <li key={s.symbol} id={"sug" + n} role="option" aria-selected={n === i} className={n === i ? "on" : ""}
              onMouseDown={() => pick(s)} onMouseEnter={() => setI(n)}>
              <b className="num">{s.symbol.replace(".NS", "")}</b><span>{s.name}</span>{s.ai && <em className="ai">AI</em>}
            </li>
          ))}
          {q && items.length === 0 && <li className="hd">No NSE stock matches “{q}”</li>}
        </ul>
      )}
    </div>
  );
}

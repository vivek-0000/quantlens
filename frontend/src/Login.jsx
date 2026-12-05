import { useEffect, useRef, useState } from "react";
const GID = import.meta.env.VITE_GOOGLE_CLIENT_ID;

export default function Login({ onAuth }) {
  const [mode, setMode] = useState("login"), [f, setF] = useState({ name: "", email: "", password: "" });
  const [err, setErr] = useState(""), [busy, setBusy] = useState(false), gref = useRef();

  const post = async (path, body) => {
    setBusy(true); setErr("");
    try {
      const r = await fetch("/api/auth" + path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
      const d = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Check your details and try again");
      localStorage.setItem("ql_token", d.token); localStorage.setItem("ql_user", JSON.stringify(d.user));
      onAuth(d.user);
    } catch (e) { setErr(e.message === "Failed to fetch" ? "Cannot reach the backend on port 8000. Start it first." : e.message); }
    setBusy(false);
  };

  useEffect(() => {
    if (!GID) return;
    const s = document.createElement("script");
    s.src = "https://accounts.google.com/gsi/client"; s.async = true;
    s.onload = () => {
      window.google.accounts.id.initialize({ client_id: GID, callback: (r) => post("/google", { credential: r.credential }) });
      window.google.accounts.id.renderButton(gref.current, { theme: "filled_black", size: "large", width: 320, text: "continue_with" });
    };
    document.body.appendChild(s);
    return () => s.remove();
  }, []);

  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const submit = (e) => { e.preventDefault(); post(mode === "login" ? "/login" : "/register", f); };
  return (
    <div className="authwrap">
      <form className="auth panel" onSubmit={submit}>
        <div className="brand" style={{ fontSize: 24 }}>QuantLens<small>Sign in to forecast NSE stocks</small></div>
        {GID ? <div ref={gref} style={{ margin: "18px 0 4px", minHeight: 44 }} /> :
          <div className="note" style={{ margin: "14px 0 0" }}>Google sign-in is off. Add your client ID to enable it (see README).</div>}
        <div className="or"><span>or use email</span></div>
        {mode === "register" && <label>Name<input value={f.name} onChange={set("name")} autoComplete="name" /></label>}
        <label>Email<input type="email" required value={f.email} onChange={set("email")} autoComplete="email" /></label>
        <label>Password<input type="password" required minLength={8} value={f.password} onChange={set("password")} autoComplete={mode === "login" ? "current-password" : "new-password"} /></label>
        {err && <div role="alert" className="dn" style={{ fontSize: 13 }}>{err}</div>}
        <button className="primary" disabled={busy}>{busy ? "Please wait…" : mode === "login" ? "Sign in" : "Create account"}</button>
        <button type="button" className="link" onClick={() => { setMode(mode === "login" ? "register" : "login"); setErr(""); }}>
          {mode === "login" ? "New here? Create an account" : "Have an account? Sign in"}
        </button>
      </form>
    </div>
  );
}

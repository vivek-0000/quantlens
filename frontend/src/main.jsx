import React from "react";
import { createRoot } from "react-dom/client";
import App from "./App.jsx";
import "./styles.css";

class Boundary extends React.Component {
  state = { err: null };
  static getDerivedStateFromError(err) { return { err }; }
  render() {
    if (!this.state.err) return this.props.children;
    return (
      <div style={{ minHeight: "100vh", display: "grid", placeItems: "center", textAlign: "center", padding: 24 }}>
        <div>
          <b style={{ color: "#ff6b81" }}>Something went wrong while drawing the page</b>
          <p style={{ color: "#8791b3", margin: "12px 0", wordBreak: "break-word" }}>{String(this.state.err.message || this.state.err)}</p>
          <button onClick={() => location.reload()} style={{ padding: "8px 16px", borderRadius: 10, border: "1px solid #1f2845", background: "#0d1224", color: "#e8ecf8", cursor: "pointer" }}>Reload</button>
        </div>
      </div>
    );
  }
}
createRoot(document.getElementById("root")).render(<Boundary><App /></Boundary>);

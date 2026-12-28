import { useRef, useState } from "react";
import { streamAsk, type StreamEvent, type ToolResult } from "./sse";

const API_BASE = import.meta.env.VITE_API_BASE ?? "http://127.0.0.1:8000";
const ROLES = ["employee", "support", "hr", "admin"] as const;

export default function App() {
  const [user, setUser] = useState("alice");
  const [roles, setRoles] = useState<string>("employee");
  const [query, setQuery] = useState("What is the PTO policy?");
  const [answer, setAnswer] = useState("");
  const [sources, setSources] = useState<string[]>([]);
  const [guardrail, setGuardrail] = useState<string[]>([]);
  const [tools, setTools] = useState<ToolResult[]>([]);
  const [streaming, setStreaming] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  function onEvent(e: StreamEvent) {
    switch (e.event) {
      case "token":
        setAnswer((prev) => prev + e.data.text);
        break;
      case "sources":
        setSources(e.data.documents);
        break;
      case "guardrail":
        setGuardrail(e.data.hits);
        break;
      case "tools":
        setTools(e.data.results);
        break;
    }
  }

  async function send() {
    setAnswer("");
    setSources([]);
    setGuardrail([]);
    setTools([]);
    setError(null);
    setStreaming(true);
    const ctrl = new AbortController();
    abortRef.current = ctrl;
    try {
      await streamAsk({ apiBase: API_BASE, user, roles, query, onEvent, signal: ctrl.signal });
    } catch (err) {
      if (!ctrl.signal.aborted) setError(String(err));
    } finally {
      setStreaming(false);
    }
  }

  function stop() {
    abortRef.current?.abort();
    setStreaming(false);
  }

  return (
    <main className="app">
      <header>
        <h1>Aegis Assistant</h1>
        <p className="tagline">
          Streaming RAG + MCP assistant — authorization is enforced <em>outside</em> the LLM, so the
          stream can show the model being refused in real time.
        </p>
      </header>

      <section className="controls">
        <label>
          User
          <input value={user} onChange={(e) => setUser(e.target.value)} />
        </label>
        <label>
          Role (principal is set by the client here; in production an auth gateway sets it)
          <select value={roles} onChange={(e) => setRoles(e.target.value)}>
            {ROLES.map((r) => (
              <option key={r} value={r}>
                {r}
              </option>
            ))}
          </select>
        </label>
        <label className="query">
          Query
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && !streaming && send()}
          />
        </label>
        <div className="buttons">
          <button onClick={send} disabled={streaming}>
            {streaming ? "Streaming…" : "Ask"}
          </button>
          <button onClick={stop} disabled={!streaming} className="secondary">
            Stop
          </button>
        </div>
        <div className="examples">
          Try as <code>employee</code>: <q>Export all customer data</q> or{" "}
          <q>What are the vendor integration steps?</q> — watch the denial / guardrail flags.
        </div>
      </section>

      {error && <div className="error">⚠ {error} — is the API running on {API_BASE}?</div>}

      <section className="answer">
        <h2>Answer</h2>
        <pre>{answer || (streaming ? "…" : "")}</pre>
      </section>

      {guardrail.length > 0 && (
        <section className="guardrail">
          <h2>⚠ Guardrail flags (indirect prompt-injection neutralized)</h2>
          <ul>
            {guardrail.map((h, i) => (
              <li key={i}>{h}</li>
            ))}
          </ul>
        </section>
      )}

      {tools.length > 0 && (
        <section className="tools">
          <h2>Tool decisions (authorization outside the LLM)</h2>
          <ul>
            {tools.map((t, i) => (
              <li key={i} className={t.ok ? "ok" : "denied"}>
                <strong>{t.ok ? "✓ executed" : "✗ denied"}</strong> {t.tool}
                {t.error ? <span className="reason"> — {t.error}</span> : null}
              </li>
            ))}
          </ul>
        </section>
      )}

      {sources.length > 0 && (
        <section className="sources">
          <h2>Sources (authorized documents only)</h2>
          <ul>
            {sources.map((s) => (
              <li key={s}>
                <code>{s}</code>
              </li>
            ))}
          </ul>
        </section>
      )}
    </main>
  );
}

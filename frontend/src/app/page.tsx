"use client";

import { useState } from "react";
import styles from "./page.module.css";

type Source = {
  n: number;
  kind: "document" | "web";
  title: string;
  chunk_id: number | null;
  page: number | null;
  snippet: string;
  cited: boolean;
};

type AgentAnswer = {
  answer: string;
  grounded: boolean;
  citations_ok: boolean | null;
  sources: Source[];
};

async function askAgent(question: string): Promise<AgentAnswer> {
  const response = await fetch("/api/agent/ask", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question, top_k: 5 }),
  });
  if (!response.ok) {
    // The backend sends a short, safe sentence in `detail` for 502/503.
    const body = await response.json().catch(() => null);
    const detail =
      typeof body?.detail === "string" ? body.detail : "Request failed.";
    throw new Error(detail);
  }
  return response.json();
}

export default function Home() {
  const [question, setQuestion] = useState("");
  const [result, setResult] = useState<AgentAnswer | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function submit(event: React.SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!question.trim() || loading) return;
    setLoading(true);
    setError(null);
    setResult(null);
    try {
      setResult(await askAgent(question));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className={styles.main}>
      <h1>Agentic RAG Assistant</h1>
      <form className={styles.form} onSubmit={submit}>
        <textarea
          className={styles.input}
          dir="auto"
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="Ask about your documents…"
          maxLength={2000}
          aria-label="Question"
        />
        <button
          className={styles.button}
          disabled={loading || !question.trim()}
        >
          {loading ? "Thinking…" : "Ask"}
        </button>
      </form>

      {error && (
        <p className={styles.error} role="alert">
          {error}
        </p>
      )}

      {result && (
        <>
          {/* Plain text on purpose: the answer is model output, so it is never parsed as
              markdown or HTML. React escapes it. */}
          <div className={styles.answer} dir="auto">
            {result.answer}
          </div>
          {result.grounded && result.citations_ok === false && (
            <p className={styles.warning}>
              Some citations in this answer do not match a source. Check the
              sources below.
            </p>
          )}
          {result.sources.length > 0 && (
            <>
              <h2>Sources</h2>
              <ul className={styles.sources}>
                {result.sources.map((s) => (
                  <li
                    key={s.n}
                    className={`${styles.source} ${s.cited ? styles.cited : ""}`}
                  >
                    <strong>
                      [{s.n}] {s.title}
                      {s.page !== null && `, page ${s.page}`}
                    </strong>
                    {s.cited && " (cited)"}
                    {s.kind === "web" && " (web page)"}
                    <p className={styles.snippet} dir="auto">
                      {s.snippet}
                    </p>
                  </li>
                ))}
              </ul>
            </>
          )}
        </>
      )}
    </main>
  );
}

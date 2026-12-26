"use client";

import { useEffect, useState } from "react";
import styles from "./login.module.css";

export default function LoginPage() {
  const [password, setPassword] = useState("");
  const [demo, setDemo] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetch("/api/login", { cache: "no-store" })
      .then((response) => (response.ok ? response.json() : null))
      .then((body) => setDemo(!!body?.demo))
      .catch(() => {});
  }, []);

  async function signIn(body: { password: string } | { demo: true }) {
    if (busy) return;
    setBusy(true);
    setError(null);
    try {
      const response = await fetch("/api/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      if (response.ok) {
        window.location.assign("/"); // a full load, so nothing is left from another session
        return;
      }
      const reply = await response.json().catch(() => null);
      setError(typeof reply?.detail === "string" ? reply.detail : "Sign-in failed.");
    } catch {
      setError("Could not reach the server.");
    }
    setBusy(false);
  }

  return (
    <main className={styles.screen}>
      <section className={styles.card}>
        <div className={styles.mark}>✳</div>
        <h1>Knowledge Studio</h1>
        <p className={styles.lead}>Ask your documents and check every cited source.</p>
        <form
          onSubmit={(event) => {
            event.preventDefault();
            void signIn({ password });
          }}
        >
          <label htmlFor="password">Password</label>
          <input
            id="password"
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            required
          />
          <button className={styles.primary} disabled={busy}>Sign in</button>
        </form>
        {error && <p className={styles.error} role="alert">{error}</p>}
        {demo && (
          <>
            <p className={styles.divider}>or</p>
            <button type="button" className={styles.secondary} disabled={busy} onClick={() => void signIn({ demo: true })}>
              Try the read-only demo
            </button>
            <p className={styles.note}>Demo questions are saved to a shared history.</p>
          </>
        )}
      </section>
    </main>
  );
}

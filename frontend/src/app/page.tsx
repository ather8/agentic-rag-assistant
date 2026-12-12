"use client";

import { useRef, useState } from "react";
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

type UploadedDocument = {
  id: number;
  filename: string;
  n_chunks: number;
};

const ACCEPTED_EXTENSIONS = [".txt", ".md", ".pdf"];
// Keep in sync with MAX_UPLOAD_BYTES on the backend, which is the real limit.
const MAX_UPLOAD_BYTES = 10 * 1024 * 1024;

// The backend sends a short, safe sentence in `detail` for the errors we expect.
// Validation errors have a list there instead, so fall back to a generic message.
async function errorMessage(response: Response, fallback: string) {
  const body = await response.json().catch(() => null);
  return typeof body?.detail === "string" ? body.detail : fallback;
}

async function askAgent(question: string): Promise<AgentAnswer> {
  const response = await fetch("/api/agent/ask", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question, top_k: 5 }),
  });
  if (!response.ok) {
    throw new Error(await errorMessage(response, "Request failed."));
  }
  return response.json();
}

async function uploadDocument(file: File): Promise<UploadedDocument> {
  const form = new FormData();
  form.append("file", file); // the browser adds the multipart Content-Type itself
  const response = await fetch("/api/documents", {
    method: "POST",
    body: form,
  });
  if (!response.ok) {
    throw new Error(await errorMessage(response, "Upload failed."));
  }
  return response.json();
}

// Quick checks so obvious mistakes fail at once. The backend checks again.
function checkFile(file: File): string | null {
  const name = file.name.toLowerCase();
  if (!ACCEPTED_EXTENSIONS.some((extension) => name.endsWith(extension))) {
    return `Unsupported file type. Use ${ACCEPTED_EXTENSIONS.join(", ")}.`;
  }
  if (file.size === 0) return "The file is empty.";
  if (file.size > MAX_UPLOAD_BYTES) return "The file is larger than 10 MB.";
  return null;
}

export default function Home() {
  const [question, setQuestion] = useState("");
  const [result, setResult] = useState<AgentAnswer | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const [file, setFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);
  const [uploaded, setUploaded] = useState<UploadedDocument | null>(null);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const fileInput = useRef<HTMLInputElement>(null);
  const fileProblem = file ? checkFile(file) : null;

  async function upload(event: React.SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!file || uploading || fileProblem) return;
    setUploading(true);
    setUploadError(null);
    setUploaded(null);
    try {
      setUploaded(await uploadDocument(file));
      setFile(null);
      if (fileInput.current) fileInput.current.value = "";
    } catch (e) {
      setUploadError(
        e instanceof TypeError
          ? "Could not reach the server."
          : e instanceof Error
            ? e.message
            : "Upload failed.",
      );
    } finally {
      setUploading(false);
    }
  }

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

      <form className={styles.upload} onSubmit={upload}>
        <h2>Add a document</h2>
        <div className={styles.fileRow}>
          <input
            ref={fileInput}
            type="file"
            accept={ACCEPTED_EXTENSIONS.join(",")}
            aria-label="Document to upload"
            disabled={uploading}
            onChange={(e) => {
              setFile(e.target.files?.[0] ?? null);
              setUploaded(null);
              setUploadError(null);
            }}
          />
          <button
            className={styles.button}
            disabled={!file || uploading || fileProblem !== null}
          >
            {uploading ? "Uploading…" : "Upload"}
          </button>
        </div>
        <p className={styles.hint}>
          .txt, .md or .pdf, up to 10 MB. The first upload loads the embedding
          model and can take a while.
        </p>
        {fileProblem && (
          <p className={styles.error} role="alert">
            {fileProblem}
          </p>
        )}
        {uploadError && (
          <p className={styles.error} role="alert">
            {uploadError}
          </p>
        )}
        {uploaded && (
          <p className={styles.success} role="status">
            Uploaded {uploaded.filename} ({uploaded.n_chunks} chunks). You can
            ask about it now.
          </p>
        )}
      </form>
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
              <h2>
                {result.grounded ? "Sources" : "Passages searched (none used)"}
              </h2>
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

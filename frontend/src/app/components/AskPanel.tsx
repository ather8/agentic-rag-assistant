import { useState } from "react";
import styles from "../page.module.css";
import { askAgent, getFullSource, citationNumbers, CITATION_GROUP, type AgentAnswer, type FullSource, type HistoryDetail, type Source } from "../lib";

export function useAsk(onAnswered: () => void) {
  const [question, setQuestion] = useState("");
  const [result, setResult] = useState<AgentAnswer | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [fullSource, setFullSource] = useState<FullSource | null>(null);
  const [sourceLoadingId, setSourceLoadingId] = useState<number | null>(null);
  const [sourceError, setSourceError] = useState<string | null>(null);
  const [activeCitation, setActiveCitation] = useState<number | null>(null);
  const [copyFeedback, setCopyFeedback] = useState<string | null>(null);

  function showSaved(saved: HistoryDetail) {
    setQuestion(saved.question);
    setResult({ answer: saved.answer, grounded: saved.grounded, citations_ok: saved.citations_ok, sources: saved.sources });
    setError(null);
    setFullSource(null);
    setSourceError(null);
    setActiveCitation(null);
    setCopyFeedback(null);
  }

  async function inspectSource(source: Source) {
    if (source.kind !== "document" || source.chunk_id === null) return;
    setActiveCitation(source.n);
    setSourceLoadingId(source.chunk_id);
    setSourceError(null);
    setFullSource(null);
    try {
      setFullSource(await getFullSource(source.chunk_id));
    } catch (e) {
      setSourceError(e instanceof Error ? e.message : "Could not load the full source passage.");
    } finally {
      setSourceLoadingId(null);
    }
  }

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!question.trim() || loading) return;
    setLoading(true);
    setError(null);
    setResult(null);
    setFullSource(null);
    setSourceError(null);
    setActiveCitation(null);
    setCopyFeedback(null);
    try {
      setResult(await askAgent(question));
      onAnswered();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong.");
    } finally {
      setLoading(false);
    }
  }

  async function copyAnswer(includeSources: boolean) {
    if (!result) return;

    const citedSources = result.sources.filter((source) => source.cited);
    let textToCopy = result.answer;

    if (includeSources) {
      const references = citedSources.map((source) => {
        const location = source.page !== null ? ` · page ${source.page}` : "";
        const kind = source.kind === "web" ? "Web" : "Document";
        return `[${source.n}] ${kind}: ${source.title}${location}${source.snippet ? `\n${source.snippet}` : ""}`;
      });
      textToCopy += `\n\nSources\n${references.length ? references.join("\n\n") : "No sources were marked as cited."}`;
    }

    try {
      await navigator.clipboard.writeText(textToCopy);
      setCopyFeedback(includeSources ? "Answer and cited sources copied." : "Answer copied.");
    } catch {
      setCopyFeedback("Clipboard access is unavailable in this browser.");
    }
  }

  function renderCitation(number: number, key: string) {
    const label = `[${number}]`;
    const source = result?.sources.find((item) => item.n === number);
    if (!source) return <span key={key}>{label}</span>;
    if (source.kind === "web") {
      let safeUrl: string | null = null;
      try {
        const parsed = new URL(source.title);
        if (parsed.protocol === "https:" || parsed.protocol === "http:") safeUrl = parsed.href;
      } catch { /* Keep malformed or non-web source labels non-clickable. */ }
      return safeUrl ? (
        <a key={key} className={`${styles.citation} ${activeCitation === number ? styles.activeCitation : ""}`}
          href={safeUrl} target="_blank" rel="noopener noreferrer" aria-label={`Open web source ${number}`}>
          {label} ↗
        </a>
      ) : <span key={key}>{label}</span>;
    }
    return (
      <button key={key} type="button"
        className={`${styles.citation} ${activeCitation === number ? styles.activeCitation : ""}`}
        onClick={() => void inspectSource(source)} disabled={sourceLoadingId !== null}
        aria-label={`Inspect document source ${number}`} aria-pressed={activeCitation === number}>
        {label}
      </button>
    );
  }

  // Models often mark bold with **…**. Only that is rendered; other Markdown stays as written.
  // The guards leave powers and names like **kwargs alone.
  function renderAnswer(answer: string) {
    return answer.split(/(?<![A-Za-z0-9_*])\*\*(?![\s*])((?:(?!\*\*)[^\n])+?)(?<![\s*])\*\*(?![A-Za-z0-9_*])/).map((part, index) =>
      index % 2 ? <strong key={`bold-${index}`}>{renderCitations(part)}</strong> : <span key={`plain-${index}`}>{renderCitations(part)}</span>);
  }

  function renderCitations(answer: string) {
    // Citation numbers are resolved by the backend-provided `n`, never by array position.
    // With a capturing group, split() puts the bracketed groups at the odd indexes.
    return answer.split(CITATION_GROUP).map((part, index) => {
      const text = <span key={`text-${index}`}>{part}</span>;
      if (index % 2 === 0) return text;
      const numbers = [...new Set(part.slice(1, -1).split(/[,\u060c]/).flatMap(citationNumbers))];
      // A bracket that points to no returned source stays exactly as the model wrote it.
      if (!numbers.some((number) => result?.sources.some((item) => item.n === number))) return text;
      return numbers.flatMap((number, position) => [position ? " " : "", renderCitation(number, `citation-${index}-${number}`)]);
    });
  }

  return { question, setQuestion, result, error, loading, fullSource, setFullSource, sourceLoadingId, sourceError, activeCitation, setActiveCitation, copyFeedback, submit, inspectSource, copyAnswer, renderAnswer, showSaved };
}

export function AskPanel({ ask }: { ask: ReturnType<typeof useAsk> }) {
  const { question, setQuestion, result, error, loading, fullSource, setFullSource, sourceLoadingId, sourceError, activeCitation, setActiveCitation, copyFeedback, submit, inspectSource, copyAnswer, renderAnswer } = ask;
  return (
              <section className={styles.panel} id="ask">
                <div className={styles.panelHeading}><div><p className={styles.eyebrow}>AI ASSISTANT</p><h2>Ask a question</h2><p>Answers are generated using the documents currently indexed in your workspace.</p></div><span className={styles.panelTag}>RAG ENABLED</span></div>
                <form className={styles.questionForm} onSubmit={submit}>
                  <label htmlFor="question">Your question</label>
                  <textarea id="question" className={styles.input} dir="auto" value={question} onChange={(e) => setQuestion(e.target.value)} placeholder="Ask something about your uploaded documents…" maxLength={2000} />
                  <div className={styles.formFooter}><span>Up to 2,000 characters</span><button className={styles.primaryButton} aria-busy={loading} disabled={loading || !question.trim()}>{loading ? "Thinking…" : "Ask AI  →"}</button></div>
                </form>
                {error && <p className={styles.error} role="alert">{error}</p>}
                {loading && <div className={styles.loadingState} role="status"><span className={styles.spinner} /> Searching documents and preparing an answer…</div>}
                {result && <div className={styles.answerBlock}>
                  <div className={styles.answerTitle}>
                    <h3>Answer</h3>
                    <div className={styles.answerTools}>
                      <span className={result.grounded ? styles.grounded : styles.ungrounded}>{result.grounded ? "DOCUMENT-GROUNDED" : "NOT GROUNDED"}</span>
                      <button className={styles.answerAction} type="button" onClick={() => void copyAnswer(false)}>Copy answer</button>
                      <button className={styles.answerAction} type="button" onClick={() => void copyAnswer(true)}>Copy with sources</button>
                    </div>
                  </div>
                  {copyFeedback && <p className={styles.copyFeedback} role="status">{copyFeedback}</p>}
                  {result.saved === false && <p className={styles.warning} role="status">This answer could not be saved to query history. Copy it if you need to keep it.</p>}
                  <div className={styles.answer} dir="auto">{renderAnswer(result.answer)}</div>
                  {result.grounded && result.citations_ok === false && <p className={styles.warning}>Some citations do not match the returned sources. Review them before relying on this answer.</p>}
                  {result.sources.length > 0 && <><h3 className={styles.sourcesHeading}>{result.grounded ? "Retrieved sources" : "Passages searched (none used)"}</h3><ul className={styles.sources}>{result.sources.map((source) => <li key={source.n} className={`${styles.source} ${source.cited ? styles.cited : ""} ${activeCitation === source.n ? styles.activeSource : ""}`}><strong>[{source.n}] {source.title}{source.page !== null && ` · page ${source.page}`}</strong><span className={styles.sourceMeta}>{source.cited ? "CITED" : "RETRIEVED"}{source.kind === "web" ? " · WEB" : " · DOCUMENT"}</span><p>{source.snippet}</p>{source.kind === "document" && source.chunk_id !== null && <button className={styles.inspectButton} type="button" onClick={() => void inspectSource(source)} disabled={sourceLoadingId !== null}>{sourceLoadingId === source.chunk_id ? "Loading passage…" : "Inspect full passage →"}</button>}</li>)}</ul>
                  {sourceError && <p className={styles.error} role="alert">{sourceError}</p>}
                  {fullSource && <section className={styles.sourceDetail} aria-live="polite" aria-label="Full source passage">
                    <div className={styles.sourceDetailHeader}><div><p className={styles.eyebrow}>SOURCE INSPECTION</p><h4>{fullSource.filename}</h4><p>Document #{fullSource.document_id} · Chunk {fullSource.chunk_index}{fullSource.page !== null ? ` · Page ${fullSource.page}` : " · Page not available"}</p></div><button className={styles.closeSourceButton} type="button" onClick={() => { setFullSource(null); setActiveCitation(null); }} aria-label="Close source passage">×</button></div>
                    <pre className={styles.fullPassage} dir="auto">{fullSource.content}</pre>
                  </section>}
                  </>}
                </div>}
              </section>
  );
}

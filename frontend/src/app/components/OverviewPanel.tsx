import { useMemo } from "react";
import styles from "../page.module.css";
import { formatDate, type UploadedDocument } from "../lib";

type Props = { documents: UploadedDocument[]; documentsLoading: boolean; documentsError: string | null };

export function OverviewPanel({ documents, documentsLoading, documentsError }: Props) {
  const overview = useMemo(() => {
    const formats = documents.reduce((counts, document) => {
      const extension = document.filename.toLowerCase().split(".").pop();
      if (extension === "pdf") counts.pdf += 1;
      else if (extension === "txt") counts.txt += 1;
      else if (extension === "md") counts.md += 1;
      return counts;
    }, { pdf: 0, txt: 0, md: 0 });

    const recent = [...documents].sort((a, b) => {
      const aTime = new Date(a.created_at).getTime();
      const bTime = new Date(b.created_at).getTime();
      return (Number.isNaN(bTime) ? 0 : bTime) - (Number.isNaN(aTime) ? 0 : aTime);
    }).slice(0, 4);

    return {
      totalDocuments: documents.length,
      totalPassages: documents.reduce((sum, document) => sum + document.n_chunks, 0),
      formats,
      recent,
    };
  }, [documents]);

  return (
          <section className={styles.panel} id="overview" aria-labelledby="overview-title">
            <div className={styles.panelHeading}>
              <div><p className={styles.eyebrow}>WORKSPACE SNAPSHOT</p><h2 id="overview-title">Your library at a glance</h2><p>These figures come directly from the document library endpoint.</p></div>
              <span className={styles.panelTag}>LIVE LIBRARY DATA</span>
            </div>
            {documentsError ? <p className={styles.overviewNotice} role="status">Library details are unavailable until the document service responds. Use Refresh data to try again.</p> : documentsLoading ? <p className={styles.overviewNotice} role="status">Loading library summary…</p> : <div className={styles.overviewGrid}>
              <div className={styles.overviewFormats}>
                <div className={styles.overviewSubheading}><strong>File formats</strong><span>{overview.totalDocuments} documents · {overview.totalPassages} passages</span></div>
                {([['PDF', overview.formats.pdf], ['TXT', overview.formats.txt], ['Markdown', overview.formats.md]] as const).map(([label, count]) => {
                  const share = overview.totalDocuments ? (count / overview.totalDocuments) * 100 : 0;
                  return <div className={styles.formatRow} key={label}><div><span>{label}</span><strong>{count}</strong></div><div className={styles.formatTrack} aria-label={`${label}: ${count} documents`}><span style={{ width: `${share}%` }} /></div></div>;
                })}
                <p className={styles.overviewFootnote}>Counts reflect file extensions in the indexed document list.</p>
              </div>
              <div className={styles.recentDocuments}>
                <div className={styles.overviewSubheading}><strong>Recently added</strong><a href="#documents">View library →</a></div>
                {overview.recent.length ? <ul className={styles.recentList}>{overview.recent.map((document) => <li key={document.id}><span className={styles.recentFileIcon}>{document.filename.toLowerCase().endsWith('.pdf') ? 'PDF' : document.filename.toLowerCase().endsWith('.md') ? 'MD' : 'TXT'}</span><div><strong title={document.filename}>{document.filename}</strong><span>{document.n_chunks} passages · {formatDate(document.created_at)}</span></div></li>)}</ul> : <div className={styles.overviewEmpty}><strong>Your library is ready for its first document.</strong><span>Upload a PDF, TXT or Markdown file to begin.</span></div>}
              </div>
            </div>}
            <div className={styles.overviewActions}><a href="#documents" className={styles.overviewSecondaryLink}>Manage documents</a></div>
          </section>
  );
}

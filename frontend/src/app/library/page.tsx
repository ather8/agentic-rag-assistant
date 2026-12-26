"use client";

import styles from "../page.module.css";
import { LibraryPanel } from "../components/LibraryPanel";
import { OverviewPanel } from "../components/OverviewPanel";
import { PageHeading } from "../components/PageHeading";
import { UploadPanel } from "../components/UploadPanel";
import { useWorkspace } from "../components/Workspace";

export default function LibraryPage() {
  const { documents, documentsLoading, documentsError, deleteError, deletingId, refreshDocuments, removeDocument, upload } = useWorkspace();
  return (
    <>
      <PageHeading eyebrow="KNOWLEDGE BASE" title="Your library" subtitle="Add, find and remove the documents available to the assistant.">
        <button className={styles.secondaryButton} onClick={() => void refreshDocuments()} disabled={documentsLoading}>↻ <span>{documentsLoading ? "Refreshing…" : "Refresh data"}</span></button>
      </PageHeading>
      <div className={styles.workspaceGrid}>
        <div className={styles.primaryColumn}>
          <OverviewPanel documents={documents} documentsLoading={documentsLoading} documentsError={documentsError} />
          <LibraryPanel documents={documents} documentsLoading={documentsLoading} documentsError={documentsError} deleteError={deleteError} deletingId={deletingId} removeDocument={removeDocument} />
        </div>
        <aside className={styles.sideColumn}><UploadPanel upload={upload} /></aside>
      </div>
    </>
  );
}

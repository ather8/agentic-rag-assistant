"use client";

import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { usePathname } from "next/navigation";
import styles from "../page.module.css";
import { listDocuments, deleteDocument, type UploadedDocument } from "../lib";
import { useAsk } from "./AskPanel";
import { useQueryHistory } from "./HistoryPanel";
import { ReadOnlyContext, useRole } from "./role";
import { Navigation, PAGES } from "./Navigation";
import { useUpload } from "./UploadPanel";

// This state lives above the pages, so switching page keeps the answer, filters on history
// and any request still in progress.
function useWorkspaceState() {
  const [documents, setDocuments] = useState<UploadedDocument[]>([]);
  const [documentsLoading, setDocumentsLoading] = useState(true);
  const [documentsError, setDocumentsError] = useState<string | null>(null);
  const [deleteError, setDeleteError] = useState<string | null>(null);
  const [deletingId, setDeletingId] = useState<number | null>(null);
  // A new answer reloads the history
  const saved = useQueryHistory();
  const ask = useAsk(() => saved.loadHistory({ offset: 0 }));

  const refreshDocuments = useCallback(async () => {
    setDocumentsLoading(true);
    setDocumentsError(null);
    setDeleteError(null);
    try {
      setDocuments(await listDocuments());
    } catch (e) {
      setDocumentsError(e instanceof Error ? e.message : "Could not load documents.");
    } finally {
      setDocumentsLoading(false);
    }
  }, []);

  useEffect(() => {
    let isActive = true;

    async function loadInitialDocuments() {
      try {
        const loadedDocuments = await listDocuments();
        if (isActive) setDocuments(loadedDocuments);
      } catch (e) {
        if (isActive) {
          setDocumentsError(e instanceof Error ? e.message : "Could not load documents.");
        }
      } finally {
        if (isActive) setDocumentsLoading(false);
      }
    }

    void loadInitialDocuments();
    return () => {
      isActive = false;
    };
  }, []);

  async function removeDocument(document: UploadedDocument) {
    const confirmed = window.confirm(`Delete “${document.filename}”? Its indexed passages will also be removed.`);
    if (!confirmed || deletingId !== null) return;
    setDeletingId(document.id);
    setDeleteError(null);
    try {
      await deleteDocument(document.id);
      setDocuments((current) => current.filter((item) => item.id !== document.id));
    } catch (e) {
      const reason = e instanceof Error ? e.message : "Please try again.";
      setDeleteError(`Could not delete “${document.filename}”. ${reason}`);
    } finally {
      setDeletingId(null);
    }
  }

  const upload = useUpload(refreshDocuments);

  return { documents, documentsLoading, documentsError, deleteError, deletingId, refreshDocuments, removeDocument, ask, saved, upload };
}

const WorkspaceContext = createContext<ReturnType<typeof useWorkspaceState> | null>(null);

export function useWorkspace() {
  const value = useContext(WorkspaceContext);
  if (!value) throw new Error("useWorkspace must be used inside Workspace");
  return value;
}

export function Workspace({ children }: { children: React.ReactNode }) {
  // The login page stands alone and must not load anything private
  return usePathname() === "/login" ? children : <Shell>{children}</Shell>;
}

async function signOut() {
  const response = await fetch("/api/logout", { method: "POST" }).catch(() => null);
  if (response?.ok) window.location.assign("/login");
}

function Shell({ children }: { children: React.ReactNode }) {
  const state = useWorkspaceState();
  const readOnly = useRole();
  const pathname = usePathname();
  return (
    <WorkspaceContext.Provider value={state}>
    <ReadOnlyContext.Provider value={readOnly}>
    <div className={styles.appShell}>
      <aside className={styles.sidebar}>
        <div className={styles.brand}>
          <div className={styles.brandMark}>✳</div>
          <div><strong>KNOWLEDGE STUDIO</strong><span>YOUR PRIVATE LIBRARY</span></div>
        </div>
        <div className={styles.workspaceBadge}><span className={styles.avatar}>AI</span><div><strong>Research workspace</strong><span>Private knowledge base</span></div></div>
        <p className={styles.navLabel}>WORKSPACE</p>
        <Navigation pathname={pathname} />
        <p className={styles.navLabel}>SYSTEM</p>
        <div className={styles.systemStatus}><span className={styles.statusDot} /><div><strong>Workspace secured</strong><span>Authenticated session</span></div></div>
        <div className={styles.sidebarFooter}><span className={styles.avatar}>U</span><div><strong>Workspace user</strong><span>Private access</span></div></div>
      </aside>

      <main className={styles.main}>
        <header className={styles.topbar}><div className={styles.breadcrumb}>WORKSPACE <span>›</span> <strong>{PAGES.find(({ href }) => href === pathname)?.label}</strong></div><div className={styles.topStatus}><span className={styles.statusDot} /> {readOnly ? "AUTHENTICATED" : "ADMIN"}<button type="button" className={styles.secondaryButton} onClick={() => void signOut()}>Sign out</button></div></header>
        <div className={styles.content}>
          {children}
          <footer className={styles.footer}>KNOWLEDGE STUDIO <span>·</span> Answers should always be checked against their cited sources.</footer>
        </div>
      </main>
    </div>
    </ReadOnlyContext.Provider>
    </WorkspaceContext.Provider>
  );
}

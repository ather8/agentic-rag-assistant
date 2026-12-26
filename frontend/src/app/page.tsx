"use client";

import styles from "./page.module.css";
import { AskPanel } from "./components/AskPanel";
import { PageHeading } from "./components/PageHeading";
import { useWorkspace } from "./components/Workspace";

export default function AskPage() {
  const { ask } = useWorkspace();
  return (
    <>
      <PageHeading eyebrow="DOCUMENT INTELLIGENCE" title="Your knowledge workspace" subtitle="Ask about your indexed documents and inspect the sources behind each answer." />
      <div className={styles.workspaceGrid}>
        <div className={styles.primaryColumn}><AskPanel ask={ask} /></div>
        <aside className={styles.sideColumn}>
              <section className={styles.panel}><div className={styles.panelHeading}><div><p className={styles.eyebrow}>HOW IT WORKS</p><h2>Transparent retrieval</h2></div></div><ol className={styles.steps}><li><span>01</span><div><strong>Upload</strong><p>Your document is parsed and divided into passages.</p></div></li><li><span>02</span><div><strong>Retrieve</strong><p>Relevant passages are found for each question.</p></div></li><li><span>03</span><div><strong>Inspect</strong><p>Review the cited sources behind the answer.</p></div></li></ol></section>
        </aside>
      </div>
    </>
  );
}

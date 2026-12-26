"use client";

import { useRouter } from "next/navigation";
import styles from "../page.module.css";
import { HistoryPanel } from "../components/HistoryPanel";
import { PageHeading } from "../components/PageHeading";
import { useWorkspace } from "../components/Workspace";
import type { HistoryDetail } from "../lib";

export default function HistoryPage() {
  const { ask, saved } = useWorkspace();
  const router = useRouter();

  function open(item: HistoryDetail) {
    ask.showSaved(item);
    router.push("/");
  }

  return (
    <>
      <PageHeading eyebrow="SAVED RESEARCH" title="Your history" subtitle="Search, export and reopen earlier questions and answers." />
      <div className={styles.primaryColumn}><HistoryPanel saved={saved} onOpen={open} /></div>
    </>
  );
}

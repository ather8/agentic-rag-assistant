import { useRef, useState } from "react";
import styles from "../page.module.css";
import { useReadOnly } from "./role";
import { uploadDocument, checkFile, ACCEPTED_EXTENSIONS, type UploadedDocument } from "../lib";

export function useUpload(onUploaded: () => Promise<void>) {
  const [file, setFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);
  const [uploaded, setUploaded] = useState<UploadedDocument | null>(null);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const fileInput = useRef<HTMLInputElement>(null);
  const fileProblem = file ? checkFile(file) : null;

  async function upload(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!file || uploading || fileProblem) return;
    setUploading(true);
    setUploadError(null);
    setUploaded(null);
    try {
      const saved = await uploadDocument(file);
      setUploaded(saved);
      setFile(null);
      if (fileInput.current) fileInput.current.value = "";
      await onUploaded();
    } catch (e) {
      setUploadError(e instanceof TypeError ? "Could not reach the server." : e instanceof Error ? e.message : "Upload failed.");
    } finally {
      setUploading(false);
    }
  }

  return { file, setFile, uploading, uploaded, setUploaded, uploadError, setUploadError, fileInput, fileProblem, upload };
}

export function UploadPanel({ upload: state }: { upload: ReturnType<typeof useUpload> }) {
  const { file, setFile, uploading, uploaded, setUploaded, uploadError, setUploadError, fileInput, fileProblem, upload } = state;
  const readOnly = useReadOnly();
  if (readOnly) {
    return (
      <section className={styles.panel}>
        <div className={styles.panelHeading}><div><p className={styles.eyebrow}>INGESTION</p><h2>Add documents</h2></div></div>
        <div className={styles.uploadNote}><span>ⓘ</span><p>Uploading and deleting are turned off in the read-only demo.</p></div>
      </section>
    );
  }
  return (
              <section className={styles.panel}>
                <div className={styles.panelHeading}><div><p className={styles.eyebrow}>INGESTION</p><h2>Add documents</h2></div><span className={styles.uploadIcon}>↑</span></div>
                <form className={styles.uploadForm} onSubmit={upload}>
                  <label className={styles.dropZone} htmlFor="document-file"><span className={styles.uploadGlyph}>↑</span><strong>{file ? file.name : "Choose a document"}</strong><span>Browse files from your device</span><input ref={fileInput} id="document-file" type="file" accept={ACCEPTED_EXTENSIONS.join(",")} disabled={uploading} onChange={(e) => { setFile(e.target.files?.[0] ?? null); setUploaded(null); setUploadError(null); }} /></label>
                  <p className={styles.hint}>PDF, TXT or MD · Maximum file size 4 MB</p>
                  {fileProblem && <p className={styles.error} role="alert">{fileProblem}</p>}
                  {uploadError && <p className={styles.error} role="alert">{uploadError}</p>}
                  {uploaded && <p className={styles.success} role="status">Uploaded {uploaded.filename} · {uploaded.n_chunks} passages indexed.</p>}
                  <button className={styles.primaryButtonFull} aria-busy={uploading} disabled={!file || uploading || fileProblem !== null}>{uploading ? "Uploading and indexing…" : "Upload document"}</button>
                </form>
                <div className={styles.uploadNote}><span>ⓘ</span><p>The first upload may take longer while the embedding model loads. Indexing completes before the document appears in your library.</p></div>
              </section>
  );
}

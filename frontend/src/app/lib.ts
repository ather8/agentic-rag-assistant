export type Source = {
  n: number;
  kind: "document" | "web";
  title: string;
  chunk_id: number | null;
  page: number | null;
  snippet: string;
  cited: boolean;
};

export type AgentAnswer = {
  answer: string;
  grounded: boolean;
  citations_ok: boolean | null;
  sources: Source[];
  saved?: boolean;
};

export type FullSource = {
  chunk_id: number;
  document_id: number;
  filename: string;
  page: number | null;
  chunk_index: number;
  content: string;
};

export type UploadedDocument = {
  id: number;
  filename: string;
  content_type: string | null;
  n_chunks: number;
  created_at: string;
};

export type HistorySummary = {
  id: number;
  question: string;
  grounded: boolean;
  created_at: string;
};

export type HistoryDetail = HistorySummary & {
  answer: string;
  citations_ok: boolean | null;
  sources: Source[];
};

export const ACCEPTED_EXTENSIONS = [".txt", ".md", ".pdf"];
export const MAX_UPLOAD_BYTES = 10 * 1024 * 1024;

export async function errorMessage(response: Response, fallback: string) {
  const body = await response.json().catch(() => null);
  return typeof body?.detail === "string" ? body.detail : fallback;
}

export async function askAgent(question: string): Promise<AgentAnswer> {
  const response = await fetch("/api/agent/ask", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question, top_k: 5 }),
  });
  if (!response.ok) throw new Error(await errorMessage(response, "Request failed."));
  return response.json();
}

export async function listDocuments(): Promise<UploadedDocument[]> {
  const response = await fetch("/api/documents", { cache: "no-store" });
  if (!response.ok) throw new Error(await errorMessage(response, "Could not load documents."));
  return response.json();
}

export async function uploadDocument(file: File): Promise<UploadedDocument> {
  const form = new FormData();
  form.append("file", file);
  const response = await fetch("/api/documents", { method: "POST", body: form });
  if (!response.ok) throw new Error(await errorMessage(response, "Upload failed."));
  return response.json();
}

export async function getFullSource(chunkId: number): Promise<FullSource> {
  const response = await fetch(`/api/sources/${chunkId}`, { cache: "no-store" });
  if (!response.ok) throw new Error(await errorMessage(response, "Could not load the full source passage."));
  return response.json();
}

export async function deleteDocument(id: number): Promise<void> {
  const response = await fetch(`/api/documents/${id}`, { method: "DELETE" });
  if (!response.ok) throw new Error(await errorMessage(response, "Please try again."));
}

export async function listHistory(search: string, offset: number): Promise<HistorySummary[]> {
  const params = new URLSearchParams({ limit: "20", offset: String(offset) });
  if (search.trim()) params.set("q", search.trim());
  const response = await fetch(`/api/history?${params.toString()}`, { cache: "no-store" });
  if (!response.ok) throw new Error(await errorMessage(response, "Could not load query history."));
  return response.json();
}

export async function exportHistory(search: string): Promise<void> {
  const params = new URLSearchParams();
  if (search.trim()) params.set("q", search.trim());
  const response = await fetch(`/api/history/export?${params.toString()}`, { cache: "no-store" });
  if (!response.ok) throw new Error(await errorMessage(response, "Could not export query history."));
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = "agentic-rag-query-history.csv";
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(url);
}

export async function getHistoryItem(id: number): Promise<HistoryDetail> {
  const response = await fetch(`/api/history/${id}`, { cache: "no-store" });
  if (!response.ok) throw new Error(await errorMessage(response, "Could not open this saved answer."));
  return response.json();
}

export async function deleteHistoryItem(id: number): Promise<void> {
  const response = await fetch(`/api/history/${id}`, { method: "DELETE" });
  if (!response.ok) throw new Error(await errorMessage(response, "Could not delete this history item."));
}

export function checkFile(file: File): string | null {
  const name = file.name.toLowerCase();
  if (!ACCEPTED_EXTENSIONS.some((extension) => name.endsWith(extension))) {
    return `Unsupported file type. Use ${ACCEPTED_EXTENSIONS.join(", ")}.`;
  }
  if (file.size === 0) return "The file is empty.";
  if (file.size > MAX_UPLOAD_BYTES) return "The file is larger than 10 MB.";
  return null;
}

export function formatDate(value: string) {
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? "Date unavailable"
    : new Intl.DateTimeFormat(undefined, { dateStyle: "medium" }).format(date);
}

// Keep these rules in step with cited_numbers() in backend/app/generation.py.
export const CITATION_GROUP = /([\[\u3010][\d\u0660-\u0669\u06f0-\u06f9\s,\u060c\-\u2010-\u2015\u2212]+[\]\u3011])/g;
const MAX_RANGE = 20;

// "1-3" -> [1, 2, 3]. Returns [] for anything the backend would not count.
export function citationNumbers(part: string): number[] {
  const bounds = part
    .split(/[\-\u2010-\u2015\u2212]/)
    .map((value) => value.trim())
    .filter((value) => /^[\d\u0660-\u0669\u06f0-\u06f9]+$/.test(value))
    // The low four bits of an Arabic-Indic digit are its value.
    .map((value) => Number(value.replace(/[\u0660-\u0669\u06f0-\u06f9]/g, (digit) => String(digit.charCodeAt(0) & 0xf))));
  if (bounds.length === 1) return bounds;
  if (bounds.length !== 2) return [];
  const [start, end] = bounds;
  if (end < start || end - start >= MAX_RANGE) return [];
  return Array.from({ length: end - start + 1 }, (_, offset) => start + offset);
}

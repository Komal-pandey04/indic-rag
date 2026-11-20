export const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export type Passage = { rank: number; score: number; document: string; page: number; text: string };
export type QueryResponse = {
  language: "en" | "hi" | "hinglish"; answer_language: "en"; answer: string; answerable: boolean; generator: string; llm_error?: string; general_answer?: string; cached?: boolean; normalized?: boolean; query_used?: string; general_error?: string; method: string;
  citations: { label: string; document: string; page: number }[]; unverified_citations: string[];
  evidence_check: { sufficient: boolean; reason: string; term_coverage: number };
  passages: Passage[]; latency_ms: number; speech_text: string;
};

export async function post<T>(path: string, body: unknown): Promise<T> {
  const r = await fetch(`${API}${path}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  if (!r.ok) throw new Error(`${r.status}: ${await r.text()}`);
  return r.json();
}
export async function get<T>(path: string): Promise<T> {
  const r = await fetch(`${API}${path}`, { cache: "no-store" });
  if (!r.ok) throw new Error(`${r.status}`);
  return r.json();
}

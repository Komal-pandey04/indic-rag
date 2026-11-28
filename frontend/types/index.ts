export type Lang = "en" | "hi" | "hinglish";
export type HlColor = "yellow" | "red" | "blue" | "green";
/** Normalized rectangle [x, y, w, h] as fractions of the page width/height. */
export type Rect = [number, number, number, number];

export interface User {
  id: string;
  email: string;
  name: string;
  preferences: { theme?: "light" | "dark" | "system"; language_override?: Lang | ""; voice_lang?: string; tts_enabled?: boolean; tts_rate?: number };
  created_at: string;
}

export interface Doc {
  id: string;
  workspace: string;
  filename: string;
  size_bytes: number;
  page_count: number;
  status: "uploading" | "processing" | "indexed" | "failed";
  progress: number;
  error: string | null;
  warnings: string[];
  doc_metadata: Record<string, unknown>;
  created_at: string;
  last_opened_at: string | null;
}

export interface Citation {
  id: string;
  label: string;
  document_id: string;
  document_name: string;
  chunk_id: string;
  page_number: number;
  passage: string;
  rects: Rect[];
  color: HlColor;
  score: number;
  cited_by_model: boolean;
}

export interface Message {
  id: string;
  role: "user" | "assistant";
  content: string;
  language: Lang | null;
  normalized_query: string | null;
  meta: {
    corrections?: { from: string; to: string; reason: string }[];
    provider?: string;
    grounded?: boolean;
    needs_clarification?: boolean;
    detected_language?: Lang;
    citations_unverified?: boolean;
    source?: string;
  };
  feedback: "up" | "down" | null;
  created_at: string;
  citations: Citation[];
}

export interface Conversation {
  id: string;
  title: string;
  language: Lang | null;
  created_at: string;
  updated_at: string;
  documents: { id: string; filename: string }[];
  messages?: Message[];
}

export interface Insight {
  id: string;
  kind: string;
  label: string;
  normalized: string | null;
  description: string;
  page_number: number;
  source_text: string;
  rects: Rect[];
  color: HlColor;
  extra: Record<string, unknown>;
}

export interface Highlight {
  documentId: string;
  page: number;
  rects: Rect[];
  color: HlColor;
}

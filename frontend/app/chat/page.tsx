"use client";
import { useEffect, useRef, useState } from "react";
import VoiceInput from "@/components/VoiceInput";
import VoicePlayer from "@/components/VoicePlayer";
import { post, QueryResponse } from "@/lib/api";
import { Turn, useChats } from "@/lib/store";

const METHODS = ["hybrid", "dense", "bm25", "charngram", "tfidf"];
const EXAMPLES = [
  "What is the minimum attendance required?",
  "hostel fee refund kitne percent milta hai?",
  "छात्रवृत्ति के लिए क्या पात्रता है?",
  "What happens in case of plagiarism?",
];

function Answer({ t }: { t: Turn }) {
  const r = t.r!;
  return (
    <div className="space-y-3 rounded-2xl border border-line bg-surface p-4 shadow-card">
      {r.answerable
        ? <p className="whitespace-pre-wrap leading-relaxed">{r.answer}</p>
        : <p className="rounded-lg bg-warn-soft px-3 py-2 text-sm text-warn"><b>Not found in the policy documents.</b> {r.answer}</p>}
      {!r.answerable && r.general_answer && (
        <div className="space-y-1 rounded-xl border border-warn/40 bg-warn-soft/50 p-3">
          <p className="text-xs text-warn"><b>Not from the Bennett documents.</b> General AI answer (Gemini): no citations, may be wrong. Verify important facts.</p>
          <p className="whitespace-pre-wrap leading-relaxed">{r.general_answer}</p>
        </div>
      )}
      {r.llm_error && <p role="status" className="text-xs text-warn">The AI writer was unavailable ({r.llm_error}). Showing the matching policy text instead.</p>}
      {r.citations.length > 0 && (
        <div className="flex flex-wrap gap-2">
          {r.citations.map(c => <span key={c.label} className="rounded-full bg-brand-soft px-3 py-1 text-xs font-medium text-brand">📄 {c.document}, p.{c.page}</span>)}
        </div>
      )}
      <VoicePlayer speechText={r.speech_text} lang={r.answer_language} />
      <p className="text-xs text-muted">
        {r.method} · {r.language} · {r.generator}{r.cached ? " · cached" : ""} · {r.latency_ms.toFixed(1)} ms
        {r.normalized && <> · searched as “{r.query_used}”</>}
        {r.unverified_citations.length > 0 && <span className="text-warn"> · unverified citations: {r.unverified_citations.join(", ")}</span>}
      </p>
      <details>
        <summary className="cursor-pointer text-sm font-medium text-brand">Evidence ({r.passages.length} passages)</summary>
        <p className="my-2 text-xs text-muted">Scores are ranking values, not probabilities. Check: {r.evidence_check.reason}.</p>
        {r.passages.map(p => (
          <blockquote key={p.rank} className="my-2 border-l-2 border-brand pl-3 text-sm">
            <b>#{p.rank} {p.document}, p.{p.page}</b> <span className="text-muted">(score {p.score.toFixed(3)})</span><br />{p.text}
          </blockquote>
        ))}
      </details>
    </div>
  );
}

export default function Chat() {
  const { ready, active, addTurn, patchTurn } = useChats();
  const [text, setText] = useState("");
  const [method, setMethod] = useState("hybrid");
  const [busy, setBusy] = useState(false);
  const end = useRef<HTMLDivElement>(null);
  const turns = active?.turns ?? [];

  useEffect(() => { end.current?.scrollIntoView({ behavior: "smooth", block: "end" }); }, [turns.length, busy, active?.id]);

  async function send(q0?: string) {
    const q = (q0 ?? text).trim();
    if (!q || busy) return;
    setBusy(true); setText("");
    const { chatId, turnId } = addTurn(q);
    try {
      const r = await post<QueryResponse>("/query", { question: q, method, top_k: 5 });
      patchTurn(chatId, turnId, { r });
    } catch (e: any) {
      patchTurn(chatId, turnId, { err: e.message });
    } finally { setBusy(false); }
  }

  return (
    <div className="flex h-full flex-col">
      <div className="mx-auto w-full max-w-3xl flex-1 space-y-6 px-4 py-6">
        {ready && turns.length === 0 && (
          <div className="pt-10 text-center">
            <h1 className="text-3xl font-bold">Ask about Bennett University policies</h1>
            <p className="mt-2 text-muted">Type in English, हिंदी or Hinglish. Answers are in English, with page citations.</p>
            <div className="mx-auto mt-8 grid max-w-2xl gap-3 sm:grid-cols-2">
              {EXAMPLES.map(e => (
                <button key={e} onClick={() => send(e)} className="rounded-xl border border-line bg-surface p-4 text-left text-sm shadow-card hover:border-brand">{e}</button>
              ))}
            </div>
          </div>
        )}
        {turns.map(t => (
          <div key={t.id} className="space-y-3">
            <div className="flex justify-end"><p className="max-w-[85%] whitespace-pre-wrap rounded-2xl rounded-br-md bg-brand px-4 py-2.5 text-brand-ink">{t.q}</p></div>
            {t.err && <p role="alert" className="rounded-lg bg-warn-soft px-3 py-2 text-sm text-warn">Could not reach the service ({t.err}). Check that the backend is running on port 8000.</p>}
            {t.r && <Answer t={t} />}
            {!t.r && !t.err && <p className="animate-pulse text-sm text-muted">Searching the documents…</p>}
          </div>
        ))}
        <div ref={end} />
      </div>

      <div className="sticky bottom-0 border-t border-line bg-bg/95 backdrop-blur">
        <div className="mx-auto flex max-w-3xl items-end gap-2 px-4 py-3">
          <select value={method} onChange={e => setMethod(e.target.value)} aria-label="Retrieval method"
            className="hidden h-11 rounded-xl border border-line bg-surface px-2 text-sm sm:block">
            {METHODS.map(m => <option key={m} value={m}>{m}</option>)}
          </select>
          <textarea value={text} rows={1} onChange={e => setText(e.target.value)} aria-label="Your question"
            onKeyDown={e => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(); } }}
            placeholder="Ask in English, हिंदी, or Hinglish…"
            className="max-h-32 min-h-11 min-w-0 flex-1 resize-none rounded-xl border border-line bg-surface px-3 py-2.5 outline-none focus:border-brand" />
          <VoiceInput lang="en" onTranscript={setText} />
          <button onClick={() => send()} disabled={busy || !text.trim()}
            className="h-11 rounded-xl bg-brand px-5 font-semibold text-brand-ink disabled:opacity-40">{busy ? "…" : "Send"}</button>
        </div>
        <p className="pb-2 text-center text-xs text-muted">Chats are saved only on this device. AI answers can be wrong: check the cited pages.</p>
      </div>
    </div>
  );
}

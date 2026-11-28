"use client";
import dynamic from "next/dynamic";
import { useSearchParams } from "next/navigation";
import { useQueryClient } from "@tanstack/react-query";
import { FileText, MessageSquare } from "lucide-react";
import { Suspense, useCallback, useEffect, useRef, useState } from "react";
import ChatPanel from "@/components/ChatPanel";
import UploadZone from "@/components/UploadZone";
import { Button, Spinner } from "@/components/ui";
import { useDocuments } from "@/hooks/useDocuments";
import { api } from "@/lib/api";
import { cn } from "@/lib/utils";
import type { Citation, Conversation, Highlight, Message } from "@/types";

const PdfViewer = dynamic(() => import("@/components/PdfViewer"), { ssr: false, loading: () => <div className="flex h-full items-center justify-center"><Spinner /></div> });

function Workspace() {
  const sp = useSearchParams();
  const cParam = sp.get("c");
  const dParam = sp.get("d");
  const qc = useQueryClient();
  const { data: docs } = useDocuments();

  const [convId, setConvId] = useState<string | null>(null);
  const [selected, setSelected] = useState<string[]>([]);
  const [activeDoc, setActiveDoc] = useState<string | null>(null);
  const [page, setPage] = useState(1);
  const [highlights, setHighlights] = useState<Highlight[]>([]);
  const [messages, setMessages] = useState<Message[]>([]);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  const [tab, setTab] = useState<"doc" | "chat">("chat");
  const [split, setSplit] = useState(52);
  const convRef = useRef<string | null>(null);
  const container = useRef<HTMLDivElement>(null);
  convRef.current = convId;

  // (re)initialise when the URL points somewhere new, but not when we just wrote ?c= ourselves
  useEffect(() => {
    if (cParam && cParam === convRef.current) return;
    if (!cParam && !dParam && !convRef.current) return;
    setError(""); setHighlights([]); setPage(1);
    if (cParam) {
      api<Conversation>(`/api/conversations/${cParam}`).then((c) => {
        setConvId(c.id); setMessages(c.messages || []);
        const ids = c.documents.map((d) => d.id);
        setSelected(ids); setActiveDoc(ids[0] || null);
      }).catch((e: Error) => setError(e.message));
    } else {
      setConvId(null); setMessages([]);
      const ids = dParam ? dParam.split(",").filter(Boolean) : [];
      setSelected(ids); setActiveDoc(ids[0] || null);
    }
  }, [cParam, dParam]);

  // highlight handed over from the Insights page
  useEffect(() => {
    try {
      const raw = sessionStorage.getItem("indigrag_pending_hl");
      if (!raw) return;
      sessionStorage.removeItem("indigrag_pending_hl");
      const h = JSON.parse(raw) as Highlight;
      setActiveDoc(h.documentId); setPage(h.page); setHighlights([h]); setTab("doc");
      setSelected((s) => (s.includes(h.documentId) ? s : [...s, h.documentId]));
    } catch { /* ignore malformed handoff */ }
  }, []);

  const indexed = (docs || []).filter((d) => d.status === "indexed");
  const chosen = indexed.filter((d) => selected.includes(d.id));
  const toggleDoc = (id: string) => {
    setSelected((s) => (s.includes(id) ? s.filter((x) => x !== id) : [...s, id]));
    setActiveDoc((a) => a || id);
  };

  const cite = useCallback((c: Citation, m: Message) => {
    setActiveDoc(c.document_id); setPage(c.page_number); setTab("doc");
    const mine = m.citations.map((x): Highlight => ({ documentId: x.document_id, page: x.page_number, rects: x.rects, color: x.color }));
    setHighlights(mine);
  }, []);

  async function send(text: string, source: "text" | "voice") {
    setError(""); setPending(true);
    const temp: Message = { id: `tmp-${Date.now()}`, role: "user", content: text, language: null, normalized_query: null, meta: { source }, feedback: null, created_at: new Date().toISOString(), citations: [] };
    setMessages((m) => [...m, temp]);
    try {
      const r = await api<{ conversation: Conversation; user_message: Message; assistant_message: Message }>("/api/chat", {
        json: { message: text, conversation_id: convId, document_ids: selected, source },
      });
      setMessages((m) => [...m.filter((x) => x.id !== temp.id), r.user_message, r.assistant_message]);
      if (!convId) {
        setConvId(r.conversation.id);
        convRef.current = r.conversation.id;
        window.history.replaceState(null, "", `/chat?c=${r.conversation.id}`);
      }
      qc.invalidateQueries({ queryKey: ["conversations"] });
      qc.invalidateQueries({ queryKey: ["dashboard"] });
      const first = r.assistant_message.citations[0];
      if (first) cite(first, r.assistant_message);
    } catch (e) {
      setMessages((m) => m.filter((x) => x.id !== temp.id));
      setError((e as Error).message);
    } finally {
      setPending(false);
    }
  }

  async function regenerate(id: string) {
    setError(""); setPending(true);
    try {
      const r = await api<{ assistant_message: Message }>("/api/chat/regenerate", { json: { message_id: id } });
      setMessages((m) => m.map((x) => (x.id === id ? r.assistant_message : x)));
    } catch (e) { setError((e as Error).message); } finally { setPending(false); }
  }

  async function feedback(id: string, v: "up" | "down" | null) {
    setMessages((m) => m.map((x) => (x.id === id ? { ...x, feedback: v } : x)));
    try { await api(`/api/messages/${id}/feedback`, { method: "PATCH", json: { value: v } }); } catch (e) { setError((e as Error).message); }
  }

  function startDrag(e: React.PointerEvent) {
    e.preventDefault();
    const box = container.current!.getBoundingClientRect();
    const move = (ev: PointerEvent) => setSplit(Math.min(75, Math.max(25, ((ev.clientX - box.left) / box.width) * 100)));
    const up = () => { window.removeEventListener("pointermove", move); window.removeEventListener("pointerup", up); };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
  }

  const hasDocs = chosen.length > 0;
  const docPane = (
    <div className="flex h-full flex-col">
      {chosen.length > 1 && (
        <div className="flex gap-1 overflow-x-auto border-b border-line p-1.5">
          {chosen.map((d) => <button key={d.id} onClick={() => { setActiveDoc(d.id); setPage(1); }} className={cn("shrink-0 rounded-lg px-2.5 py-1 text-xs", activeDoc === d.id ? "bg-brand text-white" : "bg-surface2 hover:bg-line")}>{d.filename}</button>)}
        </div>
      )}
      <div className="min-h-0 flex-1">
        {activeDoc && chosen.some((d) => d.id === activeDoc) ? (
          <PdfViewer documentId={activeDoc} page={page} onPageChange={setPage} highlights={highlights} onClearHighlights={() => setHighlights([])} />
        ) : (
          <div className="flex h-full flex-col items-center justify-center gap-3 p-6 text-center text-sm text-muted"><FileText className="h-8 w-8" />Select a document to preview it here.</div>
        )}
      </div>
    </div>
  );

  return (
    <div className="flex h-full flex-col pt-12 md:pt-0">
      <div className="flex flex-wrap items-center gap-2 border-b border-line bg-surface px-3 py-2">
        <span className="text-xs font-medium text-muted">Chatting with:</span>
        {indexed.length ? indexed.map((d) => (
          <label key={d.id} className={cn("flex cursor-pointer items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs", selected.includes(d.id) ? "border-brand bg-brand/10 text-brand" : "border-line hover:bg-surface2")}>
            <input type="checkbox" className="hidden" checked={selected.includes(d.id)} onChange={() => toggleDoc(d.id)} />
            {d.filename}
          </label>
        )) : <span className="text-xs text-muted">no indexed documents yet</span>}
        {docs?.some((d) => d.status === "processing") && <span className="flex items-center gap-1 text-xs text-muted"><Spinner className="h-3 w-3" />processing…</span>}
        <div className="ml-auto flex gap-1 md:hidden">
          <Button size="sm" variant={tab === "doc" ? "primary" : "secondary"} onClick={() => setTab("doc")}><FileText className="h-3.5 w-3.5" />PDF</Button>
          <Button size="sm" variant={tab === "chat" ? "primary" : "secondary"} onClick={() => setTab("chat")}><MessageSquare className="h-3.5 w-3.5" />Chat</Button>
        </div>
      </div>

      {!indexed.length && docs && !docs.some((d) => d.status === "processing") ? (
        <div className="mx-auto mt-10 w-full max-w-lg p-4"><p className="mb-3 text-center text-sm text-muted">Upload a PDF to begin.</p><UploadZone /></div>
      ) : (
        <div ref={container} className="flex min-h-0 flex-1">
          <section className={cn("min-w-0 border-r border-line md:block md:w-auto md:shrink-0 md:grow-0 md:basis-[var(--split)]", tab === "doc" ? "block w-full" : "hidden")} style={{ "--split": `${split}%` } as React.CSSProperties}>{docPane}</section>
          <div onPointerDown={startDrag} role="separator" aria-orientation="vertical" className="hidden w-1 shrink-0 cursor-col-resize bg-line transition-colors hover:bg-brand md:block" />
          <section className={cn("min-w-0 flex-1", tab === "chat" ? "block w-full" : "hidden", "md:block")}>
            <ChatPanel messages={messages} pending={pending} error={error} disabled={!hasDocs}
              disabledReason={!hasDocs ? "Select at least one indexed document above to start chatting." : undefined}
              onSend={send} onCite={cite} onRegenerate={regenerate} onFeedback={feedback} />
          </section>
        </div>
      )}
    </div>
  );
}

export default function ChatPage() {
  return <Suspense fallback={<div className="flex h-full items-center justify-center"><Spinner /></div>}><Workspace /></Suspense>;
}

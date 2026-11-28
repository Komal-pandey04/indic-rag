"use client";
import { Check, Copy, RefreshCw, ThumbsDown, ThumbsUp, Volume2, VolumeX, Wand2, AlertCircle } from "lucide-react";
import ReactMarkdown from "react-markdown";
import rehypeKatex from "rehype-katex";
import remarkGfm from "remark-gfm";
import remarkMath from "remark-math";
import { useState } from "react";
import { Badge } from "@/components/ui";
import { cn, HL_BG, LANG_LABEL } from "@/lib/utils";
import type { Citation, Message } from "@/types";

interface Props {
  m: Message;
  onCite: (c: Citation, m: Message) => void;
  onRegenerate?: (id: string) => void;
  onFeedback?: (id: string, v: "up" | "down" | null) => void;
  onSpeak?: (m: Message) => void;
  speaking?: boolean;
  canSpeak?: boolean;
}

export default function MessageView({ m, onCite, onRegenerate, onFeedback, onSpeak, speaking, canSpeak }: Props) {
  const [copied, setCopied] = useState(false);
  const isUser = m.role === "user";
  const byLabel = new Map(m.citations.map((c) => [c.label, c]));
  // turn [S1] markers into links we can intercept; unknown labels stay plain text
  const md = m.content.replace(/\[(S\d+)\]/g, (all, l) => (byLabel.has(l) ? `[${l}](cite:${l})` : ""));
  const corrections = m.meta?.corrections || [];

  return (
    <div className={cn("flex", isUser ? "justify-end" : "justify-start")}>
      <div className={cn("max-w-[92%] rounded-2xl px-4 py-2.5", isUser ? "bg-brand text-white" : "border border-line bg-surface shadow-card")}>
        {isUser ? (
          <p className="whitespace-pre-wrap text-sm">{m.content}</p>
        ) : (
          <div className="prose-chat">
            <ReactMarkdown
              remarkPlugins={[remarkGfm, remarkMath]}
              rehypePlugins={[rehypeKatex]}
              urlTransform={(u) => u}
              components={{
                a: ({ href, children }) => {
                  if (href?.startsWith("cite:")) {
                    const c = byLabel.get(href.slice(5));
                    return c ? <button type="button" className="cite-chip" onClick={() => onCite(c, m)} title={`${c.document_name}, page ${c.page_number}`}>{children}</button> : <>{children}</>;
                  }
                  return <a href={href} target="_blank" rel="noreferrer">{children}</a>;
                },
              }}
            >
              {md}
            </ReactMarkdown>
          </div>
        )}

        {isUser && corrections.length > 0 && (
          <p className="mt-1 flex flex-wrap items-center gap-1 text-[11px] text-white/80"><Wand2 className="h-3 w-3" />Understood as: {m.normalized_query}</p>
        )}

        <div className={cn("mt-1 flex flex-wrap items-center gap-1.5", isUser && "justify-end")}>
          {m.language && <Badge className={isUser ? "bg-white/20 text-white" : ""} tone="blue">{LANG_LABEL[m.language]}</Badge>}
          {isUser && m.meta?.source === "voice" && <Badge className="bg-white/20 text-white">voice</Badge>}
          {!isUser && m.meta?.grounded === false && !m.meta?.needs_clarification && <Badge tone="amber"><AlertCircle className="h-3 w-3" />Not in document</Badge>}
          {!isUser && m.meta?.provider === "extractive" && <Badge tone="gray" title="No LLM key configured: showing quoted passages">offline mode</Badge>}
        </div>

        {!isUser && m.citations.length > 0 && (
          <div className="mt-2 space-y-1.5 border-t border-line pt-2">
            <p className="text-[11px] font-semibold uppercase tracking-wide text-muted">Sources</p>
            {m.citations.map((c) => (
              <button key={c.id} type="button" onClick={() => onCite(c, m)} className="block w-full rounded-lg border border-line p-2 text-left text-xs hover:bg-surface2">
                <span className="flex items-center gap-2">
                  <i className="inline-block h-2.5 w-2.5 shrink-0 rounded-sm" style={{ background: HL_BG[c.color] }} />
                  <span className="font-semibold text-brand">{c.label}</span>
                  <span className="truncate text-muted">{c.document_name} · page {c.page_number}</span>
                </span>
                <span className="mt-1 line-clamp-2 text-muted">{c.passage}</span>
              </button>
            ))}
            {m.meta?.citations_unverified && <p className="text-[11px] text-amber-600 dark:text-amber-400">The model did not mark which passages it used; these are the best-matching passages.</p>}
          </div>
        )}

        {!isUser && (
          <div className="mt-2 flex items-center gap-0.5 text-muted">
            <IconBtn label={copied ? "Copied" : "Copy answer"} onClick={() => { navigator.clipboard.writeText(m.content.replace(/\[S\d+\]/g, "")); setCopied(true); setTimeout(() => setCopied(false), 1500); }}>{copied ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}</IconBtn>
            {onRegenerate && <IconBtn label="Regenerate answer" onClick={() => onRegenerate(m.id)}><RefreshCw className="h-3.5 w-3.5" /></IconBtn>}
            {onFeedback && <>
              <IconBtn label="Helpful" active={m.feedback === "up"} onClick={() => onFeedback(m.id, m.feedback === "up" ? null : "up")}><ThumbsUp className="h-3.5 w-3.5" /></IconBtn>
              <IconBtn label="Not helpful" active={m.feedback === "down"} onClick={() => onFeedback(m.id, m.feedback === "down" ? null : "down")}><ThumbsDown className="h-3.5 w-3.5" /></IconBtn>
            </>}
            {canSpeak && onSpeak && <IconBtn label={speaking ? "Stop playback" : "Listen"} onClick={() => onSpeak(m)}>{speaking ? <VolumeX className="h-3.5 w-3.5" /> : <Volume2 className="h-3.5 w-3.5" />}</IconBtn>}
          </div>
        )}
      </div>
    </div>
  );
}

function IconBtn({ label, active, ...p }: { label: string; active?: boolean } & React.ButtonHTMLAttributes<HTMLButtonElement>) {
  return <button type="button" aria-label={label} title={label} className={cn("rounded p-1.5 hover:bg-surface2 hover:text-ink", active && "text-brand")} {...p} />;
}

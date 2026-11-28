"use client";
import { Send } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import MessageView from "@/components/MessageView";
import VoiceButton from "@/components/VoiceButton";
import { Badge, ErrorText, Textarea } from "@/components/ui";
import { useSpeak } from "@/hooks/useSpeak";
import { useAuth } from "@/lib/auth";
import { LANG_LABEL } from "@/lib/utils";
import type { Citation, Lang, Message } from "@/types";

// Example prompts, one per supported language, shown until the first message.
const SUGGESTIONS = [
  "What is the main objective of this document?",
  "इस दस्तावेज़ की मुख्य तारीखें क्या हैं?",
  "Is document ka conclusion kya hai?",
];

interface Props {
  messages: Message[];
  pending: boolean;
  disabled: boolean;
  disabledReason?: string;
  error: string;
  onSend: (text: string, source: "text" | "voice") => void;
  onCite: (c: Citation, m: Message) => void;
  onRegenerate: (id: string) => void;
  onFeedback: (id: string, v: "up" | "down" | null) => void;
}

export default function ChatPanel({ messages, pending, disabled, disabledReason, error, onSend, onCite, onRegenerate, onFeedback }: Props) {
  const { user } = useAuth();
  const prefs = user?.preferences || {};
  const [text, setText] = useState("");
  const [fromVoice, setFromVoice] = useState(false);
  const [voiceLang, setVoiceLang] = useState<Lang | undefined>();
  const [voiceErr, setVoiceErr] = useState("");
  const end = useRef<HTMLDivElement>(null);
  const { speak, speakingId, supported: ttsOk } = useSpeak(prefs.tts_rate || 1);

  useEffect(() => {
    end.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages.length, pending]);

  function submit() {
    const t = text.trim();
    if (!t || pending || disabled) return;
    onSend(t, fromVoice ? "voice" : "text");
    setText(""); setFromVoice(false); setVoiceLang(undefined);
  }

  return (
    <div className="flex h-full flex-col">
      <div className="min-h-0 flex-1 space-y-4 overflow-y-auto p-4">
        {!messages.length && !pending && (
          <div className="mx-auto mt-6 max-w-md text-center">
            <p className="text-sm font-medium">Ask anything about your document</p>
            <p className="mt-1 text-xs text-muted">Type or speak in English, हिन्दी or Hinglish — the answer comes back in the same language. Spelling mistakes are fine.</p>
            <div className="mt-4 flex flex-col gap-2">
              {SUGGESTIONS.map((s) => (
                <button key={s} disabled={disabled} onClick={() => onSend(s, "text")} className="rounded-lg border border-line bg-surface px-3 py-2 text-left text-sm hover:bg-surface2 disabled:opacity-50">{s}</button>
              ))}
            </div>
          </div>
        )}
        {messages.map((m) => (
          <MessageView key={m.id} m={m} onCite={onCite} onRegenerate={onRegenerate} onFeedback={onFeedback}
            canSpeak={ttsOk && prefs.tts_enabled !== false} speaking={speakingId === m.id} onSpeak={(x) => speak(x.id, x.content, x.language)} />
        ))}
        {pending && (
          <div className="flex" aria-label="Assistant is typing"><div className="flex items-center gap-1 rounded-2xl border border-line bg-surface px-4 py-3"><span className="typing-dot" /><span className="typing-dot" /><span className="typing-dot" /></div></div>
        )}
        <div ref={end} />
      </div>

      <div className="border-t border-line p-3">
        <ErrorText>{error || voiceErr}</ErrorText>
        {disabled && disabledReason && <p className="mb-2 text-xs text-muted">{disabledReason}</p>}
        <div className="rounded-xl border border-line bg-surface p-2 focus-within:ring-2 focus-within:ring-brand">
          <Textarea
            rows={2}
            value={text}
            disabled={disabled}
            onChange={(e) => { setText(e.target.value); setVoiceErr(""); }}
            onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); submit(); } }}
            placeholder={fromVoice ? "Check the recognised text, edit if needed, then send…" : "Ask a question…  (English / हिन्दी / Hinglish)"}
            aria-label="Your question"
          />
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <VoiceButton
                langHint={prefs.voice_lang || "en-IN"}
                onError={setVoiceErr}
                onResult={(r) => { setText(r.text); setFromVoice(true); setVoiceLang(r.language); }}
              />
              {voiceLang && <Badge tone="blue">heard: {LANG_LABEL[voiceLang]}</Badge>}
            </div>
            <button type="button" onClick={submit} disabled={!text.trim() || pending || disabled} aria-label="Send" className="flex h-9 w-9 items-center justify-center rounded-lg bg-brand text-white hover:bg-brand-dark disabled:opacity-40"><Send className="h-4 w-4" /></button>
          </div>
        </div>
      </div>
    </div>
  );
}
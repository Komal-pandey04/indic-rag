"use client";
import { useEffect, useRef, useState } from "react";

// Transcript is placed into the editable input by the parent; it is NEVER auto-submitted.
export default function VoiceInput({ lang, onTranscript }: { lang: "en" | "hi" | "hinglish"; onTranscript: (t: string) => void }) {
  const [state, setState] = useState<"idle" | "listening" | "error">("idle");
  const [msg, setMsg] = useState("");
  const rec = useRef<any>(null);
  const [SR, setSR] = useState<any>(null);
  const [mounted, setMounted] = useState(false);
  // Browser support is checked after mount so server and first client render match (no hydration error).
  useEffect(() => { const ctor = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition || null; setSR(() => ctor); /* wrapped: React would otherwise CALL a function value */ setMounted(true); }, []);

  if (!mounted) return null;
  if (!SR) return <span className="text-xs text-warn" role="status">Voice input is not supported in this browser. Please type your question.</span>;

  function start() { // runs only on user click: this is when the browser asks for mic permission
    const r = new SR();
    r.lang = lang === "hi" ? "hi-IN" : "en-IN";
    r.interimResults = false; r.maxAlternatives = 1;
    r.onresult = (e: any) => { onTranscript(e.results[0][0].transcript); setMsg("Check the text, edit if needed, then press Send."); };
    r.onerror = (e: any) => { setState("error"); setMsg(e.error === "not-allowed" ? "Microphone permission denied. Please type your question." : `Recognition failed (${e.error}). Please type your question.`); };
    r.onend = () => setState(s => (s === "error" ? s : "idle"));
    rec.current = r; setState("listening"); setMsg(""); r.start();
  }
  const stop = () => rec.current?.stop();
  return (
    <span className="inline-flex items-center gap-2">
      <button type="button" onClick={state === "listening" ? stop : start} aria-pressed={state === "listening"}
        aria-label={state === "listening" ? "Stop recording" : "Speak your question"}
        className="min-h-11 min-w-11 rounded-xl border border-line bg-surface hover:border-brand">{state === "listening" ? "⏹" : "🎤"}</button>
      <span role="status" aria-live="polite" className="text-xs">{state === "listening" ? "Listening…" : msg}</span>
    </span>
  );
}

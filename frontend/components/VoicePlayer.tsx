"use client";
import { useEffect, useRef, useState } from "react";

type Props = { speechText: string; lang: "en" | "hi" | "hinglish"; rate?: number; volume?: number; voiceURI?: string };
const BCP47 = { en: "en-IN", hi: "hi-IN", hinglish: "en-IN" } as const; // Hinglish has no dedicated voice: closest = en-IN, shown to user

let current: SpeechSynthesisUtterance | null = null; // module-level so starting one answer stops the previous

export default function VoicePlayer({ speechText, lang, rate = 1, volume = 1, voiceURI }: Props) {
  const [state, setState] = useState<"idle" | "speaking" | "paused" | "error">("idle");
  const [msg, setMsg] = useState("");
  const [supported, setSupported] = useState(true);
  useEffect(() => { setSupported("speechSynthesis" in window); }, []);
  const uttRef = useRef<SpeechSynthesisUtterance | null>(null);

  useEffect(() => () => { if (uttRef.current === current) window.speechSynthesis?.cancel(); }, []);

  function listen() {
    if (!supported) return;
    window.speechSynthesis.cancel(); // interrupt any other answer
    const u = new SpeechSynthesisUtterance(speechText);
    const voices = window.speechSynthesis.getVoices();
    const v = voices.find(x => x.voiceURI === voiceURI) ?? voices.find(x => x.lang === BCP47[lang]) ??
      voices.find(x => x.lang.startsWith(BCP47[lang].slice(0, 2)));
    if (v) u.voice = v;
    u.lang = v?.lang ?? BCP47[lang];
    u.rate = rate; u.volume = volume;
    if (lang === "hi" && !v) setMsg("No Hindi voice installed on this device; using the default voice.");
    else if (lang === "hinglish") setMsg("Hinglish has no dedicated voice; reading with the closest available voice.");
    else setMsg("");
    u.onstart = () => setState("speaking");
    u.onend = () => setState("idle");
    u.onerror = e => { if (e.error !== "interrupted" && e.error !== "canceled") { setState("error"); setMsg("Speech failed. The written answer is unchanged."); } };
    uttRef.current = current = u;
    window.speechSynthesis.speak(u);
  }
  const pause = () => { window.speechSynthesis.pause(); setState("paused"); };
  const resume = () => { window.speechSynthesis.resume(); setState("speaking"); };
  const stop = () => { window.speechSynthesis.cancel(); setState("idle"); };

  if (!supported) return <p role="status" className="text-sm text-warn">Voice output is not supported in this browser. Text answer is available above.</p>;
  const btn = "min-h-9 rounded-lg border border-line bg-subtle px-3 py-1.5 text-sm font-medium hover:border-brand disabled:opacity-40";
  return (
    <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Listen to answer">
      <button className={btn} onClick={listen} aria-label="Listen to answer">🔊 {state === "idle" ? "Listen" : "Replay"}</button>
      <button className={btn} onClick={pause} disabled={state !== "speaking"}>⏸ Pause</button>
      <button className={btn} onClick={resume} disabled={state !== "paused"}>▶ Resume</button>
      <button className={btn} onClick={stop} disabled={state === "idle"}>⏹ Stop</button>
      {state === "speaking" && <span aria-hidden className="animate-pulse text-brand">● speaking</span>}
      <span role="status" aria-live="polite" className="text-xs text-muted">{msg}</span>
    </div>
  );
}

"use client";
import { useCallback, useEffect, useState } from "react";
import { plainForSpeech } from "@/lib/utils";
import type { Lang } from "@/types";

const VOICE_LANG: Record<Lang, string> = { en: "en-IN", hi: "hi-IN", hinglish: "hi-IN" };

/** Optional answer playback via the browser's speech synthesis. */
export function useSpeak(rate = 1) {
  const [speakingId, setSpeakingId] = useState<string | null>(null);
  const supported = typeof window !== "undefined" && "speechSynthesis" in window;

  useEffect(() => () => { if (supported) window.speechSynthesis.cancel(); }, [supported]);

  const speak = useCallback((id: string, text: string, lang: Lang | null) => {
    if (!supported) return;
    window.speechSynthesis.cancel();
    if (speakingId === id) return setSpeakingId(null);
    const u = new SpeechSynthesisUtterance(plainForSpeech(text));
    u.lang = VOICE_LANG[lang || "en"];
    u.rate = rate;
    u.onend = () => setSpeakingId(null);
    u.onerror = () => setSpeakingId(null);
    setSpeakingId(id);
    window.speechSynthesis.speak(u);
  }, [supported, speakingId, rate]);

  return { speak, speakingId, supported };
}

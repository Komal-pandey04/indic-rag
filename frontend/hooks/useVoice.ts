"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import type { Lang } from "@/types";

type State = "idle" | "listening" | "transcribing";
interface Result { text: string; language?: Lang }

/* eslint-disable @typescript-eslint/no-explicit-any */
/**
 * Voice input. Preferred path: record audio (MediaRecorder) and send it to POST /api/voice/transcribe,
 * which uses Gemini/Whisper and copes with Hindi and Hinglish. If the server has no speech-to-text
 * configured, fall back to the browser's Web Speech API (language chosen in Settings, default en-IN).
 * Either way the recognised text is handed back for the user to edit before sending.
 */
export function useVoice(opts: { langHint: string; onResult: (r: Result, interim?: boolean) => void }) {
  const [state, setState] = useState<State>("idle");
  const [error, setError] = useState("");
  const [levels, setLevels] = useState<number[]>(Array(24).fill(0));
  const [serverStt, setServerStt] = useState<boolean | null>(null);
  const rec = useRef<MediaRecorder | null>(null);
  const speech = useRef<any>(null);
  const stream = useRef<MediaStream | null>(null);
  const raf = useRef<number>(0);
  const ctx = useRef<AudioContext | null>(null);
  const onResult = useRef(opts.onResult);
  onResult.current = opts.onResult;

  useEffect(() => {
    api<{ server_stt: boolean }>("/api/voice/capabilities").then((r) => setServerStt(r.server_stt)).catch(() => setServerStt(false));
  }, []);

  const cleanup = useCallback(() => {
    cancelAnimationFrame(raf.current);
    stream.current?.getTracks().forEach((t) => t.stop());
    stream.current = null;
    ctx.current?.close().catch(() => {});
    ctx.current = null;
    setLevels(Array(24).fill(0));
  }, []);

  useEffect(() => cleanup, [cleanup]);

  const SpeechRec = typeof window !== "undefined" ? (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition : null;
  const supported = serverStt === null ? true : serverStt ? !!navigator.mediaDevices?.getUserMedia : !!SpeechRec;

  function startWaveform(s: MediaStream) {
    const AC = window.AudioContext || (window as any).webkitAudioContext;
    const ac = new AC();
    ctx.current = ac;
    const analyser = ac.createAnalyser();
    analyser.fftSize = 64;
    ac.createMediaStreamSource(s).connect(analyser);
    const data = new Uint8Array(analyser.frequencyBinCount);
    const tick = () => {
      analyser.getByteFrequencyData(data);
      setLevels(Array.from(data.slice(0, 24), (v) => v / 255));
      raf.current = requestAnimationFrame(tick);
    };
    tick();
  }

  const start = useCallback(async () => {
    setError("");
    try {
      if (serverStt) {
        const s = await navigator.mediaDevices.getUserMedia({ audio: true });
        stream.current = s;
        startWaveform(s);
        const mime = MediaRecorder.isTypeSupported("audio/webm;codecs=opus") ? "audio/webm;codecs=opus" : "";
        const mr = new MediaRecorder(s, mime ? { mimeType: mime } : undefined);
        const chunks: Blob[] = [];
        mr.ondataavailable = (e) => e.data.size && chunks.push(e.data);
        mr.onstop = async () => {
          cleanup();
          const blob = new Blob(chunks, { type: mr.mimeType || "audio/webm" });
          if (blob.size < 800) { setState("idle"); return setError("No audio was captured. Please try again."); }
          setState("transcribing");
          try {
            const fd = new FormData();
            fd.append("file", blob, "speech.webm");
            fd.append("lang_hint", opts.langHint);
            const r = await api<{ text: string; language: Lang }>("/api/voice/transcribe", { form: fd });
            onResult.current({ text: r.text, language: r.language });
          } catch (e) {
            setError((e as Error).message);
          } finally {
            setState("idle");
          }
        };
        rec.current = mr;
        mr.start();
        setState("listening");
      } else if (SpeechRec) {
        const s = await navigator.mediaDevices.getUserMedia({ audio: true }); // triggers the permission prompt + waveform
        stream.current = s;
        startWaveform(s);
        const r = new SpeechRec();
        r.lang = opts.langHint;
        r.interimResults = true;
        r.continuous = false;
        r.onresult = (e: any) => {
          const text = Array.from(e.results).map((x: any) => x[0].transcript).join(" ");
          onResult.current({ text }, !e.results[e.results.length - 1].isFinal);
        };
        r.onerror = (e: any) => setError(e.error === "no-speech" ? "No speech detected. Please try again." : e.error === "not-allowed" ? "Microphone permission was denied." : `Speech recognition error: ${e.error}`);
        r.onend = () => { cleanup(); setState("idle"); };
        speech.current = r;
        r.start();
        setState("listening");
      } else {
        setError("Voice input is not available: this browser has no speech recognition and the server has no speech-to-text configured.");
      }
    } catch (e) {
      cleanup();
      const name = (e as DOMException).name;
      setError(name === "NotAllowedError" ? "Microphone permission was denied. Allow it in your browser's site settings." : name === "NotFoundError" ? "No microphone was found." : `Could not start recording: ${(e as Error).message}`);
      setState("idle");
    }
  }, [serverStt, SpeechRec, opts.langHint, cleanup]); // eslint-disable-line react-hooks/exhaustive-deps

  const stop = useCallback(() => {
    if (rec.current && rec.current.state !== "inactive") rec.current.stop();
    speech.current?.stop();
  }, []);

  return { state, error, levels, start, stop, supported, serverStt, clearError: () => setError("") };
}

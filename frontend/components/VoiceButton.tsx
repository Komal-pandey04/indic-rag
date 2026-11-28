"use client";
import { Loader2, Mic, Square } from "lucide-react";
import { useVoice } from "@/hooks/useVoice";
import { cn } from "@/lib/utils";
import type { Lang } from "@/types";

interface Props {
  langHint: string;
  onResult: (r: { text: string; language?: Lang }, interim?: boolean) => void;
  onError: (msg: string) => void;
}

export default function VoiceButton({ langHint, onResult, onError }: Props) {
  const v = useVoice({ langHint, onResult });
  const listening = v.state === "listening";

  return (
    <div className="flex items-center gap-2">
      {listening && (
        <div className="flex h-8 items-end gap-[2px]" aria-hidden>
          {v.levels.map((l, i) => <span key={i} className="w-[3px] rounded-full bg-red-500 transition-[height]" style={{ height: `${Math.max(12, l * 100)}%` }} />)}
        </div>
      )}
      {listening && <span className="flex items-center gap-1 text-xs font-medium text-red-500"><span className="h-2 w-2 animate-pulse rounded-full bg-red-500" />Recording</span>}
      {v.state === "transcribing" && <span className="text-xs text-muted">Transcribing…</span>}
      <button
        type="button"
        disabled={v.state === "transcribing" || !v.supported}
        onClick={() => { if (listening) v.stop(); else { v.start().then(() => undefined); } }}
        onMouseEnter={() => v.error && onError(v.error)}
        aria-label={listening ? "Stop recording" : "Ask by voice"}
        title={!v.supported ? "Voice input is not supported in this browser" : listening ? "Stop recording" : "Ask by voice"}
        className={cn("flex h-9 w-9 items-center justify-center rounded-lg transition-colors disabled:opacity-40", listening ? "bg-red-500 text-white" : "text-muted hover:bg-surface2 hover:text-ink")}
      >
        {v.state === "transcribing" ? <Loader2 className="h-4 w-4 animate-spin" /> : listening ? <Square className="h-4 w-4" /> : <Mic className="h-4 w-4" />}
      </button>
      {v.error && <span role="alert" className="max-w-[16rem] text-xs text-red-500">{v.error}</span>}
    </div>
  );
}

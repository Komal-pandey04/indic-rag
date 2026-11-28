"use client";
import { useQueryClient } from "@tanstack/react-query";
import { UploadCloud } from "lucide-react";
import { useRef, useState, type DragEvent } from "react";
import { uploadFiles } from "@/lib/api";
import { cn } from "@/lib/utils";
import { ErrorText } from "@/components/ui";

export default function UploadZone({ workspace = "default", compact = false }: { workspace?: string; compact?: boolean }) {
  const qc = useQueryClient();
  const input = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  const [progress, setProgress] = useState<number | null>(null);
  const [error, setError] = useState("");

  async function send(list: FileList | File[]) {
    const files = Array.from(list);
    if (!files.length) return;
    const bad = files.find((f) => !f.name.toLowerCase().endsWith(".pdf"));
    if (bad) return setError(`${bad.name}: only PDF files are supported`);
    setError("");
    setProgress(0);
    try {
      await uploadFiles(files, workspace, setProgress);
      qc.invalidateQueries({ queryKey: ["documents"] });
      qc.invalidateQueries({ queryKey: ["dashboard"] });
    } catch (e) {
      setError(e instanceof Error ? e.message : "Upload failed");
    } finally {
      setProgress(null);
      if (input.current) input.current.value = "";
    }
  }

  const onDrop = (e: DragEvent) => {
    e.preventDefault();
    setOver(false);
    send(e.dataTransfer.files);
  };

  return (
    <div>
      <div
        onDragOver={(e) => { e.preventDefault(); setOver(true); }}
        onDragLeave={() => setOver(false)}
        onDrop={onDrop}
        onClick={() => input.current?.click()}
        role="button"
        tabIndex={0}
        onKeyDown={(e) => e.key === "Enter" && input.current?.click()}
        className={cn("flex cursor-pointer flex-col items-center justify-center gap-2 rounded-xl border-2 border-dashed border-line text-center transition-colors hover:border-brand", compact ? "p-4" : "p-8", over && "border-brand bg-brand/5")}
      >
        <UploadCloud className="h-7 w-7 text-brand" />
        <p className="text-sm font-medium">Drag & drop PDFs here, or <span className="text-brand">browse</span></p>
        <p className="text-xs text-muted">Text PDFs and scanned PDFs (OCR) · English / हिन्दी</p>
        {progress !== null && (
          <div className="mt-2 w-full max-w-xs" onClick={(e) => e.stopPropagation()}>
            <div className="h-2 overflow-hidden rounded-full bg-surface2"><div className="h-full bg-brand transition-all" style={{ width: `${progress}%` }} /></div>
            <p className="mt-1 text-xs text-muted">{progress < 100 ? `Uploading… ${progress}%` : "Upload complete, starting processing…"}</p>
          </div>
        )}
        <input ref={input} type="file" accept="application/pdf,.pdf" multiple hidden onChange={(e) => e.target.files && send(e.target.files)} />
      </div>
      <div className="mt-2"><ErrorText>{error}</ErrorText></div>
    </div>
  );
}

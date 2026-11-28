"use client";
import { ChevronLeft, ChevronRight, Eraser, Search, ZoomIn, ZoomOut } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Document, Page, pdfjs } from "react-pdf";
import "react-pdf/dist/Page/TextLayer.css";
import "react-pdf/dist/Page/AnnotationLayer.css";
import { Button, ErrorText, Spinner } from "@/components/ui";
import { api } from "@/lib/api";
import { HL_BG } from "@/lib/utils";
import type { Highlight, Rect } from "@/types";

pdfjs.GlobalWorkerOptions.workerSrc = "/pdf.worker.min.mjs"; // copied to public/ by scripts/copy-pdf-worker.mjs

interface Props {
  documentId: string;
  page: number;
  onPageChange: (p: number) => void;
  highlights: Highlight[];
  onClearHighlights: () => void;
}

interface SearchHit { page_number: number; rects: Rect[]; count: number }

const LEGEND = [
  ["yellow", "Fact"], ["red", "Date / deadline"], ["blue", "Definition"], ["green", "Finding"],
] as const;

export default function PdfViewer({ documentId, page, onPageChange, highlights, onClearHighlights }: Props) {
  const [url, setUrl] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [numPages, setNumPages] = useState(0);
  const [zoom, setZoom] = useState(1);
  const [width, setWidth] = useState(600);
  const [query, setQuery] = useState("");
  const [hits, setHits] = useState<SearchHit[]>([]);
  const [searched, setSearched] = useState(false);
  const wrap = useRef<HTMLDivElement>(null);

  // Fetch the PDF with the auth header, then give pdf.js a blob URL.
  useEffect(() => {
    let live = true;
    let created: string | null = null;
    setUrl(null); setError(""); setHits([]); setSearched(false); setQuery("");
    api<Blob>(`/api/documents/${documentId}/file`, { blob: true })
      .then((b) => { if (live) { created = URL.createObjectURL(b); setUrl(created); } })
      .catch((e: Error) => live && setError(e.message));
    return () => { live = false; if (created) URL.revokeObjectURL(created); };
  }, [documentId]);

  useEffect(() => {
    if (!wrap.current) return;
    const ro = new ResizeObserver(([e]) => setWidth(Math.max(280, e.contentRect.width - 24)));
    ro.observe(wrap.current);
    return () => ro.disconnect();
  }, []);

  async function runSearch() {
    if (query.trim().length < 2) return;
    try {
      const r = await api<{ pages: SearchHit[] }>(`/api/documents/${documentId}/search?q=${encodeURIComponent(query.trim())}`);
      setHits(r.pages); setSearched(true);
      if (r.pages[0]) onPageChange(r.pages[0].page_number);
    } catch (e) { setError((e as Error).message); }
  }

  const pageHl = highlights.filter((h) => h.documentId === documentId && h.page === page);
  const pageHits = hits.find((h) => h.page_number === page);
  const clearAll = () => { onClearHighlights(); setHits([]); setSearched(false); setQuery(""); };

  return (
    <div className="flex h-full flex-col">
      <div className="flex flex-wrap items-center gap-2 border-b border-line p-2">
        <Button variant="ghost" size="icon" aria-label="Previous page" disabled={page <= 1} onClick={() => onPageChange(page - 1)}><ChevronLeft className="h-4 w-4" /></Button>
        <span className="flex items-center gap-1 text-sm">
          <input aria-label="Page number" type="number" min={1} max={numPages || 1} value={page} onChange={(e) => { const n = Number(e.target.value); if (n >= 1 && n <= numPages) onPageChange(n); }} className="h-8 w-14 rounded-lg border border-line bg-surface px-2 text-center" />
          / {numPages || "…"}
        </span>
        <Button variant="ghost" size="icon" aria-label="Next page" disabled={page >= numPages} onClick={() => onPageChange(page + 1)}><ChevronRight className="h-4 w-4" /></Button>
        <Button variant="ghost" size="icon" aria-label="Zoom out" onClick={() => setZoom((z) => Math.max(0.5, +(z - 0.15).toFixed(2)))}><ZoomOut className="h-4 w-4" /></Button>
        <span className="w-10 text-center text-xs text-muted">{Math.round(zoom * 100)}%</span>
        <Button variant="ghost" size="icon" aria-label="Zoom in" onClick={() => setZoom((z) => Math.min(3, +(z + 0.15).toFixed(2)))}><ZoomIn className="h-4 w-4" /></Button>
        <form className="ml-auto flex items-center gap-1" onSubmit={(e) => { e.preventDefault(); runSearch(); }}>
          <input aria-label="Search in PDF" placeholder="Search in PDF" value={query} onChange={(e) => setQuery(e.target.value)} className="h-8 w-36 rounded-lg border border-line bg-surface px-2 text-xs" />
          <Button type="submit" variant="ghost" size="icon" aria-label="Search"><Search className="h-4 w-4" /></Button>
        </form>
        <Button variant="secondary" size="sm" onClick={clearAll} disabled={!highlights.length && !hits.length}><Eraser className="h-3.5 w-3.5" />Clear highlights</Button>
      </div>

      <div className="flex flex-wrap items-center gap-3 border-b border-line px-3 py-1 text-[11px] text-muted">
        {LEGEND.map(([c, l]) => <span key={c} className="flex items-center gap-1"><i className="inline-block h-2.5 w-2.5 rounded-sm" style={{ background: HL_BG[c] }} />{l}</span>)}
        {searched && <span className="ml-auto">{hits.length ? `Found on ${hits.length} page(s): ${hits.slice(0, 8).map((h) => h.page_number).join(", ")}` : "No matches"}</span>}
      </div>

      <div ref={wrap} className="min-h-0 flex-1 overflow-auto bg-surface2 p-3">
        <ErrorText>{error}</ErrorText>
        {!url && !error && <div className="flex justify-center p-10"><Spinner /></div>}
        {url && (
          <Document file={url} onLoadSuccess={(d) => setNumPages(d.numPages)} onLoadError={(e) => setError(`Could not display the PDF: ${e.message}`)} loading={<div className="flex justify-center p-10"><Spinner /></div>}>
            <div className="relative mx-auto w-fit shadow-card">
              <Page pageNumber={page} width={width * zoom} renderAnnotationLayer={false} />
              <div className="pointer-events-none absolute inset-0">
                {pageHl.flatMap((h, i) => h.rects.map((r, j) => <Box key={`h${i}-${j}`} r={r} color={HL_BG[h.color]} />))}
                {pageHits?.rects.map((r, j) => <Box key={`s${j}`} r={r} color="rgba(249,115,22,0.35)" />)}
              </div>
            </div>
          </Document>
        )}
      </div>
    </div>
  );
}

function Box({ r, color }: { r: Rect; color: string }) {
  return <div className="absolute rounded-[2px] mix-blend-multiply dark:mix-blend-normal" style={{ left: `${r[0] * 100}%`, top: `${r[1] * 100}%`, width: `${r[2] * 100}%`, height: `${r[3] * 100}%`, background: color }} />;
}

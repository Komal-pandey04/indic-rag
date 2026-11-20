"use client";
import { useEffect, useState } from "react";
import { get } from "@/lib/api";

type Doc = { document_id: string; document_name: string; pages: number; ocr_pages: number; pending_review: number };

export default function Documents() {
  const [docs, setDocs] = useState<Doc[]>([]);
  const [filter, setFilter] = useState("");
  const [err, setErr] = useState("");
  useEffect(() => { get<Doc[]>("/documents").then(setDocs).catch(e => setErr(String(e))); }, []);
  const shown = docs.filter(d => d.document_name.toLowerCase().includes(filter.toLowerCase()));
  const total = (k: keyof Doc) => shown.reduce((s, d) => s + (d[k] as number), 0);
  return (
    <div className="mx-auto max-w-4xl space-y-4 px-6 py-8">
      <h1 className="text-2xl font-bold">Document Library</h1>
      <input value={filter} onChange={e => setFilter(e.target.value)} placeholder="Filter documents" aria-label="Filter"
        className="min-h-11 w-full rounded-xl border border-line bg-surface px-3" />
      {err && <p className="text-warn" role="alert">Could not load documents: {err}</p>}
      <table className="w-full text-sm">
        <thead><tr className="text-left text-muted"><th>Document</th><th>Pages</th><th>OCR pages</th><th>Pending manual review</th></tr></thead>
        <tbody>{shown.map(d => (
          <tr key={d.document_id} className="border-t border-line"><td className="py-2">{d.document_name}</td><td>{d.pages}</td><td>{d.ocr_pages}</td><td>{d.pending_review}</td></tr>))}
          <tr className="border-t border-line font-semibold"><td className="py-2">Total</td><td>{total("pages")}</td><td>{total("ocr_pages")}</td><td>{total("pending_review")}</td></tr>
        </tbody>
      </table>
      <p className="text-xs text-muted">OCR output is not treated as correct until a reviewer marks the page verified.</p>
    </div>
  );
}

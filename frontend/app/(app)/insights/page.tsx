"use client";
import { useRouter, useSearchParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { Download, Lightbulb } from "lucide-react";
import { Suspense, useEffect, useMemo, useState } from "react";
import { Badge, Button, Card, Empty, ErrorText, Input, Spinner } from "@/components/ui";
import { useDocuments } from "@/hooks/useDocuments";
import { api, downloadBlob } from "@/lib/api";
import { cn } from "@/lib/utils";
import type { Highlight, Insight } from "@/types";

const SECTIONS: { id: string; label: string; kinds: string[] }[] = [
  { id: "dates", label: "Important Dates", kinds: ["date"] },
  { id: "key", label: "Key Points", kinds: ["key_point"] },
  { id: "entities", label: "Entities", kinds: ["entity"] },
  { id: "stats", label: "Statistics", kinds: ["number"] },
  { id: "defs", label: "Definitions", kinds: ["definition", "formula"] },
  { id: "findings", label: "Research Findings", kinds: ["objective", "methodology", "finding", "conclusion"] },
  { id: "actions", label: "Action Items", kinds: ["action"] },
];

function Insights() {
  const sp = useSearchParams();
  const router = useRouter();
  const { data: docs } = useDocuments();
  const [docId, setDocId] = useState<string>(sp.get("d") || "");
  const [section, setSection] = useState("dates");
  const [filter, setFilter] = useState("");
  const [sort, setSort] = useState<"page" | "label" | "date">("page");
  const [error, setError] = useState("");

  const indexed = (docs || []).filter((d) => d.status === "indexed");
  useEffect(() => { if (!docId && indexed[0]) setDocId(indexed[0].id); }, [docId, indexed]);

  const { data, isLoading } = useQuery({ queryKey: ["insights", docId], enabled: !!docId, queryFn: () => api<{ insights: Insight[] }>(`/api/documents/${docId}/insights`) });

  const sec = SECTIONS.find((s) => s.id === section)!;
  const items = useMemo(() => {
    let r = (data?.insights || []).filter((i) => sec.kinds.includes(i.kind));
    const f = filter.trim().toLowerCase();
    if (f) r = r.filter((i) => `${i.label} ${i.description} ${i.source_text}`.toLowerCase().includes(f));
    return [...r].sort((a, b) =>
      sort === "label" ? a.label.localeCompare(b.label) : sort === "date" ? (a.normalized || "9999").localeCompare(b.normalized || "9999") : a.page_number - b.page_number);
  }, [data, sec, filter, sort]);
  const counts = (kinds: string[]) => (data?.insights || []).filter((i) => kinds.includes(i.kind)).length;

  function open(i: Insight) {
    const h: Highlight = { documentId: docId, page: i.page_number, rects: i.rects, color: i.color };
    sessionStorage.setItem("indigrag_pending_hl", JSON.stringify(h));
    router.push(`/chat?d=${docId}`);
  }

  const doc = indexed.find((d) => d.id === docId);
  const exp = (fmt: "csv" | "pdf") => downloadBlob(`/api/insights/${docId}/export?format=${fmt}`, `${doc?.filename || "insights"}_insights.${fmt}`).catch((e: Error) => setError(e.message));

  return (
    <div className="mx-auto max-w-5xl space-y-4 p-6 pt-14 md:pt-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-xl font-semibold">Document Insights</h1>
        <div className="flex items-center gap-2">
          <select aria-label="Document" value={docId} onChange={(e) => setDocId(e.target.value)} className="h-9 max-w-[16rem] rounded-lg border border-line bg-surface px-2 text-sm">
            {!indexed.length && <option value="">No indexed documents</option>}
            {indexed.map((d) => <option key={d.id} value={d.id}>{d.filename}</option>)}
          </select>
          <Button variant="secondary" size="sm" disabled={!docId} onClick={() => exp("csv")}><Download className="h-3.5 w-3.5" />CSV</Button>
          <Button variant="secondary" size="sm" disabled={!docId} onClick={() => exp("pdf")}><Download className="h-3.5 w-3.5" />PDF</Button>
        </div>
      </div>
      <ErrorText>{error}</ErrorText>

      <div className="flex flex-wrap gap-1.5">
        {SECTIONS.map((s) => (
          <button key={s.id} onClick={() => setSection(s.id)} className={cn("rounded-full border px-3 py-1 text-sm", section === s.id ? "border-brand bg-brand text-white" : "border-line bg-surface hover:bg-surface2")}>
            {s.label} <span className="opacity-70">{counts(s.kinds)}</span>
          </button>
        ))}
      </div>

      <div className="flex gap-2">
        <Input placeholder="Filter…" value={filter} onChange={(e) => setFilter(e.target.value)} className="max-w-xs" />
        <select aria-label="Sort" value={sort} onChange={(e) => setSort(e.target.value as typeof sort)} className="h-10 rounded-lg border border-line bg-surface px-2 text-sm">
          <option value="page">Sort: page</option>
          <option value="label">Sort: A–Z</option>
          {section === "dates" && <option value="date">Sort: date</option>}
        </select>
      </div>

      <Card className="divide-y divide-line">
        {isLoading ? <div className="flex justify-center p-8"><Spinner /></div>
          : !items.length ? <Empty icon={<Lightbulb className="h-8 w-8" />} title="Nothing found" hint="Only items actually stated in the document are listed; nothing is inferred." />
          : items.map((i) => (
            <button key={i.id} onClick={() => open(i)} className="block w-full p-4 text-left hover:bg-surface2">
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-sm font-medium">{i.label}</span>
                {section === "dates" && (i.normalized ? <Badge tone="red">{i.normalized}</Badge> : <Badge tone="amber">{(i.extra as { note?: string }).note || "date not resolved"}</Badge>)}
                {section === "dates" && (i.extra as { category?: string }).category && <Badge tone="blue">{(i.extra as { category?: string }).category}</Badge>}
                {(i.extra as { type?: string }).type && section !== "dates" && <Badge>{(i.extra as { type?: string }).type}</Badge>}
                <Badge className="ml-auto">page {i.page_number}</Badge>
              </div>
              {i.source_text && <p className="mt-1 line-clamp-2 text-xs text-muted">{i.source_text}</p>}
            </button>
          ))}
      </Card>
      <p className="text-xs text-muted">Click an item to open the PDF at its page with the exact passage highlighted.</p>
    </div>
  );
}

export default function Page() {
  return <Suspense fallback={<div className="flex justify-center p-10"><Spinner /></div>}><Insights /></Suspense>;
}

"use client";
import { useState } from "react";
import { post } from "@/lib/api";

type Cmp = Record<string, { latency_ms: number; hits: { rank: number; score: number; document: string; page: number }[] }>;

export default function Compare() {
  const [q, setQ] = useState("");
  const [data, setData] = useState<Cmp | null>(null);
  const [err, setErr] = useState("");

  async function run() {
    setErr("");
    try { setData(await post<Cmp>("/retrieve/compare", { question: q, top_k: 5 })); }
    catch (e: any) { setErr(e.message); }
  }
  return (
    <div className="mx-auto max-w-4xl space-y-4 px-6 py-8">
      <h1 className="text-2xl font-bold">Retrieval Comparison Lab</h1>
      <div className="flex gap-2">
        <input value={q} onChange={e => setQ(e.target.value)} onKeyDown={e => e.key === "Enter" && q.trim() && run()}
          aria-label="Query" placeholder="One query, every method" className="flex-1 min-h-11 rounded-xl border border-line bg-surface px-3" />
        <button onClick={run} disabled={!q.trim()} className="min-h-11 rounded-xl bg-brand text-brand-ink font-semibold px-4 disabled:opacity-40">Compare</button>
      </div>
      {err && <p className="text-warn" role="alert">{err}</p>}
      {data && (
        <div className="grid md:grid-cols-2 gap-4">
          {Object.entries(data).map(([m, r]) => (
            <div key={m} className="rounded-2xl border border-line bg-surface p-4 shadow-card">
              <h2 className="font-semibold text-brand">{m} <span className="text-xs text-muted">{r.latency_ms.toFixed(1)} ms</span></h2>
              <ol className="text-sm mt-2 space-y-1">
                {r.hits.map(h => <li key={h.rank}>{h.rank}. {h.document}, p.{h.page} <span className="text-muted">({h.score.toFixed(3)})</span></li>)}
              </ol>
            </div>
          ))}
        </div>
      )}
      <p className="text-xs text-muted">Scores are not comparable across methods (different scales); compare rankings.</p>
    </div>
  );
}

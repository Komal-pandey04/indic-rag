"use client";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, History, Pencil, Search, Trash2, X } from "lucide-react";
import { useEffect, useState } from "react";
import { Badge, Button, Card, Empty, Input, Spinner } from "@/components/ui";
import { api } from "@/lib/api";
import { formatDate, LANG_LABEL } from "@/lib/utils";
import type { Conversation } from "@/types";

export default function HistoryPage() {
  const qc = useQueryClient();
  const [q, setQ] = useState("");
  const [debounced, setDebounced] = useState("");
  const [editing, setEditing] = useState<string | null>(null);
  const [title, setTitle] = useState("");

  useEffect(() => {
    const t = setTimeout(() => setDebounced(q.trim()), 300);
    return () => clearTimeout(t);
  }, [q]);

  const { data, isLoading } = useQuery({
    queryKey: ["conversations", "search", debounced],
    queryFn: () => api<Conversation[]>(`/api/conversations?limit=200${debounced ? `&q=${encodeURIComponent(debounced)}` : ""}`),
  });
  const refresh = () => qc.invalidateQueries({ queryKey: ["conversations"] });
  const rename = useMutation({
    mutationFn: ({ id, title }: { id: string; title: string }) => api(`/api/conversations/${id}`, { method: "PATCH", json: { title } }),
    onSuccess: () => { setEditing(null); refresh(); },
  });
  const del = useMutation({ mutationFn: (id: string) => api(`/api/conversations/${id}`, { method: "DELETE" }), onSuccess: refresh });

  return (
    <div className="mx-auto max-w-4xl space-y-4 p-6 pt-14 md:pt-6">
      <h1 className="text-xl font-semibold">Chat History</h1>
      <div className="relative">
        <Search className="pointer-events-none absolute left-3 top-3 h-4 w-4 text-muted" />
        <Input className="pl-9" placeholder="Search conversations and messages…" value={q} onChange={(e) => setQ(e.target.value)} />
      </div>
      <Card className="divide-y divide-line">
        {isLoading ? <div className="flex justify-center p-8"><Spinner /></div>
          : !data?.length ? <Empty icon={<History className="h-8 w-8" />} title={debounced ? "No matching conversations" : "No conversations yet"} />
          : data.map((c) => (
            <div key={c.id} className="flex items-center gap-3 p-4">
              <div className="min-w-0 flex-1">
                {editing === c.id ? (
                  <form onSubmit={(e) => { e.preventDefault(); title.trim() && rename.mutate({ id: c.id, title: title.trim() }); }} className="flex gap-2">
                    <Input autoFocus value={title} onChange={(e) => setTitle(e.target.value)} className="h-8" />
                    <Button type="submit" size="icon" variant="secondary" aria-label="Save"><Check className="h-4 w-4" /></Button>
                    <Button type="button" size="icon" variant="ghost" aria-label="Cancel" onClick={() => setEditing(null)}><X className="h-4 w-4" /></Button>
                  </form>
                ) : (
                  <Link href={`/chat?c=${c.id}`} className="block truncate text-sm font-medium hover:text-brand">{c.title}</Link>
                )}
                <p className="mt-0.5 truncate text-xs text-muted">{formatDate(c.updated_at)} · {c.documents.map((d) => d.filename).join(", ") || "no documents"}</p>
              </div>
              {c.language && <Badge tone="blue">{LANG_LABEL[c.language]}</Badge>}
              <Button variant="ghost" size="icon" aria-label="Rename" onClick={() => { setEditing(c.id); setTitle(c.title); }}><Pencil className="h-4 w-4" /></Button>
              <Button variant="ghost" size="icon" aria-label="Delete" onClick={() => confirm("Delete this conversation?") && del.mutate(c.id)}><Trash2 className="h-4 w-4 text-red-500" /></Button>
            </div>
          ))}
      </Card>
    </div>
  );
}

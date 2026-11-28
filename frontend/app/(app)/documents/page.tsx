"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { FileText, MessageSquare, RefreshCw, Trash2 } from "lucide-react";
import { useState } from "react";
import DocStatus from "@/components/DocStatus";
import UploadZone from "@/components/UploadZone";
import { Button, Card, Empty, ErrorText, Modal, Spinner } from "@/components/ui";
import { useDocuments } from "@/hooks/useDocuments";
import { api } from "@/lib/api";
import { formatBytes, formatDate } from "@/lib/utils";
import type { Doc } from "@/types";

export default function DocumentsPage() {
  const { data: docs, isLoading } = useDocuments();
  const qc = useQueryClient();
  const router = useRouter();
  const [selected, setSelected] = useState<string[]>([]);
  const [workspace, setWorkspace] = useState("all");
  const [toDelete, setToDelete] = useState<Doc | null>(null);
  const [error, setError] = useState("");

  const del = useMutation({
    mutationFn: (id: string) => api(`/api/documents/${id}`, { method: "DELETE" }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["documents"] }); setToDelete(null); },
    onError: (e: Error) => setError(e.message),
  });
  const reprocess = useMutation({
    mutationFn: (id: string) => api(`/api/documents/${id}/process`, { method: "POST" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["documents"] }),
  });

  const workspaces = Array.from(new Set((docs || []).map((d) => d.workspace)));
  const shown = (docs || []).filter((d) => workspace === "all" || d.workspace === workspace);
  const toggle = (id: string) => setSelected((s) => (s.includes(id) ? s.filter((x) => x !== id) : [...s, id]));

  return (
    <div className="mx-auto max-w-5xl space-y-5 p-6 pt-14 md:pt-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-xl font-semibold">My Documents</h1>
        <div className="flex items-center gap-2">
          {workspaces.length > 1 && (
            <select value={workspace} onChange={(e) => setWorkspace(e.target.value)} className="h-9 rounded-lg border border-line bg-surface px-2 text-sm" aria-label="Workspace">
              <option value="all">All workspaces</option>
              {workspaces.map((w) => <option key={w} value={w}>{w}</option>)}
            </select>
          )}
          <Button disabled={!selected.length} onClick={() => router.push(`/chat?d=${selected.join(",")}`)}>
            <MessageSquare className="h-4 w-4" />Chat with {selected.length || ""} selected
          </Button>
        </div>
      </div>

      <UploadZone workspace={workspace === "all" ? "default" : workspace} />
      <ErrorText>{error}</ErrorText>

      <Card className="divide-y divide-line">
        {isLoading ? <div className="flex justify-center p-8"><Spinner /></div>
          : !shown.length ? <Empty icon={<FileText className="h-8 w-8" />} title="No documents yet" hint="Upload a PDF above to start asking questions." />
          : shown.map((d) => (
            <div key={d.id} className="flex flex-wrap items-center gap-3 p-4">
              <input type="checkbox" aria-label={`Select ${d.filename}`} disabled={d.status !== "indexed"} checked={selected.includes(d.id)} onChange={() => toggle(d.id)} className="h-4 w-4 accent-[rgb(var(--brand))]" />
              <FileText className="h-5 w-5 shrink-0 text-brand" />
              <div className="min-w-0 flex-1">
                <Link href={`/chat?d=${d.id}`} className="block truncate text-sm font-medium hover:text-brand">{d.filename}</Link>
                <p className="text-xs text-muted">{formatBytes(d.size_bytes)} · {d.page_count || "—"} pages · uploaded {formatDate(d.created_at)} · {d.workspace}</p>
                {d.error && <p className="text-xs text-red-500">{d.error}</p>}
                {d.warnings?.length > 0 && <p className="text-xs text-amber-600 dark:text-amber-400" title={d.warnings.join("\n")}>{d.warnings.length} processing warning(s): {d.warnings[0]}</p>}
              </div>
              <DocStatus doc={d} />
              {(d.status === "failed" || d.status === "indexed") && (
                <Button variant="ghost" size="icon" aria-label="Reprocess" title="Reprocess" onClick={() => reprocess.mutate(d.id)}><RefreshCw className="h-4 w-4" /></Button>
              )}
              <Button variant="ghost" size="icon" aria-label="Delete" title="Delete" onClick={() => setToDelete(d)}><Trash2 className="h-4 w-4 text-red-500" /></Button>
            </div>
          ))}
      </Card>

      <Modal open={!!toDelete} onClose={() => setToDelete(null)} title="Delete document?">
        <p className="mb-4 text-sm text-muted">“{toDelete?.filename}” and its extracted data, embeddings and insights will be permanently removed. Past chats keep their text but lose the PDF link.</p>
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={() => setToDelete(null)}>Cancel</Button>
          <Button variant="danger" loading={del.isPending} onClick={() => toDelete && del.mutate(toDelete.id)}>Delete</Button>
        </div>
      </Modal>
    </div>
  );
}

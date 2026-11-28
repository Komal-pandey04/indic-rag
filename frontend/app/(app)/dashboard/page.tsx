"use client";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { CalendarClock, FileText, Lightbulb, MessageSquare, Plus } from "lucide-react";
import UploadZone from "@/components/UploadZone";
import { Badge, Card, Spinner } from "@/components/ui";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatDate } from "@/lib/utils";
import type { Conversation } from "@/types";

interface Dash {
  documents: number;
  indexed_documents: number;
  conversations: number;
  recent_documents: { id: string; filename: string; status: string; page_count: number }[];
  recent_conversations: Conversation[];
  important_dates: { label: string; normalized: string; document_id: string; document: string; page_number: number; category: string | null; description: string }[];
}

export default function Dashboard() {
  const { user } = useAuth();
  const { data, isLoading } = useQuery({ queryKey: ["dashboard"], queryFn: () => api<Dash>("/api/dashboard") });

  return (
    <div className="mx-auto max-w-6xl space-y-5 p-6 pt-14 md:pt-6">
      <div>
        <h1 className="text-xl font-semibold">Welcome, {user?.name?.split(" ")[0]}</h1>
        <p className="text-sm text-muted">Upload a PDF and ask questions in English, हिन्दी or Hinglish — by text or voice.</p>
      </div>

      {isLoading || !data ? <div className="flex justify-center p-10"><Spinner /></div> : (
        <>
          <div className="grid gap-4 md:grid-cols-3">
            <Card className="p-4 md:col-span-1"><UploadZone compact /></Card>
            <Card className="flex items-center gap-4 p-4"><FileText className="h-8 w-8 text-brand" /><div><p className="text-2xl font-semibold">{data.documents}</p><p className="text-xs text-muted">Documents ({data.indexed_documents} indexed)</p></div></Card>
            <Card className="flex items-center gap-4 p-4"><MessageSquare className="h-8 w-8 text-brand" /><div><p className="text-2xl font-semibold">{data.conversations}</p><p className="text-xs text-muted">Conversations</p></div></Card>
          </div>

          <div className="flex flex-wrap gap-2">
            <Link href="/chat" className="inline-flex h-9 items-center gap-2 rounded-lg bg-brand px-3 text-sm font-medium text-white hover:bg-brand-dark"><Plus className="h-4 w-4" />New chat</Link>
            <Link href="/documents" className="inline-flex h-9 items-center gap-2 rounded-lg border border-line bg-surface px-3 text-sm hover:bg-surface2"><FileText className="h-4 w-4" />Manage documents</Link>
            <Link href="/insights" className="inline-flex h-9 items-center gap-2 rounded-lg border border-line bg-surface px-3 text-sm hover:bg-surface2"><Lightbulb className="h-4 w-4" />Document insights</Link>
          </div>

          <div className="grid gap-4 lg:grid-cols-3">
            <Card className="p-4">
              <h2 className="mb-3 text-sm font-semibold">Recently opened documents</h2>
              {data.recent_documents.length ? data.recent_documents.map((d) => (
                <Link key={d.id} href={`/chat?d=${d.id}`} className="flex items-center justify-between rounded-lg px-2 py-2 text-sm hover:bg-surface2">
                  <span className="truncate">{d.filename}</span><Badge>{d.page_count} p</Badge>
                </Link>
              )) : <p className="text-sm text-muted">Nothing yet.</p>}
            </Card>
            <Card className="p-4">
              <h2 className="mb-3 text-sm font-semibold">Recent chats</h2>
              {data.recent_conversations.length ? data.recent_conversations.map((c) => (
                <Link key={c.id} href={`/chat?c=${c.id}`} className="block rounded-lg px-2 py-2 text-sm hover:bg-surface2">
                  <p className="truncate">{c.title}</p><p className="text-xs text-muted">{formatDate(c.updated_at)}</p>
                </Link>
              )) : <p className="text-sm text-muted">No conversations yet.</p>}
            </Card>
            <Card className="p-4">
              <h2 className="mb-3 flex items-center gap-2 text-sm font-semibold"><CalendarClock className="h-4 w-4 text-red-500" />Important dates</h2>
              {data.important_dates.length ? data.important_dates.map((d, i) => (
                <Link key={i} href={`/insights?d=${d.document_id}`} className="block rounded-lg px-2 py-2 text-sm hover:bg-surface2">
                  <p className="font-medium">{d.normalized}</p>
                  <p className="line-clamp-2 text-xs text-muted">{d.description} — {d.document}, p.{d.page_number}</p>
                </Link>
              )) : <p className="text-sm text-muted">Dates found in your documents appear here.</p>}
            </Card>
          </div>
        </>
      )}
    </div>
  );
}

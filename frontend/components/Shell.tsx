"use client";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useState } from "react";
import { ChatProvider, useChats } from "@/lib/store";
import ThemeToggle from "@/components/ThemeToggle";

const NAV = [{ href: "/", label: "Home", icon: "🏠" }, { href: "/chat", label: "Chat", icon: "💬" },
  { href: "/compare", label: "Retrieval Lab", icon: "🔬" }, { href: "/documents", label: "Documents", icon: "📄" }];

function Group({ title, items }: { title: string; items: ReturnType<typeof useChats>["chats"] }) {
  const { activeId, select, remove, rename } = useChats();
  const router = useRouter(); const path = usePathname();
  const [editing, setEditing] = useState<string | null>(null); const [val, setVal] = useState("");
  if (!items.length) return null;
  return (
    <div className="mb-3">
      <p className="px-2 pb-1 text-xs font-semibold uppercase tracking-wide text-muted">{title}</p>
      {items.map(c => (
        <div key={c.id} className={`group flex items-center rounded-lg ${c.id === activeId && path === "/chat" ? "bg-brand-soft" : "hover:bg-subtle"}`}>
          {editing === c.id ? (
            <input autoFocus value={val} onChange={e => setVal(e.target.value)} aria-label="Rename chat"
              onBlur={() => { rename(c.id, val); setEditing(null); }}
              onKeyDown={e => { if (e.key === "Enter") (e.target as HTMLInputElement).blur(); if (e.key === "Escape") setEditing(null); }}
              className="m-1 w-full rounded border border-line bg-surface px-2 py-1 text-sm" />
          ) : (
            <>
              <button onClick={() => { select(c.id); router.push("/chat"); }} className="min-w-0 flex-1 truncate px-2 py-2 text-left text-sm" title={c.title}>{c.title}</button>
              <button onClick={() => { setVal(c.title); setEditing(c.id); }} aria-label={`Rename ${c.title}`} className="hidden px-1 text-muted hover:text-ink group-hover:block focus:block">✏️</button>
              <button onClick={() => { if (confirm("Delete this chat?")) remove(c.id); }} aria-label={`Delete ${c.title}`} className="hidden px-2 text-muted hover:text-warn group-hover:block focus:block">🗑</button>
            </>
          )}
        </div>
      ))}
    </div>
  );
}

function Sidebar({ close }: { close: () => void }) {
  const { chats, newChat, clearAll, saveHistory, setSaveHistory, ready } = useChats();
  const path = usePathname(); const router = useRouter();
  const day = 86400000, now = Date.now();
  const sec = (a: number, b: number) => chats.filter(c => now - c.updated >= a && now - c.updated < b);
  return (
    <aside className="flex h-full w-72 flex-col border-r border-line bg-surface">
      <div className="flex items-center gap-2 px-4 py-4">
        <span className="grid h-8 w-8 place-items-center rounded-lg bg-brand font-bold text-brand-ink">I</span>
        <div className="leading-tight"><p className="font-semibold">IndicRAG-QA</p><p className="text-xs text-muted">Bennett University policies</p></div>
      </div>
      <div className="px-3">
        <button onClick={() => { newChat(); router.push("/chat"); close(); }}
          className="flex w-full items-center justify-center gap-2 rounded-lg bg-brand px-3 py-2.5 text-sm font-semibold text-brand-ink shadow-card hover:opacity-90">＋ New chat</button>
      </div>
      <nav className="mt-3 px-3" aria-label="Main">
        {NAV.map(n => (
          <Link key={n.href} href={n.href} onClick={close} aria-current={path === n.href ? "page" : undefined}
            className={`flex items-center gap-2 rounded-lg px-2 py-2 text-sm no-underline ${path === n.href ? "bg-brand-soft font-semibold text-brand" : "text-ink hover:bg-subtle"}`}>
            <span aria-hidden>{n.icon}</span>{n.label}</Link>
        ))}
      </nav>
      <div className="scroll-thin mt-4 min-h-0 flex-1 overflow-y-auto px-3" aria-label="Chat history">
        {ready && chats.length === 0 && <p className="px-2 text-sm text-muted">{saveHistory ? "No chats yet. Your conversations will appear here." : "History is off. Chats are not saved."}</p>}
        <Group title="Today" items={sec(0, day)} /><Group title="Last 7 days" items={sec(day, 7 * day)} /><Group title="Older" items={sec(7 * day, Infinity)} />
      </div>
      <div className="space-y-2 border-t border-line p-3">
        <label className="flex cursor-pointer items-center justify-between gap-2 text-xs text-muted">
          <span>Save chat history on this device</span>
          <input type="checkbox" checked={saveHistory} onChange={e => { if (!e.target.checked && chats.length && !confirm("Turn off history? Saved chats on this device will be deleted.")) return; setSaveHistory(e.target.checked); }} className="h-4 w-4 accent-[rgb(var(--brand))]" />
        </label>
        {chats.length > 0 && <button onClick={() => { if (confirm("Delete all chats on this device?")) clearAll(); }} className="w-full rounded-md border border-line py-1.5 text-xs text-muted hover:bg-subtle">Clear all history</button>}
        <ThemeToggle />
      </div>
    </aside>
  );
}

export default function Shell({ children }: { children: React.ReactNode }) {
  const [open, setOpen] = useState(false);
  return (
    <ChatProvider>
      <div className="flex h-dvh overflow-hidden">
        <div className="hidden md:block"><Sidebar close={() => {}} /></div>
        {open && (<div className="fixed inset-0 z-40 md:hidden"><div className="absolute inset-0 bg-black/40" onClick={() => setOpen(false)} />
          <div className="relative h-full w-72"><Sidebar close={() => setOpen(false)} /></div></div>)}
        <div className="flex min-w-0 flex-1 flex-col">
          <header className="flex items-center gap-3 border-b border-line bg-surface px-4 py-3 md:hidden">
            <button onClick={() => setOpen(true)} aria-label="Open menu" className="h-9 w-9 rounded-lg border border-line">☰</button>
            <span className="font-semibold">IndicRAG-QA</span>
          </header>
          <main className="scroll-thin min-h-0 flex-1 overflow-y-auto">{children}</main>
        </div>
      </div>
    </ChatProvider>
  );
}

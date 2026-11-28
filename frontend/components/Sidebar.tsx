"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { BookOpenText, FileText, History, LayoutDashboard, LogOut, Lightbulb, Menu, Monitor, Moon, PanelLeftClose, PanelLeftOpen, Plus, Settings, Sun } from "lucide-react";
import { useState } from "react";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useTheme, type Theme } from "@/lib/theme";
import { cn } from "@/lib/utils";
import type { Conversation } from "@/types";

const NAV = [
  { href: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { href: "/documents", label: "My Documents", icon: FileText },
  { href: "/history", label: "Chat History", icon: History },
  { href: "/insights", label: "Document Insights", icon: Lightbulb },
  { href: "/settings", label: "Settings", icon: Settings },
];

export default function Sidebar() {
  const path = usePathname();
  const { user, logout } = useAuth();
  const { theme, setTheme } = useTheme();
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const { data: convs } = useQuery({ queryKey: ["conversations", "recent"], queryFn: () => api<Conversation[]>("/api/conversations?limit=8") });

  const nextTheme: Record<Theme, Theme> = { light: "dark", dark: "system", system: "light" };
  const ThemeIcon = theme === "dark" ? Moon : theme === "light" ? Sun : Monitor;
  const show = !collapsed;

  const body = (
    <div className="flex h-full flex-col">
      <div className={cn("flex items-center gap-2 p-3", collapsed && "justify-center")}>
        <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-brand text-white"><BookOpenText className="h-5 w-5" /></span>
        {show && <span className="text-base font-semibold">IndiGRAG</span>}
        <button onClick={() => setCollapsed(!collapsed)} aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"} className={cn("ml-auto hidden rounded p-1 text-muted hover:bg-surface2 md:block", collapsed && "ml-0")}>
          {collapsed ? <PanelLeftOpen className="h-4 w-4" /> : <PanelLeftClose className="h-4 w-4" />}
        </button>
      </div>

      <div className="px-3 pb-2">
        <Link href="/chat" onClick={() => setMobileOpen(false)} className={cn("flex h-10 items-center justify-center gap-2 rounded-lg bg-brand text-sm font-medium text-white hover:bg-brand-dark", collapsed && "px-0")}>
          <Plus className="h-4 w-4" />{show && "New Chat"}
        </Link>
      </div>

      <nav className="space-y-0.5 px-2">
        {NAV.map(({ href, label, icon: Icon }) => (
          <Link key={href} href={href} onClick={() => setMobileOpen(false)} title={label}
            className={cn("flex h-9 items-center gap-3 rounded-lg px-3 text-sm hover:bg-surface2", path.startsWith(href) && "bg-brand/10 font-medium text-brand", collapsed && "justify-center px-0")}>
            <Icon className="h-4 w-4 shrink-0" />{show && label}
          </Link>
        ))}
      </nav>

      {show && (
        <div className="mt-4 min-h-0 flex-1 overflow-y-auto px-2">
          <p className="px-3 pb-1 text-[11px] font-semibold uppercase tracking-wide text-muted">Recent</p>
          {convs?.length ? convs.map((c) => (
            <Link key={c.id} href={`/chat?c=${c.id}`} onClick={() => setMobileOpen(false)} className="block truncate rounded-lg px-3 py-1.5 text-sm text-muted hover:bg-surface2 hover:text-ink">{c.title}</Link>
          )) : <p className="px-3 text-xs text-muted">No conversations yet</p>}
        </div>
      )}
      {!show && <div className="flex-1" />}

      <div className="space-y-1 border-t border-line p-2">
        <button onClick={() => setTheme(nextTheme[theme])} title={`Theme: ${theme}`} className={cn("flex h-9 w-full items-center gap-3 rounded-lg px-3 text-sm hover:bg-surface2", collapsed && "justify-center px-0")}>
          <ThemeIcon className="h-4 w-4" />{show && <span className="capitalize">Theme: {theme}</span>}
        </button>
        <div className={cn("flex items-center gap-2 rounded-lg px-2 py-1.5", collapsed && "justify-center px-0")}>
          <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-brand/15 text-sm font-semibold text-brand">{(user?.name || user?.email || "?")[0].toUpperCase()}</span>
          {show && (
            <div className="min-w-0 flex-1">
              <p className="truncate text-sm font-medium">{user?.name}</p>
              <p className="truncate text-[11px] text-muted">{user?.email}</p>
            </div>
          )}
          {show && <button onClick={logout} aria-label="Log out" title="Log out" className="rounded p-1.5 text-muted hover:bg-surface2"><LogOut className="h-4 w-4" /></button>}
        </div>
      </div>
    </div>
  );

  return (
    <>
      <button onClick={() => setMobileOpen(true)} aria-label="Open menu" className="fixed left-3 top-3 z-30 rounded-lg border border-line bg-surface p-2 shadow-card md:hidden"><Menu className="h-5 w-5" /></button>
      {mobileOpen && <div className="fixed inset-0 z-40 bg-black/40 md:hidden" onClick={() => setMobileOpen(false)} />}
      <aside className={cn("fixed inset-y-0 left-0 z-50 w-64 -translate-x-full border-r border-line bg-surface transition-transform md:static md:translate-x-0", mobileOpen && "translate-x-0", collapsed && "md:w-16")}>{body}</aside>
    </>
  );
}

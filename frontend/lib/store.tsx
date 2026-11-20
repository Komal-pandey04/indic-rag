"use client";
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import type { QueryResponse } from "@/lib/api";

export type Turn = { id: string; q: string; r?: QueryResponse; err?: string; ts: number };
export type Chat = { id: string; title: string; created: number; updated: number; turns: Turn[] };

const KEY = "indicrag.chats.v1";
const MAX_CHATS = 100;
export const uid = () => Math.random().toString(36).slice(2, 10) + Date.now().toString(36);

type Ctx = {
  ready: boolean; chats: Chat[]; activeId: string | null; active: Chat | null; saveHistory: boolean;
  newChat: () => void; select: (id: string) => void; remove: (id: string) => void; rename: (id: string, t: string) => void;
  clearAll: () => void; setSaveHistory: (v: boolean) => void;
  addTurn: (q: string) => { chatId: string; turnId: string }; patchTurn: (chatId: string, turnId: string, p: Partial<Turn>) => void;
};
const C = createContext<Ctx | null>(null);
export const useChats = () => { const c = useContext(C); if (!c) throw new Error("ChatProvider missing"); return c; };

function load(): { chats: Chat[]; save: boolean } {
  try {
    const raw = localStorage.getItem(KEY);
    if (raw) { const j = JSON.parse(raw); return { chats: Array.isArray(j.chats) ? j.chats : [], save: j.save !== false }; }
  } catch { /* private mode or corrupt data: start empty */ }
  return { chats: [], save: true };
}

export function ChatProvider({ children }: { children: React.ReactNode }) {
  const [ready, setReady] = useState(false);
  const [chats, setChats] = useState<Chat[]>([]);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [saveHistory, setSave] = useState(true);
  const skip = useRef(true);

  useEffect(() => { const d = load(); setChats(d.chats); setSave(d.save); setReady(true); }, []);
  useEffect(() => {
    if (!ready) return;
    if (skip.current) { skip.current = false; return; }
    try {
      if (saveHistory) localStorage.setItem(KEY, JSON.stringify({ chats, save: true }));
      else localStorage.setItem(KEY, JSON.stringify({ chats: [], save: false }));  // remember the choice, keep nothing
    } catch { /* quota/blocked: chat still works in memory */ }
  }, [chats, saveHistory, ready]);

  const newChat = useCallback(() => setActiveId(null), []);  // a chat is created on the first message (no empty entries)
  const select = useCallback((id: string) => setActiveId(id), []);
  const remove = useCallback((id: string) => { setChats(cs => cs.filter(c => c.id !== id)); setActiveId(a => (a === id ? null : a)); }, []);
  const rename = useCallback((id: string, t: string) => setChats(cs => cs.map(c => (c.id === id ? { ...c, title: t.trim() || c.title } : c))), []);
  const clearAll = useCallback(() => { setChats([]); setActiveId(null); }, []);
  const setSaveHistory = useCallback((v: boolean) => { setSave(v); if (!v) setChats([]); }, []);

  const addTurn = useCallback((q: string) => {
    const turn: Turn = { id: uid(), q, ts: Date.now() };
    let chatId = activeId;
    if (!chatId || !chats.some(c => c.id === chatId)) {
      chatId = uid();
      const c: Chat = { id: chatId, title: q.length > 48 ? q.slice(0, 48) + "…" : q, created: Date.now(), updated: Date.now(), turns: [turn] };
      setChats(cs => [c, ...cs].slice(0, MAX_CHATS)); setActiveId(chatId);
    } else {
      const id = chatId;
      setChats(cs => cs.map(c => (c.id === id ? { ...c, updated: Date.now(), turns: [...c.turns, turn] } : c))
        .sort((a, b) => b.updated - a.updated));
    }
    return { chatId, turnId: turn.id };
  }, [activeId, chats]);

  const patchTurn = useCallback((chatId: string, turnId: string, p: Partial<Turn>) =>
    setChats(cs => cs.map(c => (c.id === chatId ? { ...c, turns: c.turns.map(t => (t.id === turnId ? { ...t, ...p } : t)) } : c))), []);

  const active = useMemo(() => chats.find(c => c.id === activeId) ?? null, [chats, activeId]);
  const value = useMemo(() => ({ ready, chats, activeId, active, saveHistory, newChat, select, remove, rename, clearAll, setSaveHistory, addTurn, patchTurn }),
    [ready, chats, activeId, active, saveHistory, newChat, select, remove, rename, clearAll, setSaveHistory, addTurn, patchTurn]);
  return <C.Provider value={value}>{children}</C.Provider>;
}

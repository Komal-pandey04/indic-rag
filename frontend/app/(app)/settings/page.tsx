"use client";
import { useState } from "react";
import { Button, Card, ErrorText, Input, Modal } from "@/components/ui";
import { api, setToken } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useTheme, type Theme } from "@/lib/theme";
import { cn } from "@/lib/utils";
import type { Lang } from "@/types";

const Section = ({ title, children }: { title: string; children: React.ReactNode }) => (
  <Card className="p-5"><h2 className="mb-3 text-sm font-semibold">{title}</h2><div className="space-y-3">{children}</div></Card>
);
const Select = (p: React.SelectHTMLAttributes<HTMLSelectElement>) => <select {...p} className="h-10 w-full rounded-lg border border-line bg-surface px-2 text-sm" />;

export default function SettingsPage() {
  const { user, updateUser } = useAuth();
  const { theme, setTheme } = useTheme();
  const prefs = user?.preferences || {};
  const [name, setName] = useState(user?.name || "");
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState("");
  const [del, setDel] = useState(false);
  const [confirm, setConfirm] = useState("");

  const savePrefs = (p: Record<string, unknown>) => updateUser({ preferences: p }).catch((e: Error) => setError(e.message));

  async function saveProfile() {
    try { await updateUser({ name }); setSaved(true); setTimeout(() => setSaved(false), 1500); } catch (e) { setError((e as Error).message); }
  }
  async function deleteAccount() {
    try { await api("/api/auth/me", { method: "DELETE" }); setToken(null); window.location.href = "/register"; } catch (e) { setError((e as Error).message); }
  }

  return (
    <div className="mx-auto max-w-2xl space-y-4 p-6 pt-14 md:pt-6">
      <h1 className="text-xl font-semibold">Settings</h1>
      <ErrorText>{error}</ErrorText>

      <Section title="Profile">
        <Input value={name} onChange={(e) => setName(e.target.value)} aria-label="Name" />
        <Input value={user?.email || ""} disabled aria-label="Email" />
        <Button onClick={saveProfile}>{saved ? "Saved" : "Save profile"}</Button>
      </Section>

      <Section title="Theme">
        <div className="flex gap-2">
          {(["light", "dark", "system"] as Theme[]).map((t) => (
            <button key={t} onClick={() => { setTheme(t); savePrefs({ theme: t }); }} className={cn("flex-1 rounded-lg border px-3 py-2 text-sm capitalize", theme === t ? "border-brand bg-brand/10 text-brand" : "border-line hover:bg-surface2")}>{t}</button>
          ))}
        </div>
      </Section>

      <Section title="Language">
        <label className="block text-xs text-muted">Answer language</label>
        <Select value={prefs.language_override || ""} onChange={(e) => savePrefs({ language_override: e.target.value as Lang | "" })} aria-label="Answer language">
          <option value="">Automatic — match each question (recommended)</option>
          <option value="en">Always English</option>
          <option value="hi">Always हिन्दी (Devanagari)</option>
          <option value="hinglish">Always Hinglish (Roman script)</option>
        </Select>
      </Section>

      <Section title="Voice">
        <label className="block text-xs text-muted">Browser speech recognition language (used only when server speech-to-text is not configured)</label>
        <Select value={prefs.voice_lang || "en-IN"} onChange={(e) => savePrefs({ voice_lang: e.target.value })} aria-label="Voice language">
          <option value="en-IN">English (India) — also works for most Hinglish</option>
          <option value="hi-IN">हिन्दी (India)</option>
          <option value="en-US">English (US)</option>
        </Select>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={prefs.tts_enabled !== false} onChange={(e) => savePrefs({ tts_enabled: e.target.checked })} className="accent-[rgb(var(--brand))]" />Show “Listen” button on answers</label>
        <label className="block text-xs text-muted">Playback speed: {prefs.tts_rate || 1}×</label>
        <input type="range" min={0.6} max={1.6} step={0.1} value={prefs.tts_rate || 1} onChange={(e) => savePrefs({ tts_rate: Number(e.target.value) })} className="w-full accent-[rgb(var(--brand))]" aria-label="Playback speed" />
      </Section>

      <Section title="Data & privacy">
        <p className="text-sm text-muted">Your documents, extracted text, embeddings and chats are stored under your account only and are never visible to other users. Deleting a document removes its file, vectors and insights. Document text is sent to the configured AI provider only to answer your questions.</p>
        <Button variant="danger" onClick={() => setDel(true)}>Delete account and all data</Button>
      </Section>

      <Modal open={del} onClose={() => setDel(false)} title="Delete account?">
        <p className="mb-3 text-sm text-muted">This permanently deletes every document, conversation and insight. Type <b>DELETE</b> to confirm.</p>
        <Input value={confirm} onChange={(e) => setConfirm(e.target.value)} aria-label="Type DELETE" />
        <div className="mt-4 flex justify-end gap-2">
          <Button variant="secondary" onClick={() => setDel(false)}>Cancel</Button>
          <Button variant="danger" disabled={confirm !== "DELETE"} onClick={deleteAccount}>Delete everything</Button>
        </div>
      </Modal>
    </div>
  );
}

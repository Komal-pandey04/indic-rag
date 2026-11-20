"use client";
import { useEffect, useState } from "react";

type Mode = "light" | "dark" | "system";
const apply = (m: Mode) => {
  const dark = m === "dark" || (m === "system" && matchMedia("(prefers-color-scheme: dark)").matches);
  document.documentElement.dataset.theme = dark ? "dark" : "light";
};

export default function ThemeToggle() {
  const [mode, setMode] = useState<Mode>("system");
  useEffect(() => {
    let m: Mode = "system";
    try { m = (localStorage.getItem("indicrag.theme") as Mode) || "system"; } catch {}
    setMode(m);
    const mq = matchMedia("(prefers-color-scheme: dark)");
    const on = () => { try { if ((localStorage.getItem("indicrag.theme") || "system") === "system") apply("system"); } catch {} };
    mq.addEventListener("change", on); return () => mq.removeEventListener("change", on);
  }, []);
  const pick = (m: Mode) => { setMode(m); apply(m); try { localStorage.setItem("indicrag.theme", m); } catch {} };
  const opt = (m: Mode, label: string, icon: string) => (
    <button key={m} onClick={() => pick(m)} aria-pressed={mode === m} aria-label={`${label} theme`} title={`${label} theme`}
      className={`h-8 flex-1 rounded-md text-sm ${mode === m ? "bg-brand text-brand-ink" : "text-muted hover:bg-subtle"}`}>{icon}</button>
  );
  return <div role="group" aria-label="Theme" className="flex gap-1 rounded-lg border border-line bg-surface p-1">
    {opt("light", "Light", "☀️")}{opt("system", "System", "🖥️")}{opt("dark", "Dark", "🌙")}</div>;
}

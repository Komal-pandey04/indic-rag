import clsx, { type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export const cn = (...v: ClassValue[]) => twMerge(clsx(v));

export function formatBytes(n: number): string {
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
  return `${(n / 1024 / 1024).toFixed(1)} MB`;
}

export function formatDate(iso: string | null | undefined): string {
  if (!iso) return "—";
  return new Date(iso).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });
}

export const HL_BG: Record<string, string> = {
  yellow: "rgba(250, 204, 21, 0.42)",
  red: "rgba(239, 68, 68, 0.36)",
  blue: "rgba(59, 130, 246, 0.36)",
  green: "rgba(34, 197, 94, 0.38)",
};

export const LANG_LABEL: Record<string, string> = { en: "English", hi: "हिन्दी", hinglish: "Hinglish" };

/** Remove markdown/citation markers before sending text to speech synthesis. */
export function plainForSpeech(md: string): string {
  return md.replace(/\[S\d+\]/g, "").replace(/[*_`#>|]/g, " ").replace(/\s+/g, " ").trim();
}

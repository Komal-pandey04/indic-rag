import Link from "next/link";

const FEATURES = [
  ["🔎", "Four retrieval methods", "TF-IDF, BM25, character n-grams and multilingual dense search, fused by RRF and compared side by side."],
  ["✅", "Evidence first", "Citations are validated. If the documents do not support an answer, it says so instead of guessing."],
  ["🗣️", "Voice and 3 languages", "Ask in English, Hindi or Hinglish (typos are fine), by keyboard or microphone, and listen to any answer."],
];

export default function Home() {
  return (
    <div className="mx-auto max-w-4xl space-y-10 px-6 py-12">
      <header className="space-y-4">
        <span className="inline-block rounded-full bg-brand-soft px-3 py-1 text-xs font-semibold text-brand">Bennett University · Policy assistant</span>
        <h1 className="text-4xl font-bold tracking-tight sm:text-5xl">Ask in your language.<br /><span className="text-brand">Get answers backed by official evidence.</span></h1>
        <p className="max-w-2xl text-lg text-muted">University policies live in many PDFs. IndicRAG-QA finds the right pages, answers only from that evidence with document and page citations, and tells you when it cannot find support.</p>
        <Link href="/chat" className="inline-block rounded-xl bg-brand px-6 py-3 font-semibold text-brand-ink no-underline shadow-card hover:opacity-90">Start chatting →</Link>
      </header>
      <ul className="grid gap-4 sm:grid-cols-3">
        {FEATURES.map(([i, t, d]) => (
          <li key={t} className="rounded-2xl border border-line bg-surface p-5 shadow-card">
            <p className="text-2xl" aria-hidden>{i}</p><p className="mt-2 font-semibold">{t}</p><p className="mt-1 text-sm text-muted">{d}</p>
          </li>))}
      </ul>
    </div>
  );
}

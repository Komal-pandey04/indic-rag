"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { BookOpenText } from "lucide-react";
import { useAuth } from "@/lib/auth";
import { Button, Card, ErrorText, Input } from "@/components/ui";

export default function AuthForm({ mode }: { mode: "login" | "register" }) {
  const { login, register } = useAuth();
  const router = useRouter();
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      if (mode === "login") await login(email, password);
      else await register(email, password, name);
      router.replace("/dashboard");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="flex min-h-screen items-center justify-center p-4">
      <Card className="w-full max-w-sm p-6">
        <div className="mb-5 flex items-center gap-2">
          <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-brand text-white"><BookOpenText className="h-5 w-5" /></span>
          <div>
            <h1 className="text-lg font-semibold leading-tight">IndiGRAG</h1>
            <p className="text-xs text-muted">English · हिन्दी · Hinglish</p>
          </div>
        </div>
        <form onSubmit={submit} className="space-y-3">
          {mode === "register" && <Input placeholder="Name" value={name} onChange={(e) => setName(e.target.value)} autoComplete="name" />}
          <Input type="email" required placeholder="Email" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="email" />
          <Input type="password" required minLength={mode === "register" ? 8 : 1} placeholder={mode === "register" ? "Password (min 8 characters)" : "Password"} value={password} onChange={(e) => setPassword(e.target.value)} autoComplete={mode === "login" ? "current-password" : "new-password"} />
          <ErrorText>{error}</ErrorText>
          <Button type="submit" className="w-full" loading={busy}>{mode === "login" ? "Log in" : "Create account"}</Button>
        </form>
        <p className="mt-4 text-center text-sm text-muted">
          {mode === "login" ? (
            <>New here? <Link href="/register" className="text-brand">Create an account</Link></>
          ) : (
            <>Already registered? <Link href="/login" className="text-brand">Log in</Link></>
          )}
        </p>
      </Card>
    </main>
  );
}

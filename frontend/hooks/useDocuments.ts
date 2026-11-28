"use client";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import type { Doc } from "@/types";

/** Lists documents and polls every 2s while any of them is still being processed. */
export function useDocuments() {
  return useQuery({
    queryKey: ["documents"],
    queryFn: () => api<Doc[]>("/api/documents"),
    refetchInterval: (q) => (q.state.data?.some((d) => d.status === "processing" || d.status === "uploading") ? 2000 : false),
  });
}

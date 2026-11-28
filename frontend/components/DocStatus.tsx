import { AlertTriangle, CheckCircle2, Loader2, UploadCloud } from "lucide-react";
import { Badge } from "@/components/ui";
import type { Doc } from "@/types";

export default function DocStatus({ doc }: { doc: Doc }) {
  switch (doc.status) {
    case "indexed":
      return <Badge tone="green"><CheckCircle2 className="h-3 w-3" />Indexed</Badge>;
    case "failed":
      return <Badge tone="red" title={doc.error || undefined}><AlertTriangle className="h-3 w-3" />Failed</Badge>;
    case "uploading":
      return <Badge tone="amber"><UploadCloud className="h-3 w-3" />Uploading</Badge>;
    default:
      return <Badge tone="blue"><Loader2 className="h-3 w-3 animate-spin" />Processing {Math.round((doc.progress || 0) * 100)}%</Badge>;
  }
}

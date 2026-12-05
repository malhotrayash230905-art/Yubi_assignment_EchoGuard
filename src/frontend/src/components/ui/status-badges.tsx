import { Badge } from "@/components/ui/badge";
import type { AuditStatus, ConsentStatus, Severity, SourceType } from "@/types/api";

export function SeverityBadge({ severity }: { severity: Severity | null }) {
  if (!severity) {
    return <Badge variant="neutral">None</Badge>;
  }
  const labels: Record<Severity, string> = {
    critical: "Critical",
    high: "High",
    medium: "Medium",
    low: "Low",
  };
  return <Badge variant={severity}>{labels[severity]}</Badge>;
}

export function AuditStatusBadge({ status }: { status: AuditStatus }) {
  if (status === "clean") return <Badge variant="clean">Clean</Badge>;
  if (status === "flagged") return <Badge variant="critical">Flagged</Badge>;
  return <Badge variant="error">Processing Error</Badge>;
}

export function ConsentBadge({ status }: { status: ConsentStatus }) {
  if (status === "granted") return <Badge variant="clean">Granted</Badge>;
  if (status === "denied") return <Badge variant="critical">Denied</Badge>;
  if (status === "missing") return <Badge variant="medium">Missing</Badge>;
  return <Badge variant="neutral">Unknown</Badge>;
}

export function SourceBadge({ source }: { source: SourceType }) {
  if (source === "upload") return <Badge variant="primary">Uploaded Batch</Badge>;
  if (source === "sample") return <Badge variant="neutral">Synthetic Sample</Badge>;
  return <Badge variant="low">Benchmark</Badge>;
}

export type SpeakerRole = "customer" | "agent";
export type ConsentStatus = "granted" | "denied" | "missing" | "unknown";
export type Severity = "critical" | "high" | "medium" | "low";
export type AuditStatus = "clean" | "flagged" | "processing_error";
export type SourceType = "upload" | "sample" | "benchmark";

export interface RuleMetadata {
  rule_id: string;
  name: string;
  description: string;
  severity: Severity;
  weight: number;
  category: string;
  enabled: boolean;
}

export interface FindingRecord {
  rule_id: string;
  rule_name: string;
  severity: Severity;
  turn_id: string;
  evidence: string;
  explanation: string;
}

export interface RedactedMessage {
  turn_id: string;
  speaker: SpeakerRole;
  text: string;
  timestamp: string;
  is_flagged: boolean;
}

export interface ToolEvent {
  tool_name: string;
  outcome: string;
  timestamp: string;
  metadata: Record<string, unknown>;
}

export interface IngestionLineError {
  line_number: number;
  call_id: string | null;
  error_type: string;
  message: string;
}

export interface AuditRunSummary {
  run_id: string;
  filename: string;
  source_type: SourceType;
  status: "completed" | "completed_with_errors" | "failed";
  total_calls: number;
  clean_calls: number;
  flagged_calls: number;
  error_calls: number;
  duplicate_calls: number;
  total_findings: number;
  critical_findings: number;
  avg_latency_ms: number;
  processing_time_ms: number;
  created_at: string;
}

export interface AuditUploadResponse {
  run: AuditRunSummary;
  errors: IngestionLineError[];
}

export interface CallListItem {
  run_id: string;
  source_type: SourceType;
  call_id: string;
  agent_id: string;
  started_at: string;
  consent_status: ConsentStatus;
  audit_status: AuditStatus;
  risk_score: number;
  max_severity: Severity | null;
  finding_count: number;
  latency_ms: number;
  error_message: string | null;
}

export interface PaginatedCallsResponse {
  items: CallListItem[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
  available_agents: string[];
}

export interface CallDetailResponse {
  run_id: string;
  source_type: SourceType;
  call_id: string;
  agent_id: string;
  started_at: string;
  consent_status: ConsentStatus;
  audit_status: AuditStatus;
  risk_score: number;
  max_severity: Severity | null;
  latency_ms: number;
  error_message: string | null;
  messages: RedactedMessage[];
  findings: FindingRecord[];
  tool_events: ToolEvent[];
  severity_breakdown: Record<Severity, number>;
}

export interface TrendPoint {
  date: string;
  total_calls: number;
  flagged_calls: number;
  clean_calls: number;
  critical_findings: number;
}

export interface SeverityCount {
  severity: Severity;
  count: number;
}

export interface RuleTriggerStat {
  rule_id: string;
  rule_name: string;
  severity: Severity;
  count: number;
}

export interface RecentIncident {
  run_id: string;
  call_id: string;
  agent_id: string;
  started_at: string;
  risk_score: number;
  max_severity: Severity | null;
  top_rule_name: string;
  top_explanation: string;
}

export interface DashboardSummaryResponse {
  total_calls: number;
  clean_calls: number;
  flagged_calls: number;
  error_calls: number;
  critical_violations: number;
  flagged_percentage: number;
  avg_processing_latency_ms: number;
  safety_trend: TrendPoint[];
  severity_distribution: SeverityCount[];
  top_triggered_rules: RuleTriggerStat[];
  recent_critical_incidents: RecentIncident[];
  source_breakdown: Record<string, number>;
  active_run_id: string | null;
}

export interface BenchmarkEnvironment {
  python_version: string;
  os: string;
  os_release: string;
  machine: string;
  processor: string;
  cpu_count: number | null;
  dataset_size: number;
  random_seed: number;
}

export interface BenchmarkMetrics {
  total_calls_processed: number;
  clean_calls: number;
  flagged_calls: number;
  error_calls: number;
  total_findings: number;
  total_processing_time_seconds: number;
  calls_per_second: number;
  latency_p50_ms: number;
  latency_p95_ms: number;
  latency_p99_ms: number;
  peak_python_memory_mb: number | null;
}

export interface BenchmarkReportResponse {
  status: "available" | "not_run";
  generated_at: string | null;
  environment: BenchmarkEnvironment | null;
  metrics: BenchmarkMetrics | null;
  rule_breakdown: Record<string, number>;
  notes: string;
}

export interface HealthResponse {
  status: "ok";
  service: string;
  version: string;
  database_connected: boolean;
  wal_mode: string;
  registered_rules: number;
}

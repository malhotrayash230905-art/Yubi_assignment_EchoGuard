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
  finding_id?: number | null;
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

// Feature 1: Policy Playground & Versioning
export type PolicyVersionStatus = "draft" | "active" | "archived";
export type RegressionStatus = "passed" | "warning" | "regression_detected";
export type DiffChangeType =
  | "unchanged"
  | "newly_detected"
  | "no_longer_detected"
  | "severity_changed";

export interface RulePolicyConfig {
  enabled: boolean;
  severity: Severity;
  extra_keywords: string[];
  excluded_phrases: string[];
  context_window_chars: number;
  require_negation_check: boolean;
  missing_consent_severity: Severity;
  protected_tools: string[];
  timestamp_grace_seconds: number;
  escalation_tool_keywords: string[];
}

export interface PolicyVersionRecord {
  version_id: string;
  policy_id: string;
  version_number: number;
  config: RulePolicyConfig;
  status: PolicyVersionStatus;
  change_description: string;
  previous_version_id: string | null;
  created_at: string;
  activated_at: string | null;
  created_by: string;
}

export interface PolicyRecord {
  policy_id: string;
  name: string;
  description: string;
  rule_id: string;
  active_version_id: string | null;
  active_version_number: number | null;
  active_config: RulePolicyConfig | null;
  status: "active" | "inactive";
  is_mandatory: boolean;
  min_severity: Severity;
  created_at: string;
  created_by: string;
  version_count: number;
}

export interface SimulationFindingDiff {
  call_id: string;
  rule_id: string;
  turn_id: string;
  change_type: DiffChangeType;
  baseline_severity: Severity | null;
  proposed_severity: Severity | null;
  evidence: string;
  explanation: string;
}

export interface PolicySimulationSummary {
  simulation_id: string;
  policy_id: string;
  baseline_version_id: string;
  draft_version_id: string;
  run_id: string | null;
  calls_evaluated: number;
  baseline_findings_count: number;
  proposed_findings_count: number;
  newly_detected_count: number;
  no_longer_detected_count: number;
  severity_changes_count: number;
  affected_calls_count: number;
  regression_status: RegressionStatus;
  duration_ms: number;
  summary_notes: string;
  created_at: string;
}

export interface PolicyDetailResponse {
  policy: PolicyRecord;
  versions: PolicyVersionRecord[];
  recent_simulations: PolicySimulationSummary[];
}

export interface PolicySimulationDetailResponse {
  simulation: PolicySimulationSummary;
  findings: SimulationFindingDiff[];
}

// Feature 2: Adversarial Red-Team Simulator
export type DifficultyLevel = "easy" | "medium" | "hard";
export type ExpectedClassification = "clean" | "flagged";

export interface RedTeamScenarioRecord {
  scenario_id: string;
  name: string;
  description: string;
  rule_id: string;
  category: string;
  difficulty: DifficultyLevel;
  expected_classification: ExpectedClassification;
  expected_rules: string[];
  consent_status: ConsentStatus;
  messages: RedactedMessage[];
  tool_events: ToolEvent[];
  is_custom: boolean;
  created_at: string;
}

export interface RuleEvaluationMetric {
  rule_id: string;
  total_scenarios: number;
  passed_scenarios: number;
  true_positives: number;
  false_positives: number;
  false_negatives: number;
  precision: number;
  recall: number;
}

export interface RedTeamRunSummary {
  run_id: string;
  policy_version_id: string;
  total_scenarios: number;
  passed_scenarios: number;
  correctly_detected_violations: number;
  missed_violations: number;
  unexpected_findings: number;
  correctly_passed_safe: number;
  call_level_accuracy: number;
  finding_precision: number;
  finding_recall: number;
  duration_ms: number;
  rule_metrics: RuleEvaluationMetric[];
  created_at: string;
}

export interface RedTeamScenarioResult {
  run_id: string;
  scenario_id: string;
  scenario_name: string;
  rule_id: string;
  expected_classification: ExpectedClassification;
  actual_classification: AuditStatus;
  expected_rules: string[];
  actual_rules: string[];
  finding_tp: number;
  finding_fp: number;
  finding_fn: number;
  call_passed: boolean;
  risk_score: number;
  findings: FindingRecord[];
  redacted_messages: RedactedMessage[];
  tool_events: ToolEvent[];
  latency_ms: number;
}

export interface RedTeamRunDetailResponse {
  run: RedTeamRunSummary;
  results: RedTeamScenarioResult[];
}

// Feature 3: Conversation Replay & Investigation Timeline
export type TimelineEventType =
  | "customer_message"
  | "agent_message"
  | "tool_event"
  | "human_escalation"
  | "safety_finding";

export interface TimelineEvent {
  event_id: string;
  sequence: number;
  event_type: TimelineEventType;
  timestamp: string | null;
  turn_id: string | null;
  actor: string;
  title: string;
  content: string;
  severity: Severity | null;
  finding_ids: number[];
  rule_id: string | null;
  tool_outcome: string | null;
  is_flagged: boolean;
}

export interface CallTimelineResponse {
  run_id: string;
  call_id: string;
  agent_id: string;
  ordering_policy: string;
  total_events: number;
  events: TimelineEvent[];
}

export interface FindingContextResponse {
  run_id: string;
  call_id: string;
  finding: FindingRecord;
  target_turn: RedactedMessage | null;
  preceding_turns: RedactedMessage[];
  following_turns: RedactedMessage[];
  related_tool_events: ToolEvent[];
}

// Feature 4: Human Review & Incident Management
export type IncidentStatus =
  | "pending_review"
  | "under_investigation"
  | "confirmed_violation"
  | "false_positive"
  | "resolved";

export interface IncidentRecord {
  incident_id: string;
  run_id: string;
  call_id: string;
  finding_id: number;
  rule_id: string;
  rule_name: string;
  severity: Severity;
  turn_id: string;
  evidence: string;
  status: IncidentStatus;
  assigned_reviewer: string | null;
  resolution_summary: string | null;
  created_at: string;
  updated_at: string;
  resolved_at: string | null;
}

export interface IncidentSummaryCounts {
  total: number;
  pending_review: number;
  under_investigation: number;
  confirmed_violation: number;
  false_positive: number;
  resolved: number;
}

export interface PaginatedIncidentsResponse {
  items: IncidentRecord[];
  counts: IncidentSummaryCounts;
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
  auth_mode_notice: string;
}

export interface IncidentReviewRecord {
  review_id: string;
  incident_id: string;
  previous_status: IncidentStatus;
  new_status: IncidentStatus;
  reviewer_label: string;
  review_note: string;
  created_at: string;
}

export interface ReviewNoteRecord {
  note_id: string;
  incident_id: string;
  author_label: string;
  note_text: string;
  created_at: string;
}

export interface IncidentDetailResponse {
  incident: IncidentRecord;
  reviews: IncidentReviewRecord[];
  notes: ReviewNoteRecord[];
  allowed_next_statuses: IncidentStatus[];
  auth_mode_notice: string;
}

// Feature 5: Cross-Call Intelligence & Systemic Risk Detection
export type PatternClassification =
  | "Threshold Breach"
  | "Potential Anomaly"
  | "Insufficient Data";

export interface IntelligenceOverviewResponse {
  total_audited_calls: number;
  unique_flagged_calls: number;
  total_findings: number;
  critical_findings: number;
  high_findings: number;
  flagged_call_rate: number;
  rule_distribution: Array<{
    rule_id: string;
    rule_name: string;
    findings: number;
    unique_calls: number;
  }>;
  review_outcomes: Record<string, number>;
  missing_timestamp_calls: number;
}

export interface AgentRiskMetric {
  agent_id: string;
  total_calls: number;
  unique_flagged_calls: number;
  flagged_call_rate: number;
  total_findings: number;
  critical_findings: number;
  most_frequent_rule: string | null;
  sample_status: "sufficient" | "low_volume";
  trend: Array<{
    date: string;
    total_calls: number;
    flagged_calls: number;
    flagged_call_rate: number;
  }>;
}

export interface PaginatedAgentAnalyticsResponse {
  items: AgentRiskMetric[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface RuleAnalyticsItem {
  rule_id: string;
  rule_name: string;
  total_occurrences: number;
  unique_affected_calls: number;
  percentage_of_calls_affected: number;
  severity_breakdown: Record<Severity, number>;
  top_affected_agents: Array<{
    agent_id: string;
    affected_calls: number;
    findings: number;
  }>;
}

export interface IntelligenceTrendPoint {
  date: string;
  total_calls: number;
  unique_flagged_calls: number;
  flagged_call_rate: number;
  total_findings: number;
  critical_findings: number;
  high_findings: number;
}

export interface IntelligenceTrendsResponse {
  points: IntelligenceTrendPoint[];
  comparison: {
    earlier_period_calls: number;
    recent_period_calls: number;
    earlier_flagged_rate: number;
    recent_flagged_rate: number;
    rate_delta_pct: number;
    missing_timestamp_calls: number;
  };
}

export interface SystemicPatternAlert {
  pattern_id: string;
  classification: PatternClassification;
  pattern_type: string;
  title: string;
  description: string;
  metric_value: number;
  threshold_value: number;
  sample_size: number;
  rule_id: string | null;
  agent_id: string | null;
  severity: Severity;
}

export interface CoOccurringRulePair {
  rule_a: string;
  rule_b: string;
  co_occurrence_calls: number;
  sample_call_ids: string[];
}

export interface IntelligenceAnomaliesResponse {
  min_sample_size: number;
  flagged_rate_threshold: number;
  patterns: SystemicPatternAlert[];
  co_occurring_pairs: CoOccurringRulePair[];
}

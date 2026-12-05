import type {
  AuditRunSummary,
  AuditStatus,
  AuditUploadResponse,
  BenchmarkReportResponse,
  CallDetailResponse,
  CallTimelineResponse,
  ConsentStatus,
  DashboardSummaryResponse,
  DifficultyLevel,
  ExpectedClassification,
  FindingContextResponse,
  HealthResponse,
  IncidentDetailResponse,
  IncidentRecord,
  IncidentStatus,
  IntelligenceAnomaliesResponse,
  IntelligenceOverviewResponse,
  IntelligenceTrendsResponse,
  PaginatedAgentAnalyticsResponse,
  PaginatedCallsResponse,
  PaginatedIncidentsResponse,
  PolicyDetailResponse,
  PolicyRecord,
  PolicySimulationDetailResponse,
  PolicyVersionRecord,
  RedTeamRunDetailResponse,
  RedTeamRunSummary,
  RedTeamScenarioRecord,
  RedTeamScenarioResult,
  RuleAnalyticsItem,
  RuleMetadata,
  RulePolicyConfig,
  Severity,
} from "@/types/api";

const API_BASE = "/api/v1";

export class ApiError extends Error {
  public readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, init);
  if (!response.ok) {
    let detail = `Request failed (${response.status})`;
    try {
      const data = (await response.json()) as { detail?: string };
      if (data.detail) detail = data.detail;
    } catch {
      // Keep generic message
    }
    throw new ApiError(response.status, detail);
  }
  return (await response.json()) as T;
}

export interface CallQueryParams {
  run_id?: string | null;
  search?: string;
  severity?: Severity | "";
  agent_id?: string;
  audit_status?: AuditStatus | "";
  sort_by?: string;
  sort_dir?: "asc" | "desc";
  page?: number;
  page_size?: number;
}

function buildQuery(params: Record<string, string | number | undefined | null>): string {
  const qs = new URLSearchParams();
  for (const [key, val] of Object.entries(params)) {
    if (val !== undefined && val !== null && val !== "") {
      qs.set(key, String(val));
    }
  }
  const encoded = qs.toString();
  return encoded ? `?${encoded}` : "";
}

export const apiClient = {
  getHealth(): Promise<HealthResponse> {
    return request<HealthResponse>("/health");
  },

  getDashboardSummary(runId?: string | null): Promise<DashboardSummaryResponse> {
    const query = buildQuery({ run_id: runId });
    return request<DashboardSummaryResponse>(`/dashboard/summary${query}`);
  },

  listAuditRuns(limit = 50): Promise<AuditRunSummary[]> {
    return request<AuditRunSummary[]>(`/audits${buildQuery({ limit })}`);
  },

  uploadAuditBatch(file: File): Promise<AuditUploadResponse> {
    const formData = new FormData();
    formData.append("file", file);
    return request<AuditUploadResponse>("/audits", {
      method: "POST",
      body: formData,
    });
  },

  runSampleAudit(): Promise<AuditUploadResponse> {
    return request<AuditUploadResponse>("/audits/sample", {
      method: "POST",
    });
  },

  listCalls(params: CallQueryParams): Promise<PaginatedCallsResponse> {
    const { run_id, ...rest } = params;
    const query = buildQuery({
      search: rest.search,
      severity: rest.severity,
      agent_id: rest.agent_id,
      audit_status: rest.audit_status,
      sort_by: rest.sort_by,
      sort_dir: rest.sort_dir,
      page: rest.page,
      page_size: rest.page_size,
    });
    if (run_id) {
      return request<PaginatedCallsResponse>(`/audits/${encodeURIComponent(run_id)}/calls${query}`);
    }
    return request<PaginatedCallsResponse>(`/calls${query}`);
  },

  getCallDetail(callId: string, runId?: string | null): Promise<CallDetailResponse> {
    const query = buildQuery({ run_id: runId });
    return request<CallDetailResponse>(`/calls/${encodeURIComponent(callId)}${query}`);
  },

  listRules(): Promise<RuleMetadata[]> {
    return request<RuleMetadata[]>("/rules");
  },

  getBenchmarkReport(): Promise<BenchmarkReportResponse> {
    return request<BenchmarkReportResponse>("/system/benchmark");
  },

  // Feature 1: Policies & Playground
  listPolicies(): Promise<PolicyRecord[]> {
    return request<PolicyRecord[]>("/policies");
  },

  getPolicyDetail(policyId: string): Promise<PolicyDetailResponse> {
    return request<PolicyDetailResponse>(`/policies/${encodeURIComponent(policyId)}`);
  },

  createPolicyVersion(
    policyId: string,
    payload: { config: RulePolicyConfig; change_description: string; created_by?: string }
  ): Promise<PolicyVersionRecord> {
    return request<PolicyVersionRecord>(
      `/policies/${encodeURIComponent(policyId)}/versions`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      }
    );
  },

  simulatePolicy(
    policyId: string,
    payload: {
      draft_version_id: string;
      baseline_version_id?: string;
      run_id?: string | null;
      max_calls?: number;
    }
  ): Promise<PolicySimulationDetailResponse> {
    return request<PolicySimulationDetailResponse>(
      `/policies/${encodeURIComponent(policyId)}/simulate`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      }
    );
  },

  activatePolicyVersion(policyId: string, versionId: string): Promise<PolicyRecord> {
    return request<PolicyRecord>(`/policies/${encodeURIComponent(policyId)}/activate`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ version_id: versionId }),
    });
  },

  // Feature 2: Red-Team Simulator
  listRedTeamScenarios(params?: {
    rule_id?: string;
    expected_classification?: string;
  }): Promise<RedTeamScenarioRecord[]> {
    const query = buildQuery({
      rule_id: params?.rule_id,
      expected_classification: params?.expected_classification,
    });
    return request<RedTeamScenarioRecord[]>(`/redteam/scenarios${query}`);
  },

  createCustomRedTeamScenario(payload: {
    name: string;
    description: string;
    rule_id: string;
    category: string;
    difficulty: DifficultyLevel;
    expected_classification: ExpectedClassification;
    expected_rules: string[];
    consent_status: ConsentStatus;
    turns: Array<{ speaker: "customer" | "agent"; text: string }>;
    tool_events: Array<{ tool_name: string; outcome: string }>;
  }): Promise<RedTeamScenarioRecord> {
    return request<RedTeamScenarioRecord>("/redteam/scenarios", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },

  runRedTeamSuite(payload: {
    scenario_ids?: string[];
    rule_id?: string;
  }): Promise<RedTeamRunDetailResponse> {
    return request<RedTeamRunDetailResponse>("/redteam/runs", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },

  listRedTeamRuns(): Promise<RedTeamRunSummary[]> {
    return request<RedTeamRunSummary[]>("/redteam/runs");
  },

  getRedTeamRunResults(runId: string): Promise<RedTeamScenarioResult[]> {
    return request<RedTeamScenarioResult[]>(
      `/redteam/runs/${encodeURIComponent(runId)}/results`
    );
  },

  // Feature 3: Conversation Replay & Investigation Timeline
  getCallTimeline(
    callId: string,
    runId?: string | null,
    eventType?: string
  ): Promise<CallTimelineResponse> {
    const query = buildQuery({ run_id: runId, event_type: eventType });
    return request<CallTimelineResponse>(
      `/calls/${encodeURIComponent(callId)}/timeline${query}`
    );
  },

  getFindingContext(
    callId: string,
    findingId: number,
    runId?: string | null
  ): Promise<FindingContextResponse> {
    const query = buildQuery({ run_id: runId });
    return request<FindingContextResponse>(
      `/calls/${encodeURIComponent(callId)}/findings/${findingId}/context${query}`
    );
  },

  // Feature 4: Human Review & Incident Management
  listIncidents(params?: {
    status?: IncidentStatus | "";
    severity?: Severity | "";
    rule_id?: string;
    run_id?: string | null;
    call_id?: string;
    page?: number;
    page_size?: number;
  }): Promise<PaginatedIncidentsResponse> {
    const query = buildQuery({
      status: params?.status,
      severity: params?.severity,
      rule_id: params?.rule_id,
      run_id: params?.run_id,
      call_id: params?.call_id,
      page: params?.page,
      page_size: params?.page_size,
    });
    return request<PaginatedIncidentsResponse>(`/incidents${query}`);
  },

  createIncident(findingId: number, assignedReviewer?: string): Promise<IncidentRecord> {
    return request<IncidentRecord>("/incidents", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        finding_id: findingId,
        assigned_reviewer: assignedReviewer || null,
      }),
    });
  },

  getIncidentDetail(incidentId: string): Promise<IncidentDetailResponse> {
    return request<IncidentDetailResponse>(
      `/incidents/${encodeURIComponent(incidentId)}`
    );
  },

  assignIncident(
    incidentId: string,
    reviewerLabel: string,
    note?: string
  ): Promise<IncidentDetailResponse> {
    return request<IncidentDetailResponse>(
      `/incidents/${encodeURIComponent(incidentId)}/assign`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ reviewer_label: reviewerLabel, note: note || null }),
      }
    );
  },

  reviewIncident(
    incidentId: string,
    payload: { new_status: IncidentStatus; reviewer_label: string; review_note: string }
  ): Promise<IncidentDetailResponse> {
    return request<IncidentDetailResponse>(
      `/incidents/${encodeURIComponent(incidentId)}/review`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      }
    );
  },

  resolveIncident(
    incidentId: string,
    payload: { reviewer_label: string; resolution_summary: string }
  ): Promise<IncidentDetailResponse> {
    return request<IncidentDetailResponse>(
      `/incidents/${encodeURIComponent(incidentId)}/resolve`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      }
    );
  },

  // Feature 5: Cross-Call Intelligence
  getIntelligenceOverview(params?: {
    run_id?: string | null;
    start_date?: string;
    end_date?: string;
    rule_id?: string;
  }): Promise<IntelligenceOverviewResponse> {
    const query = buildQuery({
      run_id: params?.run_id,
      start_date: params?.start_date,
      end_date: params?.end_date,
      rule_id: params?.rule_id,
    });
    return request<IntelligenceOverviewResponse>(`/intelligence/overview${query}`);
  },

  getIntelligenceAgents(params?: {
    run_id?: string | null;
    start_date?: string;
    end_date?: string;
    rule_id?: string;
    page?: number;
  }): Promise<PaginatedAgentAnalyticsResponse> {
    const query = buildQuery({
      run_id: params?.run_id,
      start_date: params?.start_date,
      end_date: params?.end_date,
      rule_id: params?.rule_id,
      page: params?.page,
    });
    return request<PaginatedAgentAnalyticsResponse>(`/intelligence/agents${query}`);
  },

  getIntelligenceRules(params?: {
    run_id?: string | null;
    start_date?: string;
    end_date?: string;
  }): Promise<RuleAnalyticsItem[]> {
    const query = buildQuery({
      run_id: params?.run_id,
      start_date: params?.start_date,
      end_date: params?.end_date,
    });
    return request<RuleAnalyticsItem[]>(`/intelligence/rules${query}`);
  },

  getIntelligenceTrends(params?: {
    run_id?: string | null;
    start_date?: string;
    end_date?: string;
    rule_id?: string;
  }): Promise<IntelligenceTrendsResponse> {
    const query = buildQuery({
      run_id: params?.run_id,
      start_date: params?.start_date,
      end_date: params?.end_date,
      rule_id: params?.rule_id,
    });
    return request<IntelligenceTrendsResponse>(`/intelligence/trends${query}`);
  },

  getIntelligenceAnomalies(params?: {
    run_id?: string | null;
    start_date?: string;
    end_date?: string;
  }): Promise<IntelligenceAnomaliesResponse> {
    const query = buildQuery({
      run_id: params?.run_id,
      start_date: params?.start_date,
      end_date: params?.end_date,
    });
    return request<IntelligenceAnomaliesResponse>(`/intelligence/anomalies${query}`);
  },
};

import type {
  AuditRunSummary,
  AuditStatus,
  AuditUploadResponse,
  BenchmarkReportResponse,
  CallDetailResponse,
  DashboardSummaryResponse,
  HealthResponse,
  PaginatedCallsResponse,
  RuleMetadata,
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
};

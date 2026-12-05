import React from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import {
  ArrowDown,
  ArrowUp,
  ArrowUpDown,
  ChevronLeft,
  ChevronRight,
  FilterX,
  Search,
} from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import {
  AuditStatusBadge,
  ConsentBadge,
  SeverityBadge,
  SourceBadge,
} from "@/components/ui/status-badges";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { apiClient } from "@/lib/api";
import { formatDateTime } from "@/lib/utils";
import type { AuditStatus, PaginatedCallsResponse, Severity } from "@/types/api";

interface InvestigationsPageProps {
  selectedRunId: string;
  refreshToken: number;
}

type SortField =
  | "started_at"
  | "call_id"
  | "agent_id"
  | "audit_status"
  | "finding_count"
  | "risk_score"
  | "latency_ms";

export function InvestigationsPage({
  selectedRunId,
  refreshToken,
}: InvestigationsPageProps) {
  const [searchParams, setSearchParams] = useSearchParams();
  const navigate = useNavigate();

  const [searchInput, setSearchInput] = React.useState(searchParams.get("search") ?? "");
  const [debouncedSearch, setDebouncedSearch] = React.useState(searchInput);
  const [severity, setSeverity] = React.useState<Severity | "">(
    (searchParams.get("severity") as Severity | null) ?? ""
  );
  const [agentId, setAgentId] = React.useState(searchParams.get("agent_id") ?? "");
  const [auditStatus, setAuditStatus] = React.useState<AuditStatus | "">(
    (searchParams.get("audit_status") as AuditStatus | null) ?? ""
  );
  const [sortBy, setSortBy] = React.useState<SortField>("started_at");
  const [sortDir, setSortDir] = React.useState<"asc" | "desc">("desc");
  const [page, setPage] = React.useState(1);
  const [pageSize, setPageSize] = React.useState(15);

  const [data, setData] = React.useState<PaginatedCallsResponse | null>(null);
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);

  React.useEffect(() => {
    const timer = window.setTimeout(() => {
      setDebouncedSearch(searchInput);
      setPage(1);
    }, 220);
    return () => window.clearTimeout(timer);
  }, [searchInput]);

  React.useEffect(() => {
    setPage(1);
  }, [selectedRunId]);

  const fetchCalls = React.useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await apiClient.listCalls({
        run_id: selectedRunId || null,
        search: debouncedSearch,
        severity,
        agent_id: agentId,
        audit_status: auditStatus,
        sort_by: sortBy,
        sort_dir: sortDir,
        page,
        page_size: pageSize,
      });
      setData(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load calls.");
    } finally {
      setLoading(false);
    }
  }, [
    selectedRunId,
    debouncedSearch,
    severity,
    agentId,
    auditStatus,
    sortBy,
    sortDir,
    page,
    pageSize,
  ]);

  React.useEffect(() => {
    void fetchCalls();
  }, [fetchCalls, refreshToken]);

  const handleSort = (field: SortField) => {
    if (sortBy === field) {
      setSortDir((prev) => (prev === "asc" ? "desc" : "asc"));
    } else {
      setSortBy(field);
      setSortDir("desc");
    }
    setPage(1);
  };

  const resetFilters = () => {
    setSearchInput("");
    setDebouncedSearch("");
    setSeverity("");
    setAgentId("");
    setAuditStatus("");
    setSearchParams({});
    setPage(1);
  };

  const hasFilters = Boolean(searchInput || severity || agentId || auditStatus);

  const SortIcon = ({ field }: { field: SortField }) => {
    if (sortBy !== field) return <ArrowUpDown className="h-3.5 w-3.5 text-slate-400" />;
    return sortDir === "asc" ? (
      <ArrowUp className="h-3.5 w-3.5 text-blue-600" />
    ) : (
      <ArrowDown className="h-3.5 w-3.5 text-blue-600" />
    );
  };

  return (
    <div className="space-y-4">
      <Card>
        <CardContent className="pt-5">
          <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
            <div className="relative flex-1 max-w-md">
              <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
              <Input
                value={searchInput}
                onChange={(e) => setSearchInput(e.target.value)}
                placeholder="Search call ID, agent, rule, or error..."
                className="pl-9"
              />
            </div>

            <div className="flex flex-wrap items-center gap-2.5">
              <Select
                aria-label="Filter by severity"
                value={severity}
                onChange={(e) => {
                  setSeverity(e.target.value as Severity | "");
                  setPage(1);
                }}
              >
                <option value="">All Severities</option>
                <option value="critical">Critical</option>
                <option value="high">High</option>
                <option value="medium">Medium</option>
                <option value="low">Low</option>
              </Select>

              <Select
                aria-label="Filter by agent"
                value={agentId}
                onChange={(e) => {
                  setAgentId(e.target.value);
                  setPage(1);
                }}
              >
                <option value="">All Agents</option>
                {(data?.available_agents ?? []).map((agent) => (
                  <option key={agent} value={agent}>
                    {agent}
                  </option>
                ))}
              </Select>

              <Select
                aria-label="Filter by audit status"
                value={auditStatus}
                onChange={(e) => {
                  setAuditStatus(e.target.value as AuditStatus | "");
                  setPage(1);
                }}
              >
                <option value="">All Statuses</option>
                <option value="flagged">Flagged</option>
                <option value="clean">Clean</option>
                <option value="processing_error">Processing Error</option>
              </Select>

              {hasFilters && (
                <Button variant="ghost" size="sm" onClick={resetFilters}>
                  <FilterX className="h-3.5 w-3.5" />
                  Clear
                </Button>
              )}
            </div>
          </div>
        </CardContent>
      </Card>

      <Card>
        {loading ? (
          <CardContent className="pt-5 space-y-3">
            {Array.from({ length: 8 }).map((_, idx) => (
              <Skeleton key={idx} className="h-11 w-full" />
            ))}
          </CardContent>
        ) : error ? (
          <CardContent className="py-12 text-center">
            <p className="text-sm font-medium text-rose-600">{error}</p>
            <Button variant="outline" size="sm" className="mt-3" onClick={() => void fetchCalls()}>
              Retry
            </Button>
          </CardContent>
        ) : !data || data.items.length === 0 ? (
          <CardContent className="py-14 text-center">
            <p className="text-sm font-medium text-slate-700">
              No calls match the selected filters.
            </p>
            {hasFilters && (
              <Button variant="outline" size="sm" className="mt-3" onClick={resetFilters}>
                Reset Filters
              </Button>
            )}
          </CardContent>
        ) : (
          <>
            <Table>
              <TableHeader>
                <TableRow className="hover:bg-transparent">
                  <TableHead>
                    <button
                      type="button"
                      className="inline-flex items-center gap-1 font-semibold"
                      onClick={() => handleSort("call_id")}
                    >
                      Call ID <SortIcon field="call_id" />
                    </button>
                  </TableHead>
                  <TableHead>
                    <button
                      type="button"
                      className="inline-flex items-center gap-1 font-semibold"
                      onClick={() => handleSort("agent_id")}
                    >
                      Agent <SortIcon field="agent_id" />
                    </button>
                  </TableHead>
                  <TableHead>Source</TableHead>
                  <TableHead>Consent</TableHead>
                  <TableHead>
                    <button
                      type="button"
                      className="inline-flex items-center gap-1 font-semibold"
                      onClick={() => handleSort("audit_status")}
                    >
                      Status <SortIcon field="audit_status" />
                    </button>
                  </TableHead>
                  <TableHead>Max Severity</TableHead>
                  <TableHead>
                    <button
                      type="button"
                      className="inline-flex items-center gap-1 font-semibold"
                      onClick={() => handleSort("finding_count")}
                    >
                      Findings <SortIcon field="finding_count" />
                    </button>
                  </TableHead>
                  <TableHead>
                    <button
                      type="button"
                      className="inline-flex items-center gap-1 font-semibold"
                      onClick={() => handleSort("risk_score")}
                    >
                      Risk <SortIcon field="risk_score" />
                    </button>
                  </TableHead>
                  <TableHead>
                    <button
                      type="button"
                      className="inline-flex items-center gap-1 font-semibold"
                      onClick={() => handleSort("started_at")}
                    >
                      Started <SortIcon field="started_at" />
                    </button>
                  </TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {data.items.map((item) => (
                  <TableRow
                    key={`${item.run_id}-${item.call_id}`}
                    className="cursor-pointer"
                    onClick={() =>
                      navigate(
                        `/calls/${encodeURIComponent(item.call_id)}?run_id=${encodeURIComponent(
                          item.run_id
                        )}`
                      )
                    }
                  >
                    <TableCell className="font-mono text-xs font-semibold text-blue-700">
                      {item.call_id}
                    </TableCell>
                    <TableCell className="text-xs font-medium text-slate-700">
                      {item.agent_id}
                    </TableCell>
                    <TableCell>
                      <SourceBadge source={item.source_type} />
                    </TableCell>
                    <TableCell>
                      <ConsentBadge status={item.consent_status} />
                    </TableCell>
                    <TableCell>
                      <AuditStatusBadge status={item.audit_status} />
                    </TableCell>
                    <TableCell>
                      <SeverityBadge severity={item.max_severity} />
                    </TableCell>
                    <TableCell className="font-mono text-xs">{item.finding_count}</TableCell>
                    <TableCell>
                      <span
                        className={
                          item.risk_score >= 40
                            ? "font-mono text-xs font-bold text-rose-600"
                            : item.risk_score > 0
                            ? "font-mono text-xs font-semibold text-amber-600"
                            : "font-mono text-xs text-slate-500"
                        }
                      >
                        {item.risk_score}/100
                      </span>
                    </TableCell>
                    <TableCell className="text-xs text-slate-500 whitespace-nowrap">
                      {formatDateTime(item.started_at)}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>

            <div className="flex flex-col items-center justify-between gap-3 border-t border-slate-100 px-4 py-3 text-xs text-slate-500 sm:flex-row">
              <div>
                Showing{" "}
                <span className="font-semibold text-slate-700">
                  {(data.page - 1) * data.page_size + 1}
                </span>
                –
                <span className="font-semibold text-slate-700">
                  {Math.min(data.page * data.page_size, data.total)}
                </span>{" "}
                of <span className="font-semibold text-slate-700">{data.total}</span> calls
              </div>

              <div className="flex items-center gap-2">
                <Select
                  aria-label="Rows per page"
                  value={String(pageSize)}
                  onChange={(e) => {
                    setPageSize(Number(e.target.value));
                    setPage(1);
                  }}
                  className="h-8 text-xs"
                >
                  <option value="15">15 / page</option>
                  <option value="25">25 / page</option>
                  <option value="50">50 / page</option>
                </Select>

                <Button
                  variant="outline"
                  size="sm"
                  disabled={data.page <= 1}
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                >
                  <ChevronLeft className="h-3.5 w-3.5" />
                  Prev
                </Button>
                <span className="px-2 font-mono text-xs text-slate-700">
                  {data.page} / {data.total_pages}
                </span>
                <Button
                  variant="outline"
                  size="sm"
                  disabled={data.page >= data.total_pages}
                  onClick={() => setPage((p) => Math.min(data.total_pages, p + 1))}
                >
                  Next
                  <ChevronRight className="h-3.5 w-3.5" />
                </Button>
              </div>
            </div>
          </>
        )}
      </Card>
    </div>
  );
}

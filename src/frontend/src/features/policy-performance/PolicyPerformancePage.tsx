import React from "react";
import { useNavigate } from "react-router-dom";
import {
  AlertCircle,
  CheckCircle2,
  Cpu,
  Database,
  FileUp,
  Gauge,
  Play,
  Shield,
  Timer,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { SeverityBadge } from "@/components/ui/status-badges";
import { apiClient } from "@/lib/api";
import { cn, formatDateTime, formatNumber } from "@/lib/utils";
import type {
  AuditUploadResponse,
  BenchmarkReportResponse,
  RuleMetadata,
} from "@/types/api";

interface PolicyPerformancePageProps {
  onAuditCompleted: (runId: string) => void;
}

export function PolicyPerformancePage({ onAuditCompleted }: PolicyPerformancePageProps) {
  const navigate = useNavigate();
  const fileInputRef = React.useRef<HTMLInputElement | null>(null);

  const [rules, setRules] = React.useState<RuleMetadata[]>([]);
  const [benchmark, setBenchmark] = React.useState<BenchmarkReportResponse | null>(null);
  const [loading, setLoading] = React.useState(true);
  const [loadError, setLoadError] = React.useState<string | null>(null);

  const [selectedFile, setSelectedFile] = React.useState<File | null>(null);
  const [dragActive, setDragActive] = React.useState(false);
  const [uploading, setUploading] = React.useState(false);
  const [uploadError, setUploadError] = React.useState<string | null>(null);
  const [uploadResult, setUploadResult] = React.useState<AuditUploadResponse | null>(null);

  const fetchData = React.useCallback(async () => {
    setLoading(true);
    setLoadError(null);
    try {
      const [rulesData, benchData] = await Promise.all([
        apiClient.listRules(),
        apiClient.getBenchmarkReport(),
      ]);
      setRules(rulesData);
      setBenchmark(benchData);
    } catch (err) {
      setLoadError(
        err instanceof Error ? err.message : "Failed to load policies and benchmark metrics."
      );
    } finally {
      setLoading(false);
    }
  }, []);

  React.useEffect(() => {
    void fetchData();
  }, [fetchData]);

  const handleUpload = async () => {
    if (!selectedFile) return;
    setUploading(true);
    setUploadError(null);
    setUploadResult(null);
    try {
      const res = await apiClient.uploadAuditBatch(selectedFile);
      setUploadResult(res);
      setSelectedFile(null);
      if (fileInputRef.current) fileInputRef.current.value = "";
      onAuditCompleted(res.run.run_id);
    } catch (err) {
      setUploadError(err instanceof Error ? err.message : "JSONL upload failed.");
    } finally {
      setUploading(false);
    }
  };

  const handleRunSample = async () => {
    setUploading(true);
    setUploadError(null);
    setUploadResult(null);
    try {
      const res = await apiClient.runSampleAudit();
      setUploadResult(res);
      onAuditCompleted(res.run.run_id);
    } catch (err) {
      setUploadError(err instanceof Error ? err.message : "Sample audit failed.");
    } finally {
      setUploading(false);
    }
  };

  const handleDrop = (e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setDragActive(false);
    const file = e.dataTransfer.files?.[0];
    if (file) {
      setSelectedFile(file);
      setUploadError(null);
    }
  };

  if (loading) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-52 rounded-xl" />
        <Skeleton className="h-64 rounded-xl" />
        <Skeleton className="h-64 rounded-xl" />
      </div>
    );
  }

  if (loadError) {
    return (
      <Card className="border-rose-200 bg-rose-50/40">
        <CardContent className="py-12 text-center">
          <AlertCircle className="mx-auto mb-2 h-8 w-8 text-rose-600" />
          <p className="text-sm font-medium text-slate-800">{loadError}</p>
          <Button variant="outline" size="sm" className="mt-4" onClick={() => void fetchData()}>
            Retry
          </Button>
        </CardContent>
      </Card>
    );
  }

  const latencyChartData = benchmark?.metrics
    ? [
        { percentile: "p50", ms: benchmark.metrics.latency_p50_ms },
        { percentile: "p95", ms: benchmark.metrics.latency_p95_ms },
        { percentile: "p99", ms: benchmark.metrics.latency_p99_ms },
      ]
    : [];

  return (
    <div className="space-y-6">
      {/* JSONL Upload Interface */}
      <Card>
        <CardHeader>
          <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <CardTitle>JSONL Batch Audit Ingestion</CardTitle>
              <CardDescription>
                Stream voice-agent transcripts through the deterministic safety engine and
                redaction pipeline
              </CardDescription>
            </div>
            <Button
              variant="outline"
              size="sm"
              disabled={uploading}
              onClick={() => void handleRunSample()}
            >
              <Play className="h-3.5 w-3.5" />
              Re-run Synthetic Sample
            </Button>
          </div>
        </CardHeader>
        <CardContent className="space-y-4">
          <div
            onDragOver={(e) => {
              e.preventDefault();
              setDragActive(true);
            }}
            onDragLeave={() => setDragActive(false)}
            onDrop={handleDrop}
            className={cn(
              "flex flex-col items-center justify-center rounded-xl border-2 border-dashed px-6 py-8 text-center transition-colors",
              dragActive
                ? "border-blue-500 bg-blue-50/60"
                : "border-slate-200 bg-slate-50/50 hover:border-slate-300"
            )}
          >
            <div className="mb-3 rounded-full bg-blue-50 p-3 text-blue-600">
              <FileUp className="h-6 w-6" />
            </div>
            <p className="text-sm font-medium text-slate-800">
              {selectedFile
                ? `Selected: ${selectedFile.name} (${(selectedFile.size / 1024).toFixed(1)} KB)`
                : "Drop a .jsonl or .ndjson transcript batch here"}
            </p>
            <p className="mt-1 text-xs text-slate-500">
              Validated line-by-line with Pydantic. Malformed records are flagged as processing
              errors; temp uploads are deleted immediately.
            </p>
            <div className="mt-4 flex flex-wrap items-center justify-center gap-2.5">
              <input
                ref={fileInputRef}
                type="file"
                accept=".jsonl,.ndjson"
                className="hidden"
                onChange={(e) => {
                  const file = e.target.files?.[0] ?? null;
                  setSelectedFile(file);
                  setUploadError(null);
                }}
              />
              <Button
                variant="outline"
                size="sm"
                type="button"
                disabled={uploading}
                onClick={() => fileInputRef.current?.click()}
              >
                Choose File
              </Button>
              <Button
                variant="primary"
                size="sm"
                type="button"
                disabled={!selectedFile || uploading}
                onClick={() => void handleUpload()}
              >
                {uploading ? "Auditing Batch..." : "Start Audit Run"}
              </Button>
            </div>
          </div>

          {uploadError && (
            <div className="flex items-start gap-2.5 rounded-xl border border-rose-200 bg-rose-50 p-3.5 text-xs text-rose-800">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-600" />
              <div>
                <div className="font-semibold">Upload Rejected</div>
                <p className="mt-0.5">{uploadError}</p>
              </div>
            </div>
          )}

          {uploadResult && (
            <div className="rounded-xl border border-emerald-200 bg-emerald-50/40 p-4 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                  <span className="text-sm font-semibold text-slate-900">
                    Audit Run Complete:{" "}
                    <span className="font-mono">{uploadResult.run.run_id}</span>
                  </span>
                  <Badge variant={uploadResult.run.source_type === "sample" ? "neutral" : "primary"}>
                    {uploadResult.run.source_type === "sample"
                      ? "Synthetic Sample"
                      : "Uploaded Batch"}
                  </Badge>
                </div>
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => navigate("/investigations")}
                >
                  Inspect Calls
                </Button>
              </div>

              <div className="grid grid-cols-2 gap-3 text-xs sm:grid-cols-6">
                <div className="rounded-lg bg-white p-2.5 border border-slate-200/70">
                  <div className="text-slate-400">Total</div>
                  <div className="font-mono font-bold text-slate-900">
                    {uploadResult.run.total_calls}
                  </div>
                </div>
                <div className="rounded-lg bg-white p-2.5 border border-slate-200/70">
                  <div className="text-slate-400">Clean</div>
                  <div className="font-mono font-bold text-emerald-600">
                    {uploadResult.run.clean_calls}
                  </div>
                </div>
                <div className="rounded-lg bg-white p-2.5 border border-slate-200/70">
                  <div className="text-slate-400">Flagged</div>
                  <div className="font-mono font-bold text-rose-600">
                    {uploadResult.run.flagged_calls}
                  </div>
                </div>
                <div className="rounded-lg bg-white p-2.5 border border-slate-200/70">
                  <div className="text-slate-400">Errors</div>
                  <div className="font-mono font-bold text-purple-700">
                    {uploadResult.run.error_calls}
                  </div>
                </div>
                <div className="rounded-lg bg-white p-2.5 border border-slate-200/70">
                  <div className="text-slate-400">Duplicates Skipped</div>
                  <div className="font-mono font-bold text-slate-700">
                    {uploadResult.run.duplicate_calls}
                  </div>
                </div>
                <div className="rounded-lg bg-white p-2.5 border border-slate-200/70">
                  <div className="text-slate-400">Duration</div>
                  <div className="font-mono font-bold text-slate-900">
                    {uploadResult.run.processing_time_ms.toFixed(1)} ms
                  </div>
                </div>
              </div>

              {uploadResult.errors.length > 0 && (
                <div className="rounded-lg border border-purple-200 bg-white p-3 text-xs">
                  <div className="font-semibold text-purple-900 mb-1.5">
                    Rejected / Malformed Lines ({uploadResult.errors.length})
                  </div>
                  <div className="max-h-36 overflow-y-auto space-y-1 font-mono text-[11px] text-slate-600">
                    {uploadResult.errors.map((err, idx) => (
                      <div key={idx}>
                        Line {err.line_number} ({err.error_type}): {err.message}
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}
        </CardContent>
      </Card>

      {/* Registered Safety Policies */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Shield className="h-4 w-4 text-blue-600" />
            <span>Registered Safety Policies ({rules.length})</span>
          </CardTitle>
          <CardDescription>
            Modular deterministic rules decoupled from API routes and scored without double counting
          </CardDescription>
        </CardHeader>
        <CardContent>
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
            {rules.map((rule) => (
              <div
                key={rule.rule_id}
                className="flex flex-col justify-between rounded-xl border border-slate-200/90 bg-slate-50/40 p-4"
              >
                <div className="space-y-2">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono text-xs font-semibold text-slate-500">
                      {rule.rule_id}
                    </span>
                    <SeverityBadge severity={rule.severity} />
                  </div>
                  <h4 className="text-sm font-semibold text-slate-900">{rule.name}</h4>
                  <p className="text-xs leading-relaxed text-slate-600">
                    {rule.description}
                  </p>
                </div>

                <div className="mt-4 flex items-center justify-between border-t border-slate-200/70 pt-3 text-[11px] text-slate-500">
                  <span>{rule.category}</span>
                  <span className="font-mono font-semibold text-slate-700">
                    Weight: {rule.weight} · {rule.enabled ? "Active" : "Disabled"}
                  </span>
                </div>
              </div>
            ))}
          </div>
        </CardContent>
      </Card>

      {/* Empirical Benchmark Results */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Gauge className="h-4 w-4 text-blue-600" />
            <span>Empirical Benchmark &amp; System Performance</span>
          </CardTitle>
          <CardDescription>
            Actual measured execution from scripts/benchmark.py (never hardcoded or simulated)
          </CardDescription>
        </CardHeader>
        <CardContent>
          {!benchmark || benchmark.status === "not_run" || !benchmark.metrics || !benchmark.environment ? (
            <div className="rounded-xl border border-slate-200 bg-slate-50 p-8 text-center">
              <p className="text-sm font-medium text-slate-800">
                No empirical benchmark report generated yet.
              </p>
              <p className="mt-1 font-mono text-xs text-slate-500">
                python scripts/benchmark.py --count 100000 --seed 42
              </p>
            </div>
          ) : (
            <div className="space-y-6">
              <div className="rounded-xl border border-blue-200/80 bg-blue-50/50 px-4 py-3 text-xs text-slate-700">
                <strong className="text-slate-900">Scope Note:</strong> {benchmark.notes}
              </div>

              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
                <div className="rounded-xl border border-slate-200 p-4">
                  <div className="flex items-center justify-between text-xs text-slate-500">
                    <span>Measured Throughput</span>
                    <Gauge className="h-4 w-4 text-blue-600" />
                  </div>
                  <div className="mt-2 font-mono text-2xl font-bold text-slate-900">
                    {formatNumber(Math.round(benchmark.metrics.calls_per_second))} calls/s
                  </div>
                  <div className="mt-1 text-xs text-slate-500">
                    {formatNumber(benchmark.metrics.total_calls_processed)} calls in{" "}
                    {benchmark.metrics.total_processing_time_seconds.toFixed(2)}s
                  </div>
                </div>

                <div className="rounded-xl border border-slate-200 p-4">
                  <div className="flex items-center justify-between text-xs text-slate-500">
                    <span>Latency p50 / p95</span>
                    <Timer className="h-4 w-4 text-emerald-600" />
                  </div>
                  <div className="mt-2 font-mono text-2xl font-bold text-slate-900">
                    {benchmark.metrics.latency_p50_ms.toFixed(3)} ms
                  </div>
                  <div className="mt-1 text-xs text-slate-500">
                    p95: {benchmark.metrics.latency_p95_ms.toFixed(3)} ms · p99:{" "}
                    {benchmark.metrics.latency_p99_ms.toFixed(3)} ms
                  </div>
                </div>

                <div className="rounded-xl border border-slate-200 p-4">
                  <div className="flex items-center justify-between text-xs text-slate-500">
                    <span>Findings Detected</span>
                    <Shield className="h-4 w-4 text-rose-600" />
                  </div>
                  <div className="mt-2 font-mono text-2xl font-bold text-slate-900">
                    {formatNumber(benchmark.metrics.total_findings)}
                  </div>
                  <div className="mt-1 text-xs text-slate-500">
                    {formatNumber(benchmark.metrics.flagged_calls)} flagged ·{" "}
                    {formatNumber(benchmark.metrics.clean_calls)} clean
                  </div>
                </div>

                <div className="rounded-xl border border-slate-200 p-4">
                  <div className="flex items-center justify-between text-xs text-slate-500">
                    <span>Peak Python Memory</span>
                    <Database className="h-4 w-4 text-slate-600" />
                  </div>
                  <div className="mt-2 font-mono text-2xl font-bold text-slate-900">
                    {benchmark.metrics.peak_python_memory_mb !== null
                      ? `${benchmark.metrics.peak_python_memory_mb.toFixed(2)} MB`
                      : "N/A"}
                  </div>
                  <div className="mt-1 text-xs text-slate-500">
                    Streaming JSONL + chunked WAL
                  </div>
                </div>
              </div>

              <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
                <div className="rounded-xl border border-slate-200 p-4 lg:col-span-6">
                  <div className="mb-3 text-xs font-semibold uppercase tracking-wider text-slate-500">
                    Per-Call Latency Percentiles (ms)
                  </div>
                  <div className="h-52 w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={latencyChartData} margin={{ top: 8, right: 16, left: -12, bottom: 0 }}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" vertical={false} />
                        <XAxis dataKey="percentile" tick={{ fontSize: 12, fill: "#475569" }} />
                        <YAxis tick={{ fontSize: 11, fill: "#64748B" }} />
                        <Tooltip
                          contentStyle={{
                            backgroundColor: "#FFFFFF",
                            borderColor: "#E2E8F0",
                            borderRadius: "10px",
                            fontSize: "12px",
                          }}
                        />
                        <Bar dataKey="ms" name="Latency (ms)" fill="#2563EB" radius={[6, 6, 0, 0]} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                </div>

                <div className="rounded-xl border border-slate-200 p-4 lg:col-span-6 space-y-3">
                  <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-slate-500">
                    <Cpu className="h-3.5 w-3.5" />
                    <span>Benchmark Environment</span>
                  </div>
                  <div className="grid grid-cols-2 gap-2.5 text-xs">
                    <div className="rounded-lg bg-slate-50 p-2.5">
                      <div className="text-slate-400">Python Version</div>
                      <div className="font-mono font-semibold text-slate-800">
                        {benchmark.environment.python_version}
                      </div>
                    </div>
                    <div className="rounded-lg bg-slate-50 p-2.5">
                      <div className="text-slate-400">Operating System</div>
                      <div className="font-mono font-semibold text-slate-800">
                        {benchmark.environment.os} {benchmark.environment.os_release}
                      </div>
                    </div>
                    <div className="rounded-lg bg-slate-50 p-2.5">
                      <div className="text-slate-400">Architecture / CPUs</div>
                      <div className="font-mono font-semibold text-slate-800">
                        {benchmark.environment.machine} · {benchmark.environment.cpu_count ?? "?"} cores
                      </div>
                    </div>
                    <div className="rounded-lg bg-slate-50 p-2.5">
                      <div className="text-slate-400">Dataset Seed &amp; Size</div>
                      <div className="font-mono font-semibold text-slate-800">
                        seed={benchmark.environment.random_seed} ·{" "}
                        {formatNumber(benchmark.environment.dataset_size)}
                      </div>
                    </div>
                  </div>
                  {benchmark.generated_at && (
                    <div className="text-[11px] text-slate-400">
                      Measured at {formatDateTime(benchmark.generated_at)}
                    </div>
                  )}
                </div>
              </div>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}

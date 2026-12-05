import React from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";

import { AppShell } from "@/components/layout/AppShell";
import { CallDetailPage } from "@/features/call-detail/CallDetailPage";
import { IncidentsPage } from "@/features/incidents/IncidentsPage";
import { IntelligencePage } from "@/features/intelligence/IntelligencePage";
import { InvestigationsPage } from "@/features/investigations/InvestigationsPage";
import { OverviewPage } from "@/features/overview/OverviewPage";
import { PolicyPerformancePage } from "@/features/policy-performance/PolicyPerformancePage";
import { PolicyPlaygroundPage } from "@/features/policy-playground/PolicyPlaygroundPage";
import { RedTeamPage } from "@/features/redteam/RedTeamPage";
import { apiClient } from "@/lib/api";
import type { AuditRunSummary, HealthResponse } from "@/types/api";

export function App() {
  const [runs, setRuns] = React.useState<AuditRunSummary[]>([]);
  const [selectedRunId, setSelectedRunId] = React.useState<string>("");
  const [health, setHealth] = React.useState<HealthResponse | null>(null);
  const [refreshToken, setRefreshToken] = React.useState(0);

  const loadMeta = React.useCallback(async () => {
    try {
      const [runsData, healthData] = await Promise.all([
        apiClient.listAuditRuns(),
        apiClient.getHealth(),
      ]);
      setRuns(runsData);
      setHealth(healthData);
    } catch {
      // Child pages surface explicit API errors when unreachable
    }
  }, []);

  React.useEffect(() => {
    void loadMeta();
  }, [loadMeta, refreshToken]);

  const handleAuditCompleted = (newRunId: string) => {
    setSelectedRunId(newRunId);
    setRefreshToken((prev) => prev + 1);
  };

  return (
    <BrowserRouter>
      <AppShell
        runs={runs}
        selectedRunId={selectedRunId}
        onSelectRunId={setSelectedRunId}
        health={health}
      >
        <Routes>
          <Route
            path="/"
            element={
              <OverviewPage selectedRunId={selectedRunId} refreshToken={refreshToken} />
            }
          />
          <Route
            path="/investigations"
            element={
              <InvestigationsPage
                selectedRunId={selectedRunId}
                refreshToken={refreshToken}
              />
            }
          />
          <Route
            path="/intelligence"
            element={
              <IntelligencePage
                selectedRunId={selectedRunId}
                refreshToken={refreshToken}
              />
            }
          />
          <Route path="/calls/:callId" element={<CallDetailPage />} />
          <Route
            path="/playground"
            element={<PolicyPlaygroundPage selectedRunId={selectedRunId} />}
          />
          <Route path="/redteam" element={<RedTeamPage />} />
          <Route
            path="/incidents"
            element={<IncidentsPage selectedRunId={selectedRunId} />}
          />
          <Route
            path="/policies"
            element={<PolicyPerformancePage onAuditCompleted={handleAuditCompleted} />}
          />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </AppShell>
    </BrowserRouter>
  );
}

export default App;

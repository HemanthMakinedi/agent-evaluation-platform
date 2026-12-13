import { useCallback, useEffect, useState, type FormEvent } from "react";
import { ArrowRight, GitCompare, Plus, Trophy } from "lucide-react";
import { apiClient } from "../api/client";
import { EmptyState, ErrorBanner, LoadingSkeleton } from "../components/FeedbackStates";
import { StatusBadge } from "../components/StatusBadge";
import type {
  AgentItem,
  AgentVersionComparisonResponse,
  LeaderboardEntry,
} from "../types/api";

function formatDelta(val: number, suffix = ""): string {
  const sign = val > 0 ? "+" : "";
  return `${sign}${val.toFixed(2)}${suffix}`;
}

export function LeaderboardPage() {
  const [entries, setEntries] = useState<LeaderboardEntry[]>([]);
  const [agents, setAgents] = useState<AgentItem[]>([]);
  const [agentFilter, setAgentFilter] = useState("");

  const [compareAgentName, setCompareAgentName] = useState("");
  const [baseVersion, setBaseVersion] = useState("");
  const [targetVersion, setTargetVersion] = useState("");
  const [comparison, setComparison] = useState<AgentVersionComparisonResponse | null>(null);
  const [compareError, setCompareError] = useState<string | null>(null);

  const [showRegister, setShowRegister] = useState(false);
  const [newAgentName, setNewAgentName] = useState("support-agent");
  const [newAgentVersion, setNewAgentVersion] = useState("1.0.0");
  const [newAgentDesc, setNewAgentDesc] = useState("Tool-augmented customer support agent");

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadLeaderboard = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [lb, ag] = await Promise.all([
        apiClient.getLeaderboard({ agent_name: agentFilter || undefined }),
        apiClient.listAgents(),
      ]);
      setEntries(lb);
      setAgents(ag.items);

      // Initialize version comparison selector when two versions exist for same agent
      const grouped = new Map<string, string[]>();
      for (const item of ag.items) {
        const list = grouped.get(item.agent_name) ?? [];
        list.push(item.agent_version);
        grouped.set(item.agent_name, list);
      }
      let activeAgent = compareAgentName;
      let activeBase = baseVersion;
      let activeTarget = targetVersion;

      if (!activeAgent) {
        for (const [name, versions] of grouped.entries()) {
          if (versions.length >= 2) {
            activeAgent = name;
            activeBase = versions[versions.length - 1];
            activeTarget = versions[0];
            setCompareAgentName(activeAgent);
            setBaseVersion(activeBase);
            setTargetVersion(activeTarget);
            break;
          }
        }
      }

      if (activeAgent && activeBase && activeTarget && activeBase !== activeTarget) {
        try {
          const delta = await apiClient.compareAgentVersions({
            agent_name: activeAgent,
            base_version: activeBase,
            target_version: activeTarget,
          });
          setComparison(delta);
          setCompareError(null);
        } catch {
          // One of the selected versions may not have runs yet; wait for explicit user compare
        }
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load leaderboard.");
    } finally {
      setLoading(false);
    }
  }, [agentFilter, compareAgentName, baseVersion, targetVersion]);

  useEffect(() => {
    void loadLeaderboard();
  }, [loadLeaderboard]);

  async function handleCompareVersions(e: FormEvent) {
    e.preventDefault();
    if (!compareAgentName || !baseVersion || !targetVersion) return;
    setCompareError(null);
    try {
      const res = await apiClient.compareAgentVersions({
        agent_name: compareAgentName,
        base_version: baseVersion,
        target_version: targetVersion,
      });
      setComparison(res);
    } catch (err) {
      setComparison(null);
      setCompareError(
        err instanceof Error ? err.message : "Unable to compare selected versions."
      );
    }
  }

  async function handleRegisterAgent(e: FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      await apiClient.registerAgent({
        agent_name: newAgentName,
        agent_version: newAgentVersion,
        description: newAgentDesc,
      });
      setShowRegister(false);
      await loadLeaderboard();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to register agent.");
    }
  }

  const uniqueAgentNames = Array.from(new Set(agents.map((a) => a.agent_name)));
  const versionsForSelectedAgent = agents
    .filter((a) => a.agent_name === compareAgentName)
    .map((a) => a.agent_version);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-100">
            Agent Leaderboard & Version Explorer
          </h1>
          <p className="text-xs text-slate-400">
            Compare ranked agents and evaluate v1 vs v2 deltas across score, accuracy, and hallucination rates
          </p>
        </div>
        <button
          type="button"
          onClick={() => setShowRegister((prev) => !prev)}
          className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-2 text-xs font-medium text-white hover:bg-indigo-500"
        >
          <Plus className="h-3.5 w-3.5" />
          Register Agent Version
        </button>
      </div>

      {showRegister && (
        <form
          onSubmit={handleRegisterAgent}
          className="grid grid-cols-1 gap-3 rounded-xl border border-slate-700 bg-slate-900/80 p-4 md:grid-cols-4 md:items-end"
        >
          <div>
            <label className="block text-xs text-slate-400">Agent Name</label>
            <input
              type="text"
              value={newAgentName}
              onChange={(e) => setNewAgentName(e.target.value)}
              required
              className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100"
            />
          </div>
          <div>
            <label className="block text-xs text-slate-400">Version</label>
            <input
              type="text"
              value={newAgentVersion}
              onChange={(e) => setNewAgentVersion(e.target.value)}
              required
              className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100"
            />
          </div>
          <div>
            <label className="block text-xs text-slate-400">Description</label>
            <input
              type="text"
              value={newAgentDesc}
              onChange={(e) => setNewAgentDesc(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100"
            />
          </div>
          <button
            type="submit"
            className="rounded-lg bg-indigo-600 px-4 py-2 text-xs font-medium text-white hover:bg-indigo-500"
          >
            Save Agent
          </button>
        </form>
      )}

      {error && <ErrorBanner message={error} onRetry={() => void loadLeaderboard()} />}

      {/* Agent Version Explorer (Score Delta, Accuracy Delta, Hallucination Delta) */}
      <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4 space-y-4">
        <div className="flex items-center gap-2 text-sm font-semibold text-slate-100">
          <GitCompare className="h-4 w-4 text-indigo-400" />
          Agent Version Explorer (v1 vs v2 Comparison)
        </div>

        <form
          onSubmit={handleCompareVersions}
          className="grid grid-cols-1 gap-3 md:grid-cols-4 md:items-end"
        >
          <div>
            <label className="block text-xs text-slate-400">Agent Family</label>
            <select
              aria-label="Compare agent family"
              value={compareAgentName}
              onChange={(e) => {
                const name = e.target.value;
                setCompareAgentName(name);
                const vers = agents.filter((a) => a.agent_name === name).map((a) => a.agent_version);
                setBaseVersion(vers[vers.length - 1] ?? "");
                setTargetVersion(vers[0] ?? "");
              }}
              className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100"
            >
              <option value="">Select Agent...</option>
              {uniqueAgentNames.map((name) => (
                <option key={name} value={name}>
                  {name}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-xs text-slate-400">Base Version</label>
            <select
              aria-label="Base version"
              value={baseVersion}
              onChange={(e) => setBaseVersion(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100"
            >
              <option value="">Select base...</option>
              {versionsForSelectedAgent.map((v) => (
                <option key={v} value={v}>
                  {v}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-xs text-slate-400">Target Version</label>
            <select
              aria-label="Target version"
              value={targetVersion}
              onChange={(e) => setTargetVersion(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100"
            >
              <option value="">Select target...</option>
              {versionsForSelectedAgent.map((v) => (
                <option key={v} value={v}>
                  {v}
                </option>
              ))}
            </select>
          </div>
          <button
            type="submit"
            disabled={!compareAgentName || !baseVersion || !targetVersion}
            className="rounded-lg bg-indigo-600 px-4 py-2 text-xs font-medium text-white hover:bg-indigo-500 disabled:opacity-40"
          >
            Compare Versions
          </button>
        </form>

        {compareError && <ErrorBanner message={compareError} />}

        {comparison && (
          <div className="space-y-3 rounded-xl border border-slate-800 bg-slate-950/60 p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2 text-xs font-semibold text-slate-100">
                <span>{comparison.agent_name}</span>
                <span className="rounded bg-slate-800 px-2 py-0.5 font-mono">
                  {comparison.base.agent_version}
                </span>
                <ArrowRight className="h-3.5 w-3.5 text-slate-400" />
                <span className="rounded bg-slate-800 px-2 py-0.5 font-mono">
                  {comparison.target.agent_version}
                </span>
              </div>
              <StatusBadge value={comparison.verdict} />
            </div>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3 text-xs">
              <div className="rounded-lg border border-slate-800 bg-slate-900 p-3">
                <div className="text-slate-400">Score Delta</div>
                <div
                  className={`mt-1 font-mono text-lg font-bold ${
                    comparison.score_delta >= 0 ? "text-emerald-300" : "text-rose-300"
                  }`}
                >
                  {formatDelta(comparison.score_delta)}
                </div>
                <div className="text-[11px] text-slate-400">
                  {comparison.base.average_score.toFixed(2)} &rarr;{" "}
                  {comparison.target.average_score.toFixed(2)}
                </div>
              </div>

              <div className="rounded-lg border border-slate-800 bg-slate-900 p-3">
                <div className="text-slate-400">Accuracy Delta</div>
                <div
                  className={`mt-1 font-mono text-lg font-bold ${
                    comparison.accuracy_delta >= 0 ? "text-emerald-300" : "text-rose-300"
                  }`}
                >
                  {formatDelta(comparison.accuracy_delta, "%")}
                </div>
                <div className="text-[11px] text-slate-400">
                  {comparison.base.answer_accuracy_percent.toFixed(1)}% &rarr;{" "}
                  {comparison.target.answer_accuracy_percent.toFixed(1)}%
                </div>
              </div>

              <div className="rounded-lg border border-slate-800 bg-slate-900 p-3">
                <div className="text-slate-400">Hallucination Delta</div>
                <div
                  className={`mt-1 font-mono text-lg font-bold ${
                    comparison.hallucination_delta <= 0 ? "text-emerald-300" : "text-rose-300"
                  }`}
                >
                  {formatDelta(comparison.hallucination_delta, "%")}
                </div>
                <div className="text-[11px] text-slate-400">
                  {comparison.base.hallucination_rate_percent.toFixed(1)}% &rarr;{" "}
                  {comparison.target.hallucination_rate_percent.toFixed(1)}%
                </div>
              </div>
            </div>
          </div>
        )}
      </div>

      {/* Filter & Leaderboard Table */}
      <div className="flex items-center justify-between gap-3">
        <div className="flex items-center gap-2 text-sm font-semibold text-slate-100">
          <Trophy className="h-4 w-4 text-amber-400" />
          Ranked Agent Versions
        </div>
        <select
          aria-label="Filter leaderboard by agent"
          value={agentFilter}
          onChange={(e) => setAgentFilter(e.target.value)}
          className="rounded-lg border border-slate-800 bg-slate-900 px-3 py-1.5 text-xs text-slate-200"
        >
          <option value="">All Agents</option>
          {uniqueAgentNames.map((name) => (
            <option key={name} value={name}>
              {name}
            </option>
          ))}
        </select>
      </div>

      {loading ? (
        <LoadingSkeleton rows={5} />
      ) : entries.length === 0 ? (
        <EmptyState
          title="Leaderboard empty"
          description="Submit runs or execute benchmarks for registered agents to rank versions."
        />
      ) : (
        <div className="overflow-x-auto rounded-xl border border-slate-800 bg-slate-900/60">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-800 bg-slate-950/60 text-slate-400">
                <th className="px-4 py-3 font-medium">Rank</th>
                <th className="px-4 py-3 font-medium">Agent</th>
                <th className="px-4 py-3 font-medium">Version</th>
                <th className="px-4 py-3 font-medium">Runs</th>
                <th className="px-4 py-3 font-medium">Avg Score</th>
                <th className="px-4 py-3 font-medium">Answer Accuracy</th>
                <th className="px-4 py-3 font-medium">Tool Accuracy</th>
                <th className="px-4 py-3 font-medium">Hallucination Rate</th>
                <th className="px-4 py-3 font-medium">Completion Rate</th>
              </tr>
            </thead>
            <tbody>
              {entries.map((entry) => (
                <tr key={entry.agent_id} className="border-b border-slate-800/70">
                  <td className="px-4 py-3 font-mono font-bold text-amber-300">
                    #{entry.rank}
                  </td>
                  <td className="px-4 py-3 font-medium text-slate-100">{entry.agent_name}</td>
                  <td className="px-4 py-3 font-mono text-indigo-300">{entry.agent_version}</td>
                  <td className="px-4 py-3 text-slate-300">{entry.total_runs}</td>
                  <td className="px-4 py-3 font-mono font-semibold text-emerald-300">
                    {entry.average_score.toFixed(2)}
                  </td>
                  <td className="px-4 py-3 font-mono text-slate-200">
                    {entry.answer_accuracy_percent.toFixed(1)}%
                  </td>
                  <td className="px-4 py-3 font-mono text-slate-200">
                    {entry.tool_selection_accuracy_percent.toFixed(1)}%
                  </td>
                  <td className="px-4 py-3 font-mono text-rose-300">
                    {entry.hallucination_rate_percent.toFixed(1)}%
                  </td>
                  <td className="px-4 py-3 font-mono text-slate-300">
                    {entry.completion_rate_percent.toFixed(1)}%
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

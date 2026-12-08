import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  AlertTriangle,
  ArrowRight,
  CalendarClock,
  CheckCircle2,
  ClipboardCheck,
  FileUp,
  Layers,
} from "lucide-react";
import { api } from "../api/client";
import EmptyState from "../components/EmptyState";
import StatusBadge from "../components/StatusBadge";

export default function DashboardPage() {
  const [summary, setSummary] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    async function load() {
      try {
        const data = await api.getDashboardSummary();
        setSummary(data);
      } catch (err) {
        setError(err.message || "Failed to load dashboard.");
      } finally {
        setLoading(false);
      }
    }
    load();
  }, []);

  if (loading) {
    return <div className="py-12 text-center text-sm text-slate-500">Loading diagnostic dashboard...</div>;
  }

  if (error) {
    return (
      <div className="rounded-lg border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700">
        {error}
      </div>
    );
  }

  const hasMaterials = summary && summary.documents_count > 0;

  return (
    <div className="space-y-6">
      {/* Header & Action Bar */}
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">
            Welcome back, {summary.student.name}
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Diagnostic overview of your syllabus mastery, active knowledge gaps, and priority revision tasks.
          </p>
        </div>
        <div className="flex flex-wrap gap-2.5">
          <Link
            to="/quiz"
            className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700"
          >
            <ClipboardCheck className="h-4 w-4" />
            Take Diagnostic Quiz
          </Link>
          <Link
            to="/revision"
            className="inline-flex items-center gap-2 rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-50"
          >
            <CalendarClock className="h-4 w-4" />
            View Revision Plan
          </Link>
        </div>
      </div>

      {!hasMaterials ? (
        <EmptyState
          icon={FileUp}
          title="No study materials uploaded yet"
          description="Upload your syllabus, textbook chapters, study notes, or past papers to build your topic map and start your diagnostic evaluation."
          actionLabel="Upload Study Materials"
          actionTo="/upload"
        />
      ) : (
        <>
          {/* Core Diagnostic Metrics */}
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
            <div className="rounded-xl border border-slate-200 bg-white p-4">
              <div className="flex items-center justify-between text-xs font-medium text-slate-500">
                <span>Topics Identified</span>
                <Layers className="h-4 w-4 text-slate-400" />
              </div>
              <div className="mt-2 text-2xl font-bold tabular-nums text-slate-900">
                {summary.total_topics}
              </div>
              <div className="mt-1 text-xs text-slate-500">{summary.documents_count} source files</div>
            </div>

            <div className="rounded-xl border border-rose-200 bg-rose-50/40 p-4">
              <div className="flex items-center justify-between text-xs font-medium text-rose-700">
                <span>Need Improvement</span>
                <AlertTriangle className="h-4 w-4 text-rose-600" />
              </div>
              <div className="mt-2 text-2xl font-bold tabular-nums text-rose-700">
                {summary.topics_requiring_improvement}
              </div>
              <div className="mt-1 text-xs text-rose-600">Weak, medium, or high-weight unverified</div>
            </div>

            <div className="rounded-xl border border-emerald-200 bg-emerald-50/40 p-4">
              <div className="flex items-center justify-between text-xs font-medium text-emerald-700">
                <span>Topics Mastered</span>
                <CheckCircle2 className="h-4 w-4 text-emerald-600" />
              </div>
              <div className="mt-2 text-2xl font-bold tabular-nums text-emerald-700">
                {summary.topics_mastered}
              </div>
              <div className="mt-1 text-xs text-emerald-600">Accuracy ≥ 80%</div>
            </div>

            <div className="rounded-xl border border-slate-200 bg-white p-4">
              <div className="text-xs font-medium text-slate-500">Diagnostic Score</div>
              <div className="mt-2 text-2xl font-bold tabular-nums text-indigo-700">
                {summary.overall_diagnostic_score}%
              </div>
              <div className="mt-1 text-xs text-slate-500">Average across tested topics</div>
            </div>

            <div className="rounded-xl border border-slate-200 bg-white p-4">
              <div className="text-xs font-medium text-slate-500">Revision Progress</div>
              <div className="mt-2 text-2xl font-bold tabular-nums text-slate-900">
                {summary.study_progress_percent}%
              </div>
              <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-slate-100">
                <div
                  className="h-full rounded-full bg-indigo-600"
                  style={{ width: `${Math.min(100, summary.study_progress_percent)}%` }}
                />
              </div>
            </div>
          </div>

          {/* Two-column Actionable Worklists */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            {/* Upcoming Revision Tasks */}
            <section className="rounded-xl border border-slate-200 bg-white">
              <div className="flex items-center justify-between border-b border-slate-200 px-5 py-3.5">
                <div className="flex items-center gap-2">
                  <CalendarClock className="h-4 w-4 text-indigo-600" />
                  <h2 className="text-sm font-semibold text-slate-900">Upcoming Priority Revision Tasks</h2>
                </div>
                <Link to="/revision" className="inline-flex items-center gap-1 text-xs font-medium text-indigo-600 hover:text-indigo-700">
                  Full plan <ArrowRight className="h-3.5 w-3.5" />
                </Link>
              </div>
              <div className="divide-y divide-slate-100">
                {summary.upcoming_revision_tasks.length === 0 ? (
                  <div className="p-5 text-sm text-slate-500">
                    No pending revision tasks. Generate an adaptive revision plan or mark tasks in Revision Plan.
                  </div>
                ) : (
                  summary.upcoming_revision_tasks.map((task) => (
                    <div key={task.id} className="flex items-start justify-between gap-4 px-5 py-3.5">
                      <div className="min-w-0">
                        <div className="flex items-center gap-2">
                          <span className="text-xs font-semibold text-slate-500">
                            Day {task.day_number} ({task.scheduled_date})
                          </span>
                          <StatusBadge category={task.category} />
                        </div>
                        <div className="mt-1 text-sm font-semibold text-slate-900">{task.topic_name}</div>
                        <div className="mt-0.5 text-xs text-slate-600">{task.recommended_activity}</div>
                      </div>
                      <div className="shrink-0 text-right">
                        <div className="text-sm font-semibold tabular-nums text-slate-900">
                          {task.allocated_duration}h
                        </div>
                        <div className="text-[11px] tabular-nums text-slate-500">
                          P: {task.priority.toFixed(2)}
                        </div>
                      </div>
                    </div>
                  ))
                )}
              </div>
            </section>

            {/* Recent Quiz Attempts */}
            <section className="rounded-xl border border-slate-200 bg-white">
              <div className="flex items-center justify-between border-b border-slate-200 px-5 py-3.5">
                <div className="flex items-center gap-2">
                  <ClipboardCheck className="h-4 w-4 text-indigo-600" />
                  <h2 className="text-sm font-semibold text-slate-900">Recent Diagnostic Quiz Attempts</h2>
                </div>
                <Link to="/quiz" className="inline-flex items-center gap-1 text-xs font-medium text-indigo-600 hover:text-indigo-700">
                  Take quiz <ArrowRight className="h-3.5 w-3.5" />
                </Link>
              </div>
              <div className="divide-y divide-slate-100">
                {summary.recent_quiz_attempts.length === 0 ? (
                  <div className="p-5 text-sm text-slate-500">
                    No quiz attempts yet. Start a diagnostic quiz on any topic.
                  </div>
                ) : (
                  summary.recent_quiz_attempts.map((att) => {
                    const cat = att.score >= 80 ? "Strong" : att.score >= 50 ? "Medium" : "Weak";
                    return (
                      <div key={att.id} className="flex items-center justify-between gap-4 px-5 py-3.5">
                        <div>
                          <div className="text-sm font-semibold text-slate-900">{att.topic_name}</div>
                          <div className="mt-0.5 text-xs text-slate-500">
                            {att.correct_count}/{att.total_questions} correct •{" "}
                            {new Date(att.attempt_date).toLocaleDateString()}
                          </div>
                        </div>
                        <div className="flex items-center gap-2.5">
                          <span className="text-sm font-bold tabular-nums text-slate-900">{att.score}%</span>
                          <StatusBadge category={cat} />
                        </div>
                      </div>
                    );
                  })
                )}
              </div>
            </section>
          </div>
        </>
      )}
    </div>
  );
}

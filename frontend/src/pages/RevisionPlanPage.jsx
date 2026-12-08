import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  CalendarClock,
  CheckCircle2,
  Circle,
  ClipboardCheck,
  Clock,
  SlidersHorizontal,
} from "lucide-react";
import { api } from "../api/client";
import EmptyState from "../components/EmptyState";
import StatusBadge from "../components/StatusBadge";

export default function RevisionPlanPage() {
  const [plan, setPlan] = useState(null);
  const [daysRemaining, setDaysRemaining] = useState(7);
  const [dailyHours, setDailyHours] = useState(2.5);
  const [startDate, setStartDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [loading, setLoading] = useState(true);
  const [generating, setGenerating] = useState(false);
  const [error, setError] = useState("");

  const loadPlan = async () => {
    setLoading(true);
    try {
      const data = await api.getRevisionPlan();
      setPlan(data);
      setDaysRemaining(data.days_remaining);
      setDailyHours(data.daily_hours);
      if (data.start_date) setStartDate(data.start_date);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadPlan();
  }, []);

  const handleGenerate = async (e) => {
    e.preventDefault();
    setError("");
    setGenerating(true);
    try {
      const data = await api.generateRevisionPlan(daysRemaining, dailyHours, startDate);
      setPlan(data);
    } catch (err) {
      setError(err.message || "Failed to generate revision plan.");
    } finally {
      setGenerating(false);
    }
  };

  const handleToggleStatus = async (task) => {
    const nextStatus = task.completion_status === "completed" ? "pending" : "completed";
    try {
      const updated = await api.updateTaskStatus(task.id, nextStatus);
      setPlan((prev) => ({
        ...prev,
        items: prev.items.map((i) => (i.id === task.id ? updated : i)),
      }));
    } catch (err) {
      setError(err.message);
    }
  };

  // Group tasks by day_number
  const groupedDays = (plan?.items || []).reduce((acc, item) => {
    const key = `${item.day_number}|${item.scheduled_date}`;
    if (!acc[key]) acc[key] = [];
    acc[key].push(item);
    return acc;
  }, {});

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">
          Personalized Adaptive Revision Plan
        </h1>
        <p className="mt-1 text-sm text-slate-600">
          Prioritized using <code className="rounded bg-slate-100 px-1.5 py-0.5 text-xs">Priority = (1 - Accuracy) × Exam Weightage</code>. Automatically adapts when you retest topics.
        </p>
      </div>

      {/* Plan Configuration Form */}
      <form
        onSubmit={handleGenerate}
        className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm"
      >
        <div className="mb-3 flex items-center gap-2 text-sm font-semibold text-slate-900">
          <SlidersHorizontal className="h-4 w-4 text-indigo-600" />
          Schedule Constraints
        </div>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-4">
          <div>
            <label className="block text-xs font-medium text-slate-700">Days Until Exam</label>
            <input
              type="number"
              min={1}
              max={90}
              value={daysRemaining}
              onChange={(e) => setDaysRemaining(Number(e.target.value))}
              className="mt-1.5 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm tabular-nums focus:border-indigo-500 focus:outline-none"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-700">Available Hours / Day</label>
            <input
              type="number"
              min={0.5}
              max={12}
              step={0.5}
              value={dailyHours}
              onChange={(e) => setDailyHours(Number(e.target.value))}
              className="mt-1.5 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm tabular-nums focus:border-indigo-500 focus:outline-none"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-700">Preferred Start Date</label>
            <input
              type="date"
              value={startDate}
              onChange={(e) => setStartDate(e.target.value)}
              className="mt-1.5 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
            />
          </div>
          <div className="flex items-end">
            <button
              type="submit"
              disabled={generating}
              className="w-full rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-50"
            >
              {generating ? "Adapting Schedule..." : "Generate Adaptive Plan"}
            </button>
          </div>
        </div>
      </form>

      {error && (
        <div className="rounded-lg border border-rose-200 bg-rose-50 p-3.5 text-sm text-rose-700">
          {error}
        </div>
      )}

      {loading ? (
        <div className="py-12 text-center text-sm text-slate-500">Loading adaptive revision schedule...</div>
      ) : !plan || plan.items.length === 0 ? (
        <EmptyState
          icon={CalendarClock}
          title="No revision schedule generated yet"
          description="Extract your syllabus topics first so Study Doctor can compute topic priorities and build your personalized day-by-day revision schedule."
          actionLabel="Go to Topic Map"
          actionTo="/topics"
        />
      ) : (
        <div className="space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 bg-white px-4 py-3 text-xs text-slate-600">
            <span>
              Total Scheduled: <strong className="text-slate-900">{plan.total_hours_scheduled} hours</strong> across{" "}
              <strong className="text-slate-900">{Object.keys(groupedDays).length} day(s)</strong> (Max{" "}
              {plan.daily_hours}h/day enforced)
            </span>
            <span>
              Completed:{" "}
              <strong className="text-emerald-700">
                {plan.items.filter((i) => i.completion_status === "completed").length}/{plan.items.length} tasks
              </strong>
            </span>
          </div>

          {Object.entries(groupedDays).map(([key, tasks]) => {
            const [dayNum, schedDate] = key.split("|");
            const dayTotal = tasks.reduce((s, t) => s + t.allocated_duration, 0).toFixed(2);
            return (
              <div key={key} className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
                <div className="flex items-center justify-between border-b border-slate-200 bg-slate-50 px-5 py-3">
                  <div className="text-sm font-bold text-slate-900">
                    Day {dayNum} — {schedDate}
                  </div>
                  <div className="inline-flex items-center gap-1.5 text-xs font-semibold tabular-nums text-slate-600">
                    <Clock className="h-3.5 w-3.5 text-slate-400" />
                    {Number(dayTotal)}h / {plan.daily_hours}h cap
                  </div>
                </div>

                <div className="divide-y divide-slate-100">
                  {tasks.map((task) => {
                    const done = task.completion_status === "completed";
                    return (
                      <div
                        key={task.id}
                        className={`flex flex-col justify-between gap-4 p-5 sm:flex-row sm:items-start ${
                          done ? "bg-slate-50/70 opacity-75" : ""
                        }`}
                      >
                        <div className="flex items-start gap-3">
                          <button
                            onClick={() => handleToggleStatus(task)}
                            className="mt-0.5 text-slate-400 hover:text-indigo-600"
                            aria-label="Toggle task completion"
                          >
                            {done ? (
                              <CheckCircle2 className="h-5 w-5 text-emerald-600" />
                            ) : (
                              <Circle className="h-5 w-5" />
                            )}
                          </button>
                          <div>
                            <div className="flex flex-wrap items-center gap-2">
                              <span
                                className={`text-sm font-bold ${
                                  done ? "line-through text-slate-500" : "text-slate-900"
                                }`}
                              >
                                {task.topic_name}
                              </span>
                              <StatusBadge category={task.category} />
                              <span className="rounded bg-indigo-50 px-2 py-0.5 text-[11px] font-semibold tabular-nums text-indigo-700">
                                Priority: {task.priority.toFixed(2)}
                              </span>
                            </div>
                            <p className="mt-1.5 text-xs font-medium text-slate-800">
                              Activity: {task.recommended_activity}
                            </p>
                            <p className="mt-1 text-xs text-slate-600">
                              Expected Outcome: {task.expected_outcome}
                            </p>
                            <p className="mt-1 text-xs text-slate-500">
                              Source Material: {task.related_source}
                            </p>
                          </div>
                        </div>

                        <div className="flex shrink-0 items-center gap-3 pl-8 sm:pl-0">
                          <span className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs font-bold tabular-nums text-slate-900">
                            {task.allocated_duration}h
                          </span>
                          <Link
                            to={`/quiz?topicId=${task.topic_id}`}
                            className="inline-flex items-center gap-1 rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-semibold text-white hover:bg-slate-800"
                          >
                            <ClipboardCheck className="h-3.5 w-3.5" />
                            Retest
                          </Link>
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

import React, { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { AlertCircle, BookOpen, MessageSquareText, Send, ShieldAlert } from "lucide-react";
import { api } from "../api/client";
import EmptyState from "../components/EmptyState";
import ModeBadge from "../components/ModeBadge";

export default function ExplainTopicPage() {
  const [searchParams] = useSearchParams();
  const initialTopicId = searchParams.get("topicId") || "";

  const [topics, setTopics] = useState([]);
  const [selectedTopicId, setSelectedTopicId] = useState(initialTopicId);
  const [question, setQuestion] = useState("");
  const [result, setResult] = useState(null);
  const [history, setHistory] = useState([]);
  const [loading, setLoading] = useState(true);
  const [asking, setAsking] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    async function load() {
      try {
        const [list, hist] = await Promise.all([api.getTopicsList(), api.getExplainHistory()]);
        const subtopics = list.filter((t) => t.level === "subtopic");
        const usable = subtopics.length > 0 ? subtopics : list;
        setTopics(usable);
        if (!selectedTopicId && usable.length > 0) {
          setSelectedTopicId(String(usable[0].id));
        }
        setHistory(hist);
      } catch (err) {
        setError(err.message);
      } finally {
        setLoading(false);
      }
    }
    load();
  }, []);

  const handleAsk = async (e) => {
    e.preventDefault();
    if (!selectedTopicId || !question.trim()) return;
    setError("");
    setAsking(true);
    try {
      const res = await api.explainTopic(selectedTopicId, question.trim());
      setResult(res);
      setQuestion("");
      const hist = await api.getExplainHistory();
      setHistory(hist);
    } catch (err) {
      setError(err.message || "Failed to generate grounded explanation.");
    } finally {
      setAsking(false);
    }
  };

  if (loading) {
    return <div className="py-12 text-center text-sm text-slate-500">Loading topic tutor...</div>;
  }

  if (topics.length === 0) {
    return (
      <EmptyState
        icon={MessageSquareText}
        title="No syllabus topics found"
        description="Upload your syllabus and study notes first so the grounded Explain This Topic tutor can retrieve your materials."
        actionLabel="Upload Materials"
        actionTo="/upload"
      />
    );
  }

  const selectedTopic = topics.find((t) => String(t.id) === String(selectedTopicId));

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">Explain This Topic Tutor</h1>
        <p className="mt-1 text-sm text-slate-600">
          Topic-scoped tutor strictly bound to your uploaded notes and textbooks. Will not answer outside-syllabus general queries.
        </p>
      </div>

      {/* Topic Selector & Question Form */}
      <form
        onSubmit={handleAsk}
        className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-4"
      >
        <div>
          <label className="block text-xs font-medium text-slate-700">Selected Syllabus Topic</label>
          <select
            value={selectedTopicId}
            onChange={(e) => setSelectedTopicId(e.target.value)}
            className="mt-1.5 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
          >
            {topics.map((t) => (
              <option key={t.id} value={t.id}>
                {t.parent_topic ? `${t.parent_topic} › ` : ""}
                {t.topic_name}
              </option>
            ))}
          </select>
        </div>

        <div>
          <label className="block text-xs font-medium text-slate-700">
            Ask a specific question about {selectedTopic?.topic_name || "this topic"}
          </label>
          <div className="mt-1.5 flex gap-2">
            <input
              type="text"
              required
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder={`e.g. How does ${selectedTopic?.topic_name || "this concept"} work?`}
              className="flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
            />
            <button
              type="submit"
              disabled={asking}
              className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-50"
            >
              <Send className="h-4 w-4" />
              {asking ? "Retrieving..." : "Explain"}
            </button>
          </div>
          <div className="mt-2 flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() =>
                setQuestion(`Explain the key formulas and rules of ${selectedTopic?.topic_name || "this topic"}`)
              }
              className="rounded-full border border-slate-200 bg-slate-50 px-2.5 py-1 text-xs text-slate-600 hover:bg-slate-100"
            >
              Explain key formulas & rules
            </button>
            <button
              type="button"
              onClick={() => setQuestion("What is quantum entanglement in astrophysics?")}
              className="rounded-full border border-slate-200 bg-slate-50 px-2.5 py-1 text-xs text-slate-600 hover:bg-slate-100"
            >
              Test out-of-material guard
            </button>
          </div>
        </div>
      </form>

      {error && (
        <div className="flex items-start gap-2 rounded-lg border border-rose-200 bg-rose-50 p-3.5 text-sm text-rose-700">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {/* Grounded Explanation Output */}
      {result && (
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-3">
            <div>
              <span className="text-xs font-semibold uppercase tracking-wide text-indigo-600">
                {result.topic_name}
              </span>
              <h2 className="text-sm font-bold text-slate-900">{result.question}</h2>
            </div>
            <ModeBadge mode={result.ai_mode} />
          </div>

          {!result.sufficient_material ? (
            <div className="flex items-start gap-2.5 rounded-lg border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
              <ShieldAlert className="mt-0.5 h-5 w-5 shrink-0 text-amber-700" />
              <div>
                <div className="font-semibold">Material Coverage Guard Triggered</div>
                <p className="mt-1">{result.explanation}</p>
              </div>
            </div>
          ) : (
            <div className="whitespace-pre-wrap text-sm leading-relaxed text-slate-800">
              {result.explanation}
            </div>
          )}

          {result.citations?.length > 0 && (
            <div className="border-t border-slate-100 pt-3">
              <div className="mb-2 flex items-center gap-1.5 text-xs font-semibold text-slate-700">
                <BookOpen className="h-3.5 w-3.5 text-indigo-600" />
                Verified Source Citations ({result.citations.length})
              </div>
              <div className="space-y-2">
                {result.citations.map((cit, idx) => (
                  <div key={idx} className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs">
                    <div className="font-semibold text-slate-800">
                      {cit.filename} — Page {cit.page_number} ({cit.section_heading})
                    </div>
                    <p className="mt-1 text-slate-600">{cit.excerpt}</p>
                  </div>
                ))}
              </div>
            </div>
          )}

          <div className="rounded-lg bg-slate-50 px-3 py-2 text-[11px] text-slate-500">
            <div>Stage A: {result.rag_pipeline?.stage_a_retrieval}</div>
            <div>Stage B: {result.rag_pipeline?.stage_b_generation}</div>
          </div>
        </div>
      )}

      {/* Recent Tutor Explanations */}
      {history.length > 0 && (
        <div className="rounded-xl border border-slate-200 bg-white">
          <div className="border-b border-slate-200 px-5 py-3">
            <h3 className="text-sm font-semibold text-slate-900">Recent Grounded Explanations</h3>
          </div>
          <div className="divide-y divide-slate-100">
            {history.slice(0, 5).map((h) => (
              <div key={h.id} className="p-4 text-xs">
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-indigo-700">{h.topic_name}</span>
                  <span className="text-slate-400">{new Date(h.created_at).toLocaleString()}</span>
                </div>
                <div className="mt-1 font-medium text-slate-900">{h.question}</div>
                <p className="mt-1 line-clamp-3 text-slate-600">{h.explanation}</p>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

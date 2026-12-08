import React, { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import {
  AlertCircle,
  ArrowLeft,
  ArrowRight,
  BookOpen,
  CalendarClock,
  CheckCircle2,
  ClipboardCheck,
  Database,
  XCircle,
} from "lucide-react";
import { api } from "../api/client";
import EmptyState from "../components/EmptyState";
import ModeBadge from "../components/ModeBadge";

export default function DiagnosticQuizPage() {
  const [searchParams] = useSearchParams();
  const initialTopicId = searchParams.get("topicId") || "";

  const [topics, setTopics] = useState([]);
  const [selectedTopicId, setSelectedTopicId] = useState(initialTopicId);
  const [numQuestions, setNumQuestions] = useState(3);
  const [quizData, setQuizData] = useState(null);
  const [currentIdx, setCurrentIdx] = useState(0);
  const [answers, setAnswers] = useState({});
  const [result, setResult] = useState(null);
  const [showChunks, setShowChunks] = useState(false);

  const [loadingTopics, setLoadingTopics] = useState(true);
  const [generating, setGenerating] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    async function load() {
      try {
        const list = await api.getTopicsList();
        const subtopics = list.filter((t) => t.level === "subtopic");
        const usable = subtopics.length > 0 ? subtopics : list;
        setTopics(usable);
        if (!selectedTopicId && usable.length > 0) {
          setSelectedTopicId(String(usable[0].id));
        }
      } catch (err) {
        setError(err.message);
      } finally {
        setLoadingTopics(false);
      }
    }
    load();
  }, []);

  const handleGenerateQuiz = async () => {
    if (!selectedTopicId) return;
    setError("");
    setResult(null);
    setQuizData(null);
    setAnswers({});
    setCurrentIdx(0);
    setGenerating(true);
    try {
      const res = await api.generateQuiz(selectedTopicId, numQuestions);
      setQuizData(res);
    } catch (err) {
      setError(err.message || "Failed to generate diagnostic quiz.");
    } finally {
      setGenerating(false);
    }
  };

  const handleAnswerChange = (questionId, value) => {
    setAnswers((prev) => ({ ...prev, [questionId]: value }));
  };

  const handleSubmitQuiz = async () => {
    if (!quizData?.questions?.length) return;
    setError("");
    setSubmitting(true);
    try {
      const payloadAnswers = quizData.questions.map((q) => ({
        question_id: q.question_id,
        student_answer: answers[q.question_id] || "",
      }));
      const res = await api.submitQuiz(quizData.topic_id, quizData.questions, payloadAnswers);
      setResult(res);
    } catch (err) {
      setError(err.message || "Failed to evaluate quiz.");
    } finally {
      setSubmitting(false);
    }
  };

  if (loadingTopics) {
    return <div className="py-12 text-center text-sm text-slate-500">Loading topics...</div>;
  }

  if (topics.length === 0) {
    return (
      <EmptyState
        icon={ClipboardCheck}
        title="No syllabus topics available for quizzing"
        description="Upload your syllabus and study notes, then extract your Topic Map before launching a diagnostic quiz."
        actionLabel="Go to Upload Materials"
        actionTo="/upload"
      />
    );
  }

  const currentQuestion = quizData?.questions?.[currentIdx];
  const answeredCount = quizData?.questions
    ? quizData.questions.filter((q) => (answers[q.question_id] || "").trim().length > 0).length
    : 0;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">Diagnostic Quiz</h1>
        <p className="mt-1 text-sm text-slate-600">
          Every question is grounded strictly in Stage A retrieved chunks from your private study materials.
        </p>
      </div>

      {/* Topic & Config Selector */}
      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <div className="grid grid-cols-1 gap-4 md:grid-cols-4">
          <div className="md:col-span-2">
            <label className="block text-xs font-medium text-slate-700">Select Topic to Diagnose</label>
            <select
              value={selectedTopicId}
              onChange={(e) => setSelectedTopicId(e.target.value)}
              className="mt-1.5 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
            >
              {topics.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.parent_topic ? `${t.parent_topic} › ` : ""}
                  {t.topic_name} (Weightage: {Math.round(t.exam_weightage * 100)}%)
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-700">Questions</label>
            <select
              value={numQuestions}
              onChange={(e) => setNumQuestions(Number(e.target.value))}
              className="mt-1.5 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
            >
              <option value={2}>2 Questions</option>
              <option value={3}>3 Questions</option>
            </select>
          </div>

          <div className="flex items-end">
            <button
              onClick={handleGenerateQuiz}
              disabled={generating || !selectedTopicId}
              className="w-full rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-50"
            >
              {generating ? "Retrieving & Generating..." : result || quizData ? "Start New Quiz" : "Generate Quiz"}
            </button>
          </div>
        </div>
      </div>

      {error && (
        <div className="flex items-start gap-2 rounded-lg border border-rose-200 bg-rose-50 p-3.5 text-sm text-rose-700">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {/* Insufficient Material Notice */}
      {quizData && !quizData.sufficient_material && (
        <div className="rounded-xl border border-amber-200 bg-amber-50 p-5">
          <h3 className="text-sm font-semibold text-amber-900">Insufficient Source Material</h3>
          <p className="mt-1 text-sm text-amber-800">{quizData.insufficient_reason}</p>
          <Link
            to="/upload"
            className="mt-3 inline-flex items-center rounded-lg bg-amber-900 px-3 py-1.5 text-xs font-semibold text-white hover:bg-amber-800"
          >
            Upload Notes for {quizData.topic_name}
          </Link>
        </div>
      )}

      {/* Active Quiz Interface */}
      {quizData && quizData.sufficient_material && !result && currentQuestion && (
        <div className="space-y-4">
          {/* RAG Transparency Bar */}
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white px-4 py-3 text-xs">
            <div className="flex items-center gap-3">
              <ModeBadge mode={quizData.ai_mode} />
              <span className="text-slate-600">
                Stage A retrieved {quizData.retrieved_chunks.length} grounded chunks for{" "}
                <strong>{quizData.topic_name}</strong>
              </span>
            </div>
            <button
              type="button"
              onClick={() => setShowChunks(!showChunks)}
              className="inline-flex items-center gap-1 font-medium text-indigo-600 hover:text-indigo-700"
            >
              <Database className="h-3.5 w-3.5" />
              {showChunks ? "Hide Retrieved Chunks" : "Inspect Retrieved Chunks"}
            </button>
          </div>

          {showChunks && (
            <div className="space-y-2 rounded-xl border border-slate-200 bg-slate-50 p-4 text-xs">
              {quizData.retrieved_chunks.map((c) => (
                <div key={c.chunk_id} className="rounded-lg border border-slate-200 bg-white p-3">
                  <div className="font-semibold text-slate-700">
                    {c.filename} — Page {c.page_number} ({c.section_heading})
                  </div>
                  <p className="mt-1 text-slate-600">{c.text}</p>
                </div>
              ))}
            </div>
          )}

          {/* Question Progress + Navigation Pills */}
          <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-4">
              <div className="flex items-center gap-2">
                {quizData.questions.map((q, idx) => {
                  const isAnswered = Boolean((answers[q.question_id] || "").trim());
                  return (
                    <button
                      key={q.question_id}
                      onClick={() => setCurrentIdx(idx)}
                      className={`h-8 w-8 rounded-lg text-xs font-semibold transition-colors ${
                        idx === currentIdx
                          ? "bg-indigo-600 text-white"
                          : isAnswered
                          ? "bg-emerald-50 text-emerald-700 border border-emerald-200"
                          : "bg-slate-100 text-slate-600 hover:bg-slate-200"
                      }`}
                    >
                      {idx + 1}
                    </button>
                  );
                })}
              </div>
              <div className="text-xs font-medium text-slate-500">
                Question {currentIdx + 1} of {quizData.questions.length} ({answeredCount} answered)
              </div>
            </div>

            {/* Question Metadata Citation */}
            <div className="mt-4 flex flex-wrap items-center gap-2 text-xs text-slate-500">
              <span className="rounded bg-indigo-50 px-2 py-0.5 font-medium text-indigo-700">
                {currentQuestion.topic_name}
                {currentQuestion.subtopic ? ` › ${currentQuestion.subtopic}` : ""}
              </span>
              <span className="rounded bg-slate-100 px-2 py-0.5 font-medium uppercase text-slate-700">
                {currentQuestion.question_type === "mcq" ? "Multiple Choice" : "Short Answer"}
              </span>
              <span className="inline-flex items-center gap-1 text-slate-500">
                <BookOpen className="h-3.5 w-3.5" />
                Source: {currentQuestion.source_filename}, Page {currentQuestion.page_number} ({currentQuestion.section_heading})
              </span>
            </div>

            <h2 className="mt-4 text-base font-semibold text-slate-900">
              {currentQuestion.question_text}
            </h2>

            {/* Answer Input */}
            <div className="mt-5">
              {currentQuestion.question_type === "mcq" ? (
                <div className="space-y-2.5">
                  {currentQuestion.options.map((opt, oIdx) => {
                    const checked = answers[currentQuestion.question_id] === opt;
                    return (
                      <label
                        key={oIdx}
                        className={`flex cursor-pointer items-center gap-3 rounded-lg border p-3.5 text-sm transition-colors ${
                          checked
                            ? "border-indigo-600 bg-indigo-50/70 font-medium text-slate-900"
                            : "border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
                        }`}
                      >
                        <input
                          type="radio"
                          name={currentQuestion.question_id}
                          value={opt}
                          checked={checked}
                          onChange={() => handleAnswerChange(currentQuestion.question_id, opt)}
                          className="h-4 w-4 text-indigo-600"
                        />
                        <span>{opt}</span>
                      </label>
                    );
                  })}
                </div>
              ) : (
                <div>
                  <textarea
                    rows={4}
                    value={answers[currentQuestion.question_id] || ""}
                    onChange={(e) => handleAnswerChange(currentQuestion.question_id, e.target.value)}
                    placeholder="Write your explanation in your own words. Evaluated semantically against the retrieved study material..."
                    className="w-full rounded-lg border border-slate-300 p-3 text-sm focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
                  />
                </div>
              )}
            </div>

            {/* Navigation & Submit */}
            <div className="mt-6 flex items-center justify-between border-t border-slate-100 pt-4">
              <button
                type="button"
                disabled={currentIdx === 0}
                onClick={() => setCurrentIdx((i) => Math.max(0, i - 1))}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 px-3.5 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-40"
              >
                <ArrowLeft className="h-3.5 w-3.5" /> Previous
              </button>

              {currentIdx < quizData.questions.length - 1 ? (
                <button
                  type="button"
                  onClick={() => setCurrentIdx((i) => i + 1)}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-4 py-2 text-xs font-semibold text-white hover:bg-slate-800"
                >
                  Next <ArrowRight className="h-3.5 w-3.5" />
                </button>
              ) : (
                <button
                  type="button"
                  onClick={handleSubmitQuiz}
                  disabled={submitting}
                  className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-5 py-2 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-50"
                >
                  <ClipboardCheck className="h-4 w-4" />
                  {submitting ? "Evaluating Answers..." : "Submit Diagnostic Quiz"}
                </button>
              )}
            </div>
          </div>
        </div>
      )}

      {/* Results & Answer Evaluation Screen */}
      {result && (
        <div className="space-y-5">
          <div className="rounded-xl border border-indigo-200 bg-indigo-50/60 p-5">
            <div className="flex flex-wrap items-center justify-between gap-4">
              <div>
                <div className="text-xs font-semibold uppercase tracking-wide text-indigo-700">
                  Diagnostic Evaluation Complete
                </div>
                <h2 className="mt-1 text-xl font-bold text-slate-900">
                  {result.topic_name}: {result.score}% ({result.correct_count}/{result.total_questions} correct)
                </h2>
                <p className="mt-1 text-xs text-slate-600">
                  Your Adaptive Revision Plan has been automatically recalculated based on this attempt.
                </p>
              </div>
              <div className="flex flex-wrap gap-2">
                <Link
                  to="/revision"
                  className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3.5 py-2 text-xs font-semibold text-white hover:bg-slate-800"
                >
                  <CalendarClock className="h-3.5 w-3.5" />
                  View Adapted Plan
                </Link>
              </div>
            </div>
          </div>

          <div className="space-y-3">
            {result.evaluations.map((ev, idx) => (
              <div
                key={ev.question_id}
                className={`rounded-xl border p-5 ${
                  ev.is_correct
                    ? "border-emerald-200 bg-white"
                    : "border-rose-200 bg-rose-50/30"
                }`}
              >
                <div className="flex items-start justify-between gap-3">
                  <div className="flex items-start gap-2.5">
                    {ev.is_correct ? (
                      <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-emerald-600" />
                    ) : (
                      <XCircle className="mt-0.5 h-5 w-5 shrink-0 text-rose-600" />
                    )}
                    <div>
                      <div className="text-xs font-semibold uppercase text-slate-500">
                        Question {idx + 1} • {ev.question_type === "mcq" ? "MCQ" : `Short Answer (Semantic match: ${Math.round(ev.semantic_score * 100)}%)`}
                      </div>
                      <h3 className="mt-0.5 text-sm font-semibold text-slate-900">{ev.question_text}</h3>
                    </div>
                  </div>
                  <span
                    className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                      ev.is_correct ? "bg-emerald-100 text-emerald-800" : "bg-rose-100 text-rose-800"
                    }`}
                  >
                    {ev.is_correct ? "Correct" : "Incorrect"}
                  </span>
                </div>

                <div className="mt-3 grid grid-cols-1 gap-3 pl-7 text-xs sm:grid-cols-2">
                  <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
                    <div className="font-semibold text-slate-600">Your Answer:</div>
                    <div className="mt-1 text-slate-900">{ev.student_answer}</div>
                  </div>
                  <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
                    <div className="font-semibold text-slate-600">Expected Answer:</div>
                    <div className="mt-1 text-slate-900">{ev.correct_answer}</div>
                  </div>
                </div>

                <div className="mt-3 pl-7 text-xs text-slate-700">
                  <span className="font-semibold">Evaluation: </span>
                  {ev.explanation}
                </div>
                <div className="mt-1.5 pl-7 text-xs text-indigo-700">
                  <span className="font-semibold">Source Citation: </span>
                  {ev.source_citation}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

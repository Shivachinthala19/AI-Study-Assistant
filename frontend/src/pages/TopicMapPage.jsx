import React, { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  BookOpen,
  ChevronDown,
  ChevronRight,
  ClipboardCheck,
  FileQuestion,
  Network,
  RefreshCw,
} from "lucide-react";
import { api } from "../api/client";
import EmptyState from "../components/EmptyState";

function TopicNode({ node, depth = 0, onStartQuiz }) {
  const [expanded, setExpanded] = useState(true);
  const hasChildren = node.children && node.children.length > 0;
  const isTestable = node.level === "subtopic" || (!hasChildren && node.level === "topic");

  const levelColors = {
    subject: "bg-slate-900 text-white",
    topic: "bg-indigo-50 text-indigo-700 border border-indigo-200",
    subtopic: "bg-slate-100 text-slate-700",
  };

  return (
    <div className={depth > 0 ? "ml-5 border-l border-slate-200 pl-4" : ""}>
      <div className="my-2 rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            {hasChildren ? (
              <button
                onClick={() => setExpanded(!expanded)}
                className="rounded p-1 text-slate-500 hover:bg-slate-100"
                aria-label="Toggle topic"
              >
                {expanded ? <ChevronDown className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />}
              </button>
            ) : (
              <span className="w-6" />
            )}

            <span className={`rounded px-2 py-0.5 text-[11px] font-semibold uppercase ${levelColors[node.level] || ""}`}>
              {node.level}
            </span>
            <h3 className="text-sm font-semibold text-slate-900">{node.topic_name}</h3>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <span className="inline-flex items-center gap-1 rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium tabular-nums text-slate-700">
              <FileQuestion className="h-3.5 w-3.5 text-slate-500" />
              Past Papers: {node.exam_frequency}
            </span>
            <span className="inline-flex items-center rounded-full bg-indigo-50 px-2.5 py-0.5 text-xs font-semibold tabular-nums text-indigo-700">
              Weightage: {Math.round((node.exam_weightage || 0) * 100)}%
            </span>
            {isTestable && (
              <button
                onClick={() => onStartQuiz(node.id)}
                className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-indigo-700"
              >
                <ClipboardCheck className="h-3.5 w-3.5" />
                Diagnose
              </button>
            )}
          </div>
        </div>

        {/* Related Materials & Mapped Past-Paper Questions (shown on leaf/topic nodes) */}
        {(node.related_materials?.length > 0 || node.past_paper_questions?.length > 0) && (
          <div className="mt-3 space-y-2 border-t border-slate-100 pt-3 pl-8 text-xs">
            {node.related_materials?.length > 0 && (
              <div className="flex flex-wrap items-start gap-1.5 text-slate-600">
                <BookOpen className="mt-0.5 h-3.5 w-3.5 shrink-0 text-slate-400" />
                <span className="font-medium text-slate-700">Study Materials:</span>
                <span>{node.related_materials.join(" • ")}</span>
              </div>
            )}
            {node.past_paper_questions?.length > 0 && node.level !== "topic" && (
              <div className="rounded-lg bg-slate-50 p-2.5">
                <div className="font-semibold text-slate-700">
                  Mapped Past-Paper Questions ({node.past_paper_questions.length}):
                </div>
                <ul className="mt-1 space-y-1 text-slate-600">
                  {node.past_paper_questions.map((pq, idx) => (
                    <li key={idx}>
                      • {pq.question}{" "}
                      <span className="text-slate-400">
                        ({pq.source_filename}, p. {pq.page_number})
                      </span>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        )}
      </div>

      {expanded && hasChildren && (
        <div>
          {node.children.map((child) => (
            <TopicNode key={child.id} node={child} depth={depth + 1} onStartQuiz={onStartQuiz} />
          ))}
        </div>
      )}
    </div>
  );
}

export default function TopicMapPage() {
  const navigate = useNavigate();
  const [tree, setTree] = useState([]);
  const [loading, setLoading] = useState(true);
  const [extracting, setExtracting] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  const loadTree = async () => {
    setLoading(true);
    try {
      const data = await api.getTopicTree();
      setTree(data);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadTree();
  }, []);

  const handleExtract = async () => {
    setError("");
    setMessage("");
    setExtracting(true);
    try {
      const res = await api.extractTopics();
      setTree(res.tree);
      setMessage(res.message);
    } catch (err) {
      setError(err.message);
    } finally {
      setExtracting(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">Syllabus Topic Map</h1>
          <p className="mt-1 text-sm text-slate-600">
            Automatically structured from your uploaded syllabus with past-paper question frequency and weightage.
          </p>
        </div>
        <button
          onClick={handleExtract}
          disabled={extracting}
          className="inline-flex items-center gap-2 rounded-lg bg-slate-900 px-4 py-2 text-sm font-semibold text-white hover:bg-slate-800 disabled:opacity-50"
        >
          <RefreshCw className={`h-4 w-4 ${extracting ? "animate-spin" : ""}`} />
          {extracting ? "Rebuilding Topic Tree..." : "Rebuild Topic Map"}
        </button>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-200 bg-rose-50 p-3.5 text-sm text-rose-700">
          {error}
        </div>
      )}
      {message && (
        <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-3.5 text-sm text-emerald-800">
          {message}
        </div>
      )}

      {loading ? (
        <div className="py-12 text-center text-sm text-slate-500">Loading syllabus topic tree...</div>
      ) : tree.length === 0 ? (
        <EmptyState
          icon={Network}
          title="No syllabus topics mapped yet"
          description="Upload a Syllabus document first, then click 'Extract & Map Topics' to build your interactive topic tree and past-paper weightage."
          actionLabel="Upload Syllabus"
          actionTo="/upload"
        />
      ) : (
        <div>
          {tree.map((subj) => (
            <TopicNode
              key={subj.id}
              node={subj}
              onStartQuiz={(topicId) => navigate(`/quiz?topicId=${topicId}`)}
            />
          ))}
        </div>
      )}
    </div>
  );
}

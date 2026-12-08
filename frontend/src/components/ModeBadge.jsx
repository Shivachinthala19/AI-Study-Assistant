import React from "react";
import { Sparkles, ShieldCheck } from "lucide-react";

export default function ModeBadge({ mode = "demo" }) {
  const normalized = (mode || "demo").toLowerCase();
  if (normalized === "gemini" || normalized === "openai") {
    return (
      <span
        title="Live AI Model connected with strict 2-stage RAG grounding"
        className="inline-flex items-center gap-1.5 rounded-full border border-indigo-200 bg-indigo-50 px-2.5 py-1 text-xs font-medium text-indigo-700"
      >
        <Sparkles className="h-3.5 w-3.5" />
        {normalized === "gemini" ? "Gemini RAG Mode" : "OpenAI RAG Mode"}
      </span>
    );
  }
  return (
    <span
      title="No external AI API key set. Running deterministic, source-grounded Demo Mode using your uploaded materials."
      className="inline-flex items-center gap-1.5 rounded-full border border-amber-200 bg-amber-50 px-2.5 py-1 text-xs font-medium text-amber-800"
    >
      <ShieldCheck className="h-3.5 w-3.5" />
      Grounded Demo Mode
    </span>
  );
}

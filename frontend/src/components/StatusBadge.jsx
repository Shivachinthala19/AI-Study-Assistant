import React from "react";

export default function StatusBadge({ category }) {
  const styles = {
    Weak: "border-rose-200 bg-rose-50 text-rose-700",
    Medium: "border-amber-200 bg-amber-50 text-amber-800",
    Strong: "border-emerald-200 bg-emerald-50 text-emerald-700",
    Unattempted: "border-slate-200 bg-slate-100 text-slate-600",
    completed: "border-emerald-200 bg-emerald-50 text-emerald-700",
    pending: "border-slate-200 bg-slate-100 text-slate-700",
    failed: "border-rose-200 bg-rose-50 text-rose-700",
    processing: "border-indigo-200 bg-indigo-50 text-indigo-700",
  };

  const cls = styles[category] || "border-slate-200 bg-slate-100 text-slate-700";

  return (
    <span className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-semibold ${cls}`}>
      {category}
    </span>
  );
}

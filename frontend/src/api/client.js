function resolveApiBase() {
  const raw = (import.meta.env.VITE_API_URL || "").trim().replace(/\/+$/, "");
  if (!raw) return "/api";
  return raw.endsWith("/api") ? raw : `${raw}/api`;
}

const API_BASE = resolveApiBase();

export function getStoredToken() {
  return localStorage.getItem("study_doctor_token");
}

export async function apiRequest(path, options = {}) {
  const token = getStoredToken();
  const headers = { ...(options.headers || {}) };

  if (!(options.body instanceof FormData) && !headers["Content-Type"]) {
    headers["Content-Type"] = "application/json";
  }
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }

  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  });

  if (res.status === 204) {
    return null;
  }

  let data = null;
  const contentType = res.headers.get("content-type") || "";
  if (contentType.includes("application/json")) {
    data = await res.json();
  } else {
    const text = await res.text();
    data = text ? { detail: text } : null;
  }

  if (!res.ok) {
    if (res.status === 401) {
      localStorage.removeItem("study_doctor_token");
      localStorage.removeItem("study_doctor_user");
    }
    const errMsg =
      data?.detail ||
      (Array.isArray(data) ? data.map((d) => d.msg).join(", ") : null) ||
      `Request failed (${res.status})`;
    throw new Error(typeof errMsg === "string" ? errMsg : JSON.stringify(errMsg));
  }

  return data;
}

export const api = {
  // Auth
  login: (email, password) =>
    apiRequest("/auth/login", { method: "POST", body: JSON.stringify({ email, password }) }),
  register: (name, email, password) =>
    apiRequest("/auth/register", { method: "POST", body: JSON.stringify({ name, email, password }) }),
  me: () => apiRequest("/auth/me"),
  health: () => apiRequest("/health"),

  // Documents
  listDocuments: () => apiRequest("/documents"),
  uploadDocument: (file, documentType) => {
    const form = new FormData();
    form.append("document_type", documentType);
    form.append("file", file);
    return apiRequest("/documents/upload", { method: "POST", body: form });
  },
  getDocumentChunks: (docId) => apiRequest(`/documents/${docId}/chunks`),
  deleteDocument: (docId) => apiRequest(`/documents/${docId}`, { method: "DELETE" }),

  // Topics
  extractTopics: () => apiRequest("/topics/extract", { method: "POST" }),
  getTopicTree: () => apiRequest("/topics/tree"),
  getTopicsList: () => apiRequest("/topics/list"),

  // Quiz
  generateQuiz: (topicId, numQuestions = 3) =>
    apiRequest("/quiz/generate", {
      method: "POST",
      body: JSON.stringify({ topic_id: Number(topicId), num_questions: numQuestions }),
    }),
  submitQuiz: (topicId, questions, answers) =>
    apiRequest("/quiz/submit", {
      method: "POST",
      body: JSON.stringify({ topic_id: Number(topicId), questions, answers }),
    }),
  getQuizAttempts: () => apiRequest("/quiz/attempts"),

  // Gap Report
  getGapReport: () => apiRequest("/gaps/report"),
  recalculateGaps: () => apiRequest("/gaps/recalculate", { method: "POST" }),

  // Revision Plan
  getRevisionPlan: () => apiRequest("/revision/plan"),
  generateRevisionPlan: (daysRemaining, dailyHours, startDate) =>
    apiRequest("/revision/generate", {
      method: "POST",
      body: JSON.stringify({
        days_remaining: Number(daysRemaining),
        daily_hours: Number(dailyHours),
        start_date: startDate || null,
      }),
    }),
  updateTaskStatus: (taskId, completionStatus) =>
    apiRequest(`/revision/tasks/${taskId}/status`, {
      method: "PATCH",
      body: JSON.stringify({ completion_status: completionStatus }),
    }),

  // Explain This Topic
  explainTopic: (topicId, question) =>
    apiRequest("/explain/ask", {
      method: "POST",
      body: JSON.stringify({ topic_id: Number(topicId), question }),
    }),
  getExplainHistory: () => apiRequest("/explain/history"),

  // Progress & Dashboard
  getDashboardSummary: () => apiRequest("/progress/summary"),
  getProgressDashboard: () => apiRequest("/progress/dashboard"),
};

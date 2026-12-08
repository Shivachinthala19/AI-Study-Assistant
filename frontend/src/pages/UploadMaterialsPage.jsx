import React, { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  AlertCircle,
  CheckCircle2,
  Eye,
  FileText,
  FileUp,
  Network,
  Trash2,
} from "lucide-react";
import { api } from "../api/client";
import StatusBadge from "../components/StatusBadge";

const DOC_TYPES = [
  { value: "syllabus", label: "Syllabus Document" },
  { value: "notes", label: "Study Notes" },
  { value: "textbook", label: "Textbook Chapter" },
  { value: "past_paper", label: "Past Examination Paper" },
];

export default function UploadMaterialsPage() {
  const navigate = useNavigate();
  const [documents, setDocuments] = useState([]);
  const [docType, setDocType] = useState("notes");
  const [selectedFile, setSelectedFile] = useState(null);
  const [uploading, setUploading] = useState(false);
  const [extracting, setExtracting] = useState(false);
  const [error, setError] = useState("");
  const [statusMsg, setStatusMsg] = useState("");
  const [previewChunks, setPreviewChunks] = useState(null);
  const [previewFilename, setPreviewFilename] = useState("");

  const loadDocuments = async () => {
    try {
      const docs = await api.listDocuments();
      setDocuments(docs);
    } catch (err) {
      setError(err.message);
    }
  };

  useEffect(() => {
    loadDocuments();
  }, []);

  const handleUpload = async (e) => {
    e.preventDefault();
    if (!selectedFile) {
      setError("Please select a PDF or TXT file before uploading.");
      return;
    }
    setError("");
    setStatusMsg("");
    setUploading(true);
    try {
      const created = await api.uploadDocument(selectedFile, docType);
      setStatusMsg(
        `Processed '${created.filename}' (${created.page_count} pages, ${created.chunk_count} indexed chunks in ChromaDB).`
      );
      setSelectedFile(null);
      const fileInput = document.getElementById("material-file-input");
      if (fileInput) fileInput.value = "";
      await loadDocuments();
    } catch (err) {
      setError(err.message || "Document upload failed.");
    } finally {
      setUploading(false);
    }
  };

  const handleDelete = async (docId) => {
    setError("");
    try {
      await api.deleteDocument(docId);
      if (previewChunks) setPreviewChunks(null);
      await loadDocuments();
    } catch (err) {
      setError(err.message);
    }
  };

  const handlePreviewChunks = async (doc) => {
    try {
      const chunks = await api.getDocumentChunks(doc.id);
      setPreviewFilename(doc.filename);
      setPreviewChunks(chunks);
    } catch (err) {
      setError(err.message);
    }
  };

  const handleRebuildTopicMap = async () => {
    setError("");
    setStatusMsg("");
    setExtracting(true);
    try {
      const res = await api.extractTopics();
      setStatusMsg(res.message);
      setTimeout(() => navigate("/topics"), 600);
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
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">Upload Study Materials</h1>
          <p className="mt-1 text-sm text-slate-600">
            Upload PDF or TXT files. Text is extracted with page numbers and section headings, chunked with overlap, and stored privately in ChromaDB.
          </p>
        </div>
        <button
          onClick={handleRebuildTopicMap}
          disabled={extracting || documents.length === 0}
          className="inline-flex items-center gap-2 rounded-lg bg-slate-900 px-4 py-2 text-sm font-semibold text-white hover:bg-slate-800 disabled:opacity-50"
        >
          <Network className="h-4 w-4" />
          {extracting ? "Mapping Syllabus..." : "Extract & Map Topics"}
        </button>
      </div>

      {error && (
        <div className="flex items-start gap-2 rounded-lg border border-rose-200 bg-rose-50 p-3.5 text-sm text-rose-700">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {statusMsg && (
        <div className="flex items-start gap-2 rounded-lg border border-emerald-200 bg-emerald-50 p-3.5 text-sm text-emerald-800">
          <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" />
          <span>{statusMsg}</span>
        </div>
      )}

      {/* Upload Form */}
      <form
        onSubmit={handleUpload}
        className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm"
      >
        <h2 className="text-sm font-semibold text-slate-900">Add New Document</h2>
        <div className="mt-4 grid grid-cols-1 gap-4 md:grid-cols-3">
          <div>
            <label className="block text-xs font-medium text-slate-700">Document Type</label>
            <select
              value={docType}
              onChange={(e) => setDocType(e.target.value)}
              className="mt-1.5 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
            >
              {DOC_TYPES.map((t) => (
                <option key={t.value} value={t.value}>
                  {t.label}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-700">File (PDF or TXT)</label>
            <input
              id="material-file-input"
              type="file"
              accept=".pdf,.txt"
              onChange={(e) => setSelectedFile(e.target.files?.[0] || null)}
              className="mt-1.5 block w-full text-sm text-slate-600 file:mr-3 file:rounded-lg file:border-0 file:bg-indigo-50 file:px-3 file:py-2 file:text-xs file:font-semibold file:text-indigo-700 hover:file:bg-indigo-100"
            />
          </div>

          <div className="flex items-end">
            <button
              type="submit"
              disabled={uploading || !selectedFile}
              className="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-50"
            >
              <FileUp className="h-4 w-4" />
              {uploading ? "Extracting & Embedding..." : "Upload & Index"}
            </button>
          </div>
        </div>
      </form>

      {/* Uploaded Documents Table */}
      <div className="overflow-hidden rounded-xl border border-slate-200 bg-white">
        <div className="border-b border-slate-200 px-5 py-3.5">
          <h2 className="text-sm font-semibold text-slate-900">
            Your Private Study Repository ({documents.length} files)
          </h2>
        </div>

        {documents.length === 0 ? (
          <div className="p-8 text-center text-sm text-slate-500">
            No documents uploaded yet. Start by uploading a Syllabus document, then Study Notes and Past Papers.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="px-5 py-3">Filename</th>
                  <th className="px-5 py-3">Type</th>
                  <th className="px-5 py-3">Status</th>
                  <th className="px-5 py-3">Pages</th>
                  <th className="px-5 py-3">Chunks</th>
                  <th className="px-5 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {documents.map((doc) => (
                  <tr key={doc.id} className="hover:bg-slate-50/60">
                    <td className="px-5 py-3 font-medium text-slate-900">
                      <div className="flex items-center gap-2">
                        <FileText className="h-4 w-4 text-slate-400" />
                        <span>{doc.filename}</span>
                      </div>
                      {doc.error_message && (
                        <div className="mt-0.5 text-xs text-rose-600">{doc.error_message}</div>
                      )}
                    </td>
                    <td className="px-5 py-3 capitalize text-slate-600">
                      {doc.document_type.replace("_", " ")}
                    </td>
                    <td className="px-5 py-3">
                      <StatusBadge category={doc.processing_status} />
                    </td>
                    <td className="px-5 py-3 tabular-nums text-slate-600">{doc.page_count}</td>
                    <td className="px-5 py-3 tabular-nums text-slate-600">{doc.chunk_count}</td>
                    <td className="px-5 py-3 text-right">
                      <div className="inline-flex items-center gap-2">
                        <button
                          onClick={() => handlePreviewChunks(doc)}
                          className="inline-flex items-center gap-1 rounded border border-slate-200 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100"
                        >
                          <Eye className="h-3.5 w-3.5" /> Chunks
                        </button>
                        <button
                          onClick={() => handleDelete(doc.id)}
                          className="inline-flex items-center gap-1 rounded border border-rose-200 px-2.5 py-1 text-xs font-medium text-rose-700 hover:bg-rose-50"
                        >
                          <Trash2 className="h-3.5 w-3.5" /> Delete
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Chunk Metadata Inspector */}
      {previewChunks && (
        <div className="rounded-xl border border-slate-200 bg-white p-5">
          <div className="flex items-center justify-between border-b border-slate-200 pb-3">
            <div>
              <h3 className="text-sm font-semibold text-slate-900">
                Indexed ChromaDB Chunks: {previewFilename}
              </h3>
              <p className="text-xs text-slate-500">
                Showing preserved student_id, document_type, page_number, and section_heading metadata.
              </p>
            </div>
            <button
              onClick={() => setPreviewChunks(null)}
              className="text-xs font-medium text-slate-500 hover:text-slate-800"
            >
              Close
            </button>
          </div>
          <div className="mt-4 max-h-80 space-y-3 overflow-y-auto pr-1">
            {previewChunks.map((ch) => (
              <div key={ch.chunk_id} className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs">
                <div className="mb-1.5 flex flex-wrap gap-2 font-mono text-[11px] text-slate-600">
                  <span className="rounded bg-white px-1.5 py-0.5 border border-slate-200">
                    student_id: {ch.student_id}
                  </span>
                  <span className="rounded bg-white px-1.5 py-0.5 border border-slate-200">
                    page: {ch.page_number}
                  </span>
                  <span className="rounded bg-white px-1.5 py-0.5 border border-slate-200">
                    section: {ch.section_heading}
                  </span>
                </div>
                <p className="whitespace-pre-wrap text-slate-800">{ch.text}</p>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

# Study Doctor AI — Full-Stack Diagnostic Study Application

An AI-powered **"Study Doctor"** web application that identifies what students do not understand, diagnoses specific knowledge gaps from their actual study materials and past papers, and continuously adapts a personalized revision plan.

Core workflow:
`Upload Materials → Build Topic Map → Diagnostic Quiz → Evaluate Answers → Identify Knowledge Gaps → Generate Revision Plan → Retest → Update Plan`

---

## Technology Stack

- **Frontend:** React.js (Vite), Tailwind CSS, React Router, Recharts, Lucide React
- **Backend:** Python, FastAPI, Uvicorn, SQLAlchemy, Pydantic
- **Database:** SQLite (`study_doctor.db`)
- **AI & RAG:** Google Gemini API (`google-genai`) or OpenAI API (`openai`), ChromaDB persistent vector store, PyMuPDF (`pymupdf`) for PDF text extraction

---

## Mandatory 2-Stage RAG Architecture

Retrieval and Generation are strictly separated across modules:

1. **Stage A — Retrieval (`backend/services/vector_store.py` & `stage_a_retrieve` in `backend/services/rag_pipeline.py`)**
   - Identifies the target topic and query.
   - Executes semantic similarity search in ChromaDB **strictly filtered by `where={"student_id": authenticated_user_id}`**.
   - Returns top chunks with complete metadata: `student_id`, `filename`, `document_type`, `page_number`, `section_heading`, and extracted `text`.
2. **Stage B — Generation (`stage_b_generate_json` in `backend/services/rag_pipeline.py`)**
   - Refuses to invoke any model if Stage A retrieved zero relevant chunks.
   - Passes **only** the Stage A retrieved chunks and task instructions to Gemini / OpenAI with strict JSON schema output and mandatory source citations.
   - Explicitly reports `sufficient_material=false` when the uploaded documents do not cover the requested topic or question.
   - When no external API key (`GEMINI_API_KEY` or `OPENAI_API_KEY`) is configured, the app runs in clearly labeled **Grounded Demo Mode** using deterministic, source-grounded extraction over the student's uploaded materials (never fabricating outside facts).

---

## Quick Start Setup

### 1. Environment Configuration
Copy `.env.example` to `.env` in the project root (optional if running in Grounded Demo Mode):
```bash
cp .env.example .env
```
To enable live LLM generation & cloud embeddings, add `GEMINI_API_KEY` (with `AI_PROVIDER=gemini`) or `OPENAI_API_KEY` (with `AI_PROVIDER=openai`).

### 2. Backend Setup & Run
```bash
cd backend
python -m pip install -r requirements.txt
python -m uvicorn main:app --reload --port 8000
```
On startup, the backend automatically creates all SQLite tables and seeds the assessment demo student (`student@demo.com` / `demo123`) with sample syllabus, mathematics & CS study notes, past exam paper, mapped topics, quiz attempt history, gap report, and an initial adaptive revision plan.

### 3. Frontend Setup & Run
```bash
cd frontend
npm install
npm run dev
```
Open **http://localhost:5173** in your browser.

---

## Assessment Demo Credentials
Displayed directly on the Login page with a one-click **"Use Demo Login"** button:
- **Email:** `student@demo.com`
- **Password:** `demo123`

---

## Automated End-to-End Tests
Run the full-stack API workflow test (demo login, student isolation, PDF/TXT upload, chunk metadata, topic mapping, RAG quiz generation, semantic short-answer evaluation, gap diagnosis, adaptive revision plan, retesting, and out-of-scope tutor guard):
```bash
cd backend
python -m pytest -v
```

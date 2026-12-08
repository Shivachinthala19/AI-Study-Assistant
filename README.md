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

---

## Deploying to Render (Backend) & Vercel (Frontend)

### 1. Deploy Backend on Render
This repository includes a [render.yaml](file:///c:/Users/shiva/OneDrive/Desktop/AI-Diagnostic/render.yaml) Blueprint.
1. Push this repository to GitHub.
2. In **Render Dashboard**, choose **New + → Blueprint** (or **Web Service** with Root Directory `backend`) and connect your repo.
3. Verify the settings:
   - **Root Directory:** `backend`
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `uvicorn main:app --host 0.0.0.0 --port $PORT`
   - **Health Check Path:** `/api/health`
4. Set optional environment variables (`GEMINI_API_KEY` or `OPENAI_API_KEY`) and after deploying your Vercel frontend, set `FRONTEND_ORIGIN` to your Vercel URL (e.g., `https://study-doctor.vercel.app`).
5. Copy your live Render URL (e.g., `https://study-doctor-backend.onrender.com`).

> **Note:** On Render's free tier, local disk (`study_doctor.db`, `chroma_db/`, `uploads/`) resets on redeploy/sleep, and `seed_demo.py` automatically re-seeds `student@demo.com` / `demo123` on every boot. Attach a Render Persistent Disk if you want permanent storage across redeploys.

### 2. Deploy Frontend on Vercel
This repository includes [frontend/vercel.json](file:///c:/Users/shiva/OneDrive/Desktop/AI-Diagnostic/frontend/vercel.json) with SPA route rewrites.
1. In **Vercel Dashboard**, click **Add New → Project** and import your GitHub repo.
2. Set **Root Directory** to `frontend` (Framework Preset: **Vite**).
3. Add the Environment Variable:
   - `VITE_API_URL` = `https://your-render-service.onrender.com`
4. Click **Deploy**.


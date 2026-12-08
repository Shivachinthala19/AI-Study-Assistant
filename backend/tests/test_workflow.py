import os
import sys
import tempfile
from pathlib import Path
import pymupdf
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

_TEST_TMP = Path(tempfile.mkdtemp(prefix="study_doctor_test_"))
os.environ["DATABASE_URL"] = f"sqlite:///{(_TEST_TMP / 'test.db').as_posix()}"
os.environ["CHROMA_PERSIST_DIR"] = str(_TEST_TMP / "chroma")
os.environ["UPLOAD_DIR"] = str(_TEST_TMP / "uploads")

from main import app


def _make_sample_pdf_bytes(pages_text: list[str]) -> bytes:
    doc = pymupdf.open()
    for txt in pages_text:
        page = doc.new_page()
        page.insert_text((72, 72), txt)
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def test_full_study_doctor_workflow():
    with TestClient(app) as client:
        # 1. Health & Demo Login
        health = client.get("/api/health")
        assert health.status_code == 200
        assert health.json()["status"] == "ok"

        demo_login = client.post(
            "/api/auth/login",
            json={"email": "student@demo.com", "password": "demo123"},
        )
        assert demo_login.status_code == 200
        demo_token = demo_login.json()["access_token"]
        demo_headers = {"Authorization": f"Bearer {demo_token}"}

        # Verify preloaded demo data
        summary = client.get("/api/progress/summary", headers=demo_headers)
        assert summary.status_code == 200
        s_json = summary.json()
        assert s_json["total_topics"] >= 5
        assert s_json["documents_count"] >= 4
        assert len(s_json["recent_quiz_attempts"]) >= 4

        gaps = client.get("/api/gaps/report", headers=demo_headers)
        assert gaps.status_code == 200
        assert gaps.json()["weak_count"] >= 1
        assert gaps.json()["strong_count"] >= 1

        # 2. Register a new isolated student
        import uuid
        unique_email = f"student_{uuid.uuid4().hex[:6]}@university.edu"
        reg = client.post(
            "/api/auth/register",
            json={"name": "Test Student", "email": unique_email, "password": "password123"},
        )
        assert reg.status_code == 201
        user_token = reg.json()["access_token"]
        user_id = reg.json()["user"]["id"]
        headers = {"Authorization": f"Bearer {user_token}"}

        # Verify strict isolation (0 docs, 0 topics)
        docs_init = client.get("/api/documents", headers=headers)
        assert docs_init.status_code == 200
        assert docs_init.json() == []

        # 3. Upload Syllabus (TXT), Notes (PDF), and Past Paper (TXT)
        syllabus_txt = b"Subject: Physics\n1. Mechanics\n1.1 Newton Laws\n1.2 Work and Energy\n"
        res_syl = client.post(
            "/api/documents/upload",
            headers=headers,
            data={"document_type": "syllabus"},
            files={"file": ("physics_syllabus.txt", syllabus_txt, "text/plain")},
        )
        assert res_syl.status_code == 201
        assert res_syl.json()["processing_status"] == "completed"

        pdf_bytes = _make_sample_pdf_bytes([
            "1.1 Newton Laws\nNewton First Law is defined as an object remains at rest or in uniform motion unless acted on by a net external force.\nNewton Second Law equals F = m * a, relating net force, mass, and acceleration.",
            "1.2 Work and Energy\nKinetic Energy is defined as KE = 0.5 * m * v^2 for an object of mass m moving at velocity v.\nWork-Energy Theorem states that net work done equals the change in kinetic energy.",
        ])
        res_notes = client.post(
            "/api/documents/upload",
            headers=headers,
            data={"document_type": "notes"},
            files={"file": ("physics_notes.pdf", pdf_bytes, "application/pdf")},
        )
        assert res_notes.status_code == 201
        notes_doc = res_notes.json()
        assert notes_doc["page_count"] == 2
        assert notes_doc["chunk_count"] >= 2

        # Check chunk metadata preservation
        chunks_res = client.get(f"/api/documents/{notes_doc['id']}/chunks", headers=headers)
        assert chunks_res.status_code == 200
        chunks = chunks_res.json()
        assert all(c["student_id"] == user_id for c in chunks)
        assert any(c["page_number"] == 2 for c in chunks)

        past_txt = (
            b"Q1. State Newton Second Law F = m * a and apply it to a 4 kg block. [8 marks]\n"
            b"Q2. Explain Newton First Law of inertia with an example. [6 marks]\n"
            b"Q3. Derive kinetic energy KE = 0.5 * m * v^2 using the Work-Energy Theorem. [5 marks]\n"
        )
        res_past = client.post(
            "/api/documents/upload",
            headers=headers,
            data={"document_type": "past_paper"},
            files={"file": ("physics_past.txt", past_txt, "text/plain")},
        )
        assert res_past.status_code == 201

        # 4. Extract Topic Map
        extract = client.post("/api/topics/extract", headers=headers)
        assert extract.status_code == 200
        ex_json = extract.json()
        assert ex_json["topics_extracted"] >= 3
        assert ex_json["past_papers_mapped"] >= 2

        flat_topics = client.get("/api/topics/list", headers=headers).json()
        newton_topic = next(t for t in flat_topics if "Newton" in t["topic_name"])

        # 5. Generate Diagnostic Quiz (Stage A -> Stage B)
        quiz_res = client.post(
            "/api/quiz/generate",
            headers=headers,
            json={"topic_id": newton_topic["id"], "num_questions": 2},
        )
        assert quiz_res.status_code == 200
        quiz = quiz_res.json()
        assert quiz["sufficient_material"] is True
        assert len(quiz["questions"]) >= 2
        assert all(q["source_filename"] for q in quiz["questions"])

        # 6. Submit wrong answers first -> verify Weak gap & Revision Plan
        wrong_answers = [
            {"question_id": q["question_id"], "student_answer": "completely wrong guess"}
            for q in quiz["questions"]
        ]
        sub_wrong = client.post(
            "/api/quiz/submit",
            headers=headers,
            json={"topic_id": newton_topic["id"], "questions": quiz["questions"], "answers": wrong_answers},
        )
        assert sub_wrong.status_code == 200
        assert sub_wrong.json()["score"] == 0.0

        gap_after_wrong = client.get("/api/gaps/report", headers=headers).json()
        newton_gap = next(i for i in gap_after_wrong["items"] if i["topic_id"] == newton_topic["id"])
        assert newton_gap["category"] == "Weak"

        plan_res = client.post(
            "/api/revision/generate",
            headers=headers,
            json={"days_remaining": 5, "daily_hours": 2.0},
        )
        assert plan_res.status_code == 200
        assert len(plan_res.json()["items"]) >= 1

        # 7. Retest with correct answers -> verify score rises & plan adapts
        good_answers = [
            {"question_id": q["question_id"], "student_answer": q["correct_answer"]}
            for q in quiz["questions"]
        ]
        sub_good = client.post(
            "/api/quiz/submit",
            headers=headers,
            json={"topic_id": newton_topic["id"], "questions": quiz["questions"], "answers": good_answers},
        )
        assert sub_good.status_code == 200
        assert sub_good.json()["score"] == 100.0

        prog = client.get("/api/progress/dashboard", headers=headers).json()
        assert prog["total_attempts"] == 2
        assert prog["overall_improvement"] > 0

        # 8. Explain This Topic: Grounded + Out-of-scope guard
        expl_ok = client.post(
            "/api/explain/ask",
            headers=headers,
            json={"topic_id": newton_topic["id"], "question": "Explain Newton Second Law"},
        )
        assert expl_ok.status_code == 200
        assert expl_ok.json()["sufficient_material"] is True
        assert len(expl_ok.json()["citations"]) >= 1

        expl_oos = client.post(
            "/api/explain/ask",
            headers=headers,
            json={"topic_id": newton_topic["id"], "question": "What is dark matter astrophysics?"},
        )
        assert expl_oos.status_code == 200
        assert expl_oos.json()["sufficient_material"] is False

from datetime import datetime, timedelta, date
from pathlib import Path
import shutil
from sqlalchemy.orm import Session

from auth import hash_password
from config import get_settings
from models import Document, QuizAttempt, Topic, User
from services.document_processor import chunk_pages_with_metadata, extract_document_pages
from services.gap_analyzer import recalculate_gap_report
from services.revision_planner import generate_adaptive_revision_plan
from services.topic_mapper import extract_and_map_topics
from services.vector_store import vector_store

settings = get_settings()
DEMO_DATA_DIR = Path(__file__).resolve().parent / "demo_data"


def ensure_demo_user_seeded(db: Session) -> User:
    demo_email = "student@demo.com"
    existing = db.query(User).filter(User.email == demo_email).first()
    if existing:
        # Ensure documents & topics exist if DB was partially initialized
        doc_count = db.query(Document).filter(Document.user_id == existing.id).count()
        if doc_count > 0:
            return existing
        user = existing
    else:
        user = User(
            name="Alex Morgan (Demo Student)",
            email=demo_email,
            password_hash=hash_password("demo123"),
        )
        db.add(user)
        db.commit()
        db.refresh(user)

    demo_files = [
        ("sample_syllabus.txt", "syllabus"),
        ("sample_notes_mathematics.txt", "notes"),
        ("sample_notes_cs.txt", "notes"),
        ("sample_past_paper.txt", "past_paper"),
    ]

    user_upload_dir = Path(settings.UPLOAD_DIR) / f"student_{user.id}"
    user_upload_dir.mkdir(parents=True, exist_ok=True)

    for fname, doc_type in demo_files:
        src_path = DEMO_DATA_DIR / fname
        if not src_path.exists():
            continue
        dest_path = user_upload_dir / fname
        shutil.copy2(src_path, dest_path)

        doc_row = Document(
            user_id=user.id,
            filename=fname,
            document_type=doc_type,
            processing_status="processing",
            file_path=str(dest_path),
        )
        db.add(doc_row)
        db.flush()

        pages = extract_document_pages(dest_path)
        chunks = chunk_pages_with_metadata(
            pages=pages,
            student_id=user.id,
            filename=fname,
            document_type=doc_type,
            document_id=doc_row.id,
        )
        vector_store.add_chunks(chunks)
        doc_row.page_count = len(pages)
        doc_row.chunk_count = len(chunks)
        doc_row.processing_status = "completed"

    db.commit()

    # Build topic map & past-paper mapping
    topics, _, _, _ = extract_and_map_topics(db, user.id)
    by_name = {t.topic_name: t for t in topics}

    now = datetime.utcnow()

    def _seed_attempt(
        topic_name: str,
        days_ago: int,
        questions: list[dict],
        answers: list[dict],
        evaluations: list[dict],
    ):
        t = by_name.get(topic_name)
        if not t:
            return
        correct = sum(1 for ev in evaluations if ev["is_correct"])
        total = len(evaluations)
        score = round((correct / total) * 100.0, 1) if total else 0.0
        att = QuizAttempt(
            user_id=user.id,
            topic_id=t.id,
            topic_name=t.topic_name,
            questions=questions,
            student_answers=answers,
            evaluations=evaluations,
            score=score,
            correct_count=correct,
            total_questions=total,
            ai_mode="demo",
            attempt_date=now - timedelta(days=days_ago),
        )
        db.add(att)

    # 1) Linear Equations: Attempt 1 (33.3%) -> Attempt 2 (66.7%) -> Attempt 3 (100%)
    _seed_attempt(
        "Linear Equations",
        days_ago=5,
        questions=[
            {
                "question_id": "seed_le_1",
                "question_type": "mcq",
                "question_text": "What is the slope formula between two points (x1, y1) and (x2, y2)?",
                "options": ["(y2 - y1) / (x2 - x1)", "(x2 - x1) / (y2 - y1)", "(y2 + y1) / (x2 + x1)", "m = c / x"],
                "correct_answer": "(y2 - y1) / (x2 - x1)",
                "topic_name": "Algebra",
                "subtopic": "Linear Equations",
                "source_filename": "sample_notes_mathematics.txt",
                "page_number": 1,
                "section_heading": "1.1 Linear Equations",
            },
            {
                "question_id": "seed_le_2",
                "question_type": "mcq",
                "question_text": "When do two linear equations form an inconsistent system with no solution?",
                "options": ["Same slope m1 = m2 and different intercepts", "Different slopes m1 != m2", "Same slope and same intercept", "When c = 0"],
                "correct_answer": "Same slope m1 = m2 and different intercepts",
                "topic_name": "Algebra",
                "subtopic": "Linear Equations",
                "source_filename": "sample_notes_mathematics.txt",
                "page_number": 1,
                "section_heading": "1.1 Linear Equations",
            },
            {
                "question_id": "seed_le_3",
                "question_type": "short_answer",
                "question_text": "List the methods used to solve a system of two linear equations simultaneously.",
                "options": [],
                "correct_answer": "Two linear equations can be solved simultaneously using substitution, elimination, or Gaussian row reduction.",
                "topic_name": "Algebra",
                "subtopic": "Linear Equations",
                "source_filename": "sample_notes_mathematics.txt",
                "page_number": 1,
                "section_heading": "1.1 Linear Equations",
            },
        ],
        answers=[
            {"question_id": "seed_le_1", "student_answer": "(y2 - y1) / (x2 - x1)"},
            {"question_id": "seed_le_2", "student_answer": "Different slopes m1 != m2"},
            {"question_id": "seed_le_3", "student_answer": "Only quadratic formula"},
        ],
        evaluations=[
            {
                "question_id": "seed_le_1",
                "question_text": "What is the slope formula between two points (x1, y1) and (x2, y2)?",
                "question_type": "mcq",
                "student_answer": "(y2 - y1) / (x2 - x1)",
                "correct_answer": "(y2 - y1) / (x2 - x1)",
                "is_correct": True,
                "semantic_score": 1.0,
                "explanation": "Correct. Matches sample_notes_mathematics.txt, Page 1.",
                "source_citation": "sample_notes_mathematics.txt, Page 1 (1.1 Linear Equations)",
            },
            {
                "question_id": "seed_le_2",
                "question_text": "When do two linear equations form an inconsistent system with no solution?",
                "question_type": "mcq",
                "student_answer": "Different slopes m1 != m2",
                "correct_answer": "Same slope m1 = m2 and different intercepts",
                "is_correct": False,
                "semantic_score": 0.0,
                "explanation": "Incorrect. Parallel lines have equal slope m1 = m2 and different intercepts.",
                "source_citation": "sample_notes_mathematics.txt, Page 1 (1.1 Linear Equations)",
            },
            {
                "question_id": "seed_le_3",
                "question_text": "List the methods used to solve a system of two linear equations simultaneously.",
                "question_type": "short_answer",
                "student_answer": "Only quadratic formula",
                "correct_answer": "Two linear equations can be solved simultaneously using substitution, elimination, or Gaussian row reduction.",
                "is_correct": False,
                "semantic_score": 0.1,
                "explanation": "Missed substitution, elimination, and Gaussian row reduction (sample_notes_mathematics.txt, Page 1).",
                "source_citation": "sample_notes_mathematics.txt, Page 1 (1.1 Linear Equations)",
            },
        ],
    )

    _seed_attempt(
        "Linear Equations",
        days_ago=2,
        questions=[
            {
                "question_id": "seed_le_4",
                "question_type": "mcq",
                "question_text": "In y = mx + c, what does c represent?",
                "options": ["The y-intercept", "The slope", "The discriminant", "The x-intercept"],
                "correct_answer": "The y-intercept",
                "topic_name": "Algebra",
                "subtopic": "Linear Equations",
                "source_filename": "sample_notes_mathematics.txt",
                "page_number": 1,
                "section_heading": "1.1 Linear Equations",
            },
            {
                "question_id": "seed_le_5",
                "question_type": "mcq",
                "question_text": "When do two linear equations form an inconsistent system with no solution?",
                "options": ["Same slope m1 = m2 and different intercepts", "Different slopes m1 != m2", "When x = 0", "Never"],
                "correct_answer": "Same slope m1 = m2 and different intercepts",
                "topic_name": "Algebra",
                "subtopic": "Linear Equations",
                "source_filename": "sample_notes_mathematics.txt",
                "page_number": 1,
                "section_heading": "1.1 Linear Equations",
            },
            {
                "question_id": "seed_le_6",
                "question_type": "short_answer",
                "question_text": "List the methods used to solve a system of two linear equations simultaneously.",
                "options": [],
                "correct_answer": "Substitution, elimination, or Gaussian row reduction.",
                "topic_name": "Algebra",
                "subtopic": "Linear Equations",
                "source_filename": "sample_notes_mathematics.txt",
                "page_number": 1,
                "section_heading": "1.1 Linear Equations",
            },
        ],
        answers=[
            {"question_id": "seed_le_4", "student_answer": "The y-intercept"},
            {"question_id": "seed_le_5", "student_answer": "Same slope m1 = m2 and different intercepts"},
            {"question_id": "seed_le_6", "student_answer": "Substitution, elimination, or Gaussian row reduction"},
        ],
        evaluations=[
            {
                "question_id": "seed_le_4",
                "question_text": "In y = mx + c, what does c represent?",
                "question_type": "mcq",
                "student_answer": "The y-intercept",
                "correct_answer": "The y-intercept",
                "is_correct": True,
                "semantic_score": 1.0,
                "explanation": "Correct per sample_notes_mathematics.txt, Page 1.",
                "source_citation": "sample_notes_mathematics.txt, Page 1 (1.1 Linear Equations)",
            },
            {
                "question_id": "seed_le_5",
                "question_text": "When do two linear equations form an inconsistent system with no solution?",
                "question_type": "mcq",
                "student_answer": "Same slope m1 = m2 and different intercepts",
                "correct_answer": "Same slope m1 = m2 and different intercepts",
                "is_correct": True,
                "semantic_score": 1.0,
                "explanation": "Correct per sample_notes_mathematics.txt, Page 1.",
                "source_citation": "sample_notes_mathematics.txt, Page 1 (1.1 Linear Equations)",
            },
            {
                "question_id": "seed_le_6",
                "question_text": "List the methods used to solve a system of two linear equations simultaneously.",
                "question_type": "short_answer",
                "student_answer": "Substitution, elimination, or Gaussian row reduction",
                "correct_answer": "Substitution, elimination, or Gaussian row reduction.",
                "is_correct": True,
                "semantic_score": 0.96,
                "explanation": "Semantically accurate answer matching sample_notes_mathematics.txt, Page 1.",
                "source_citation": "sample_notes_mathematics.txt, Page 1 (1.1 Linear Equations)",
            },
        ],
    )

    # 2) Quadratic Equations: Weak (33.3%) with High Exam Weightage
    _seed_attempt(
        "Quadratic Equations",
        days_ago=3,
        questions=[
            {
                "question_id": "seed_qe_1",
                "question_type": "mcq",
                "question_text": "What does D < 0 indicate for the discriminant D = b^2 - 4ac?",
                "options": ["Two complex conjugate roots and no real roots", "Two distinct real roots", "One repeated real root", "Infinite roots"],
                "correct_answer": "Two complex conjugate roots and no real roots",
                "topic_name": "Algebra",
                "subtopic": "Quadratic Equations",
                "source_filename": "sample_notes_mathematics.txt",
                "page_number": 2,
                "section_heading": "1.2 Quadratic Equations",
            },
            {
                "question_id": "seed_qe_2",
                "question_type": "mcq",
                "question_text": "For ax^2 + bx + c = 0, what are the sum and product of roots?",
                "options": ["Sum is -b/a and product is c/a", "Sum is b/a and product is -c/a", "Sum is c/a and product is -b/a", "Sum is -2a/b and product is ac"],
                "correct_answer": "Sum is -b/a and product is c/a",
                "topic_name": "Algebra",
                "subtopic": "Quadratic Equations",
                "source_filename": "sample_notes_mathematics.txt",
                "page_number": 2,
                "section_heading": "1.2 Quadratic Equations",
            },
            {
                "question_id": "seed_qe_3",
                "question_type": "short_answer",
                "question_text": "State the quadratic formula and explain what happens when D = 0.",
                "options": [],
                "correct_answer": "x = (-b +/- sqrt(b^2 - 4ac)) / (2a); when D = 0 there is one repeated real root at x = -b / (2a).",
                "topic_name": "Algebra",
                "subtopic": "Quadratic Equations",
                "source_filename": "sample_notes_mathematics.txt",
                "page_number": 2,
                "section_heading": "1.2 Quadratic Equations",
            },
        ],
        answers=[
            {"question_id": "seed_qe_1", "student_answer": "Two complex conjugate roots and no real roots"},
            {"question_id": "seed_qe_2", "student_answer": "Sum is b/a and product is -c/a"},
            {"question_id": "seed_qe_3", "student_answer": "x = -b / a and there are two roots"},
        ],
        evaluations=[
            {
                "question_id": "seed_qe_1",
                "question_text": "What does D < 0 indicate for the discriminant D = b^2 - 4ac?",
                "question_type": "mcq",
                "student_answer": "Two complex conjugate roots and no real roots",
                "correct_answer": "Two complex conjugate roots and no real roots",
                "is_correct": True,
                "semantic_score": 1.0,
                "explanation": "Correct per sample_notes_mathematics.txt, Page 2.",
                "source_citation": "sample_notes_mathematics.txt, Page 2 (1.2 Quadratic Equations)",
            },
            {
                "question_id": "seed_qe_2",
                "question_text": "For ax^2 + bx + c = 0, what are the sum and product of roots?",
                "question_type": "mcq",
                "student_answer": "Sum is b/a and product is -c/a",
                "correct_answer": "Sum is -b/a and product is c/a",
                "is_correct": False,
                "semantic_score": 0.0,
                "explanation": "Incorrect signs. Sum of roots is -b/a and product is c/a (sample_notes_mathematics.txt, Page 2).",
                "source_citation": "sample_notes_mathematics.txt, Page 2 (1.2 Quadratic Equations)",
            },
            {
                "question_id": "seed_qe_3",
                "question_text": "State the quadratic formula and explain what happens when D = 0.",
                "question_type": "short_answer",
                "student_answer": "x = -b / a and there are two roots",
                "correct_answer": "x = (-b +/- sqrt(b^2 - 4ac)) / (2a); when D = 0 there is one repeated real root at x = -b / (2a).",
                "is_correct": False,
                "semantic_score": 0.22,
                "explanation": "Missing sqrt(b^2 - 4ac) and denominator 2a; D = 0 produces one repeated real root at -b/(2a).",
                "source_citation": "sample_notes_mathematics.txt, Page 2 (1.2 Quadratic Equations)",
            },
        ],
    )

    # 3) Differentiation Rules: Weak (33.3%) with High Exam Weightage
    _seed_attempt(
        "Differentiation Rules",
        days_ago=2,
        questions=[
            {
                "question_id": "seed_dr_1",
                "question_type": "mcq",
                "question_text": "What is the derivative of u(x) * v(x) according to the Product Rule?",
                "options": ["u'(x)*v(x) + u(x)*v'(x)", "u'(x)*v'(x)", "u'(x)*v(x) - u(x)*v'(x)", "u(x) / v'(x)"],
                "correct_answer": "u'(x)*v(x) + u(x)*v'(x)",
                "topic_name": "Calculus",
                "subtopic": "Differentiation Rules",
                "source_filename": "sample_notes_mathematics.txt",
                "page_number": 5,
                "section_heading": "2.2 Differentiation Rules",
            },
            {
                "question_id": "seed_dr_2",
                "question_type": "mcq",
                "question_text": "How does the second derivative test classify a local minimum at a stationary point?",
                "options": ["f''(x) > 0", "f''(x) < 0", "f'(x) > 0", "f''(x) = 0 always"],
                "correct_answer": "f''(x) > 0",
                "topic_name": "Calculus",
                "subtopic": "Differentiation Rules",
                "source_filename": "sample_notes_mathematics.txt",
                "page_number": 5,
                "section_heading": "2.2 Differentiation Rules",
            },
            {
                "question_id": "seed_dr_3",
                "question_type": "short_answer",
                "question_text": "State the Chain Rule for differentiating a composite function f(g(x)).",
                "options": [],
                "correct_answer": "For a composite function f(g(x)), the derivative is f'(g(x)) * g'(x).",
                "topic_name": "Calculus",
                "subtopic": "Differentiation Rules",
                "source_filename": "sample_notes_mathematics.txt",
                "page_number": 5,
                "section_heading": "2.2 Differentiation Rules",
            },
        ],
        answers=[
            {"question_id": "seed_dr_1", "student_answer": "u'(x)*v(x) + u(x)*v'(x)"},
            {"question_id": "seed_dr_2", "student_answer": "f''(x) < 0"},
            {"question_id": "seed_dr_3", "student_answer": "f'(x) + g'(x)"},
        ],
        evaluations=[
            {
                "question_id": "seed_dr_1",
                "question_text": "What is the derivative of u(x) * v(x) according to the Product Rule?",
                "question_type": "mcq",
                "student_answer": "u'(x)*v(x) + u(x)*v'(x)",
                "correct_answer": "u'(x)*v(x) + u(x)*v'(x)",
                "is_correct": True,
                "semantic_score": 1.0,
                "explanation": "Correct per sample_notes_mathematics.txt, Page 5.",
                "source_citation": "sample_notes_mathematics.txt, Page 5 (2.2 Differentiation Rules)",
            },
            {
                "question_id": "seed_dr_2",
                "question_text": "How does the second derivative test classify a local minimum at a stationary point?",
                "question_type": "mcq",
                "student_answer": "f''(x) < 0",
                "correct_answer": "f''(x) > 0",
                "is_correct": False,
                "semantic_score": 0.0,
                "explanation": "Incorrect: f''(x) < 0 indicates a local maximum; f''(x) > 0 indicates a local minimum.",
                "source_citation": "sample_notes_mathematics.txt, Page 5 (2.2 Differentiation Rules)",
            },
            {
                "question_id": "seed_dr_3",
                "question_text": "State the Chain Rule for differentiating a composite function f(g(x)).",
                "question_type": "short_answer",
                "student_answer": "f'(x) + g'(x)",
                "correct_answer": "For a composite function f(g(x)), the derivative is f'(g(x)) * g'(x).",
                "is_correct": False,
                "semantic_score": 0.18,
                "explanation": "Chain rule requires multiplying outer derivative at g(x) by inner derivative g'(x).",
                "source_citation": "sample_notes_mathematics.txt, Page 5 (2.2 Differentiation Rules)",
            },
        ],
    )

    # 4) Binary Search Trees: Medium (66.7%)
    _seed_attempt(
        "Binary Search Trees",
        days_ago=1,
        questions=[
            {
                "question_id": "seed_bst_1",
                "question_type": "mcq",
                "question_text": "Which traversal of a Binary Search Tree always produces keys in sorted ascending order?",
                "options": ["In-order traversal", "Pre-order traversal", "Post-order traversal", "Level-order traversal"],
                "correct_answer": "In-order traversal",
                "topic_name": "Data Structures",
                "subtopic": "Binary Search Trees",
                "source_filename": "sample_notes_cs.txt",
                "page_number": 1,
                "section_heading": "3.1 Binary Search Trees",
            },
            {
                "question_id": "seed_bst_2",
                "question_type": "mcq",
                "question_text": "What is the average-case search time complexity in a balanced BST?",
                "options": ["O(log n)", "O(n^2)", "O(1)", "O(n log n)"],
                "correct_answer": "O(log n)",
                "topic_name": "Data Structures",
                "subtopic": "Binary Search Trees",
                "source_filename": "sample_notes_cs.txt",
                "page_number": 1,
                "section_heading": "3.1 Binary Search Trees",
            },
            {
                "question_id": "seed_bst_3",
                "question_type": "short_answer",
                "question_text": "Why does BST worst-case time complexity degrade to O(n)?",
                "options": [],
                "correct_answer": "Worst-case time complexity degrades to O(n) when the tree becomes skewed, such as inserting already-sorted keys without balancing.",
                "topic_name": "Data Structures",
                "subtopic": "Binary Search Trees",
                "source_filename": "sample_notes_cs.txt",
                "page_number": 1,
                "section_heading": "3.1 Binary Search Trees",
            },
        ],
        answers=[
            {"question_id": "seed_bst_1", "student_answer": "In-order traversal"},
            {"question_id": "seed_bst_2", "student_answer": "O(log n)"},
            {"question_id": "seed_bst_3", "student_answer": "Because nodes are hashed randomly"},
        ],
        evaluations=[
            {
                "question_id": "seed_bst_1",
                "question_text": "Which traversal of a Binary Search Tree always produces keys in sorted ascending order?",
                "question_type": "mcq",
                "student_answer": "In-order traversal",
                "correct_answer": "In-order traversal",
                "is_correct": True,
                "semantic_score": 1.0,
                "explanation": "Correct per sample_notes_cs.txt, Page 1.",
                "source_citation": "sample_notes_cs.txt, Page 1 (3.1 Binary Search Trees)",
            },
            {
                "question_id": "seed_bst_2",
                "question_text": "What is the average-case search time complexity in a balanced BST?",
                "question_type": "mcq",
                "student_answer": "O(log n)",
                "correct_answer": "O(log n)",
                "is_correct": True,
                "semantic_score": 1.0,
                "explanation": "Correct per sample_notes_cs.txt, Page 1.",
                "source_citation": "sample_notes_cs.txt, Page 1 (3.1 Binary Search Trees)",
            },
            {
                "question_id": "seed_bst_3",
                "question_text": "Why does BST worst-case time complexity degrade to O(n)?",
                "question_type": "short_answer",
                "student_answer": "Because nodes are hashed randomly",
                "correct_answer": "Worst-case time complexity degrades to O(n) when the tree becomes skewed, such as inserting already-sorted keys without balancing.",
                "is_correct": False,
                "semantic_score": 0.12,
                "explanation": "Missed skewed tree / sorted key insertion cause (sample_notes_cs.txt, Page 1).",
                "source_citation": "sample_notes_cs.txt, Page 1 (3.1 Binary Search Trees)",
            },
        ],
    )

    # 5) Matrices and Determinants: Strong (100%)
    _seed_attempt(
        "Matrices and Determinants",
        days_ago=1,
        questions=[
            {
                "question_id": "seed_md_1",
                "question_type": "mcq",
                "question_text": "When is a square matrix A invertible?",
                "options": ["det(A) != 0", "det(A) = 0", "Only when A is 2x2", "Whenever AB = BA"],
                "correct_answer": "det(A) != 0",
                "topic_name": "Algebra",
                "subtopic": "Matrices and Determinants",
                "source_filename": "sample_notes_mathematics.txt",
                "page_number": 3,
                "section_heading": "1.3 Matrices and Determinants",
            },
            {
                "question_id": "seed_md_2",
                "question_type": "short_answer",
                "question_text": "What is det(A) for a 2x2 matrix [[a, b], [c, d]] and what is a singular matrix?",
                "options": [],
                "correct_answer": "det(A) = ad - bc; a singular matrix has det(A) = 0 and no inverse.",
                "topic_name": "Algebra",
                "subtopic": "Matrices and Determinants",
                "source_filename": "sample_notes_mathematics.txt",
                "page_number": 3,
                "section_heading": "1.3 Matrices and Determinants",
            },
        ],
        answers=[
            {"question_id": "seed_md_1", "student_answer": "det(A) != 0"},
            {"question_id": "seed_md_2", "student_answer": "ad - bc, and singular means determinant is 0 with no inverse"},
        ],
        evaluations=[
            {
                "question_id": "seed_md_1",
                "question_text": "When is a square matrix A invertible?",
                "question_type": "mcq",
                "student_answer": "det(A) != 0",
                "correct_answer": "det(A) != 0",
                "is_correct": True,
                "semantic_score": 1.0,
                "explanation": "Correct per sample_notes_mathematics.txt, Page 3.",
                "source_citation": "sample_notes_mathematics.txt, Page 3 (1.3 Matrices and Determinants)",
            },
            {
                "question_id": "seed_md_2",
                "question_text": "What is det(A) for a 2x2 matrix [[a, b], [c, d]] and what is a singular matrix?",
                "question_type": "short_answer",
                "student_answer": "ad - bc, and singular means determinant is 0 with no inverse",
                "correct_answer": "det(A) = ad - bc; a singular matrix has det(A) = 0 and no inverse.",
                "is_correct": True,
                "semantic_score": 0.92,
                "explanation": "Semantically accurate answer matching sample_notes_mathematics.txt, Page 3.",
                "source_citation": "sample_notes_mathematics.txt, Page 3 (1.3 Matrices and Determinants)",
            },
        ],
    )

    db.commit()

    # Build initial Gap Report & Adaptive Revision Plan
    recalculate_gap_report(db, user.id)
    generate_adaptive_revision_plan(
        db=db,
        student_id=user.id,
        days_remaining=7,
        daily_hours=2.5,
        start_date=date.today(),
    )

    return user

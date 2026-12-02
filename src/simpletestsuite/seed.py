"""Deterministic demo data for a fresh installation.

``create_demo`` populates an empty database with a small, fully wired-up
example: 20 questions, 8 students, one exam, one empty session and one
pre-filled session with results, a manual correction and a stored scan image.
Copy seeds and codes are fixed so repeated runs and screenshots stay
reproducible.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import cv2
import numpy as np
import segno
from sqlalchemy import func, select

from .db import Database
from .models import (
    Answer,
    Copy,
    Exam,
    ExamQuestion,
    Question,
    Result,
    Scan,
    Session,
    Student,
    utcnow,
)
from .services.grading import grade_copy
from .services.review import save_manual_answers
from .typst.layout import answer_sheet_geometry, default_layout

DEMO_EXAM_TITLE = "Przykładowy test"
DEMO_SESSION_NAME = "Przykład: pusty sprawdzian"
DEMO_FILLED_SESSION_NAME = "Przykład: wypełniony sprawdzian"
DEMO_STUDENT_IDS = [f"S{i:03d}" for i in range(1, 9)]

# (text, category, options, correct index, points, difficulty, tags, explanation)
QUESTION_SPECS: list[tuple[str, str, list[str], int, float, int, list[str], str]] = [
    (
        "Jaka jest pochodna $x^2 + 1$ po $x$?",
        "matematyka",
        ["$2x$", "$x$", "$2x + 1$", "$x^2$"],
        0,
        1.0,
        2,
        ["pochodne", "wielomiany"],
        "Pochodna $x^2$ to $2x$; pochodna stałej 1 to 0.",
    ),
    (
        "Rozwiąż $x^2 - 5x + 6 = 0$.",
        "matematyka",
        ["$x = 1$ lub $x = 6$", "$x = 2$ lub $x = 3$", "$x = -2$ lub $x = -3$", "$x = 0$ lub $x = 5$"],
        1,
        2.0,
        3,
        ["równania kwadratowe", "rozkład na czynniki"],
        "Po rozłożeniu mamy $(x - 2)(x - 3) = 0$, więc pierwiastki to 2 i 3.",
    ),
    (
        "Ile wynosi $2^4$?",
        "matematyka",
        ["8", "16", "24", "32"],
        1,
        1.0,
        1,
        ["potęgi"],
        "$2^4$ to $2 times 2 times 2 times 2$, czyli 16.",
    ),
    (
        "Pole koła o promieniu $r$ to:",
        "matematyka",
        ["$2pi r$", "$pi r^2$", "$2 r^2$", "$pi r$"],
        1,
        1.5,
        2,
        ["geometria", "koła"],
        "Pole koła to $pi r^2$; $2pi r$ to obwód.",
    ),
    (
        "Rozwiń $(a+b)^2$.",
        "matematyka",
        ["$a^2 + b^2$", "$a^2 + 2 a b + b^2$", "$a^2 - 2 a b + b^2$", "$2a + 2b$"],
        1,
        2.0,
        2,
        ["algebra", "rozwinięcia"],
        "Kwadrat dwumianu to $a^2 + 2 a b + b^2$.",
    ),
    (
        "Jaka jednostka w SI mierzy siłę?",
        "fizyka",
        ["*dżul*", "*niuton*", "*wat*", "*paskal*"],
        1,
        1.0,
        1,
        ["jednostki", "mechanika"],
        "Siłę mierzymy w niutonach; dżul to energia, a wat to moc.",
    ),
    (
        "Dla ciała o masie $m$ i przyspieszeniu $a$ druga zasada Newtona mówi, że siła to:",
        "fizyka",
        ["$F = m/a$", "$F = m a$", "$F = a/m$", "$F = m + a$"],
        1,
        1.5,
        2,
        ["Newton", "mechanika"],
        "Druga zasada Newtona to $F = m a$: siła to masa razy przyspieszenie.",
    ),
    (
        "Siła 10 N działa na masę 2 kg. Jakie jest przyspieszenie? Użyj $a = F/m$.",
        "fizyka",
        ["2 m/s²", "5 m/s²", "10 m/s²", "20 m/s²"],
        1,
        2.0,
        2,
        ["mechanika", "obliczenia"],
        "Dzieląc 10 N przez 2 kg, otrzymujemy przyspieszenie 5 m/s².",
    ),
    (
        "Energia kinetyczna poruszającego się ciała to:",
        "fizyka",
        ["$m v$", "$1/2 m v^2$", "$m v^2$", "$1/2 m^2 v$"],
        1,
        2.5,
        3,
        ["energia", "mechanika"],
        "Energia kinetyczna to $1/2 m v^2$, gdzie $m$ to masa, a $v$ to prędkość.",
    ),
    (
        "Która z tych wielkości jest *wektorem*?",
        "fizyka",
        ["masa", "temperatura", "przemieszczenie", "czas"],
        2,
        1.5,
        2,
        ["wektory"],
        "Przemieszczenie ma wartość i kierunek; pozostałe wielkości są skalarami.",
    ),
    (
        "Który organellum nazywamy *elektrownią komórki*?",
        "biologia",
        ["jądro", "mitochondrium", "rybosom", "aparat Golgiego"],
        1,
        1.0,
        1,
        ["komórki", "organelle"],
        "Mitochondria wytwarzają większość ATP w komórce, dlatego nazywa się je elektrownią.",
    ),
    (
        "Jaki gaz powstaje podczas fotosyntezy?",
        "biologia",
        ["dwutlenek węgla", "azot", "tlen", "wodór"],
        2,
        1.5,
        2,
        ["fotosynteza", "rośliny"],
        "Rośliny pobierają dwutlenek węgla i wydzielają tlen podczas fotosyntezy.",
    ),
    (
        "W DNA adenina łączy się z którą zasadą?",
        "biologia",
        ["guanina", "cytozyna", "tymina", "uracil"],
        2,
        2.0,
        2,
        ["DNA", "genetyka"],
        "Adenina łączy się z tyminą w DNA; w RNA tyminę zastępuje uracil.",
    ),
    (
        "Jaki jest największy narząd ciała człowieka?",
        "biologia",
        ["wątroba", "skóra", "płuca", "mózg"],
        1,
        1.0,
        1,
        ["ciało człowieka", "narządy"],
        "Skóra to największy narząd. Pokrywa całe ciało i je chroni.",
    ),
    (
        "Które krwinki głównie przenoszą tlen?",
        "biologia",
        ["białe krwinki", "płytki krwi", "czerwone krwinki", "komórki osocza"],
        2,
        2.0,
        2,
        ["krew", "komórki"],
        "Czerwone krwinki zawierają hemoglobinę, która wiąże i przenosi tlen.",
    ),
    (
        "W którym roku zaczęła się I wojna światowa?",
        "historia",
        ["1912", "1914", "1918", "1939"],
        1,
        1.0,
        1,
        ["I wojna światowa", "XX wiek"],
        "I wojna światowa zaczęła się w 1914 i skończyła w 1918.",
    ),
    (
        "Kto był pierwszym prezydentem USA?",
        "historia",
        ["Thomas Jefferson", "George Washington", "John Adams", "Abraham Lincoln"],
        1,
        1.0,
        1,
        ["USA", "prezydenci"],
        "George Washington był pierwszym prezydentem USA w latach 1789–1797.",
    ),
    (
        "Która starożytna cywilizacja zbudowała piramidy w Gizie?",
        "historia",
        ["starożytni Grecy", "starożytni Rzymianie", "starożytni Egipcjanie", "starożytni Persowie"],
        2,
        1.5,
        2,
        ["starożytność", "Egipt"],
        "Piramidy w Gizie zbudowano jako grobowce egipskich faraonów.",
    ),
    (
        "W którym roku upadł mur berliński?",
        "historia",
        ["1961", "1979", "1989", "1991"],
        2,
        2.0,
        2,
        ["zimna wojna", "XX wiek"],
        "Mur berliński upadł w 1989 roku, otwierając drogę do zjednoczenia Niemiec.",
    ),
    (
        "W którym kraju zaczęło się *odrodzenie*?",
        "historia",
        ["Francja", "Włochy", "Anglia", "Hiszpania"],
        1,
        2.5,
        3,
        ["odrodzenie", "Europa"],
        "Odrodzenie zaczęło się we włoskich miastach w XIV wieku.",
    ),
]


def _add_questions(db_sess) -> list[Question]:
    questions: list[Question] = []
    for index, (text, category, options, correct, points, difficulty, tags, explanation) in enumerate(
        QUESTION_SPECS, start=1
    ):
        question = Question(
            external_id=f"DEMO-Q{index:02d}",
            text=text,
            kind="single",
            category=category,
            tags=list(tags),
            difficulty=difficulty,
            points=points,
            explanation=explanation,
        )
        question.answers = [
            Answer(text=option, is_correct=(position == correct), position=position)
            for position, option in enumerate(options)
        ]
        db_sess.add(question)
        questions.append(question)
    db_sess.flush()
    return questions


def _add_students(db_sess) -> list[Student]:
    names = [
        ("Anna", "Kowalska", "1A"),
        ("Bartosz", "Nowak", "1A"),
        ("Celina", "Wiśniewska", "1A"),
        ("Dawid", "Lewandowski", "1A"),
        ("Ewa", "Zielińska", "1B"),
        ("Filip", "Szymański", "1B"),
        ("Gabriela", "Wójcik", "1B"),
        ("Hubert", "Kamiński", "1B"),
    ]
    students: list[Student] = []
    for index, (first_name, last_name, group_name) in enumerate(names):
        student = Student(
            external_id=DEMO_STUDENT_IDS[index],
            first_name=first_name,
            last_name=last_name,
            group_name=group_name,
            active=True,
        )
        db_sess.add(student)
        students.append(student)
    db_sess.flush()
    return students


def _demo_key(exam: Exam) -> dict:
    """Build a stable answer key in the exam's stored question order."""

    questions = []
    for number, link in enumerate(exam.questions, start=1):
        question = link.question
        answers = list(question.answers)
        questions.append(
            {
                "number": number,
                "question_id": question.id,
                "points": float(link.effective_points),
                "correct": [i for i, answer in enumerate(answers) if answer.is_correct],
                "option_count": len(answers),
                "original_positions": [answer.position for answer in answers],
                "text": question.text,
                "options": [answer.text for answer in answers],
                "kind": question.kind,
            }
        )
    return {
        "questions": questions,
        "max_score": round(sum(q["points"] for q in questions), 4),
    }


def _demo_answers(key: dict, *, mode: str) -> dict[str, list[int]]:
    correct = {
        str(question["number"]): list(question["correct"])
        for question in key["questions"]
    }
    if mode == "correct":
        return correct
    if mode == "blank":
        return {str(question["number"]): [] for question in key["questions"]}
    answers = {number: list(values) for number, values in correct.items()}
    for number in ("1", "2", "3"):
        question = next(
            item for item in key["questions"] if str(item["number"]) == number
        )
        wrong = [
            option
            for option in range(question["option_count"])
            if option not in question["correct"]
        ]
        if wrong:
            answers[number] = [wrong[0]]
    answers["5"] = []
    return answers


def _demo_scan_filename(
    db: Database, session: Session, copy: Copy, key: dict
) -> str | None:
    """Draw a small, realistic answer-sheet scan for the review page."""

    if str(db.path) == ":memory:":
        return None
    try:
        return _draw_demo_scan(db, session, copy, key)
    except Exception:
        # A demo must never prevent the app from starting.
        return None


def _draw_demo_scan(db: Database, session: Session, copy: Copy, key: dict) -> str | None:
    data_dir = Path(db.path).parent
    target = data_dir / "uploads" / "scans" / f"session-{session.id}"
    target.mkdir(parents=True, exist_ok=True)
    answers = _demo_answers(key, mode="correct")
    option_count = max(question["option_count"] for question in key["questions"])
    geometry = answer_sheet_geometry(default_layout(), len(key["questions"]), option_count)
    ppmm = 8.0
    width = int(geometry["page_mm"]["width"] * ppmm)
    height = int(geometry["page_mm"]["height"] * ppmm)
    image = np.full((height, width, 3), 255, dtype=np.uint8)

    dictionary = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
    for marker in geometry["markers"]:
        size = int(marker["size_mm"] * ppmm)
        marker_image = cv2.aruco.generateImageMarker(
            dictionary, marker["id"], size
        )
        marker_image = cv2.cvtColor(marker_image, cv2.COLOR_GRAY2BGR)
        x = int(marker["x_mm"] * ppmm - size / 2)
        y = int(marker["y_mm"] * ppmm - size / 2)
        image[y : y + size, x : x + size] = marker_image

    qr = geometry["qr"]
    qr_size = int(qr["size_mm"] * ppmm)
    qr_file = target / "_qr.png"
    segno.make(copy.code, error="m", micro=False).save(str(qr_file), scale=8, border=4)
    qr_image = cv2.imread(str(qr_file), cv2.IMREAD_COLOR)
    qr_file.unlink(missing_ok=True)
    if qr_image is not None:
        qr_image = cv2.resize(qr_image, (qr_size, qr_size), interpolation=cv2.INTER_NEAREST)
        x = int(qr["x_mm"] * ppmm)
        y = int(qr["y_mm"] * ppmm)
        image[y : y + qr_size, x : x + qr_size] = qr_image

    for bubble in geometry["bubbles"]:
        center = (
            int(bubble["x_mm"] * ppmm),
            int(bubble["y_mm"] * ppmm),
        )
        radius = int(bubble["radius_mm"] * ppmm)
        marked = bubble["option"] in answers.get(str(bubble["question"] + 1), [])
        if marked:
            cv2.circle(image, center, radius, (0, 0, 0), -1)
        else:
            cv2.circle(image, center, radius, (40, 40, 40), 1)

    filename = f"{copy.code}-p1-demo.png"
    cv2.imwrite(str(target / filename), image)
    return filename


def _add_filled_session(db: Database, db_sess, exam: Exam, students: list[Student]):
    """Create a second demo session with graded, blank and manual copies."""

    session = Session(
        exam=exam,
        name=DEMO_FILLED_SESSION_NAME,
        session_date=date.today(),
        group_name="1A",
        status="graded",
        notes="Przykład gotowych wyników: poprawny, częściowy, pusty i ręcznie poprawiony.",
    )
    db_sess.add(session)
    db_sess.flush()
    key = _demo_key(exam)
    selected = [student for student in students if student.group_name == "1A"]
    copies: list[Copy] = []
    for index, student in enumerate(selected):
        copy = Copy(
            session=session,
            student=student,
            variant=index % exam.variants,
            seed=2000 + index,
            code=f"DEMO-F{index + 1:04d}",
            key_data=key,
            status="graded",
        )
        db_sess.add(copy)
        copies.append(copy)
    db_sess.flush()

    for index, copy in enumerate(copies):
        if index == 0:
            answers = _demo_answers(key, mode="correct")
            report = grade_copy(key, answers, negative_points=0)
            copy.result = Result(
                copy_id=copy.id,
                answers=answers,
                score=report.score,
                max_score=report.max_score,
                details=report.to_details(),
                graded_at=utcnow(),
                manual=False,
            )
            filename = _demo_scan_filename(db, session, copy, key)
            if filename:
                db_sess.add(
                    Scan(
                        session_id=session.id,
                        copy_id=copy.id,
                        filename="przyklad-skan.png",
                        page=1,
                        status="ok",
                        message="Przykładowy odczyt: 4/4 znaczniki",
                        image_path=filename,
                    )
                )
        elif index == 3:
            save_manual_answers(
                db_sess, copy, _demo_answers(key, mode="correct"), negative_points=0
            )
        else:
            mode = "blank" if index == 2 else "mixed"
            answers = _demo_answers(key, mode=mode)
            report = grade_copy(key, answers, negative_points=0)
            copy.result = Result(
                copy_id=copy.id,
                answers=answers,
                score=report.score,
                max_score=report.max_score,
                details=report.to_details(),
                graded_at=utcnow(),
                manual=False,
            )
    db_sess.flush()
    return session


def _existing_counts(db_sess) -> dict:
    question_count = db_sess.scalar(select(func.count()).select_from(Question)) or 0
    student_count = db_sess.scalar(select(func.count()).select_from(Student)) or 0
    copy_count = db_sess.scalar(select(func.count()).select_from(Copy)) or 0
    exam = db_sess.scalar(
        select(Exam).where(Exam.title == DEMO_EXAM_TITLE).order_by(Exam.id)
    )
    demo_session = db_sess.scalar(
        select(Session).where(Session.name == DEMO_SESSION_NAME).order_by(Session.id)
    )
    filled_session = db_sess.scalar(
        select(Session)
        .where(Session.name == DEMO_FILLED_SESSION_NAME)
        .order_by(Session.id)
    )
    return {
        "questions": question_count,
        "students": student_count,
        "exam_id": exam.id if exam is not None else None,
        "session_id": demo_session.id if demo_session is not None else None,
        "filled_session_id": filled_session.id if filled_session is not None else None,
        "copies": copy_count,
        "filled_copies": 4 if filled_session is not None else 0,
    }


def _purge_demo(db_sess) -> None:
    for name in (DEMO_SESSION_NAME, DEMO_FILLED_SESSION_NAME):
        session = db_sess.scalar(select(Session).where(Session.name == name))
        if session is not None:
            db_sess.delete(session)
    db_sess.flush()

    demo_exam = db_sess.scalar(select(Exam).where(Exam.title == DEMO_EXAM_TITLE))
    if demo_exam is not None:
        db_sess.delete(demo_exam)
        db_sess.flush()

    for student in db_sess.scalars(
        select(Student).where(Student.external_id.in_(DEMO_STUDENT_IDS))
    ):
        db_sess.delete(student)
    db_sess.flush()

    for question in db_sess.scalars(
        select(Question).where(Question.external_id.like("DEMO-Q%"))
    ):
        db_sess.delete(question)
    db_sess.flush()


def create_demo(db: Database, *, force: bool = False) -> dict:
    """Create the demo dataset once, or return existing counts.

    With ``force=True`` the previously seeded demo rows are removed and built
    again, which keeps reseeding deterministic without touching other data.
    """

    with db.session() as db_sess:
        if not force:
            question_count = db_sess.scalar(select(func.count()).select_from(Question)) or 0
            if question_count:
                return _existing_counts(db_sess)

        _purge_demo(db_sess)

        questions = _add_questions(db_sess)
        students = _add_students(db_sess)

        exam = Exam(
            title=DEMO_EXAM_TITLE,
            description="Przykładowy test z matematyki, fizyki, biologii i historii.",
            shuffle_questions=True,
            shuffle_answers=True,
            variants=2,
            negative_points=0.0,
        )
        exam.questions = [
            ExamQuestion(question=question, position=position)
            for position, question in enumerate(questions)
        ]

        demo_session = Session(
            exam=exam,
            name=DEMO_SESSION_NAME,
            session_date=date.today(),
            group_name="1A",
            status="draft",
            notes="Przykładowy pusty sprawdzian wygenerowany przez simpletestsuite.seed.",
        )
        db_sess.add_all([exam, demo_session])
        db_sess.flush()

        copies: list[Copy] = []
        for index, student in enumerate(
            student for student in students if student.group_name == "1A"
        ):
            copies.append(
                Copy(
                    session=demo_session,
                    student=student,
                    variant=index % exam.variants,
                    seed=1000 + index,
                    code=f"DEMO-{index + 1:04d}",
                    status="ready",
                    key_data={},
                )
            )
        db_sess.add_all(copies)
        filled_session = _add_filled_session(db, db_sess, exam, students)
        db_sess.commit()

        return {
            "questions": len(questions),
            "students": len(students),
            "exam_id": exam.id,
            "session_id": demo_session.id,
            "filled_session_id": filled_session.id,
            "copies": len(copies) + len(filled_session.copies),
            "filled_copies": len(filled_session.copies),
        }

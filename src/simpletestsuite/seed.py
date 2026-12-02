"""Deterministic demo data for a fresh installation.

``create_demo`` populates an empty database with a small, fully wired-up
example: 20 questions, 8 students, one exam, one session and one copy per
student in group ``1A``.  Copy seeds and codes are fixed so repeated runs and
screenshots stay reproducible.
"""

from __future__ import annotations

from datetime import date

from sqlalchemy import func, select

from .db import Database
from .models import Answer, Copy, Exam, ExamQuestion, Question, Session, Student

DEMO_EXAM_TITLE = "Demo exam"
DEMO_SESSION_NAME = "Demo session"
DEMO_STUDENT_IDS = [f"S{i:03d}" for i in range(1, 9)]

# (text, category, options, correct index, points, difficulty, tags, explanation)
QUESTION_SPECS: list[tuple[str, str, list[str], int, float, int, list[str], str]] = [
    (
        "What is the derivative of $x^2 + 1$ with respect to $x$?",
        "math",
        ["$2x$", "$x$", "$2x + 1$", "$x^2$"],
        0,
        1.0,
        2,
        ["derivatives", "polynomials"],
        "The derivative of $x^2$ is $2x$; the constant 1 differentiates to 0.",
    ),
    (
        "Solve $x^2 - 5x + 6 = 0$.",
        "math",
        ["$x = 1$ or $x = 6$", "$x = 2$ or $x = 3$", "$x = -2$ or $x = -3$", "$x = 0$ or $x = 5$"],
        1,
        2.0,
        3,
        ["quadratics", "factorisation"],
        "Factorising gives $(x - 2)(x - 3) = 0$, so the roots are 2 and 3.",
    ),
    (
        "What is the value of $2^4$?",
        "math",
        ["8", "16", "24", "32"],
        1,
        1.0,
        1,
        ["powers"],
        "$2^4$ means $2 times 2 times 2 times 2$, which equals 16.",
    ),
    (
        "The area of a circle with radius $r$ is:",
        "math",
        ["$2pi r$", "$pi r^2$", "$2 r^2$", "$pi r$"],
        1,
        1.5,
        2,
        ["geometry", "circles"],
        "The area of a circle is $pi r^2$; $2pi r$ is its circumference.",
    ),
    (
        "Expand $(a+b)^2$.",
        "math",
        ["$a^2 + b^2$", "$a^2 + 2 a b + b^2$", "$a^2 - 2 a b + b^2$", "$2a + 2b$"],
        1,
        2.0,
        2,
        ["algebra", "expansion"],
        "Squaring the binomial gives $a^2 + 2 a b + b^2$.",
    ),
    (
        "Which unit is used to measure force in the SI system?",
        "physics",
        ["*joule*", "*newton*", "*watt*", "*pascal*"],
        1,
        1.0,
        1,
        ["units", "mechanics"],
        "Force is measured in newtons; the joule measures energy and the watt power.",
    ),
    (
        "For a body of mass $m$ and acceleration $a$, Newton's second law says the force equals:",
        "physics",
        ["$F = m/a$", "$F = m a$", "$F = a/m$", "$F = m + a$"],
        1,
        1.5,
        2,
        ["newton", "mechanics"],
        "Newton's second law is $F = m a$: force is mass times acceleration.",
    ),
    (
        "A force of 10 N acts on a 2 kg mass. What is its acceleration, using $a = F/m$?",
        "physics",
        ["2 m/s²", "5 m/s²", "10 m/s²", "20 m/s²"],
        1,
        2.0,
        2,
        ["mechanics", "calculation"],
        "Dividing 10 N by 2 kg gives an acceleration of 5 m/s².",
    ),
    (
        "The kinetic energy of a moving object is given by:",
        "physics",
        ["$m v$", "$1/2 m v^2$", "$m v^2$", "$1/2 m^2 v$"],
        1,
        2.5,
        3,
        ["energy", "mechanics"],
        "Kinetic energy is $1/2 m v^2$, where $m$ is mass and $v$ speed.",
    ),
    (
        "Which of these quantities is a *vector*?",
        "physics",
        ["mass", "temperature", "displacement", "time"],
        2,
        1.5,
        2,
        ["vectors"],
        "Displacement has both magnitude and direction; the others are scalars.",
    ),
    (
        "Which organelle is known as the *powerhouse of the cell*?",
        "biology",
        ["nucleus", "mitochondrion", "ribosome", "Golgi apparatus"],
        1,
        1.0,
        1,
        ["cells", "organelles"],
        "Mitochondria produce most of the cell's ATP, so they are called its powerhouse.",
    ),
    (
        "Which gas is released during photosynthesis?",
        "biology",
        ["carbon dioxide", "nitrogen", "oxygen", "hydrogen"],
        2,
        1.5,
        2,
        ["photosynthesis", "plants"],
        "Plants take in carbon dioxide and release oxygen during photosynthesis.",
    ),
    (
        "In DNA, adenine pairs with which base?",
        "biology",
        ["guanine", "cytosine", "thymine", "uracil"],
        2,
        2.0,
        2,
        ["dna", "genetics"],
        "Adenine pairs with thymine in DNA; uracil replaces thymine in RNA.",
    ),
    (
        "What is the largest organ of the human body?",
        "biology",
        ["liver", "skin", "lungs", "brain"],
        1,
        1.0,
        1,
        ["human body", "organs"],
        "The skin is the largest organ, covering the whole body and protecting it.",
    ),
    (
        "Which blood cells are mainly responsible for carrying oxygen?",
        "biology",
        ["white blood cells", "platelets", "red blood cells", "plasma cells"],
        2,
        2.0,
        2,
        ["blood", "cells"],
        "Red blood cells contain haemoglobin, which binds and transports oxygen.",
    ),
    (
        "In which year did World War I begin?",
        "history",
        ["1912", "1914", "1918", "1939"],
        1,
        1.0,
        1,
        ["world war i", "20th century"],
        "World War I began in 1914 and ended in 1918.",
    ),
    (
        "Who was the first president of the United States?",
        "history",
        ["Thomas Jefferson", "George Washington", "John Adams", "Abraham Lincoln"],
        1,
        1.0,
        1,
        ["usa", "presidents"],
        "George Washington served as the first US president from 1789 to 1797.",
    ),
    (
        "Which ancient civilization built the pyramids at Giza?",
        "history",
        ["Ancient Greeks", "Ancient Romans", "Ancient Egyptians", "Ancient Persians"],
        2,
        1.5,
        2,
        ["ancient history", "egypt"],
        "The pyramids at Giza were built as tombs for Egyptian pharaohs.",
    ),
    (
        "In which year did the Berlin Wall fall?",
        "history",
        ["1961", "1979", "1989", "1991"],
        2,
        2.0,
        2,
        ["cold war", "20th century"],
        "The Berlin Wall fell in 1989, opening the way to German reunification.",
    ),
    (
        "The *Renaissance* began in which country?",
        "history",
        ["France", "Italy", "England", "Spain"],
        1,
        2.5,
        3,
        ["renaissance", "europe"],
        "The Renaissance began in the Italian city-states in the 14th century.",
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
    return {
        "questions": question_count,
        "students": student_count,
        "exam_id": exam.id if exam is not None else None,
        "session_id": demo_session.id if demo_session is not None else None,
        "copies": copy_count,
    }


def _purge_demo(db_sess) -> None:
    demo_exam = db_sess.scalar(select(Exam).where(Exam.title == DEMO_EXAM_TITLE))
    if demo_exam is not None:
        db_sess.delete(demo_exam)
        db_sess.flush()

    demo_session = db_sess.scalar(select(Session).where(Session.name == DEMO_SESSION_NAME))
    if demo_session is not None:
        db_sess.delete(demo_session)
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
            description="Deterministic demo exam covering maths, physics, biology and history.",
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
            notes="Demo session generated by simpletestsuite.seed.",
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
        db_sess.commit()

        return {
            "questions": len(questions),
            "students": len(students),
            "exam_id": exam.id,
            "session_id": demo_session.id,
            "copies": len(copies),
        }

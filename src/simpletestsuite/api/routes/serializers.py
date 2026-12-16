"""JSON serializers shared by the /api/v1 routes."""

from __future__ import annotations


from ...core.models import Exam, Question, Session as ExamSession, Student, Template


def _question(question: Question) -> dict:
    return {
        "id": question.id,
        "external_id": question.external_id,
        "text": question.text,
        "kind": question.kind,
        "category": question.category,
        "tags": list(question.tags or []),
        "difficulty": question.difficulty,
        "points": question.points,
        "explanation": question.explanation,
        "image_path": question.image_path,
        "answers": [
            {"text": answer.text, "is_correct": answer.is_correct}
            for answer in question.answers
        ],
    }


def _student(student: Student) -> dict:
    return {
        "id": student.id,
        "external_id": student.external_id,
        "first_name": student.first_name,
        "last_name": student.last_name,
        "full_name": student.full_name,
        "email": student.email,
        "group": student.group_name,
        "active": student.active,
    }


def _exam(exam: Exam) -> dict:
    return {
        "id": exam.id,
        "title": exam.title,
        "description": exam.description,
        "template_id": exam.template_id,
        "shuffle_questions": exam.shuffle_questions,
        "shuffle_answers": exam.shuffle_answers,
        "variants": exam.variants,
        "negative_points": exam.negative_points,
        "force_unit_points": exam.force_unit_points,
        "variant_mode": exam.variant_mode,
        "separate_answer_sheet": exam.separate_answer_sheet,
        "is_retake": exam.is_retake,
        "question_ids": [link.question_id for link in exam.questions],
        "questions": len(exam.questions),
        "max_score": exam.max_score,
    }


def _session_summary(item: ExamSession) -> dict:
    return {
        "id": item.id,
        "name": item.name,
        "exam": item.exam.title if item.exam else None,
        "date": item.session_date.isoformat(),
        "group": item.group_name,
        "template_id": item.template_id,
        "template": item.template.name if item.template else None,
        "status": item.status,
        "copies": len(item.copies),
        "scanned": len({scan.copy_id for scan in item.scans if scan.copy_id}),
        "graded": sum(
            1
            for copy in item.copies
            if copy.result is not None and copy.result.graded_at is not None
        ),
    }


def _template(template: Template) -> dict:
    return {
        "id": template.id,
        "name": template.name,
        "description": template.description,
        "builtin": template.builtin,
        "layout": template.layout,
        "typst_override": template.typst_override,
    }


def _answers(payload: dict) -> list[dict]:
    answers = []
    for item in payload.get("answers") or []:
        text = str(item.get("text", "")).strip()
        if text:
            answers.append({"text": text, "is_correct": bool(item.get("is_correct"))})
    return answers


def _kind(answers: list[dict]) -> str:
    return "multiple" if sum(1 for answer in answers if answer["is_correct"]) > 1 else "single"

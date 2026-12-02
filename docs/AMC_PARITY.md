# AMC workflow coverage

SimpleTestSuite is not a line-by-line port of AMC: Typst replaces LaTeX and the
UI is a local web/Tauri app.  This matrix maps the AMC documentation workflow to
what exists here, so a missing feature is visible instead of implied.

| AMC workflow | Status here | Where |
| --- | --- | --- |
| Question bank, single/multiple correct answers | done | `services/questions.py` |
| Questions with maths/markup | done, Typst markup | `Question.text` |
| Question categories/tags | done | `Question.category`, `tags` |
| Exam composition and question order | done | `services/exams.py` |
| Shuffle questions/answers | done | `Exam.shuffle_*` |
| Several variants | done | `Exam.variants` |
| Variants split evenly by class group | done | `Exam.variant_mode`, `group_variants` |
| Named answer sheets with student ID/group | done | `Student.external_id`, `student_id` template field |
| Separate anonymous question cards | done | `separate_answer_sheet`, `render_question_cards` |
| Student list CSV | done | `services/imports.py` |
| Automated OMR capture | done | `services/omr.py`, ArUco + QR |
| Manual answer correction | done | `services/review.py` |
| Blank/wrong/multiple/invalid answers | done | `services/grading.py` |
| Negative marking and total clamp | done | `Exam.negative_points` |
| Results CSV | done | session results endpoint |
| SQLite backup/restore | done | `services/backup.py` |
| PDF annotation of corrected papers | planned | — |
| ODS export / LibreOffice colours | planned | — |
| Email delivery | planned | — |
| Anonymous copies / external questions | planned | — |
| Topics/levels (`topics.yml`) | planned | — |
| LaTeX / AMC-TXT source import | planned | — |
| Full LaTeX layout engine | replaced by Typst by design | `typst/` |

The group workflow is covered by `tests/test_group_workflow.py`; scanning,
review, grading, demo data and both AppImages have their own tests.

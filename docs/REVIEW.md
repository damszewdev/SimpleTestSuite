# Review, manual correction and retakes

Status: implemented. Review and manual answers live in
`src/simpletestsuite/core/services/review.py` and
`src/simpletestsuite/apps/web/routes/sessions.py`; retakes in
`src/simpletestsuite/core/services/retake.py`. The behaviour below matches the code.

## Why traceability matters

An OMR read can be wrong without looking wrong: a faint pencil mark, a shifted
page, or a smudge can change an answer silently. A teacher who cannot see what
the scanner saw has no way to catch that, and no way to defend a grade later.

The system therefore keeps two things per copy:

- the warped page image that the reader actually sampled, and
- the answers, score and per-question report that were derived from it.

Manual correction is allowed, because no reader is perfect. It is recorded on
the result, so a corrected copy is distinguishable from a machine-graded one
and the correction is visible in the result data.

## Stored data

### `Scan.image_path`

`scan_document` writes the warped page when the four corner markers were found:

```
<data_dir>/uploads/scans/session-<session_id>/<copy_code>-p<page>.png
```

`<data_dir>` is `$STS_DATA_DIR` or `~/.local/share/simpletestsuite`. The image
is the grayscale homography-warped sheet at 8 px/mm (`DEFAULT_PX_PER_MM = 8.0`)
plus an 8-pixel white border, saved as PNG. `Scan.image_path` stores only the
file name, so a restored SQLite backup keeps working when the data directory
moves. The file is served by `GET /sessions/{id}/scans/{scan_id}/image`, which
rebuilds `uploads/scans/session-<id>/` and refuses paths outside uploads
(absolute paths from the first 0.1 builds are still accepted).

Pages without markers produce no image. Test pages in a multi-page PDF are
skipped entirely and have no `Scan` row.

### `Result`

One `Result` row per copy (`copy_id` is unique):

| Field | Content |
| --- | --- |
| `answers` | `{"1": [0], "2": [2, 3], ...}` — 0-based option indices, deduplicated and sorted |
| `score` | points earned, floored at 0 |
| `max_score` | sum of key question points |
| `details` | `score`, `max_score`, `questions` (per-question report), and `audit` after a manual save |
| `manual` | `True` after a manual save |
| `graded_at` | UTC timestamp of the last grading |

Each entry in `details["questions"]` carries `number`, `question_id`,
`correct`, `selected`, `expected`, `points`, `max_points` and `status`
(`correct`, `wrong`, `blank` or `invalid`). A blank scores 0; a correct answer
scores its full points; a wrong answer scores `-negative_points` (so it is 0
when no penalty is configured, and can be negative when a penalty is set). The
report total is floored at 0; an out-of-range index is `invalid` and scores 0.

## Review page

`GET /sessions/{id}/copies/{copy_id}` renders `sessions/review.html`. It is
linked from the results table as "Review scan and correct answers".

The page shows:

- the latest stored warped image for the copy — the newest `Scan` row with a
  non-null `image_path` — plus the scan's file name, status and message;
- one checkbox group per key question, labelled A, B, C, ... with the current
  selected answers ticked;
- the correct key for each question, as letters;
- the per-question grading status and the total score as `score / max_score`
  with a percentage when `max_score` is non-zero;
- an audit list of past manual saves (timestamp and source only).

The page is read-only until the form is submitted. If the copy has no answer
key (`key_data` is empty because the session PDF was never built), it says so
and offers no form. If there is no result yet, the boxes start empty.

## Manual save

```
POST /sessions/{id}/copies/{copy_id}/answers
```

Form fields are `q_<number>`, one per ticked option, with the rendered 0-based
option index as the value:

```
q_1=0&q_2=1&q_2=2&q_3=3
```

Semantics, from `parse_answers_form`:

- every question in the copy's key gets an entry, so a question with no fields
  is saved as blank;
- selected indices are deduplicated and sorted;
- an index outside `0..option_count-1` is rejected with a flash error and
  nothing is saved;
- a non-integer value is rejected the same way;
- fields for questions that are not in the key are ignored.

On success `save_manual_answers` re-grades the copy against `copy.key_data`
with the session's exam `negative_points`, sets `Result.manual = True`,
sets `Copy.status = "graded"`, and marks the session `graded` once every copy
is graded. The response redirects back to the review page.

## Audit entry

Every manual save appends to `details["audit"]`:

```json
{
  "at": "2026-12-02T20:40:29.833521+00:00",
  "source": "manual",
  "answers": {"1": [2], "2": []}
}
```

`answers` is the normalised post-save answer map, not a diff.

The audit is cumulative: each manual save keeps the previous entries and
appends the new one. The review page lists the full history.

## Retake

```
POST /sessions/{id}/duplicate
```

`duplicate_session` copies the exam, group name and notes into a new session
named `<name> (retake)`, dated today, preserving every copy: known students keep
their link and anonymous slots stay anonymous, including mixed sessions. Copy
codes and seeds are generated fresh by `create_session`, so the retake gets an
independent PDF and answer key — it does not reuse the original codes.

The route redirects to the new session and reports "Retake created with fresh
copy codes". Failures (missing session, no copies) come back as a flash error
on the source session.

## Limitations

- No per-bubble confidence is shown. The reader stores `fill` and an
  `ambiguous` flag, but the review page only shows the per-question grading
  status; an ambiguous bubble is simply not marked.
- Re-scanning a copy whose result is manual does not overwrite it. The scan is
  stored with `Scan.status = "manual"` and a message telling the teacher to
  re-apply from the review page. A re-scan of a non-manual copy replaces the
  machine answers and re-grades it.
- The session grade action preserves `manual` and the audit, and appends a
  `{"source": "regrade"}` entry.
- Images exist only for pages whose four markers were detected. A failed or
  unmatched page has no image to inspect. Each scan uses a unique file-name
  token, so re-scans do not overwrite earlier files.
- No student identity photo is captured or stored; a copy is tied to a student
  only by its code and the session roster.
- Unknown QR codes are recorded as `Scan.status = "unknown"` and are not
  matched to a copy, so they have no review page of their own.

## Curl example

Save a manual correction for copy 34 in session 12: question 1 option A,
question 2 options B and C, question 3 left blank (omit its field).

```bash
curl -i -X POST http://127.0.0.1:8765/sessions/12/copies/34/answers \
  --data 'q_1=0' \
  --data 'q_2=1' \
  --data 'q_2=2'
```

The default bind is `127.0.0.1:8765` (`STS_HOST`, `STS_PORT`). There is no
authentication; the server is local-only by design.

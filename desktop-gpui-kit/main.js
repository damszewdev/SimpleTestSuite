import { View, div } from "gpui-kit";
import { h_flex, v_flex, InputState, Button, Input, Checkbox } from "gpui-base";
import { TitleBar } from "gpui-component";

const BASE = "http://127.0.0.1:8766";
const today = () => new Date().toISOString().slice(0, 10);
const plural = (n, one, few, many) => n === 1 ? one : (n % 10 >= 2 && n % 10 <= 4 && !(n % 100 >= 12 && n % 100 <= 14) ? few : many);

async function api(path, options = {}) {
  const response = await fetch(`${BASE}${path}`, options);
  const body = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(body.error || body.detail || `HTTP ${response.status}`);
  return body;
}
const post = (path, payload) => api(path, {
  method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload),
});
const put = (path, payload) => api(path, {
  method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload),
});
const remove = (path) => api(path, { method: "DELETE" });

const c = (cx) => cx.theme().colors;
const text = (value, cx, size = 13) => div().text_size(size).text_color(c(cx).foreground).child(value);
const muted = (value, cx) => div().text_size(12).text_color(c(cx).muted_foreground).child(value);
const card = (cx) => v_flex().bg(c(cx).surface).border(1).border_color(c(cx).border).rounded(8).p(14).gap(6);
const title = (value, cx) => div().text_size(22).font_bold().text_color(c(cx).foreground).child(value);
const subtitle = (value, cx) => div().text_size(12).text_color(c(cx).muted_foreground).child(value);

const button = (id, caption, onClick, cx, options = {}) => {
  const primary = options.primary === true;
  const danger = options.danger === true;
  return Button.new(id)
    .h(29).px(11).rounded(6).border(1)
    .border_color(danger ? c(cx).destructive : primary ? c(cx).primary : c(cx).border)
    .bg(primary ? c(cx).primary : c(cx).surface)
    .text_color(danger ? c(cx).destructive : primary ? c(cx).primary_foreground : c(cx).foreground)
    .text_size(12)
    .on_click(onClick)
    .child(caption);
};
const selectedButton = (id, caption, selected, onClick, cx) =>
  Button.new(id).h(28).px(10).rounded(6).border(1)
    .border_color(selected ? c(cx).primary : c(cx).border)
    .bg(selected ? c(cx).muted : c(cx).surface)
    .text_color(c(cx).foreground).text_size(12).on_click(onClick).child(caption);

const field = (caption, state, cx) => v_flex().gap(3)
  .child(div().text_size(11).text_color(c(cx).muted_foreground).child(caption))
  .child(Input.new(state).h(29).px(8).rounded(6).border(1).border_color(c(cx).input).bg(c(cx).surface).text_size(12));
const check = (id, checked, labelText, onChange, cx) => Checkbox.new(id)
  .checked(checked).flex().items_center().gap(6)
  .on_change(onChange)
  .child(div().text_size(12).text_color(c(cx).foreground).child(labelText));

const state = (value = "", placeholder = "") => {
  const input = InputState.new({ placeholder });
  if (value) input.set_value(String(value));
  return input;
};

export default class App extends View {
  init(_props, cx) {
    this.screen = "dashboard";
    this.bootstrap = { counts: {}, sessions: [], settings: {} };
    this.questions = [];
    this.students = [];
    this.exams = [];
    this.sessions = [];
    this.templates = [];
    this.editor = null;
    this.detail = null;
    this.sessionDetail = null;
    this.syncStatus = {};
    this.message = "";
    this.error = "";
    this.search = state("");
    this.search.on("change", (_event, cx) => cx.notify());
    this.syncPassphrase = state("");
    this.syncClientId = state("");
    this.syncClientSecret = state("");
    this.refresh(cx);
    this.load_sync(cx);
  }

  refresh(cx) {
    cx.spawn(async (cx) => {
      try {
        const [bootstrap, questions, students, exams, sessions, templates] = await Promise.all([
          api("/api/native/bootstrap"),
          api("/api/native/questions"),
          api("/api/native/students"),
          api("/api/native/exams"),
          api("/api/native/sessions"),
          api("/api/native/templates"),
        ]);
        this.bootstrap = bootstrap;
        this.questions = questions.questions;
        this.students = students.students;
        this.exams = exams.exams;
        this.sessions = sessions.sessions;
        this.templates = templates.templates;
        this.error = "";
      } catch (error) {
        this.error = String(error.message || error);
      }
      cx.notify();
    });
  }

  notify(message, cx) {
    this.message = message;
    this.error = "";
    window.push_toast({ title: message, level: "info", id: `toast-${Date.now()}` });
    cx.notify();
  }

  fail(error, cx) {
    this.error = String(error.message || error);
    cx.notify();
  }

  go(screen, cx) {
    this.screen = screen;
    this.editor = null;
    this.detail = null;
    this.error = "";
    cx.notify();
  }

  nav(cx) {
    const items = [
      ["dashboard", "Pulpit"], ["questions", "Pytania"], ["students", "Uczniowie"],
      ["exams", "Testy"], ["sessions", "Sprawdziany"], ["templates", "Szablony"],
      ["sync", "Synchronizacja"], ["settings", "Ustawienia"],
    ];
    return v_flex().w(205).h_full().bg(c(cx).surface).border_r(1).border_color(c(cx).border).p(10).gap(2)
      .child(div().text_size(18).font_bold().px(6).py(10).child("SimpleTestSuite"))
      .children(items.map(([id, caption]) =>
        Button.new(`nav-${id}`).h(32).px(10).rounded(6)
          .bg(this.screen === id ? c(cx).muted : c(cx).surface)
          .text_color(this.screen === id ? c(cx).foreground : c(cx).muted_foreground)
          .text_size(12)
          .on_click((_event, cx) => this.go(id, cx))
          .child(caption)));
  }

  header(caption, sub, cx, actions = []) {
    return h_flex().items_center().justify_between()
      .child(v_flex().gap(2).child(title(caption, cx)).child(subtitle(sub, cx)))
      .child(h_flex().gap(6).children(actions));
  }

  dashboard(cx) {
    const counts = this.bootstrap.counts || {};
    const tile = (caption, value) => card(cx).flex_1()
      .child(muted(caption, cx))
      .child(div().text_size(28).font_bold().child(String(value)));
    const recent = (this.bootstrap.sessions || []).slice(0, 8).map((item) =>
      h_flex().justify_between().py(5).border_b(1).border_color(c(cx).border)
        .child(text(item.name, cx))
        .child(muted(`${item.date} · ${item.scanned}/${item.copies}`, cx)));
    return v_flex().flex_1().h_full().p(22).gap(12)
      .child(this.header("Pulpit", "Lokalna baza pytań, arkuszy i wyników", cx,
        [button("demo", "Wczytaj przykład", (_e, cx) => this.demo(cx), cx)]))
      .when(Boolean(this.error), (el) => el.child(div().text_color(c(cx).destructive).child(this.error)))
      .child(h_flex().gap(10)
        .child(tile("Pytania", counts.questions || 0))
        .child(tile("Uczniowie", counts.students || 0))
        .child(tile("Testy", counts.exams || 0))
        .child(tile("Sprawdziany", counts.sessions || 0)))
      .child(card(cx).child(div().text_size(15).font_semibold().child("Ostatnie sprawdziany")).children(recent))
      .child(h_flex().gap(6)
        .child(button("new-q", "Nowe pytanie", (_e, cx) => this.new_question(cx), cx, { primary: true }))
        .child(button("new-s", "Nowy uczeń", (_e, cx) => this.new_student(cx), cx))
        .child(button("new-e", "Nowy test", (_e, cx) => this.new_exam(cx), cx))
        .child(button("new-session", "Nowy sprawdzian", (_e, cx) => this.new_session(cx), cx)));
  }

  demo(cx) {
    cx.spawn(async (cx) => {
      try { await post("/api/native/demo", {}); this.refresh(cx); this.notify("Przykład wczytany.", cx); }
      catch (error) { this.fail(error, cx); }
    });
  }

  // --- questions -----------------------------------------------------
  new_question(cx) {
    this.editor = {
      type: "question", id: null,
      text: state(""), category: state(""), tags: state(""), external: state(""),
      points: state("1"), difficulty: state("1"), explanation: state(""),
      answers: [this.answer(), this.answer()],
    };
    cx.notify();
  }
  edit_question(question, cx) {
    this.editor = {
      type: "question", id: question.id,
      text: state(question.text), category: state(question.category || ""),
      tags: state((question.tags || []).join(", ")), external: state(question.external_id || ""),
      points: state(question.points), difficulty: state(question.difficulty),
      explanation: state(question.explanation || ""),
      answers: (question.answers || []).map((answer) => ({
        text: state(answer.text), correct: answer.is_correct,
      })),
    };
    cx.notify();
  }
  answer() { return { text: state(""), correct: false }; }
  save_question(cx) {
    const e = this.editor;
    const answers = e.answers.filter((a) => a.text.value().trim())
      .map((a) => ({ text: a.text.value().trim(), is_correct: a.correct }));
    if (!e.text.value().trim()) { this.fail("Treść pytania jest wymagana.", cx); return; }
    if (answers.length < 2) { this.fail("Dodaj co najmniej 2 odpowiedzi.", cx); return; }
    if (!answers.some((a) => a.is_correct)) { this.fail("Zaznacz co najmniej jedną poprawną odpowiedź.", cx); return; }
    const payload = {
      text: e.text.value().trim(), category: e.category.value().trim(),
      tags: e.tags.value().split(",").map((v) => v.trim()).filter(Boolean),
      external_id: e.external.value().trim(), points: Number(e.points.value()) || 1,
      difficulty: Number(e.difficulty.value()) || 1,
      explanation: e.explanation.value().trim(), answers,
    };
    cx.spawn(async (cx) => {
      try {
        if (e.id) await put(`/api/native/questions/${e.id}`, payload);
        else await post("/api/native/questions", payload);
        this.editor = null; this.refresh(cx); this.notify("Pytanie zapisane.", cx);
      } catch (error) { this.fail(error, cx); }
    });
  }
  delete_question(question, cx) {
    cx.spawn(async (cx) => {
      try { await remove(`/api/native/questions/${question.id}`); this.refresh(cx); this.notify("Pytanie usunięte.", cx); }
      catch (error) { this.fail(error, cx); }
    });
  }
  question_row(q, cx) {
    return h_flex().items_center().gap(8).p(8).border_b(1).border_color(c(cx).border)
      .child(v_flex().flex_1().child(text(q.text, cx))
        .child(muted(`${q.category || "—"} · ${(q.tags || []).join(", ")} · ${q.points} pkt`, cx)))
      .child(button(`edit-q-${q.id}`, "Edytuj", (_e, cx) => this.edit_question(q, cx), cx))
      .child(button(`del-q-${q.id}`, "Usuń", (_e, cx) => this.delete_question(q, cx), cx, { danger: true }));
  }

  questions_view(cx) {
    const needle = this.search.value().trim().toLowerCase();
    const rows = this.questions.filter((q) => !needle || (q.text || "").toLowerCase().includes(needle));
    const list = v_flex().flex_1().h_full().p(22).gap(10)
      .child(this.header("Pytania", `${rows.length} ${plural(rows.length, "pytanie", "pytania", "pytań")}`, cx,
        [button("new-q", "Nowe pytanie", (_e, cx) => this.new_question(cx), cx, { primary: true })]))
      .child(Input.new(this.search).h(30).px(8).rounded(6).border(1).border_color(c(cx).input).bg(c(cx).surface))
      .child(v_flex().flex_1().overflow_y_scroll().gap(4).children(rows.map((q) => this.question_row(q, cx))));
    if (!this.editor || this.editor.type !== "question") return list;
    const e = this.editor;
    const editor = v_flex().w(440).h_full().p(16).gap(8).bg(c(cx).surface).border_l(1).border_color(c(cx).border)
      .child(div().text_size(16).font_semibold().child(e.id ? "Edytuj pytanie" : "Nowe pytanie"))
      .child(field("Treść", e.text, cx))
      .child(field("Dział", e.category, cx))
      .child(field("Tematy (po przecinku)", e.tags, cx))
      .child(h_flex().gap(8).child(field("Punkty", e.points, cx)).child(field("Trudność", e.difficulty, cx)))
      .child(field("Kod pytania", e.external, cx))
      .child(div().text_size(12).font_semibold().child("Odpowiedzi"))
      .children(e.answers.map((answer, index) =>
        h_flex().gap(6).items_center()
          .child(Input.new(answer.text).flex_1().h(28).px(8).rounded(6).border(1).border_color(c(cx).input))
          .child(check(`ans-${index}`, answer.correct, "Poprawna", (value, cx) => { answer.correct = value; cx.notify(); }, cx))
          .child(button(`rm-${index}`, "×", (_e, cx) => { e.answers.splice(index, 1); cx.notify(); }, cx))))
      .child(button("add-answer", "Dodaj odpowiedź", (_e, cx) => { e.answers.push(this.answer()); cx.notify(); }, cx))
      .child(field("Wyjaśnienie", e.explanation, cx))
      .child(h_flex().gap(6)
        .child(button("save-q", "Zapisz", (_e, cx) => this.save_question(cx), cx, { primary: true }))
        .child(button("cancel-q", "Anuluj", (_e, cx) => { this.editor = null; cx.notify(); }, cx)));
    return h_flex().h_full().child(list).child(editor);
  }

  // --- students ------------------------------------------------------
  new_student(cx) {
    this.editor = { type: "student", id: null, first: state(""), last: state(""),
      external: state(""), email: state(""), group: state(""), active: true };
    cx.notify();
  }
  edit_student(student, cx) {
    this.editor = { type: "student", id: student.id, first: state(student.first_name),
      last: state(student.last_name), external: state(student.external_id || ""),
      email: state(student.email || ""), group: state(student.group || ""), active: Boolean(student.active) };
    cx.notify();
  }
  save_student(cx) {
    const e = this.editor;
    if (!e.first.value().trim() || !e.last.value().trim()) { this.fail("Imię i nazwisko są wymagane.", cx); return; }
    const payload = { first_name: e.first.value().trim(), last_name: e.last.value().trim(),
      external_id: e.external.value().trim(), email: e.email.value().trim(),
      group: e.group.value().trim(), active: e.active };
    cx.spawn(async (cx) => {
      try {
        if (e.id) await put(`/api/native/students/${e.id}`, payload);
        else await post("/api/native/students", payload);
        this.editor = null; this.refresh(cx); this.notify("Uczeń zapisany.", cx);
      } catch (error) { this.fail(error, cx); }
    });
  }
  delete_student(student, cx) {
    cx.spawn(async (cx) => {
      try { await remove(`/api/native/students/${student.id}`); this.refresh(cx); this.notify("Uczeń usunięty.", cx); }
      catch (error) { this.fail(error, cx); }
    });
  }
  student_row(s, cx) {
    return h_flex().items_center().gap(8).p(8).border_b(1).border_color(c(cx).border)
      .child(v_flex().flex_1().child(text(s.full_name, cx))
        .child(muted(`${s.external_id || "brak indeksu"} · ${s.group || "brak grupy"}`, cx)))
      .child(button(`edit-s-${s.id}`, "Edytuj", (_e, cx) => this.edit_student(s, cx), cx))
      .child(button(`del-s-${s.id}`, "Usuń", (_e, cx) => this.delete_student(s, cx), cx, { danger: true }));
  }

  students_view(cx) {
    const needle = this.search.value().trim().toLowerCase();
    const rows = this.students.filter((s) => !needle ||
      `${s.first_name} ${s.last_name} ${s.external_id || ""}`.toLowerCase().includes(needle));
    const list = v_flex().flex_1().h_full().p(22).gap(10)
      .child(this.header("Uczniowie", `${rows.length} ${plural(rows.length, "uczeń", "uczniów", "uczniów")}`, cx,
        [button("new-student", "Nowy uczeń", (_e, cx) => this.new_student(cx), cx, { primary: true })]))
      .child(Input.new(this.search).h(30).px(8).rounded(6).border(1).border_color(c(cx).input).bg(c(cx).surface))
      .child(v_flex().flex_1().overflow_y_scroll().gap(4).children(rows.map((s) => this.student_row(s, cx))));
    if (!this.editor || this.editor.type !== "student") return list;
    const e = this.editor;
    const editor = v_flex().w(400).h_full().p(16).gap(8).bg(c(cx).surface).border_l(1).border_color(c(cx).border)
      .child(div().text_size(16).font_semibold().child(e.id ? "Edytuj ucznia" : "Nowy uczeń"))
      .child(field("Imię", e.first, cx)).child(field("Nazwisko", e.last, cx))
      .child(field("Numer indeksu", e.external, cx)).child(field("E-mail", e.email, cx))
      .child(field("Grupa", e.group, cx))
      .child(check("student-active", e.active, "Aktywny", (value, cx) => { e.active = value; cx.notify(); }, cx))
      .child(h_flex().gap(6)
        .child(button("save-s", "Zapisz", (_e, cx) => this.save_student(cx), cx, { primary: true }))
        .child(button("cancel-s", "Anuluj", (_e, cx) => { this.editor = null; cx.notify(); }, cx)));
    return h_flex().h_full().child(list).child(editor);
  }

  // --- exams ---------------------------------------------------------
  new_exam(cx) {
    this.editor = { type: "exam", id: null, title: state(""), description: state(""),
      variants: state("1"), negative: state("0"), selected: new Set(),
      shuffle: true, answers: true, group: false, separate: false, unit: false };
    cx.notify();
  }
  edit_exam(exam, cx) {
    this.editor = { type: "exam", id: exam.id, title: state(exam.title),
      description: state(exam.description || ""), variants: state(exam.variants),
      negative: state(exam.negative_points), selected: new Set(exam.question_ids || []),
      shuffle: Boolean(exam.shuffle_questions), answers: Boolean(exam.shuffle_answers),
      group: exam.variant_mode === "group", separate: Boolean(exam.separate_answer_sheet),
      unit: Boolean(exam.force_unit_points) };
    cx.notify();
  }
  save_exam(cx) {
    const e = this.editor;
    if (!e.title.value().trim()) { this.fail("Nazwa testu jest wymagana.", cx); return; }
    if (e.selected.size === 0) { this.fail("Wybierz co najmniej jedno pytanie.", cx); return; }
    const payload = { title: e.title.value().trim(), description: e.description.value().trim(),
      variants: Number(e.variants.value()) || 1, negative_points: Number(e.negative.value()) || 0,
      shuffle_questions: e.shuffle, shuffle_answers: e.answers, variant_mode: e.group ? "group" : "student",
      separate_answer_sheet: e.separate, force_unit_points: e.unit,
      question_ids: Array.from(e.selected) };
    cx.spawn(async (cx) => {
      try {
        if (e.id) await put(`/api/native/exams/${e.id}`, payload);
        else await post("/api/native/exams", payload);
        this.editor = null; this.refresh(cx); this.notify("Test zapisany.", cx);
      } catch (error) { this.fail(error, cx); }
    });
  }
  delete_exam(exam, cx) {
    cx.spawn(async (cx) => {
      try { await remove(`/api/native/exams/${exam.id}`); this.refresh(cx); this.notify("Test usunięty.", cx); }
      catch (error) { this.fail(error, cx); }
    });
  }
  exam_row(exam, cx) {
    return h_flex().items_center().gap(8).p(8).border_b(1).border_color(c(cx).border)
      .child(v_flex().flex_1().child(text(exam.title, cx))
        .child(muted(`${exam.questions} pytań · ${exam.variants} wersji · max ${exam.max_score} pkt`, cx)))
      .child(button(`edit-e-${exam.id}`, "Edytuj", (_e, cx) => this.edit_exam(exam, cx), cx))
      .child(button(`del-e-${exam.id}`, "Usuń", (_e, cx) => this.delete_exam(exam, cx), cx, { danger: true }));
  }

  exams_view(cx) {
    const list = v_flex().flex_1().h_full().p(22).gap(10)
      .child(this.header("Testy", `${this.exams.length} ${plural(this.exams.length, "test", "testy", "testów")}`, cx,
        [button("new-exam", "Nowy test", (_e, cx) => this.new_exam(cx), cx, { primary: true })]))
      .child(v_flex().flex_1().overflow_y_scroll().gap(4).children(this.exams.map((exam) => this.exam_row(exam, cx))));
    if (!this.editor || this.editor.type !== "exam") return list;
    const e = this.editor;
    const editor = v_flex().w(470).h_full().p(16).gap(8).bg(c(cx).surface).border_l(1).border_color(c(cx).border)
      .child(div().text_size(16).font_semibold().child(e.id ? "Edytuj test" : "Nowy test"))
      .child(field("Nazwa", e.title, cx)).child(field("Opis", e.description, cx))
      .child(h_flex().gap(8).child(field("Wersje", e.variants, cx)).child(field("Minus za błąd", e.negative, cx)))
      .child(h_flex().gap(10)
        .child(check("shuffle-q", e.shuffle, "Pomieszaj pytania", (v, cx) => { e.shuffle = v; cx.notify(); }, cx))
        .child(check("shuffle-a", e.answers, "Pomieszaj odpowiedzi", (v, cx) => { e.answers = v; cx.notify(); }, cx)))
      .child(h_flex().gap(10)
        .child(check("group-v", e.group, "Wersje według grup", (v, cx) => { e.group = v; cx.notify(); }, cx))
        .child(check("unit", e.unit, "1 pytanie = 1 punkt", (v, cx) => { e.unit = v; cx.notify(); }, cx)))
      .child(div().text_size(12).font_semibold().child(`Pytania — wybrano ${e.selected.size}`))
      .child(v_flex().flex_1().overflow_y_scroll().gap(2).children(this.questions.map((q) =>
        check(`exam-q-${q.id}`, e.selected.has(q.id), q.text,
          (value, cx) => { if (value) e.selected.add(q.id); else e.selected.delete(q.id); cx.notify(); }, cx))))
      .child(h_flex().gap(6)
        .child(button("save-e", "Zapisz", (_e, cx) => this.save_exam(cx), cx, { primary: true }))
        .child(button("cancel-e", "Anuluj", (_e, cx) => { this.editor = null; cx.notify(); }, cx)));
    return h_flex().h_full().child(list).child(editor);
  }

  // --- sessions ------------------------------------------------------
  new_session(cx) {
    this.editor = { type: "session", examId: this.exams.length ? this.exams[0].id : null, name: state(""),
      group: state(""), date: state(today()), anonymous: state("0") };
    cx.notify();
  }
  save_session(cx) {
    const e = this.editor;
    if (!e.examId) { this.fail("Najpierw utwórz test.", cx); return; }
    if (!e.name.value().trim()) { this.fail("Nazwa sprawdzianu jest wymagana.", cx); return; }
    cx.spawn(async (cx) => {
      try {
        const session = await post("/api/native/sessions", {
          exam_id: e.examId, name: e.name.value().trim(), group_name: e.group.value().trim(),
          date: e.date.value().trim(), anonymous_count: Number(e.anonymous.value()) || 0,
        });
        this.editor = null; this.refresh(cx); this.open_session(session.id, cx);
      } catch (error) { this.fail(error, cx); }
    });
  }
  open_session(id, cx) {
    cx.spawn(async (cx) => {
      try { this.sessionDetail = await api(`/api/native/sessions/${id}`); this.screen = "sessions"; this.editor = null; cx.notify(); }
      catch (error) { this.fail(error, cx); }
    });
  }
  session_action(id, name, cx) {
    cx.spawn(async (cx) => {
      try {
        await post(`/api/native/sessions/${id}/${name}`, {});
        this.sessionDetail = await api(`/api/native/sessions/${id}`);
        this.refresh(cx); this.notify("Gotowe.", cx);
      } catch (error) { this.fail(error, cx); }
    });
  }
  copy_row(copy, cx) {
    return h_flex().justify_between().py(5).border_b(1).border_color(c(cx).border)
      .child(text(copy.student || "Anonim", cx))
      .child(muted(`${copy.code} · ${copy.status}`, cx))
      .child(text(copy.score == null ? "—" : `${copy.score} / ${copy.max_score}`, cx));
  }

  session_row(session, cx) {
    return h_flex().items_center().gap(8).p(8).border_b(1).border_color(c(cx).border)
      .child(v_flex().flex_1().child(text(session.name, cx))
        .child(muted(`${session.exam || "—"} · ${session.date} · ${session.scanned}/${session.copies}`, cx)))
      .child(button(`open-${session.id}`, "Otwórz", (_e, cx) => this.open_session(session.id, cx), cx))
      .child(button(`del-session-${session.id}`, "Usuń", (_e, cx) => this.delete_session(session, cx), cx, { danger: true }));
  }

  sessions_view(cx) {
    if (this.sessionDetail) {
      const d = this.sessionDetail;
      return v_flex().flex_1().h_full().p(22).gap(10)
        .child(this.header(d.name, `${d.exam || ""} · ${d.date} · ${d.group || "wszyscy"}`, cx, [
          button("build", "Zbuduj PDF", (_e, cx) => this.session_action(d.id, "build", cx), cx, { primary: true }),
          button("pdf", "Otwórz PDF", (_e, cx) => this.session_action(d.id, "open-pdf", cx), cx),
          button("csv", "Wyniki CSV", (_e, cx) => this.session_action(d.id, "open-results", cx), cx),
          button("grade", "Sprawdź", (_e, cx) => this.session_action(d.id, "grade", cx), cx),
          button("back", "Wróć", (_e, cx) => { this.sessionDetail = null; cx.notify(); }, cx),
        ]))
        .child(h_flex().gap(10)
          .child(card(cx).flex_1().child(muted("Arkusze", cx)).child(div().text_size(24).child(String((d.copies && d.copies.length) || 0))))
          .child(card(cx).flex_1().child(muted("Zeskanowane", cx)).child(div().text_size(24).child(String(d.scanned || 0))))
          .child(card(cx).flex_1().child(muted("Ocenione", cx)).child(div().text_size(24).child(String(d.graded || 0)))))
        .child(card(cx).child(div().text_size(15).font_semibold().child("Arkusze")).children((d.copies || []).map((copy) => this.copy_row(copy, cx))));
    }
    const list = v_flex().flex_1().h_full().p(22).gap(10)
      .child(this.header("Sprawdziany", `${this.sessions.length} ${plural(this.sessions.length, "sprawdzian", "sprawdziany", "sprawdzianów")}`, cx,
        [button("new-session", "Nowy sprawdzian", (_e, cx) => this.new_session(cx), cx, { primary: true })]))
      .child(v_flex().flex_1().overflow_y_scroll().gap(4).children(this.sessions.map((session) => this.session_row(session, cx))));
    if (!this.editor || this.editor.type !== "session") return list;
    const e = this.editor;
    const editor = v_flex().w(400).h_full().p(16).gap(8).bg(c(cx).surface).border_l(1).border_color(c(cx).border)
      .child(div().text_size(16).font_semibold().child("Nowy sprawdzian"))
      .child(div().text_size(12).child("Test"))
      .child(v_flex().gap(3).children(this.exams.map((exam) =>
        selectedButton(`exam-${exam.id}`, exam.title, e.examId === exam.id,
          (_e, cx) => { e.examId = exam.id; cx.notify(); }, cx))))
      .child(field("Nazwa", e.name, cx)).child(field("Grupa", e.group, cx))
      .child(h_flex().gap(8).child(field("Data", e.date, cx)).child(field("Anonimowe", e.anonymous, cx)))
      .child(h_flex().gap(6)
        .child(button("save-session", "Zrób sprawdzian", (_e, cx) => this.save_session(cx), cx, { primary: true }))
        .child(button("cancel-session", "Anuluj", (_e, cx) => { this.editor = null; cx.notify(); }, cx)));
    return h_flex().h_full().child(list).child(editor);
  }
  delete_session(session, cx) {
    cx.spawn(async (cx) => {
      try { await remove(`/api/native/sessions/${session.id}`); this.refresh(cx); this.notify("Sprawdzian usunięty.", cx); }
      catch (error) { this.fail(error, cx); }
    });
  }

  // --- templates -----------------------------------------------------
  edit_template(template, cx) {
    this.editor = { type: "template", id: template.id, name: state(template.name),
      description: state(template.description || ""),
      layout: state(JSON.stringify(template.layout || {}, null, 2)),
      override: state(template.typst_override || "") };
    cx.notify();
  }
  save_template(cx) {
    const e = this.editor;
    let layout;
    try { layout = JSON.parse(e.layout.value()); }
    catch (error) { this.fail(`Layout JSON: ${error.message}`, cx); return; }
    cx.spawn(async (cx) => {
      try {
        await put(`/api/native/templates/${e.id}`, { name: e.name.value(), description: e.description.value(),
          layout, typst_override: e.override.value() });
        this.editor = null; this.refresh(cx); this.notify("Szablon zapisany.", cx);
      } catch (error) { this.fail(error, cx); }
    });
  }
  template_row(template, cx) {
    return h_flex().items_center().gap(8).p(8).border_b(1).border_color(c(cx).border)
      .child(v_flex().flex_1().child(text(template.name, cx))
        .child(muted(`${template.description || "Brak opisu"} · ${template.builtin ? "wbudowany" : "własny"}`, cx)))
      .child(button(`tpl-edit-${template.id}`, "Edytuj", (_e, cx) => this.edit_template(template, cx), cx))
      .child(button(`tpl-dup-${template.id}`, "Duplikuj", (_e, cx) => this.duplicate_template(template, cx), cx));
  }

  templates_view(cx) {
    const list = v_flex().flex_1().h_full().p(22).gap(10)
      .child(this.header("Szablony", `${this.templates.length} ${plural(this.templates.length, "szablon", "szablony", "szablonów")}`, cx))
      .child(v_flex().flex_1().overflow_y_scroll().gap(4).children(this.templates.map((template) => this.template_row(template, cx))));
    if (!this.editor || this.editor.type !== "template") return list;
    const e = this.editor;
    const editor = v_flex().w(520).h_full().p(16).gap(8).bg(c(cx).surface).border_l(1).border_color(c(cx).border)
      .child(div().text_size(16).font_semibold().child("Edytuj szablon"))
      .child(field("Nazwa", e.name, cx)).child(field("Opis", e.description, cx))
      .child(field("Layout JSON", e.layout, cx)).child(field("Własny Typst", e.override, cx))
      .child(h_flex().gap(6)
        .child(button("save-tpl", "Zapisz", (_e, cx) => this.save_template(cx), cx, { primary: true }))
        .child(button("cancel-tpl", "Anuluj", (_e, cx) => { this.editor = null; cx.notify(); }, cx)));
    return h_flex().h_full().child(list).child(editor);
  }
  duplicate_template(template, cx) {
    cx.spawn(async (cx) => {
      try { await post(`/api/native/templates/${template.id}/duplicate`, {}); this.refresh(cx); this.notify("Szablon zduplikowany.", cx); }
      catch (error) { this.fail(error, cx); }
    });
  }

  // --- sync ----------------------------------------------------------
  load_sync(cx) {
    cx.spawn(async (cx) => {
      try {
        this.syncStatus = await api("/api/native/sync/status");
        if (this.syncStatus.client_id) this.syncClientId.set_value(this.syncStatus.client_id);
        cx.notify();
      } catch (error) { this.fail(error, cx); }
    });
  }
  sync_view(cx) {
    const status = this.syncStatus;
    const save = (_e, cx) => cx.spawn(async (cx) => {
      try {
        this.syncStatus = await put("/api/native/sync/google", {
          client_id: this.syncClientId.value(), client_secret: this.syncClientSecret.value(),
        });
        this.notify("Dane OAuth zapisane.", cx);
      } catch (error) { this.fail(error, cx); }
    });
    const connect = (_e, cx) => cx.spawn(async (cx) => {
      try {
        await post("/api/native/sync/google/connect", {});
        this.notify("Potwierdź dostęp w przeglądarce.", cx);
        for (let attempt = 0; attempt < 60; attempt += 1) {
          await cx.sleep(1500);
          this.syncStatus = await api("/api/native/sync/status");
          cx.notify();
          if (this.syncStatus.connected) break;
        }
      } catch (error) { this.fail(error, cx); }
    });
    const run = (_e, cx) => cx.spawn(async (cx) => {
      try {
        const report = await post("/api/native/sync/run", { passphrase: this.syncPassphrase.value() });
        this.message = `klucze: ${report.keys_uploaded} · pliki wyników: ${report.results_files} · zaimportowane: ${report.results_imported} · pominięte: ${report.results_skipped}`;
        this.refresh(cx); this.notify("Synchronizacja zakończona.", cx);
      } catch (error) { this.fail(error, cx); }
    });
    return v_flex().flex_1().h_full().p(22).gap(10)
      .child(this.header("Synchronizacja", "Zaszyfrowane klucze i wyniki przez Google Drive", cx))
      .when(Boolean(this.error), (el) => el.child(div().text_color(c(cx).destructive).child(this.error)))
      .child(card(cx)
        .child(div().text_size(15).font_semibold().child("Konto Google"))
        .child(muted(status.connected ? `Połączono${status.email ? " jako " + status.email : ""}.` :
          status.configured ? "Aplikacja nie jest połączona z Google." : "Brak Client ID i Client secret.", cx))
        .child(h_flex().gap(6)
          .child(button("connect", "Połącz z Google", connect, cx, { primary: true }))
          .child(button("sync", "Synchronizuj teraz", run, cx, { primary: true }))))
      .child(card(cx).child(div().text_size(15).font_semibold().child("Dane OAuth i sejf"))
        .child(field("Client ID", this.syncClientId, cx))
        .child(field("Client secret", this.syncClientSecret, cx))
        .child(button("save-oauth", "Zapisz dane OAuth", save, cx))
        .child(field("Hasło synchronizacji", this.syncPassphrase, cx))
        .child(muted("Wpisz to samo hasło na komputerze i telefonie. Pliki są szyfrowane AES-256-GCM.", cx)))
      .when(Boolean(this.message), (el) => el.child(div().text_color(c(cx).muted_foreground).child(this.message)));
  }

  // --- settings ------------------------------------------------------
  settings_view(cx) {
    const settings = this.bootstrap.settings || {};
    return v_flex().flex_1().h_full().p(22).gap(10)
      .child(this.header("Ustawienia", "", cx))
      .child(card(cx).child(div().text_size(15).font_semibold().child("Dane lokalne"))
        .child(muted(`Folder: ${settings.data_dir || "—"}`, cx))
        .child(muted(`Baza: ${settings.db_path || "—"}`, cx))
        .child(h_flex().gap(6)
          .child(button("open-data", "Otwórz folder", (_e, cx) => this.action("/api/native/open-data", "Folder otwarty.", cx), cx))
          .child(button("backup", "Kopia SQLite", (_e, cx) => this.action("/api/native/backup", "Kopia zapisana.", cx), cx))
          .child(button("demo2", "Wczytaj przykład", (_e, cx) => this.demo(cx), cx))))
      .child(card(cx).child(div().text_size(15).font_semibold().child("O aplikacji"))
        .child(muted(`SimpleTestSuite ${this.bootstrap.version || ""} · GPUI Kit`, cx)));
  }
  action(path, message, cx) {
    cx.spawn(async (cx) => {
      try { await post(path, {}); this.notify(message, cx); }
      catch (error) { this.fail(error, cx); }
    });
  }

  content(cx) {
    switch (this.screen) {
      case "questions": return this.questions_view(cx);
      case "students": return this.students_view(cx);
      case "exams": return this.exams_view(cx);
      case "sessions": return this.sessions_view(cx);
      case "templates": return this.templates_view(cx);
      case "sync": return this.sync_view(cx);
      case "settings": return this.settings_view(cx);
      default: return this.dashboard(cx);
    }
  }

  render(cx) {
    return v_flex().size_full().bg(c(cx).background)
      .child(new TitleBar().child(div().text_size(13).child("SimpleTestSuite")))
      .child(h_flex().flex_1().min_h_0().items_start().child(this.nav(cx)).child(this.content(cx)));
  }
}

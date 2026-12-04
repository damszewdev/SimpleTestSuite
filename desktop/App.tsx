import {
  Image,
  Picker,
  Scroll,
  Text,
  View,
  colorScheme,
  computed,
  effect,
  mount,
  setColorScheme,
  signal,
} from "nsh";
import { Button, Checkbox, Input, Select } from "nsh/base";

const BASE = `http://127.0.0.1:${process.env.STS_PORT || "8766"}`;

type Screen =
  | "dashboard"
  | "questions"
  | "question-form"
  | "students"
  | "student-form"
  | "exams"
  | "exam-form"
  | "sessions"
  | "session-form"
  | "session"
  | "templates"
  | "template-editor"
  | "sync"
  | "settings";

const screen = signal<Screen>("dashboard");
const boot = signal<any>(null);
const questions = signal<any[]>([]);
const students = signal<any[]>([]);
const exams = signal<any[]>([]);
const sessions = signal<any[]>([]);
const templates = signal<any[]>([]);
const sessionDetail = signal<any>(null);
const editingQuestion = signal<any>(null);
const editingStudent = signal<any>(null);
const editingExam = signal<any>(null);
const editingTemplate = signal<any>(null);
const previewNonce = signal(0);
const notice = signal("");
const error = signal("");
const syncStatus = signal<any>(null);
const syncPassphrase = signal("");
const syncBusy = signal(false);
const syncMessage = signal("");
const syncClientId = signal("");
const syncClientSecret = signal("");
const syncShowConfig = signal(false);

const dark = () => colorScheme() === "dark";
const colors = () => ({
  bg: dark() ? "#0d1117" : "#f5f6f8",
  surface: dark() ? "#161b22" : "#ffffff",
  surface2: dark() ? "#1c232c" : "#fbfbfc",
  ink: dark() ? "#e6edf3" : "#17202a",
  muted: dark() ? "#9aa7b4" : "#667085",
  line: dark() ? "#2a3038" : "#e3e6ea",
  accent: dark() ? "#6ea8d8" : "#1f4e79",
  accentSoft: dark() ? "#1b2b3a" : "#e8f0f7",
  bad: dark() ? "#f87171" : "#b42318",
  ok: dark() ? "#4ade80" : "#18794e",
});

const text = () => ({ color: colors().ink });

function plural(count: number, one: string, few: string, many: string): string {
  const rest = count % 10;
  const tens = count % 100;
  if (count === 1) return one;
  if (rest >= 2 && rest <= 4 && !(tens >= 12 && tens <= 14)) return few;
  return many;
}

const sessionStatus = (status: string) =>
  ({
    draft: "szkic",
    ready: "gotowy",
    scanning: "skanowanie",
    graded: "oceniony",
    archived: "archiwum",
  })[status] || status;

const copyStatus = (status: string) =>
  ({
    ready: "gotowy",
    pending: "oczekuje",
    scanning: "skanowanie",
    scanned: "zeskanowany",
    graded: "oceniony",
  })[status] || status;
const inputStyle = () => ({
  borderWidth: 1,
  borderColor: colors().line,
  borderRadius: 7,
  padding: 8,
  backgroundColor: colors().surface,
  color: colors().ink,
  fontSize: 14,
});

async function api(path: string, init?: any): Promise<any> {
  const response = await fetch(`${BASE}${path}`, init);
  const body = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(body.error || `HTTP ${response.status}`);
  return body;
}

async function refreshAll(): Promise<void> {
  try {
    // The launcher starts the backend before the window; give a slow
    // machine a moment longer than that.
    for (let attempt = 1; ; attempt += 1) {
      try {
        boot.set(await api("/api/native/bootstrap"));
        break;
      } catch (reason) {
        if (attempt >= 40) throw reason;
        await new Promise((resolve) => setTimeout(resolve, 250));
      }
    }
    const [b, q, s, e, se, t] = await Promise.all([
      api("/api/native/bootstrap"),
      api("/api/native/questions"),
      api("/api/native/students"),
      api("/api/native/exams"),
      api("/api/native/sessions"),
      api("/api/native/templates"),
    ]);
    boot.set(b);
    questions.set(q.questions);
    students.set(s.students);
    exams.set(e.exams);
    sessions.set(se.sessions);
    templates.set(t.templates);
    error.set("");
  } catch (reason: any) {
    error.set(reason?.message || String(reason));
  }
}

async function reloadQuestions(): Promise<void> {
  const data = await api("/api/native/questions");
  questions.set(data.questions);
  await refreshAll();
}

async function reloadStudents(): Promise<void> {
  const data = await api("/api/native/students");
  students.set(data.students);
  await refreshAll();
}

async function reloadExams(): Promise<void> {
  const data = await api("/api/native/exams");
  exams.set(data.exams);
  await refreshAll();
}

async function reloadSessions(): Promise<void> {
  const data = await api("/api/native/sessions");
  sessions.set(data.sessions);
}

async function openSession(id: number): Promise<void> {
  try {
    sessionDetail.set(await api(`/api/native/sessions/${id}`));
    screen.set("session");
  } catch (reason: any) {
    error.set(reason?.message || String(reason));
  }
}

function navigate(next: Screen): void {
  notice.set("");
  error.set("");
  screen.set(next);
}

function flash(message: string): void {
  notice.set(message);
  error.set("");
}

function Page(props: { title: string; subtitle?: string; actions?: any; children: any }) {
  return (
    <View style={{ flex: 1, minHeight: 0 }}>
      <View
        style={{
          flexDirection: "row",
          alignItems: "center",
          gap: 12,
          paddingHorizontal: 24,
          paddingTop: 20,
          paddingBottom: 14,
          borderBottomWidth: 1,
          borderColor: colors().line,
        }}
      >
        <View style={{ flex: 1 }}>
          <Text style={{ ...text(), fontSize: 24, fontWeight: "700" }}>{props.title}</Text>
          {props.subtitle ? (
            <Text style={{ color: colors().muted, fontSize: 13, marginTop: 3 }}>
              {props.subtitle}
            </Text>
          ) : null}
        </View>
        <View style={{ flexDirection: "row", gap: 8, alignItems: "center" }}>{props.actions}</View>
      </View>
      {props.children}
    </View>
  );
}

function AppButton(props: {
  label: string;
  onPress: () => void;
  primary?: boolean;
  disabled?: boolean;
}) {
  return (
    <Button
      onPress={props.onPress}
      disabled={props.disabled}
      style={{
        paddingHorizontal: 13,
        paddingVertical: 8,
        borderRadius: 7,
        backgroundColor: props.primary ? colors().accent : colors().surface,
        borderWidth: 1,
        borderColor: props.primary ? colors().accent : colors().line,
        opacity: props.disabled ? 0.5 : 1,
      }}
    >
      <Text
        style={{
          color: props.primary ? (dark() ? "#08121b" : "#ffffff") : colors().ink,
          fontSize: 13,
          fontWeight: "600",
        }}
      >
        {props.label}
      </Text>
    </Button>
  );
}

function Field(props: { label: string; children: any }) {
  return (
    <View style={{ gap: 5, marginBottom: 12 }}>
      <Text style={{ color: colors().muted, fontSize: 12, fontWeight: "600" }}>
        {props.label}
      </Text>
      {props.children}
    </View>
  );
}

function Card(props: { children: any; style?: any }) {
  return (
    <View
      style={{
        backgroundColor: colors().surface,
        borderWidth: 1,
        borderColor: colors().line,
        borderRadius: 10,
        padding: 16,
        ...(props.style || {}),
      }}
    >
      {props.children}
    </View>
  );
}

function TextInput(props: {
  value: string;
  onChange: (value: string) => void;
  placeholder?: string;
  multiline?: boolean;
}) {
  return (
    <Input
      value={props.value}
      onChange={({ value }) => props.onChange(value)}
      placeholder={props.placeholder}
      multiline={props.multiline}
      style={{ ...inputStyle(), minHeight: props.multiline ? 90 : 36 }}
    />
  );
}

function Choice(props: { label: string; checked: boolean; onChange: (value: boolean) => void }) {
  return (
    <Checkbox
      checked={props.checked}
      onChange={({ checked }) => props.onChange(checked)}
      style={{ flexDirection: "row", alignItems: "center", gap: 7 }}
      indicator={
        <View
          style={{
            width: 10,
            height: 10,
            borderRadius: 2,
            backgroundColor: props.checked ? colors().accent : "transparent",
          }}
        />
      }
      indicatorStyle={{
        width: 18,
        height: 18,
        borderWidth: 1,
        borderColor: colors().line,
        borderRadius: 4,
        alignItems: "center",
        justifyContent: "center",
      }}
    >
      <Text style={{ ...text(), fontSize: 13 }}>{props.label}</Text>
    </Checkbox>
  );
}

function SelectInput(props: {
  value: string;
  onChange: (value: string) => void;
  items: { value: string; title: string }[];
  placeholder?: string;
}) {
  const chosen = () =>
    props.items.find((item) => item.value === props.value)?.title ??
    props.placeholder ??
    "";
  return (
    <Select
      value={props.value}
      items={props.items}
      onChange={({ value }) => props.onChange(value ?? "")}
      trigger={
        <View
          style={{
            flexDirection: "row",
            alignItems: "center",
            gap: 6,
            flex: 1,
            minWidth: 0,
          }}
        >
          <Text style={{ color: colors().ink, fontSize: 13, flex: 1 }}>
            {chosen()}
          </Text>
          <Text style={{ color: colors().muted, fontSize: 14 }}>▾</Text>
        </View>
      }
      style={{ ...inputStyle(), minHeight: 36 }}
    />
  );
}

function Notice() {
  if (notice()) {
    return (
      <View style={{ paddingHorizontal: 24, paddingTop: 10 }}>
        <Text style={{ color: colors().ok, fontSize: 13 }}>{notice()}</Text>
      </View>
    );
  }
  if (error()) {
    return (
      <View style={{ paddingHorizontal: 24, paddingTop: 10 }}>
        <Text style={{ color: colors().bad, fontSize: 13 }}>{error()}</Text>
      </View>
    );
  }
  return null;
}

function Sidebar() {
  const items: { id: Screen; label: string }[] = [
    { id: "dashboard", label: "Pulpit" },
    { id: "questions", label: "Pytania" },
    { id: "students", label: "Uczniowie" },
    { id: "exams", label: "Testy" },
    { id: "sessions", label: "Sprawdziany" },
    { id: "templates", label: "Szablony" },
    { id: "sync", label: "Synchronizacja" },
    { id: "settings", label: "Ustawienia" },
  ];
  return (
    <View
      style={{
        width: 210,
        backgroundColor: colors().surface,
        borderRightWidth: 1,
        borderColor: colors().line,
        padding: 14,
        gap: 4,
      }}
    >
      <Text style={{ ...text(), fontSize: 18, fontWeight: "700", marginBottom: 14 }}>
        SimpleTestSuite
      </Text>
      <Each of={items} key={(item) => item.id}>
        {(item) => {
          const active = () => screen() === item().id;
          return (
            <View
              onPress={() => navigate(item().id)}
              role="button"
              style={{
                paddingHorizontal: 10,
                paddingVertical: 8,
                borderRadius: 7,
                backgroundColor: active() ? colors().accentSoft : "transparent",
              }}
            >
              <Text
                style={{
                  color: active() ? colors().accent : colors().muted,
                  fontSize: 14,
                  fontWeight: active() ? "600" : "500",
                }}
              >
                {item().label}
              </Text>
            </View>
          );
        }}
      </Each>
      <View style={{ flex: 1 }} />
      <AppButton
        label={dark() ? "Tryb jasny" : "Tryb ciemny"}
        onPress={() => setColorScheme(dark() ? "light" : "dark")}
      />
      <Text style={{ color: colors().muted, fontSize: 11, marginTop: 8 }}>
        {boot()?.version ? `wersja ${boot().version}` : ""}
      </Text>
    </View>
  );
}

function Dashboard() {
  const counts = () => boot()?.counts || {};
  const tiles = () => [
    ["Pytania", counts().questions ?? 0, "questions"],
    ["Uczniowie", counts().students ?? 0, "students"],
    ["Testy", counts().exams ?? 0, "exams"],
    ["Sprawdziany", counts().sessions ?? 0, "sessions"],
  ] as const;
  return (
    <Page
      title="Pulpit"
      subtitle="Lokalna baza pytań, arkuszy i wyników"
      actions={<AppButton label="Wczytaj przykład" onPress={loadDemo} />}
    >
      <Notice />
      <Scroll style={{ flex: 1 }}>
        <View style={{ padding: 24, gap: 16 }}>
          <View style={{ flexDirection: "row", gap: 12 }}>
            <Each of={tiles()} key={(tile) => tile[0]}>
              {(tile) => (
                <View
                  onPress={() => navigate(tile()[2] as Screen)}
                  role="button"
                  style={{
                    flex: 1,
                    backgroundColor: colors().surface,
                    borderWidth: 1,
                    borderColor: colors().line,
                    borderRadius: 10,
                    padding: 16,
                  }}
                >
                  <Text style={{ color: colors().muted, fontSize: 12 }}>{tile()[0]}</Text>
                  <Text style={{ ...text(), fontSize: 30, fontWeight: "700" }}>
                    {tile()[1]}
                  </Text>
                </View>
              )}
            </Each>
          </View>
          <Card>
            <Text style={{ ...text(), fontSize: 16, fontWeight: "600", marginBottom: 10 }}>
              Ostatnie sprawdziany
            </Text>
            {sessions().length === 0 ? (
              <Text style={{ color: colors().muted }}>Brak sprawdzianów.</Text>
            ) : (
              <Each of={sessions().slice(0, 8)} key={(item) => item.id}>
                {(item) => (
                  <View
                    onPress={() => openSession(item().id)}
                    role="button"
                    style={{
                      flexDirection: "row",
                      paddingVertical: 8,
                      borderBottomWidth: 1,
                      borderColor: colors().line,
                      gap: 12,
                    }}
                  >
                    <Text style={{ ...text(), flex: 1 }}>{item().name}</Text>
                    <Text style={{ color: colors().muted, fontSize: 12 }}>
                      {item().date} · {item().scanned}/{item().copies}
                    </Text>
                  </View>
                )}
              </Each>
            )}
          </Card>
          <View style={{ flexDirection: "row", gap: 8 }}>
            <AppButton label="Nowe pytanie" primary onPress={() => { editingQuestion.set(null); navigate("question-form"); }} />
            <AppButton label="Nowy uczeń" onPress={() => { editingStudent.set(null); navigate("student-form"); }} />
            <AppButton label="Nowy test" onPress={() => { editingExam.set(null); navigate("exam-form"); }} />
            <AppButton label="Nowy sprawdzian" onPress={() => navigate("session-form")} />
          </View>
        </View>
      </Scroll>
    </Page>
  );
}

function Questions() {
  const search = signal("");
  const category = signal("");
  const topic = signal("");
  const filtered = computed(() => {
    const needle = search().toLowerCase();
    return questions().filter((q) => {
      if (needle && !q.text.toLowerCase().includes(needle)) return false;
      if (category() && q.category !== category()) return false;
      if (topic() && !(q.tags || []).includes(topic())) return false;
      return true;
    });
  });
  const categoryItems = () => [
    { value: "__all", title: "Wszystkie działy" },
    ...((boot()?.categories || []).map((item: string) => ({ value: item, title: item }))),
  ];
  const topicItems = () => [
    { value: "__all", title: "Wszystkie tematy" },
    ...((boot()?.topics || []).map((item: string) => ({ value: item, title: item }))),
  ];
  return (
    <Page
      title="Pytania"
      subtitle={`${questions().length} ${plural(questions().length, "pytanie", "pytania", "pytań")}`}
      actions={
        <View style={{ flexDirection: "row", gap: 8 }}>
          <AppButton label="Import CSV" onPress={() => importQuestions()} />
          <AppButton label="Eksport CSV" onPress={() => run(() => api("/api/native/questions/open-export", { method: "POST" }))} />
          <AppButton label="Nowe pytanie" primary onPress={() => { editingQuestion.set(null); navigate("question-form"); }} />
        </View>
      }
    >
      <Notice />
      <View style={{ padding: 24, paddingBottom: 8, gap: 8 }}>
        <TextInput value={search()} onChange={search.set} placeholder="Szukaj pytania" />
        <View style={{ flexDirection: "row", gap: 8 }}>
          <View style={{ flex: 1 }}><SelectInput value={category() || "__all"} onChange={(value) => category.set(value === "__all" ? "" : value)} items={categoryItems()} /></View>
          <View style={{ flex: 1 }}><SelectInput value={topic() || "__all"} onChange={(value) => topic.set(value === "__all" ? "" : value)} items={topicItems()} /></View>
        </View>
      </View>
      <Scroll style={{ flex: 1 }}>
        <View style={{ paddingHorizontal: 24, paddingBottom: 24, gap: 8 }}>
          {filtered().length === 0 ? (
            <Text style={{ color: colors().muted }}>Brak pytań dla filtra.</Text>
          ) : (
            <Each of={filtered()} key={(q) => q.id}>
              {(item) => (
                <Card>
                  <View style={{ flexDirection: "row", gap: 10 }}>
                    <View style={{ flex: 1 }}>
                      <Text style={{ ...text(), fontSize: 14 }}>{item().text}</Text>
                      <Text style={{ color: colors().muted, fontSize: 12, marginTop: 4 }}>
                        {item().category || "—"} · {(item().tags || []).join(", ")} · {item().points} pkt
                      </Text>
                    </View>
                    <AppButton label="Edytuj" onPress={() => { editingQuestion.set(item()); navigate("question-form"); }} />
                    <AppButton label="Usuń" onPress={() => remove("/api/native/questions/" + item().id, reloadQuestions)} />
                  </View>
                </Card>
              )}
            </Each>
          )}
        </View>
      </Scroll>
    </Page>
  );
}

function QuestionForm() {
  const source = editingQuestion();
  const question = signal(source?.text || "");
  const category = signal(source?.category || "");
  const tags = signal((source?.tags || []).join(", "));
  const points = signal(String(source?.points ?? 1));
  const difficulty = signal(String(source?.difficulty ?? 1));
  const externalId = signal(source?.external_id || "");
  const explanation = signal(source?.explanation || "");
  const answers = signal<any[]>(
    source?.answers?.length
      ? source.answers.map((a: any) => ({ text: a.text, correct: a.is_correct }))
      : [
          { text: "", correct: false },
          { text: "", correct: false },
          { text: "", correct: false },
          { text: "", correct: false },
        ]
  );
  const save = async () => {
    const payload = {
      text: question(),
      category: category(),
      tags: tags().split(",").map((v) => v.trim()).filter(Boolean),
      points: Number(points()) || 1,
      difficulty: Number(difficulty()) || 1,
      external_id: externalId(),
      explanation: explanation(),
      answers: answers().map((a) => ({ text: a.text, is_correct: a.correct })),
    };
    try {
      if (source) await api(`/api/native/questions/${source.id}`, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
      else await api("/api/native/questions", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
      await reloadQuestions();
      flash("Pytanie zapisane.");
      navigate("questions");
    } catch (reason: any) {
      error.set(reason?.message || String(reason));
    }
  };
  return (
    <Page title={source ? "Edytuj pytanie" : "Nowe pytanie"} actions={<AppButton label="Wróć" onPress={() => navigate("questions")} />}>
      <Notice />
      <Scroll style={{ flex: 1 }}>
        <View style={{ padding: 24, gap: 8 }}>
          <Field label="Treść"><TextInput value={question()} onChange={question.set} multiline /></Field>
          <View style={{ flexDirection: "row", gap: 10 }}>
            <View style={{ flex: 1 }}><Field label="Dział"><TextInput value={category()} onChange={category.set} /></Field></View>
            <View style={{ flex: 1 }}><Field label="Tematy (po przecinku)"><TextInput value={tags()} onChange={tags.set} /></Field></View>
          </View>
          <View style={{ flexDirection: "row", gap: 10 }}>
            <View style={{ flex: 1 }}><Field label="Punkty"><TextInput value={points()} onChange={points.set} /></Field></View>
            <View style={{ flex: 1 }}><Field label="Trudność 1–5"><TextInput value={difficulty()} onChange={difficulty.set} /></Field></View>
            <View style={{ flex: 1 }}><Field label="Kod pytania"><TextInput value={externalId()} onChange={externalId.set} /></Field></View>
          </View>
          <Field label="Odpowiedzi — zaznacz poprawne">
            <View style={{ gap: 6 }}>
              <Each of={answers()} key={(_, index) => index()}>
                {(answer, index) => (
                  <View style={{ flexDirection: "row", gap: 8, alignItems: "center" }}>
                    <Choice
                      label=""
                      checked={answer().correct}
                      onChange={(value) => answers.update((rows) => rows.map((row, i) => i === index() ? { ...row, correct: value } : row))}
                    />
                    <View style={{ flex: 1 }}>
                      <Input
                        value={answer().text}
                        onChange={({ value }) => answers.update((rows) => rows.map((row, i) => i === index() ? { ...row, text: value } : row))}
                        placeholder={`Odpowiedź ${String.fromCharCode(65 + index())}`}
                        style={inputStyle()}
                      />
                    </View>
                    <AppButton label="×" onPress={() => answers.update((rows) => rows.filter((_, i) => i !== index()))} />
                  </View>
                )}
              </Each>
              <View style={{ flexDirection: "row", gap: 8 }}>
                <AppButton label="Dodaj odpowiedź" onPress={() => answers.update((rows) => [...rows, { text: "", correct: false }])} />
              </View>
            </View>
          </Field>
          <Field label="Wyjaśnienie"><TextInput value={explanation()} onChange={explanation.set} multiline /></Field>
          <View style={{ flexDirection: "row", gap: 8 }}>
            <AppButton label="Zapisz pytanie" primary onPress={save} />
            <AppButton label="Anuluj" onPress={() => navigate("questions")} />
          </View>
        </View>
      </Scroll>
    </Page>
  );
}

function Students() {
  const search = signal("");
  const group = signal("");
  const filtered = computed(() => students().filter((s) => {
    const needle = search().toLowerCase();
    if (needle && !`${s.first_name} ${s.last_name} ${s.external_id || ""}`.toLowerCase().includes(needle)) return false;
    if (group() && s.group !== group()) return false;
    return true;
  }));
  const groupItems = () => [
    { value: "__all", title: "Wszystkie grupy" },
    ...((boot()?.groups || []).map((item: string) => ({ value: item, title: item }))),
  ];
  return (
    <Page
      title="Uczniowie"
      subtitle={`${students().length} ${plural(students().length, "uczeń", "uczniów", "uczniów")}`}
      actions={
        <View style={{ flexDirection: "row", gap: 8 }}>
          <AppButton label="Import CSV" onPress={() => importStudents()} />
          <AppButton label="Eksport CSV" onPress={() => run(() => api("/api/native/students/open-export", { method: "POST" }))} />
          <AppButton label="Nowy uczeń" primary onPress={() => { editingStudent.set(null); navigate("student-form"); }} />
        </View>
      }
    >
      <Notice />
      <View style={{ padding: 24, paddingBottom: 8, gap: 8 }}>
        <TextInput value={search()} onChange={search.set} placeholder="Szukaj imienia, nazwiska lub indeksu" />
        <SelectInput value={group() || "__all"} onChange={(value) => group.set(value === "__all" ? "" : value)} items={groupItems()} />
      </View>
      <Scroll style={{ flex: 1 }}>
        <View style={{ paddingHorizontal: 24, paddingBottom: 24, gap: 8 }}>
          <Each of={filtered()} key={(s) => s.id}>
            {(item) => (
              <Card>
                <View style={{ flexDirection: "row", alignItems: "center", gap: 10 }}>
                  <View style={{ flex: 1 }}>
                    <Text style={{ ...text(), fontSize: 14 }}>{item().full_name}</Text>
                    <Text style={{ color: colors().muted, fontSize: 12 }}>
                      {item().external_id || "brak indeksu"} · {item().group || "brak grupy"}{item().active ? "" : " · nieaktywny"}
                    </Text>
                  </View>
                  <AppButton label="Edytuj" onPress={() => { editingStudent.set(item()); navigate("student-form"); }} />
                  <AppButton label="Usuń" onPress={() => remove("/api/native/students/" + item().id, reloadStudents)} />
                </View>
              </Card>
            )}
          </Each>
        </View>
      </Scroll>
    </Page>
  );
}

function StudentForm() {
  const source = editingStudent();
  const levels = (source?.group || "").split(" / ");
  const first = signal(source?.first_name || "");
  const last = signal(source?.last_name || "");
  const external = signal(source?.external_id || "");
  const email = signal(source?.email || "");
  const g1 = signal(levels[0] || "");
  const g2 = signal(levels[1] || "");
  const g3 = signal(levels[2] || "");
  const g4 = signal(levels.slice(3).join(" / ") || "");
  const active = signal(source?.active ?? true);
  const save = async () => {
    const group = [g1(), g2(), g3(), g4()].map((v) => v.trim()).filter(Boolean).join(" / ");
    const payload = {
      first_name: first(), last_name: last(), external_id: external(),
      email: email(), group, active: active(),
    };
    try {
      if (source) await api(`/api/native/students/${source.id}`, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
      else await api("/api/native/students", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
      await reloadStudents();
      flash("Uczeń zapisany.");
      navigate("students");
    } catch (reason: any) { error.set(reason?.message || String(reason)); }
  };
  return (
    <Page title={source ? "Edytuj ucznia" : "Nowy uczeń"} actions={<AppButton label="Wróć" onPress={() => navigate("students")} />}>
      <Notice />
      <Scroll style={{ flex: 1 }}>
        <View style={{ padding: 24, gap: 8 }}>
          <View style={{ flexDirection: "row", gap: 10 }}>
            <View style={{ flex: 1 }}><Field label="Imię"><TextInput value={first()} onChange={first.set} /></Field></View>
            <View style={{ flex: 1 }}><Field label="Nazwisko"><TextInput value={last()} onChange={last.set} /></Field></View>
          </View>
          <View style={{ flexDirection: "row", gap: 10 }}>
            <View style={{ flex: 1 }}><Field label="Numer indeksu"><TextInput value={external()} onChange={external.set} /></Field></View>
            <View style={{ flex: 1 }}><Field label="E-mail"><TextInput value={email()} onChange={email.set} /></Field></View>
          </View>
          <Text style={{ ...text(), fontSize: 14, fontWeight: "600", marginTop: 4 }}>Grupy hierarchiczne</Text>
          <View style={{ flexDirection: "row", gap: 10 }}>
            <View style={{ flex: 1 }}><Field label="Zakres lat"><TextInput value={g1()} onChange={g1.set} /></Field></View>
            <View style={{ flex: 1 }}><Field label="Wykład"><TextInput value={g2()} onChange={g2.set} /></Field></View>
          </View>
          <View style={{ flexDirection: "row", gap: 10 }}>
            <View style={{ flex: 1 }}><Field label="Ćwiczenia"><TextInput value={g3()} onChange={g3.set} /></Field></View>
            <View style={{ flex: 1 }}><Field label="Klinika"><TextInput value={g4()} onChange={g4.set} /></Field></View>
          </View>
          <Choice label="Aktywny" checked={active()} onChange={active.set} />
          <View style={{ flexDirection: "row", gap: 8 }}>
            <AppButton label="Zapisz ucznia" primary onPress={save} />
            <AppButton label="Anuluj" onPress={() => navigate("students")} />
          </View>
        </View>
      </Scroll>
    </Page>
  );
}

function Exams() {
  return (
    <Page title="Testy" subtitle={`${exams().length} ${plural(exams().length, "test", "testy", "testów")}`}
      actions={<AppButton label="Nowy test" primary onPress={() => { editingExam.set(null); navigate("exam-form"); }} />}>
      <Notice />
      <Scroll style={{ flex: 1 }}>
        <View style={{ padding: 24, gap: 8 }}>
          <Each of={exams()} key={(e) => e.id}>
            {(item) => (
              <Card>
                <View style={{ flexDirection: "row", gap: 10, alignItems: "center" }}>
                  <View style={{ flex: 1 }}>
                    <Text style={{ ...text(), fontSize: 15, fontWeight: "600" }}>{item().title}</Text>
                    <Text style={{ color: colors().muted, fontSize: 12 }}>
                      {item().questions} pytań · {item().variants} wersji · max {item().max_score} pkt
                      {item().force_unit_points ? " · 1 pkt/pytanie" : ""}
                      {item().separate_answer_sheet ? " · osobne karty" : ""}
                    </Text>
                  </View>
                  <AppButton label="Edytuj" onPress={() => { editingExam.set(item()); navigate("exam-form"); }} />
                  <AppButton label="Usuń" onPress={() => remove("/api/native/exams/" + item().id, reloadExams)} />
                </View>
              </Card>
            )}
          </Each>
        </View>
      </Scroll>
    </Page>
  );
}

function ExamForm() {
  const source = editingExam();
  const title = signal(source?.title || "");
  const description = signal(source?.description || "");
  const templateId = signal(source?.template_id ? String(source.template_id) : "");
  const variants = signal(String(source?.variants ?? 1));
  const negative = signal(String(source?.negative_points ?? 0));
  const shuffleQuestions = signal(source?.shuffle_questions ?? true);
  const shuffleAnswers = signal(source?.shuffle_answers ?? true);
  const byGroup = signal(source?.variant_mode === "group");
  const separate = signal(source?.separate_answer_sheet ?? false);
  const unit = signal(source?.force_unit_points ?? false);
  const selected = signal<number[]>(source?.question_ids || []);
  const search = signal("");
  const category = signal("");
  const topic = signal("");
  const randomCount = signal("5");
  const filtered = computed(() => questions().filter((q) => {
    const needle = search().toLowerCase();
    if (needle && !q.text.toLowerCase().includes(needle)) return false;
    if (category() && q.category !== category()) return false;
    if (topic() && !(q.tags || []).includes(topic())) return false;
    return true;
  }));
  const templateItems = () => [
    { value: "", title: "Domyślny wygląd" },
    ...((boot()?.templates || []).map((t: any) => ({ value: String(t.id), title: t.name }))),
  ];
  const categoryItems = () => [{ value: "__all", title: "Wszystkie działy" }, ...((boot()?.categories || []).map((v: string) => ({ value: v, title: v })))];
  const topicItems = () => [{ value: "__all", title: "Wszystkie tematy" }, ...((boot()?.topics || []).map((v: string) => ({ value: v, title: v })))];
  const toggle = (id: number, value: boolean) => selected.update((ids) => value ? [...new Set([...ids, id])] : ids.filter((v) => v !== id));
  const randomize = () => {
    const pool = filtered().slice();
    for (let i = pool.length - 1; i > 0; i--) {
      const j = Math.floor(Math.random() * (i + 1));
      [pool[i], pool[j]] = [pool[j], pool[i]];
    }
    selected.set(pool.slice(0, Math.max(1, Number(randomCount()) || 5)).map((q) => q.id));
  };
  const save = async () => {
    const payload = {
      title: title(), description: description(),
      template_id: templateId() ? Number(templateId()) : null,
      variants: Number(variants()) || 1, negative_points: Number(negative()) || 0,
      shuffle_questions: shuffleQuestions(), shuffle_answers: shuffleAnswers(),
      variant_mode: byGroup() ? "group" : "student",
      separate_answer_sheet: separate(), force_unit_points: unit(),
      question_ids: selected(),
    };
    try {
      if (source) await api(`/api/native/exams/${source.id}`, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
      else await api("/api/native/exams", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
      await reloadExams();
      flash("Test zapisany.");
      navigate("exams");
    } catch (reason: any) { error.set(reason?.message || String(reason)); }
  };
  return (
    <Page title={source ? "Edytuj test" : "Nowy test"} actions={<AppButton label="Wróć" onPress={() => navigate("exams")} />}>
      <Notice />
      <Scroll style={{ flex: 1 }}>
        <View style={{ padding: 24, gap: 8 }}>
          <Field label="Nazwa testu"><TextInput value={title()} onChange={title.set} /></Field>
          <Field label="Opis"><TextInput value={description()} onChange={description.set} multiline /></Field>
          <View style={{ flexDirection: "row", gap: 10 }}>
            <View style={{ flex: 1 }}><Field label="Szablon"><SelectInput value={templateId()} onChange={templateId.set} items={templateItems()} /></Field></View>
            <View style={{ flex: 1 }}><Field label="Liczba wersji"><TextInput value={variants()} onChange={variants.set} /></Field></View>
            <View style={{ flex: 1 }}><Field label="Minus za błąd"><TextInput value={negative()} onChange={negative.set} /></Field></View>
          </View>
          <View style={{ flexDirection: "row", gap: 16, flexWrap: "wrap" }}>
            <Choice label="Pomieszaj pytania" checked={shuffleQuestions()} onChange={shuffleQuestions.set} />
            <Choice label="Pomieszaj odpowiedzi" checked={shuffleAnswers()} onChange={shuffleAnswers.set} />
            <Choice label="Wersje według grup" checked={byGroup()} onChange={byGroup.set} />
            <Choice label="Osobne karty pytań" checked={separate()} onChange={separate.set} />
            <Choice label="1 pytanie = 1 punkt" checked={unit()} onChange={unit.set} />
          </View>
          <Text style={{ ...text(), fontSize: 14, fontWeight: "600", marginTop: 6 }}>
            Pytania — wybrano {selected().length}
          </Text>
          <View style={{ flexDirection: "row", gap: 8 }}>
            <View style={{ flex: 2 }}><TextInput value={search()} onChange={search.set} placeholder="Szukaj" /></View>
            <View style={{ flex: 1 }}><SelectInput value={category() || "__all"} onChange={(value) => category.set(value === "__all" ? "" : value)} items={categoryItems()} /></View>
            <View style={{ flex: 1 }}><SelectInput value={topic() || "__all"} onChange={(value) => topic.set(value === "__all" ? "" : value)} items={topicItems()} /></View>
          </View>
          <View style={{ flexDirection: "row", gap: 8, alignItems: "center" }}>
            <View style={{ width: 70 }}><TextInput value={randomCount()} onChange={randomCount.set} /></View>
            <AppButton label="Wybierz losowe" onPress={randomize} />
            <Text style={{ color: colors().muted, fontSize: 12 }}>zastępuje wybór</Text>
          </View>
          <View style={{ gap: 4 }}>
            <Each of={filtered()} key={(q) => q.id}>
              {(item) => (
                <View style={{ flexDirection: "row", gap: 8, alignItems: "center", paddingVertical: 3 }}>
                  <Choice label="" checked={selected().includes(item().id)} onChange={(value) => toggle(item().id, value)} />
                  <Text style={{ ...text(), flex: 1, fontSize: 13 }}>{item().text}</Text>
                  <Text style={{ color: colors().muted, fontSize: 11 }}>{item().category || "—"} · {item().points} pkt</Text>
                </View>
              )}
            </Each>
          </View>
          <View style={{ flexDirection: "row", gap: 8, marginTop: 8 }}>
            <AppButton label="Zapisz test" primary onPress={save} />
            <AppButton label="Anuluj" onPress={() => navigate("exams")} />
          </View>
        </View>
      </Scroll>
    </Page>
  );
}

function Sessions() {
  return (
    <Page title="Sprawdziany" subtitle={`${sessions().length} ${plural(sessions().length, "sprawdzian", "sprawdziany", "sprawdzianów")}`}
      actions={<AppButton label="Nowy sprawdzian" primary onPress={() => navigate("session-form")} />}>
      <Notice />
      <Scroll style={{ flex: 1 }}>
        <View style={{ padding: 24, gap: 8 }}>
          <Each of={sessions()} key={(s) => s.id}>
            {(item) => (
              <Card>
                <View style={{ flexDirection: "row", gap: 10, alignItems: "center" }}>
                  <View style={{ flex: 1 }}>
                    <Text style={{ ...text(), fontSize: 15, fontWeight: "600" }}>{item().name}</Text>
                    <Text style={{ color: colors().muted, fontSize: 12 }}>
                      {item().exam || "—"} · {item().date} · {item().group || "wszyscy"} · {sessionStatus(item().status)} · {item().scanned}/{item().copies}
                    </Text>
                  </View>
                  <AppButton label="Otwórz" primary onPress={() => openSession(item().id)} />
                  <AppButton label="Usuń" onPress={() => remove("/api/native/sessions/" + item().id, reloadSessions)} />
                </View>
              </Card>
            )}
          </Each>
        </View>
      </Scroll>
    </Page>
  );
}

function SessionForm() {
  const examId = signal("");
  const name = signal("");
  const group = signal("");
  const date = signal(new Date().toISOString().slice(0, 10));
  const anonymous = signal("0");
  const examItems = () => (boot()?.exams || []).map((e: any) => ({ value: String(e.id), title: e.title }));
  const groupItems = () => [{ value: "__all", title: "Wszyscy aktywni" }, ...((boot()?.groups || []).map((g: string) => ({ value: g, title: g })))];
  const save = async () => {
    try {
      const created = await api("/api/native/sessions", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ exam_id: Number(examId()), name: name(), group_name: group(), date: date(), anonymous_count: Number(anonymous()) || 0 }),
      });
      await reloadSessions();
      flash("Sprawdzian zrobiony.");
      await openSession(created.id);
    } catch (reason: any) { error.set(reason?.message || String(reason)); }
  };
  return (
    <Page title="Nowy sprawdzian" actions={<AppButton label="Wróć" onPress={() => navigate("sessions")} />}>
      <Notice />
      <Scroll style={{ flex: 1 }}>
        <View style={{ padding: 24, gap: 8 }}>
          <Field label="Test"><SelectInput value={examId()} onChange={examId.set} items={examItems()} placeholder="Wybierz test" /></Field>
          <Field label="Nazwa sprawdzianu"><TextInput value={name()} onChange={name.set} placeholder="np. Sprawdzian · 1A" /></Field>
          <Field label="Grupa"><SelectInput value={group() || "__all"} onChange={(value) => group.set(value === "__all" ? "" : value)} items={groupItems()} /></Field>
          <View style={{ flexDirection: "row", gap: 10 }}>
            <View style={{ flex: 1 }}><Field label="Data"><TextInput value={date()} onChange={date.set} /></Field></View>
            <View style={{ flex: 1 }}><Field label="Liczba anonimowych arkuszy"><TextInput value={anonymous()} onChange={anonymous.set} /></Field></View>
          </View>
          <Text style={{ color: colors().muted, fontSize: 12 }}>
            0 = arkusze dla uczniów z grupy. Większa liczba = anonimowe arkusze; wybierz szablon „Anonimowy”, aby odczytać indeks i grupę.
          </Text>
          <View style={{ flexDirection: "row", gap: 8, marginTop: 8 }}>
            <AppButton label="Zrób sprawdzian" primary onPress={save} />
            <AppButton label="Anuluj" onPress={() => navigate("sessions")} />
          </View>
        </View>
      </Scroll>
    </Page>
  );
}

function SessionScreen() {
  const detail = () => sessionDetail();
  const action = async (path: string, method = "POST") => {
    try {
      await api(path, { method });
      if (detail()?.id) sessionDetail.set(await api(`/api/native/sessions/${detail().id}`));
      await reloadSessions();
      flash("Gotowe.");
    } catch (reason: any) { error.set(reason?.message || String(reason)); }
  };
  const scan = async () => {
    try {
      const picked = await Picker.pickFiles({ filters: [{ name: "Obraz", extensions: ["png", "jpg", "jpeg", "tif", "tiff", "pdf"] }] });
      const file = picked[0]?.file;
      if (!file) return;
      const form = new FormData();
      form.append("file", file);
      await api(`/api/native/sessions/${detail().id}/scan`, { method: "POST", body: form });
      sessionDetail.set(await api(`/api/native/sessions/${detail().id}`));
      await reloadSessions();
      flash("Skan wczytany.");
    } catch (reason: any) { error.set(reason?.message || String(reason)); }
  };
  if (!detail()) {
    return <Page title="Sprawdzian" actions={<AppButton label="Wróć" onPress={() => navigate("sessions")} />}><Text style={{ padding: 24, color: colors().muted }}>Ładowanie…</Text></Page>;
  }
  return (
    <Page
      title={detail().name}
      subtitle={`${detail().exam || ""} · ${detail().date} · ${detail().group || "wszyscy"}`}
      actions={
        <View style={{ flexDirection: "row", gap: 8 }}>
          <AppButton label="Zbuduj PDF" primary onPress={() => action(`/api/native/sessions/${detail().id}/build`)} />
          <AppButton label="Otwórz PDF" onPress={() => action(`/api/native/sessions/${detail().id}/open-pdf`)} />
          <AppButton label="Wyniki CSV" onPress={() => action(`/api/native/sessions/${detail().id}/open-results`)} />
          <AppButton label="Skanuj" onPress={scan} />
          <AppButton label="Sprawdź" onPress={() => action(`/api/native/sessions/${detail().id}/grade`)} />
          <AppButton label="Wróć" onPress={() => navigate("sessions")} />
        </View>
      }
    >
      <Notice />
      <Scroll style={{ flex: 1 }}>
        <View style={{ padding: 24, gap: 10 }}>
          <View style={{ flexDirection: "row", gap: 12 }}>
            <Card style={{ flex: 1 }}><Text style={{ color: colors().muted, fontSize: 12 }}>Arkusze</Text><Text style={{ ...text(), fontSize: 24 }}>{detail().copies?.length || 0}</Text></Card>
            <Card style={{ flex: 1 }}><Text style={{ color: colors().muted, fontSize: 12 }}>Zeskanowane</Text><Text style={{ ...text(), fontSize: 24 }}>{detail().scanned}</Text></Card>
            <Card style={{ flex: 1 }}><Text style={{ color: colors().muted, fontSize: 12 }}>Ocenione</Text><Text style={{ ...text(), fontSize: 24 }}>{detail().graded}</Text></Card>
          </View>
          <Card>
            <Text style={{ ...text(), fontSize: 16, fontWeight: "600", marginBottom: 8 }}>Arkusze</Text>
            <Each of={detail().copies || []} key={(copy) => copy.id}>
              {(item) => (
                <View style={{ flexDirection: "row", gap: 10, paddingVertical: 6, borderBottomWidth: 1, borderColor: colors().line }}>
                  <Text style={{ ...text(), flex: 1 }}>{item().student || "Anonim"}</Text>
                  <Text style={{ color: colors().muted, fontSize: 12 }}>{item().code} · {copyStatus(item().status)}</Text>
                  <Text style={{ ...text(), width: 100 }}>
                    {item().score == null ? "—" : `${item().score} / ${item().max_score ?? "?"}`}
                  </Text>
                </View>
              )}
            </Each>
          </Card>
        </View>
      </Scroll>
    </Page>
  );
}

function Templates() {
  return (
    <Page title="Szablony" subtitle={`${templates().length} ${plural(templates().length, "szablon", "szablony", "szablonów")}`}>
      <Notice />
      <Scroll style={{ flex: 1 }}>
        <View style={{ padding: 24, gap: 12 }}>
          <Each of={templates()} key={(t) => t.id}>
            {(item) => (
              <Card>
                <View style={{ flexDirection: "row", gap: 14 }}>
                  <Image
                    src={`${BASE}/templates/${item().id}/preview.png?target=answer&v=${previewNonce()}`}
                    style={{ width: 150, height: 190, borderWidth: 1, borderColor: colors().line, borderRadius: 6 }}
                  />
                  <View style={{ flex: 1 }}>
                    <Text style={{ ...text(), fontSize: 15, fontWeight: "600" }}>{item().name}</Text>
                    <Text style={{ color: colors().muted, fontSize: 12 }}>{item().description || "Brak opisu."}</Text>
                    <Text style={{ color: colors().muted, fontSize: 12, marginTop: 4 }}>
                      {item().builtin ? "wbudowany" : "własny"} · {item().layout?.page?.size || "a4"}
                    </Text>
                    <View style={{ flexDirection: "row", gap: 8, marginTop: 8 }}>
                      <AppButton label="Edytuj" primary onPress={() => { editingTemplate.set(item()); navigate("template-editor"); }} />
                      <AppButton label="Duplikuj" onPress={() => run(async () => { await api(`/api/native/templates/${item().id}/duplicate`, { method: "POST" }); await refreshAll(); })} />
                      {!item().builtin ? <AppButton label="Usuń" onPress={() => remove("/api/native/templates/" + item().id, refreshAll)} /> : null}
                    </View>
                  </View>
                </View>
              </Card>
            )}
          </Each>
        </View>
      </Scroll>
    </Page>
  );
}

function TemplateEditor() {
  const source = editingTemplate();
  const name = signal(source?.name || "");
  const description = signal(source?.description || "");
  const layout = signal(JSON.stringify(source?.layout || {}, null, 2));
  const override = signal(source?.typst_override || "");
  const save = async () => {
    try {
      await api(`/api/native/templates/${source.id}`, {
        method: "PUT", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name: name(),
          description: description(),
          layout: JSON.parse(layout()),
          typst_override: override(),
        }),
      });
      previewNonce.update((n) => n + 1);
      await refreshAll();
      flash("Szablon zapisany.");
    } catch (reason: any) { error.set(reason?.message || String(reason)); }
  };
  if (!source) return null;
  return (
    <Page title={`Edytor: ${source.name}`} actions={<AppButton label="Wróć" onPress={() => navigate("templates")} />}>
      <Notice />
      <Scroll style={{ flex: 1 }}>
        <View style={{ padding: 24, flexDirection: "row", gap: 18 }}>
          <View style={{ flex: 1, gap: 8 }}>
            <Field label="Nazwa"><TextInput value={name()} onChange={name.set} /></Field>
            <Field label="Opis"><TextInput value={description()} onChange={description.set} /></Field>
            <Field label="Layout JSON"><TextInput value={layout()} onChange={layout.set} multiline /></Field>
            <Field label="Własny Typst (opcjonalnie)"><TextInput value={override()} onChange={override.set} multiline /></Field>
            <View style={{ flexDirection: "row", gap: 8 }}>
              <AppButton label="Zapisz szablon" primary onPress={save} />
              <AppButton label="Odśwież podgląd" onPress={() => previewNonce.update((n) => n + 1)} />
            </View>
          </View>
          <View style={{ width: 380, gap: 10 }}>
            <Text style={{ ...text(), fontWeight: "600" }}>Strona testu</Text>
            <Image src={`${BASE}/templates/${source.id}/preview.png?target=test&v=${previewNonce()}`} style={{ width: 360, height: 500, borderWidth: 1, borderColor: colors().line }} />
            <Text style={{ ...text(), fontWeight: "600" }}>Arkusz odpowiedzi</Text>
            <Image src={`${BASE}/templates/${source.id}/preview.png?target=answer&v=${previewNonce()}`} style={{ width: 360, height: 500, borderWidth: 1, borderColor: colors().line }} />
          </View>
        </View>
      </Scroll>
    </Page>
  );
}

function SyncScreen() {
  const status = () => syncStatus();
  const pending = () => status()?.pending;
  const connected = () => Boolean(status()?.connected);

  const load = async () => {
    try {
      const next = await api("/api/native/sync/status");
      syncStatus.set(next);
      syncClientId.set(next?.client_id || syncClientId());
    } catch (reason: any) {
      syncMessage.set(reason?.message || String(reason));
    }
  };

  const waitForGoogle = async (attempt: number): Promise<void> => {
    try {
      const next = await api("/api/native/sync/status");
      syncStatus.set(next);
      if (next.connected) {
        syncBusy.set(false);
        syncMessage.set(`Połączono z Google${next.email ? ` jako ${next.email}` : ""}.`);
        return;
      }
      if (next.pending?.error) {
        syncBusy.set(false);
        syncMessage.set(next.pending.error);
        return;
      }
      if (attempt < 150) {
        setTimeout(() => void waitForGoogle(attempt + 1), 1500);
        return;
      }
      syncBusy.set(false);
      syncMessage.set("Nie doczekano się autoryzacji Google.");
    } catch (reason: any) {
      syncBusy.set(false);
      syncMessage.set(reason?.message || String(reason));
    }
  };

  const connect = async () => {
    syncBusy.set(true);
    syncMessage.set("Autoryzacja w przeglądarce…");
    try {
      const next = await api("/api/native/sync/google/connect", { method: "POST" });
      syncMessage.set(next?.url ? "Potwierdź dostęp w przeglądarce." : "Czekam na Google…");
      void waitForGoogle(0);
    } catch (reason: any) {
      syncBusy.set(false);
      syncMessage.set(reason?.message || String(reason));
    }
  };

  const saveCredentials = async () => {
    syncBusy.set(true);
    try {
      const next = await api("/api/native/sync/google", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          client_id: syncClientId(),
          client_secret: syncClientSecret(),
        }),
      });
      syncStatus.set(next);
      syncShowConfig.set(false);
      syncMessage.set("Dane OAuth zapisane.");
    } catch (reason: any) {
      syncMessage.set(reason?.message || String(reason));
    } finally {
      syncBusy.set(false);
    }
  };

  const disconnect = async () => {
    syncBusy.set(true);
    try {
      syncStatus.set(await api("/api/native/sync/google", { method: "DELETE" }));
      syncMessage.set("Rozłączono z Google.");
    } catch (reason: any) {
      syncMessage.set(reason?.message || String(reason));
    } finally {
      syncBusy.set(false);
    }
  };

  const synchronize = async () => {
    if (!syncPassphrase()) {
      syncMessage.set("Podaj hasło synchronizacji.");
      return;
    }
    syncBusy.set(true);
    syncMessage.set("Synchronizacja…");
    try {
      const report = await api("/api/native/sync/run", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ passphrase: syncPassphrase() }),
      });
      const parts = [
        `wysłane klucze: ${report.keys_uploaded}`,
        `pliki wyników: ${report.results_files}`,
        `zaimportowane wyniki: ${report.results_imported}`,
        `pominięte: ${report.results_skipped}`,
      ];
      if (report.vault_created) parts.push("utworzono sejf");
      if ((report.errors || []).length) parts.push(report.errors.join("; "));
      syncMessage.set(parts.join(" · "));
      await refreshAll();
    } catch (reason: any) {
      syncMessage.set(reason?.message || String(reason));
    } finally {
      syncBusy.set(false);
    }
  };

  effect(() => {
    void load();
  });

  return (
    <Page title="Synchronizacja" subtitle="Zaszyfrowane klucze i wyniki przez Google Drive">
      <Notice />
      <Scroll style={{ flex: 1 }}>
        <View style={{ padding: 24, gap: 12 }}>
          <Card>
            <Text style={{ ...text(), fontWeight: "600", marginBottom: 6 }}>Konto Google</Text>
            <Text style={{ color: colors().muted, fontSize: 12 }}>
              {connected()
                ? `Połączono${status()?.email ? ` jako ${status().email}` : ""}.`
                : status()?.configured
                  ? "Aplikacja nie jest jeszcze połączona z Google."
                  : "Brak Client ID i Client secret aplikacji OAuth typu Desktop."}
            </Text>
            <View style={{ flexDirection: "row", gap: 8, marginTop: 10, flexWrap: "wrap" }}>
              {connected() ? (
                <AppButton label="Rozłącz" onPress={disconnect} disabled={syncBusy()} />
              ) : (
                <AppButton
                  label="Połącz z Google"
                  primary
                  onPress={connect}
                  disabled={syncBusy() || !status()?.configured}
                />
              )}
              <AppButton
                label={syncShowConfig() ? "Ukryj dane OAuth" : "Dane OAuth"}
                onPress={() => syncShowConfig.update((value) => !value)}
              />
            </View>
            {!status()?.configured || syncShowConfig() ? (
              <View style={{ gap: 8, marginTop: 12 }}>
                <Text style={{ color: colors().muted, fontSize: 12 }}>
                  Google Cloud → włącz Google Drive API → utwórz OAuth client typu
                  „Desktop app”. Android używa tego samego projektu (klient Android).
                </Text>
                <Field label="Client ID">
                  <TextInput value={syncClientId()} onChange={syncClientId.set} placeholder="…apps.googleusercontent.com" />
                </Field>
                <Field label="Client secret">
                  <Input
                    value={syncClientSecret()}
                    onChange={({ value }) => syncClientSecret.set(value)}
                    masked
                    placeholder="GOCSPX-…"
                    style={inputStyle()}
                  />
                </Field>
                <View style={{ flexDirection: "row", gap: 8 }}>
                  <AppButton label="Zapisz dane OAuth" primary onPress={saveCredentials} disabled={syncBusy()} />
                </View>
              </View>
            ) : null}
          </Card>

          <Card>
            <Text style={{ ...text(), fontWeight: "600", marginBottom: 6 }}>Sejf synchronizacji</Text>
            <Text style={{ color: colors().muted, fontSize: 12, marginBottom: 10 }}>
              Wpisz to samo hasło na komputerze i telefonie. Pliki na Dysku Google są
              szyfrowane AES-256-GCM; bez hasła nie da się ich odczytać.
            </Text>
            <Field label="Hasło synchronizacji">
              <Input
                value={syncPassphrase()}
                onChange={({ value }) => syncPassphrase.set(value)}
                masked
                placeholder="długie hasło znane obu urządzeniom"
                style={inputStyle()}
              />
            </Field>
            <View style={{ flexDirection: "row", gap: 8 }}>
              <AppButton
                label={syncBusy() ? "Pracuję…" : "Synchronizuj teraz"}
                primary
                onPress={synchronize}
                disabled={syncBusy() || !connected()}
              />
            </View>
            {pending()?.url && !pending()?.done ? (
              <Text style={{ color: colors().muted, fontSize: 12, marginTop: 8 }}>
                Czekam na potwierdzenie w przeglądarce.
              </Text>
            ) : null}
            {syncMessage() ? (
              <Text
                style={{
                  color: syncMessage().match(/błąd|nie |Brak|odrzucił|Nie /i)
                    ? colors().bad
                    : colors().ok,
                  fontSize: 13,
                  marginTop: 10,
                }}
              >
                {syncMessage()}
              </Text>
            ) : null}
          </Card>

          <Card>
            <Text style={{ ...text(), fontWeight: "600", marginBottom: 6 }}>Co jest synchronizowane</Text>
            <Text style={{ color: colors().muted, fontSize: 13 }}>
              Komputer wysyła klucze sprawdzianów (po zrobieniu PDF). Telefon pobiera
              klucze i wysyła wyniki skanów. Ręczne poprawki na komputerze nie są
              nadpisywane przez starsze skany z telefonu.
            </Text>
          </Card>
        </View>
      </Scroll>
    </Page>
  );
}

function Settings() {
  const info = () => boot()?.settings || {};
  return (
    <Page title="Ustawienia">
      <Notice />
      <Scroll style={{ flex: 1 }}>
        <View style={{ padding: 24, gap: 10 }}>
          <Card>
            <Text style={{ ...text(), fontWeight: "600", marginBottom: 6 }}>Dane lokalne</Text>
            <Text style={{ color: colors().muted, fontSize: 12 }}>Folder: {info().data_dir}</Text>
            <Text style={{ color: colors().muted, fontSize: 12 }}>Baza: {info().db_path}</Text>
            <View style={{ flexDirection: "row", gap: 8, marginTop: 10 }}>
              <AppButton label="Otwórz folder" onPress={() => run(() => api("/api/native/open-data", { method: "POST" }))} />
              <AppButton label="Kopia SQLite" onPress={() => run(() => api("/api/native/backup", { method: "POST" }))} />
              <AppButton label="Wczytaj przykład" onPress={loadDemo} />
            </View>
          </Card>
          <Card>
            <Text style={{ ...text(), fontWeight: "600", marginBottom: 6 }}>Wygląd</Text>
            <AppButton label={dark() ? "Tryb jasny" : "Tryb ciemny"} onPress={() => setColorScheme(dark() ? "light" : "dark")} />
          </Card>
        </View>
      </Scroll>
    </Page>
  );
}

async function loadDemo(): Promise<void> {
  try {
    await api("/api/native/demo", { method: "POST" });
    await refreshAll();
    flash("Przykład wczytany.");
  } catch (reason: any) { error.set(reason?.message || String(reason)); }
}

async function importQuestions(): Promise<void> {
  try {
    const picked = await Picker.pickFiles({ filters: [{ name: "CSV", extensions: ["csv"] }] });
    const file = picked[0]?.file;
    if (!file) return;
    const form = new FormData();
    form.append("file", file);
    await api("/api/native/questions/import", { method: "POST", body: form });
    await reloadQuestions();
    flash("CSV pytań wczytany.");
  } catch (reason: any) { error.set(reason?.message || String(reason)); }
}

async function importStudents(): Promise<void> {
  try {
    const picked = await Picker.pickFiles({ filters: [{ name: "CSV", extensions: ["csv"] }] });
    const file = picked[0]?.file;
    if (!file) return;
    const form = new FormData();
    form.append("file", file);
    await api("/api/native/students/import", { method: "POST", body: form });
    await reloadStudents();
    flash("CSV uczniów wczytany.");
  } catch (reason: any) { error.set(reason?.message || String(reason)); }
}

async function run(action: () => Promise<any>): Promise<void> {
  try {
    await action();
    flash("Gotowe.");
  } catch (reason: any) { error.set(reason?.message || String(reason)); }
}

async function remove(path: string, reload: () => Promise<void>): Promise<void> {
  try {
    await api(path, { method: "DELETE" });
    await reload();
    flash("Usunięte.");
  } catch (reason: any) { error.set(reason?.message || String(reason)); }
}

function App() {
  effect(() => {
    void refreshAll();
  });
  return (
    <View style={{ flex: 1, flexDirection: "row", backgroundColor: colors().bg }}>
      <Sidebar />
      <View style={{ flex: 1, minHeight: 0 }}>
        <If when={screen() === "dashboard"}><Dashboard /></If>
        <If when={screen() === "questions"}><Questions /></If>
        <If when={screen() === "question-form"}><QuestionForm /></If>
        <If when={screen() === "students"}><Students /></If>
        <If when={screen() === "student-form"}><StudentForm /></If>
        <If when={screen() === "exams"}><Exams /></If>
        <If when={screen() === "exam-form"}><ExamForm /></If>
        <If when={screen() === "sessions"}><Sessions /></If>
        <If when={screen() === "session-form"}><SessionForm /></If>
        <If when={screen() === "session"}><SessionScreen /></If>
        <If when={screen() === "templates"}><Templates /></If>
        <If when={screen() === "template-editor"}><TemplateEditor /></If>
        <If when={screen() === "sync"}><SyncScreen /></If>
        <If when={screen() === "settings"}><Settings /></If>
      </View>
    </View>
  );
}

mount(App);

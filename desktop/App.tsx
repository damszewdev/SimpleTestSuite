import { mount, signal, Text, View, WebView } from "nsh";
import { Application, Window } from "nsh/desktop";
import process from "process";
import type { ChildProcess } from "process";

type State = "starting" | "ready" | "error";

const port = Number(process.env.STS_PORT ?? "8766");
const baseUrl = `http://127.0.0.1:${port}`;
const state = signal<State>("starting");
const message = signal("Uruchamiam backend…");
let backend: ChildProcess | null = null;

async function waitForBackend(): Promise<boolean> {
  const deadline = Date.now() + 30_000;
  while (Date.now() < deadline) {
    try {
      const response = await fetch(`${baseUrl}/api/health`);
      if (response.ok) return true;
    } catch {
      // The backend is still starting.
    }
    await new Promise<void>((resolve) => setTimeout(resolve, 250));
  }
  return false;
}

async function startBackend(): Promise<void> {
  backend?.kill();
  backend = null;
  state.set("starting");
  message.set("Uruchamiam backend…");
  try {
    backend = process.spawn("sts", ["serve", "--port", String(port)], { lines: true });
    backend.on("stderr", (line) => console.error(line));
    backend.on("exit", ({ code, signal }) => {
      if (state() !== "ready" || code === 0) return;
      state.set("error");
      message.set(`Backend zakończył pracę (${code ?? signal ?? "nieznany błąd"}).`);
    });
    if (await waitForBackend()) {
      state.set("ready");
      message.set("");
    } else {
      state.set("error");
      message.set("Backend nie odpowiedział w ciągu 30 sekund.");
    }
  } catch (error) {
    state.set("error");
    message.set(error instanceof Error ? error.message : String(error));
  }
}

Application.on("quit", () => {
  backend?.kill();
  backend = null;
});

function App() {
  return (
    <Window id="main" title="SimpleTestSuite" defaultSize={{ width: 1280, height: 900 }}>
      {state() === "ready" ? (
        <WebView
          src={baseUrl}
          style={{ flex: 1 }}
          onError={(event) => {
            if (event.code === "ERR_FEATURE_UNAVAILABLE_ON_PLATFORM") {
              state.set("error");
              message.set("Brak WebView w systemie.");
            }
          }}
        />
      ) : (
        <View
          style={{
            flex: 1,
            alignItems: "center",
            justifyContent: "center",
            gap: 12,
            padding: 32,
          }}
        >
          <Text style={{ fontSize: 28, fontWeight: "600" }}>SimpleTestSuite</Text>
          <Text style={{ color: "#667085" }}>{message()}</Text>
          {state() === "error" ? (
            <Text
              onPress={() => startBackend()}
              style={{ color: "#1f4e79", fontSize: 16 }}
            >
              Spróbuj ponownie
            </Text>
          ) : null}
        </View>
      )}
    </Window>
  );
}

startBackend();
mount(App);

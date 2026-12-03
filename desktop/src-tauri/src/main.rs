//! Tauri shell for SimpleTestSuite.
//!
//! The desktop window is the existing local FastAPI UI.  This shell starts the
//! bundled `sts` backend on a free loopback port, waits for it, opens the
//! webview, and stops the child on exit.

use std::net::{TcpListener, TcpStream};
use std::process::{Child, Command, Stdio};
use std::sync::Mutex;
use std::time::{Duration, Instant};

use tauri::webview::WebviewWindowBuilder;
use tauri::{Manager, RunEvent, WebviewUrl};

struct Backend(Mutex<Option<Child>>);

fn free_port() -> u16 {
    TcpListener::bind("127.0.0.1:0")
        .expect("cannot bind a loopback port")
        .local_addr()
        .expect("cannot read loopback address")
        .port()
}

fn wait_for_backend(port: u16, timeout: Duration) -> bool {
    let deadline = Instant::now() + timeout;
    while Instant::now() < deadline {
        if TcpStream::connect(("127.0.0.1", port)).is_ok() {
            return true;
        }
        std::thread::sleep(Duration::from_millis(120));
    }
    false
}

fn spawn_backend(port: u16) -> std::io::Result<Child> {
    let binary = std::env::var("STS_BACKEND").unwrap_or_else(|_| "sts".to_string());
    let mut command = Command::new(binary);
    command.args(["serve", "--port", &port.to_string()]);
    // The phone scanner needs the backend on the LAN.  STS_LAN=0 keeps the
    // desktop app loopback-only.
    if std::env::var("STS_LAN").as_deref() != Ok("0") {
        command.arg("--lan");
    }
    command
        .env("STS_OPEN_PDF", "1")
        .stdin(Stdio::null())
        .stdout(Stdio::inherit())
        .stderr(Stdio::inherit())
        .spawn()
}

fn main() {
    let port = std::env::var("STS_PORT")
        .ok()
        .and_then(|value| value.parse::<u16>().ok())
        .unwrap_or_else(free_port);
    let child = spawn_backend(port);
    if child.is_err() {
        eprintln!("SimpleTestSuite backend could not start: {:?}", child.as_ref().err());
    }
    let ready = wait_for_backend(port, Duration::from_secs(25));
    if !ready {
        eprintln!("SimpleTestSuite backend did not answer on port {port}");
    }

    let app = tauri::Builder::default()
        .manage(Backend(Mutex::new(child.ok())))
        .setup(move |app| {
            let url = format!("http://127.0.0.1:{port}")
                .parse()
                .expect("invalid backend URL");
            WebviewWindowBuilder::new(app, "main", WebviewUrl::External(url))
                .title("SimpleTestSuite")
                .inner_size(1280.0, 900.0)
                .min_inner_size(900.0, 600.0)
                .build()?;
            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("error while building SimpleTestSuite");

    app.run(|app_handle, event| {
        if let RunEvent::Exit = event {
            if let Some(mut child) = app_handle.state::<Backend>().0.lock().unwrap().take() {
                let _ = child.kill();
                let _ = child.wait();
            }
        }
    });
}

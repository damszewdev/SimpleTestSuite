//! Minimal GPUI host for the native SimpleTestSuite NSH bundle.
//!
//! Built without the NSH `webview` and `video` features, so it links no
//! GTK, WebKitGTK or GStreamer. The UI is the TSX bundle's native elements.

use std::env;
use std::path::PathBuf;

use nsh_platform_gpui::{AppOptions, AppSource, AssetBase, Bundle, Limits, run_app};

fn main() -> std::process::ExitCode {
    nsh_platform_gpui::set_ui_sets(vec![nsh_base::registry()]);

    let mut source = None;
    let mut options = AppOptions {
        limits: Limits::standalone(),
        app_id: "dev.simpletestsuite.desktop".to_owned(),
        title: "SimpleTestSuite".to_owned(),
        size: (1280, 900),
        ..AppOptions::default()
    };

    let mut args = env::args().skip(1);
    while let Some(arg) = args.next() {
        match arg.as_str() {
            "--bundle" => {
                let path = PathBuf::from(args.next().unwrap_or_default());
                // SAFETY: this host is shipped with the bundle it names.
                let bundle = match unsafe { Bundle::read_trusted(&path) } {
                    Ok(bundle) => bundle,
                    Err(error) => {
                        eprintln!("cannot read bundle {}: {error}", path.display());
                        return std::process::ExitCode::FAILURE;
                    }
                };
                options.asset_base = path
                    .parent()
                    .map(|dir| AssetBase::Directory(dir.join("assets")));
                source = Some(AppSource::Bundle(bundle));
            }
            "--window-size" => {
                if let Some((width, height)) = args
                    .next()
                    .as_deref()
                    .and_then(|value| value.split_once('x'))
                {
                    options.size = (
                        width.parse().unwrap_or(1280),
                        height.parse().unwrap_or(900),
                    );
                }
            }
            "--app-id" => {
                if let Some(id) = args.next().filter(|value| !value.is_empty()) {
                    options.app_id = id;
                }
            }
            "--data-dir" => options.data_dir = args.next().map(PathBuf::from),
            "--fps" => options.fps = true,
            "--trace" => options.trace = true,
            other => eprintln!("unknown argument {other}"),
        }
    }

    let Some(source) = source else {
        eprintln!("usage: sts-gpui-host --bundle <bundle.nshc> [--window-size 1280x900]");
        return std::process::ExitCode::FAILURE;
    };
    run_app(source, options)
}

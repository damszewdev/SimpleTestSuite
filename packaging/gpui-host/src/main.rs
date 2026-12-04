//! Minimal GPUI host for the native SimpleTestSuite NSH bundle.
//!
//! The bundle's JS root is mounted inline in one host window (no implicit
//! second window). Built without NSH's `webview` and `video` features, so it
//! links no GTK, WebKitGTK or GStreamer.

use std::env;
use std::path::PathBuf;

use gpui_platform::application;
use nsh_platform_gpui::gpui::{
    AppContext, Bounds, WindowBounds, WindowOptions, point, px, size,
};
use nsh_platform_gpui::{
    App, AppOptions, AppView, AssetBase, Bundle, Limits, set_ui_sets,
};

fn main() -> std::process::ExitCode {
    set_ui_sets(vec![nsh_base::registry()]);

    let mut bundle = None;
    let mut asset_base = None;
    let mut app_id = "dev.simpletestsuite.desktop".to_owned();
    let mut title = "SimpleTestSuite".to_owned();
    let mut width = 1280.0;
    let mut height = 900.0;
    let mut data_dir: Option<PathBuf> = None;
    let mut fps = false;

    let mut args = env::args().skip(1);
    while let Some(arg) = args.next() {
        match arg.as_str() {
            "--bundle" => {
                let path = PathBuf::from(args.next().unwrap_or_default());
                // SAFETY: this host is shipped with the bundle it names.
                match unsafe { Bundle::read_trusted(&path) } {
                    Ok(read) => bundle = Some(read),
                    Err(error) => {
                        eprintln!("cannot read bundle {}: {error}", path.display());
                        return std::process::ExitCode::FAILURE;
                    }
                }
                asset_base = path
                    .parent()
                    .map(|dir| AssetBase::Directory(dir.join("assets")));
            }
            "--window-size" => {
                if let Some((w, h)) = args
                    .next()
                    .as_deref()
                    .and_then(|value| value.split_once('x'))
                {
                    width = w.parse().unwrap_or(1280.0);
                    height = h.parse().unwrap_or(900.0);
                }
            }
            "--app-id" => {
                if let Some(id) = args.next().filter(|value| !value.is_empty()) {
                    app_id = id;
                }
            }
            "--title" => {
                if let Some(value) = args.next().filter(|value| !value.is_empty()) {
                    title = value;
                }
            }
            "--data-dir" => data_dir = args.next().map(PathBuf::from),
            "--fps" => fps = true,
            "--trace" => {}
            other => eprintln!("unknown argument {other}"),
        }
    }

    let Some(bundle) = bundle else {
        eprintln!("usage: sts-gpui-host --bundle <bundle.nshc> [--window-size 1280x900]");
        return std::process::ExitCode::FAILURE;
    };

    let ok = std::rc::Rc::new(std::cell::Cell::new(true));
    let result = ok.clone();
    application().run(move |cx| {
        cx.on_window_closed(|cx, _| {
            if cx.windows().is_empty() {
                cx.quit();
            }
        })
        .detach();

        let mut options = WindowOptions::default();
        options.window_bounds = Some(WindowBounds::Windowed(Bounds {
            origin: point(px(0.0), px(0.0)),
            size: size(px(width), px(height)),
        }));
        options.titlebar = Some(nsh_platform_gpui::gpui::TitlebarOptions {
            title: Some(title.clone().into()),
            ..Default::default()
        });
        options.app_id = Some(app_id.clone());

        let view_options = AppOptions {
            inline_root: true,
            limits: Limits::standalone(),
            app_id: app_id.clone(),
            title: title.clone(),
            size: (width as i32, height as i32),
            asset_base,
            data_dir,
            fps,
            ..AppOptions::default()
        };
        let opened = cx.open_window(options, move |window, cx| {
            cx.new(|cx| {
                let view = AppView::new(view_options, window, cx);
                view.own_window(window, cx);
                view.load(App::Js(bundle));
                view
            })
        });
        match opened {
            Ok(_) => cx.activate(true),
            Err(error) => {
                eprintln!("cannot open the window: {error}");
                ok.set(false);
                cx.quit();
            }
        }
    });

    if result.get() {
        std::process::ExitCode::SUCCESS
    } else {
        std::process::ExitCode::FAILURE
    }
}

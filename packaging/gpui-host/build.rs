//! Finds the desktop's versioned X11 libs for linking.
//!
//! Immutable distributions such as Fedora Kinoite/Bazzite ship
//! `libxkbcommon.so.0` and `libxcb.so.1` without the unversioned `.so`
//! symlinks that `-lxkbcommon` and `-lxcb` need. Link against the runtime
//! libraries through a private directory of symlinks instead of asking for
//! the `-devel` packages.

use std::env;
use std::fs;
use std::path::{Path, PathBuf};

const LIBS: [&str; 3] = ["xkbcommon", "xkbcommon-x11", "xcb"];

const DIRS: [&str; 6] = [
    "/usr/lib64",
    "/usr/lib",
    "/usr/lib/x86_64-linux-gnu",
    "/lib64",
    "/lib",
    "/lib/x86_64-linux-gnu",
];

fn main() {
    let out = PathBuf::from(env::var("OUT_DIR").expect("OUT_DIR"));
    let syslib = out.join("syslib");
    fs::create_dir_all(&syslib).expect("create syslib");

    for name in LIBS {
        let unversioned = format!("lib{name}.so");
        let prefix = format!("lib{name}.so.");
        let found = DIRS.iter().map(Path::new).find_map(|dir| {
            let entries = fs::read_dir(dir).ok()?;
            entries
                .filter_map(Result::ok)
                .map(|entry| entry.path())
                .find(|path| {
                    path.file_name()
                        .and_then(|file| file.to_str())
                        .is_some_and(|file| file.starts_with(&prefix))
                })
        });
        let Some(versioned) = found else {
            println!("cargo:warning=no runtime lib{name} found; linking may fail");
            continue;
        };
        let link = syslib.join(&unversioned);
        if !link.exists() {
            std::os::unix::fs::symlink(&versioned, &link).expect("symlink lib");
        }
    }

    println!("cargo:rustc-link-search=native={}", syslib.display());
    println!("cargo:rerun-if-changed=build.rs");
}

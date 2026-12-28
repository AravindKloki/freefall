//! The real Windows backends. Compiled on Windows only; every decision they
//! make lives in the OS-neutral modules next to this one, tested on any OS.

pub mod ax;
pub mod capture;
pub mod input;
pub mod jpeg;
pub mod monitor;
pub mod probe;

use freefall_client_core::backend::Backends;
use freefall_client_core::privacy::TargetBinding;
use windows::Win32::System::Com::{COINIT_MULTITHREADED, CoIncrementMTAUsage, CoInitializeEx};
use windows::Win32::System::Registry::{HKEY, HKEY_CURRENT_USER, HKEY_LOCAL_MACHINE, RRF_RT_REG_SZ, RegGetValueW};
use windows::Win32::UI::HiDpi::{DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2, SetProcessDpiAwarenessContext};

use crate::winlist;

/// Once per process, on the thread that runs the session: per-monitor DPI
/// awareness (every coordinate is a physical pixel) and a COM apartment.
pub fn init() -> Result<(), String> {
    // SAFETY: process-wide settings, called before any window or COM object.
    unsafe {
        // Fails when already set (by a manifest): fine either way.
        let _ = SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2);
        let hr = CoInitializeEx(None, COINIT_MULTITHREADED);
        if hr.is_err() {
            return Err(format!("COM: {}", windows::core::Error::from(hr)));
        }
        // The apartment must outlive this thread. windows-rs keeps the WinRT
        // factories it has used for the whole process, and the apartment
        // ends with the last thread that initialized it: the next thread to
        // call through one of them then crashes (an access violation in the
        // second end-to-end test, each on a thread of its own). A usage count
        // that is never given back keeps the apartment for the process.
        let _ = CoIncrementMTAUsage();
    }
    Ok(())
}

/// False only where Windows records "Deny" for a privacy consent
/// (CapabilityAccessManager's ConsentStore): for the whole PC, for this
/// user, or for this user's desktop (non-packaged) apps. A missing or
/// unreadable value is Windows' default, which allows.
pub fn consent_allows(capability: &str) -> bool {
    let base =
        format!("Software\\Microsoft\\Windows\\CurrentVersion\\CapabilityAccessManager\\ConsentStore\\{capability}");
    let read = |root: HKEY, key: &str| -> Option<String> {
        let key: Vec<u16> = key.encode_utf16().chain(std::iter::once(0)).collect();
        let mut buf = [0u16; 32];
        let mut len = (buf.len() * 2) as u32;
        // SAFETY: a NUL-terminated key name and a buffer of `len` bytes.
        unsafe {
            RegGetValueW(
                root,
                windows::core::PCWSTR(key.as_ptr()),
                windows::core::w!("Value"),
                RRF_RT_REG_SZ,
                None,
                Some(buf.as_mut_ptr().cast()),
                Some(&mut len),
            )
        }
        .ok()
        .ok()?;
        let n = (len as usize / 2).saturating_sub(1).min(buf.len());
        Some(String::from_utf16_lossy(&buf[..n]))
    };
    let denied = |v: Option<String>| v.is_some_and(|v| v.trim().eq_ignore_ascii_case("Deny"));
    !(denied(read(HKEY_LOCAL_MACHINE, &base))
        || denied(read(HKEY_CURRENT_USER, &base))
        || denied(read(HKEY_CURRENT_USER, &format!("{base}\\NonPackaged"))))
}

/// The app instance for `--private NAME` or the exact local instance selector.
/// A Store app is found through its own frame child. Ambiguity fails closed.
pub fn find_target(name: &str) -> Result<TargetBinding, String> {
    winlist::find_target_in(
        &probe::raw_windows(),
        name,
        &probe::memo_start_time(),
        &probe::image_path,
        &probe::title,
    )
}

/// A local-only app list, using the same visible window and process identity
/// rules as binding. No capture, accessibility, input, or brain connection.
pub fn list_apps() -> Result<(), String> {
    init()?;
    let windows = winlist::window_infos(&probe::raw_windows(), &probe::memo_start_time());
    let (apps, omitted) = winlist::app_choices(&windows, &probe::image_path);
    println!("Visible app instances (local only; no screen capture):");
    for app in &apps {
        println!("{:?}  {}", app.executable, app.selector());
    }
    if apps.is_empty() {
        println!("No eligible visible app instance. Open or restore the app and refresh.");
    }
    if omitted > 0 {
        println!(
            "{} additional instances omitted; close unrelated windows and refresh.",
            omitted
        );
    }
    println!("Copy a pid:PID@START selector into the app prompt. It shares all visible windows of that one process.");
    Ok(())
}

/// Refresh the name immediately before initializing backends. Never substitute
/// a new process if the selected PID has been reused.
pub fn target_label(target: TargetBinding) -> Result<String, String> {
    let stale = || "selected app has exited or changed; refresh --list-apps and try again".to_string();
    if probe::start_time(target.pid) != Some(target.start_time) {
        return Err(stale());
    }
    let path = probe::image_path(target.pid).ok_or_else(stale)?;
    if probe::start_time(target.pid) != Some(target.start_time) {
        return Err(stale());
    }
    winlist::executable_file_name(&path)
        .map(|name| name.escape_debug().to_string())
        .ok_or_else(stale)
}

/// Capture, UI Automation, input and the process probe. `target` is the
/// bound instance in Private mode; None for full screen.
pub fn backends(target: Option<TargetBinding>, background: bool) -> Result<Backends, String> {
    Ok(Backends {
        capture: Box::new(capture::WinCapture::new(target)?),
        ax: Box::new(ax::WinAx::new(background)?),
        input: Box::new(input::WinInput::default()),
        probe: Box::new(probe::WinProbe),
    })
}

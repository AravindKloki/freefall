//! The local inventory is a standalone command, never a task or brain mode.

use std::process::Command;

#[test]
fn listing_cannot_be_combined_with_session_flags() {
    let output = Command::new(env!("CARGO_BIN_EXE_freefall-windows"))
        .args(["--list-apps", "--fake"])
        .output()
        .unwrap();
    assert_eq!(output.status.code(), Some(2));
    let error = String::from_utf8_lossy(&output.stderr);
    assert!(error.contains("--list-apps"), "{error}");
    assert!(!error.contains("brain:"), "{error}");
}

#[cfg(not(windows))]
#[test]
fn non_windows_listing_refuses_without_starting_a_brain() {
    let output = Command::new(env!("CARGO_BIN_EXE_freefall-windows"))
        .arg("--list-apps")
        .output()
        .unwrap();
    assert_eq!(output.status.code(), Some(1));
    assert!(String::from_utf8_lossy(&output.stderr).contains("Windows only"));
    assert!(output.stdout.is_empty());
}

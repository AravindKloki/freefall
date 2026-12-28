"""Interactive Windows Start menu workflow for the existing native client.

The client retains responsibility for capture consent, target binding, action
confirmation, redaction, and emergency stop. This launcher never captures a
screen or sends input itself. It passes user text as an argument, not a shell
command, preserving quotes and Unicode.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

MENU = """\nFreefall for Windows (preview)
  1. Preview a task (default; no input)
  2. Guide me (no input)
  3. Act inside one open app (Background)
  4. Connection and model diagnostics
  Q. Quit this menu
"""
MODES = {"1": "dry-run", "2": "guide", "3": "background"}


def task_arguments(client: Path, mode: str, task: str, app: str, seconds: int) -> list[str]:
    """Only the supported, scoped modes can be launched from this menu."""
    if mode not in MODES.values():
        raise ValueError("Unsupported mode")
    if not task.strip() or "\0" in task or "\0" in app:
        raise ValueError("A non-empty task and valid app name are required")
    if mode == "background" and not app.strip():
        raise ValueError("Background mode requires one open app")
    if not 1 <= seconds <= 600:
        raise ValueError("Time limit must be 1–600 seconds")
    args = [str(client), "--mode", mode, "--text", task, "--seconds", str(seconds), "--require-owner"]
    if app.strip():
        args.extend(["--private", app.strip()])
    return args


def _run(args: list[str]) -> int:
    # An executable and an argument vector (not cmd.exe or PowerShell).
    # Inherit the real console for the native client's consent prompts.
    try:
        return subprocess.run(args, shell=False, check=False).returncode
    except (OSError, ValueError) as exc:
        print(f"Freefall could not start: {exc}")
        return 1


def menu(client: Path) -> int:
    """Run until the user quits, preserving the native client's safety gates."""
    try:
        while True:
            print(MENU)
            choice = input("Choose a mode [1]: ").strip().lower() or "1"
            if choice in {"q", "quit", "exit"}:
                return 0
            if choice == "4":
                # No --ping: the doctor must not make paid hosted model calls.
                _run([sys.executable, "-I", "-B", "-m", "freefall.cli", "doctor"])
                continue
            if choice not in MODES:
                print("Choose 1, 2, 3, 4 or Q.")
                continue
            mode = MODES[choice]
            if mode == "background":
                app = input("Open app executable (e.g. notepad; required): ").strip()
                if not app:
                    print("No app selected. Nothing was run.")
                    continue
            else:
                app = input("Open app executable (blank = whole screen): ").strip()
                if not app:
                    allow_screen = input("Share the entire screen for this task? Type SCREEN to continue: ")
                    if allow_screen.strip() != "SCREEN":
                        print("Cancelled. Nothing was run.")
                        continue
            print("Do not put passwords, API keys or other secrets in your task text.")
            task = input("What should Freefall do? ")
            if not task.strip():
                print("No task entered. Nothing was run.")
                continue
            duration = input("Time limit in seconds [30, up to 600]: ").strip() or "30"
            try:
                args = task_arguments(client, mode, task, app, int(duration))
            except ValueError:
                print("Invalid task, app name or time limit. Nothing was run.")
                continue
            if mode == "background":
                confirm = input(f"Allow Freefall to act inside {app!r} for this task? Type YES to continue: ")
                if confirm.strip() != "YES":
                    print("Cancelled. Nothing was run.")
                    continue
            print("Esc twice stops the native client. Its sharing and action prompts still apply.")
            code = _run(args)
            if code == 3:
                print("Another Freefall session owns the brain. Close it and reopen this menu.")
                return 3
            if code != 0:
                print(f"Task did not complete successfully (exit {code}). Review the client's message above.")
            # Code zero also covers a user stop. Do not claim the task succeeded.
    except (EOFError, KeyboardInterrupt):
        print("\nLeaving Freefall's menu.")
        return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--client", type=Path, required=True, help="Path to the installed freefall-windows.exe")
    args = parser.parse_args(argv)
    if not args.client.is_file():
        print("Windows client missing; reinstall Freefall.", file=sys.stderr)
        return 1
    return menu(args.client.resolve())


if __name__ == "__main__":
    raise SystemExit(main())

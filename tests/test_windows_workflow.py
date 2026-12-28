"""Tests for the Windows workflow, without a screen, brain or real input."""

from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from freefall import windows_workflow as workflow


class TestWorkflow(unittest.TestCase):
    client = Path("Free fall (x86) & co/bin/freefall-windows.exe")

    def menu(self, answers, code=0):
        with (
            patch("builtins.input", side_effect=answers),
            patch("builtins.print"),
            patch.object(workflow, "_run", return_value=code) as run,
        ):
            result = workflow.menu(self.client)
            return result, [call.args[0] for call in run.call_args_list]

    def test_preview_preserves_task_text_and_defaults_to_no_input(self):
        task = 'Type "hello" & not a command | தமிழ் %PATH% ^'
        result, calls = self.menu(["", "", "SCREEN", task, "", "q"])
        self.assertEqual(result, 0)
        self.assertEqual(
            calls, [[str(self.client), "--mode", "dry-run", "--text", task, "--seconds", "30", "--require-owner"]]
        )

    def test_guide_can_scope_to_an_app(self):
        result, calls = self.menu(["2", "notepad", "Show me", "120", "q"])
        self.assertEqual(result, 0)
        self.assertEqual(calls[0][-2:], ["--private", "notepad"])
        self.assertEqual(calls[0][2], "guide")

    def test_background_requires_app_and_explicit_approval(self):
        result, calls = self.menu(["3", "", "3", "notepad", "type hello", "", "no", "q"])
        self.assertEqual(result, 0)
        self.assertEqual(calls, [])
        result, calls = self.menu(["3", "notepad", 'type "hello"', "60", "YES", "q"])
        self.assertEqual(result, 0)
        self.assertEqual(
            calls,
            [
                [
                    str(self.client),
                    "--mode",
                    "background",
                    "--text",
                    'type "hello"',
                    "--seconds",
                    "60",
                    "--require-owner",
                    "--private",
                    "notepad",
                ]
            ],
        )

    def test_arguments_never_turn_off_safety_checks(self):
        for mode in workflow.MODES.values():
            args = workflow.task_arguments(self.client, mode, "--yes", "notepad", 30)
            self.assertEqual(args[4], "--yes")  # a value, not a flag
            self.assertNotIn("--yes", args[:4] + args[5:])
            self.assertNotIn("--show-password-managers", args)
            self.assertIn("--require-owner", args)
        with self.assertRaises(ValueError):
            workflow.task_arguments(self.client, "drive", "task", "notepad", 30)
        with self.assertRaises(ValueError):
            workflow.task_arguments(self.client, "background", "task", "", 30)

    def test_invalid_choices_and_inputs_do_not_launch_a_task(self):
        result, calls = self.menu(
            ["drive", "1", "", "SCREEN", "  ", "1", "", "SCREEN", "task", "0", "1", "", "SCREEN", "task", "601", "q"]
        )
        self.assertEqual(result, 0)
        self.assertEqual(calls, [])

    def test_whole_screen_requires_explicit_selection(self):
        result, calls = self.menu(["1", "", "", "2", "", "no", "q"])
        self.assertEqual(result, 0)
        self.assertEqual(calls, [])

    def test_diagnostics_never_pings_hosted_models(self):
        result, calls = self.menu(["4", "q"])
        self.assertEqual(result, 0)
        self.assertEqual(calls, [[sys.executable, "-I", "-B", "-m", "freefall.cli", "doctor"]])

    def test_owner_conflict_stops_without_starting_again(self):
        result, calls = self.menu(["1", "", "SCREEN", "task", ""], code=3)
        self.assertEqual(result, 3)
        self.assertEqual(len(calls), 1)

    def test_eof_ends_menu(self):
        with patch("builtins.input", side_effect=EOFError), patch("builtins.print"):
            self.assertEqual(workflow.menu(self.client), 0)

    def test_run_invokes_executable_without_shell(self):
        args = [str(self.client), "--text", 'say "hello" & more']
        with patch.object(workflow.subprocess, "run") as run:
            run.return_value.returncode = 7
            self.assertEqual(workflow._run(args), 7)
            run.assert_called_once_with(args, shell=False, check=False)


if __name__ == "__main__":
    unittest.main()

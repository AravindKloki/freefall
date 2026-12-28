"""Tests for the Windows workflow, without a screen, brain or real input."""

from pathlib import Path
import sys
import unittest
from unittest.mock import MagicMock, patch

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

    def test_needs_input_status_does_not_claim_success_or_auto_retry(self):
        with (
            patch("builtins.input", side_effect=["3", "notepad", "edit fixture", "30", "YES", "q"]),
            patch("builtins.print") as printed,
            patch.object(workflow, "_run", return_value=4) as run,
        ):
            self.assertEqual(workflow.menu(self.client), 0)
            run.assert_called_once()
            self.assertTrue(any("needs your answer" in str(call) for call in printed.call_args_list))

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

    def test_menu_lists_apps_locally_and_accepts_exact_instance(self):
        with (
            patch.object(workflow, "list_open_apps") as inventory,
            patch.object(workflow, "_run", return_value=0) as run,
            patch("builtins.print"),
            patch("builtins.input", side_effect=["7", "3", "pid:123@456", "edit fixture", "60", "YES", "q"]),
        ):
            self.assertEqual(workflow.menu(self.client), 0)
            inventory.assert_called_once_with(self.client)
            run.assert_called_once_with(
                workflow.task_arguments(self.client, "background", "edit fixture", "pid:123@456", 60)
            )

    def test_list_apps_has_separate_bounded_local_command(self):
        with (
            patch.object(workflow.subprocess, "run", return_value=MagicMock(returncode=0)) as run,
            patch("builtins.print"),
        ):
            workflow.list_open_apps(self.client)
            run.assert_called_once_with(
                [str(self.client), "--list-apps"],
                shell=False,
                check=False,
                stdin=workflow.subprocess.DEVNULL,
                timeout=15,
            )
        with (
            patch.object(workflow.subprocess, "run", side_effect=workflow.subprocess.TimeoutExpired("list", 15)),
            patch("builtins.print") as printed,
        ):
            workflow.list_open_apps(self.client)
            self.assertTrue(any("timed out" in str(call) for call in printed.call_args_list))

    def test_open_app_local_path_requires_one_exe_and_no_arguments(self):
        valid = r'"C:\Program Files\My App\app.exe"'
        self.assertEqual(workflow.local_exe_path(valid).name, "app.exe")
        for invalid in [
            r"app.exe",
            r"..\app.exe",
            r"C:app.exe",
            r"\\server\share\app.exe",
            r"C:\app.exe --flag",
            r"C:\app.cmd",
            r"C:\app.exe:stream",
            "https://example.com/app.exe",
            "C:\app.exe\x00",
        ]:
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                workflow.local_exe_path(invalid)

    def test_app_environment_does_not_inherit_agent_credentials(self):
        env = {
            "SystemRoot": r"C:\Windows",
            "Path": "test",
            "FREEFALL_OWNER_TOKEN": "dummy",
            "OPENAI_API_KEY": "dummy",
            "ANTHROPIC_API_KEY": "dummy",
            "UNKNOWN_SECRET": "dummy",
        }
        self.assertEqual(workflow.desktop_app_env(env), {"SystemRoot": r"C:\Windows", "Path": "test"})

    def test_open_app_is_not_available_on_other_platforms(self):
        with (
            patch.object(workflow.sys, "platform", "linux"),
            patch("builtins.print"),
            patch.object(workflow.subprocess, "Popen") as run,
        ):
            workflow.open_app()
            run.assert_not_called()

    def test_open_app_launch_is_explicit_argument_vector_and_clean_env(self):
        raw = r"C:\Program Files\My App\app.exe"
        path = MagicMock()
        path.__str__.return_value = raw
        path.parent = workflow.PureWindowsPath(raw).parent
        path.name = "app.exe"
        path.is_file.return_value = True
        with (
            patch.object(workflow.sys, "platform", "win32"),
            patch.object(workflow, "Path") as path_type,
            patch("builtins.print"),
            patch("builtins.input", side_effect=[raw, "YES"]),
            patch.dict(workflow.os.environ, {"SystemRoot": r"C:\Windows", "OPENAI_API_KEY": "dummy"}, clear=True),
            patch.object(workflow.subprocess, "Popen") as run,
        ):
            path_type.return_value.resolve.return_value = path
            workflow.open_app()
            run.assert_called_once_with(
                [raw],
                shell=False,
                cwd=str(path.parent),
                env={"SystemRoot": r"C:\Windows"},
                stdin=workflow.subprocess.DEVNULL,
                stdout=workflow.subprocess.DEVNULL,
                stderr=workflow.subprocess.DEVNULL,
                creationflags=getattr(workflow.subprocess, "CREATE_NEW_PROCESS_GROUP", 0),
            )
        with (
            patch.object(workflow.sys, "platform", "win32"),
            patch.object(workflow, "Path") as path_type,
            patch("builtins.print"),
            patch("builtins.input", side_effect=[raw, "no"]),
            patch.object(workflow.subprocess, "Popen") as run,
        ):
            path_type.return_value.resolve.return_value = path
            workflow.open_app()
            run.assert_not_called()

    def test_menu_can_request_app_launch_separately_from_task(self):
        with patch.object(workflow, "open_app") as launch:
            result, calls = self.menu(["5", "q"])
        self.assertEqual(result, 0)
        self.assertEqual(calls, [])
        launch.assert_called_once()

    def test_menu_routes_to_native_blender_workflow(self):
        with patch.object(workflow, "blender_menu") as blender:
            result, calls = self.menu(["6", "q"])
        self.assertEqual(result, 0)
        self.assertEqual(calls, [])
        blender.assert_called_once()

    def test_car_creation_menu_requires_explicit_confirmation(self):
        with (
            patch.object(workflow, "local_exe_path", return_value="blender.exe"),
            patch("freefall.blender_workflow.create_sports_car") as create,
            patch("builtins.print"),
            patch("builtins.input", side_effect=["3", "blender.exe", "car.blend", "no"]),
        ):
            workflow.blender_menu()
            create.assert_not_called()
        with (
            patch.object(workflow, "local_exe_path", return_value="blender.exe"),
            patch("freefall.blender_workflow.create_sports_car", return_value={"verified": True}) as create,
            patch("builtins.print"),
            patch("builtins.input", side_effect=["3", "blender.exe", "car.blend", "CREATE"]),
        ):
            workflow.blender_menu()
            create.assert_called_once_with(Path("blender.exe"), Path("car.blend"))

    def test_oem_coupe_menu_routes_only_after_create(self):
        with (
            patch.object(workflow, "local_exe_path", return_value="blender.exe"),
            patch("freefall.blender_workflow.create_oem_coupe", return_value={"verified": True}) as create,
            patch("builtins.print"),
            patch("builtins.input", side_effect=["4", "blender.exe", "coupe.blend", "CREATE"]),
        ):
            workflow.blender_menu()
            create.assert_called_once_with(Path("blender.exe"), Path("coupe.blend"))

    def test_production_coupe_menu_requires_prepare(self):
        with (
            patch.object(workflow, "local_exe_path", return_value="blender.exe"),
            patch("freefall.blender_workflow.prepare_oem_coupe", return_value={"verified": True}) as prep,
            patch("builtins.print"),
            patch("builtins.input", side_effect=["5", "blender.exe", "coupe.blend", "prepared.blend", "PREPARE"]),
        ):
            workflow.blender_menu()
            prep.assert_called_once_with(Path("blender.exe"), Path("coupe.blend"), Path("prepared.blend"))

    def test_vehicle_packaging_menu_is_read_only_and_needs_no_blender(self):
        with (
            patch(
                "freefall.automotive_design.validate_packaging_file", return_value={"wheelbase_to_length": 0.575}
            ) as check,
            patch.object(workflow, "local_exe_path") as exe,
            patch("builtins.print"),
            patch("builtins.input", side_effect=["7", "vehicle.json"]),
        ):
            workflow.blender_menu()
            check.assert_called_once_with(Path("vehicle.json"))
            exe.assert_not_called()

    def test_hardpoint_drawing_menu_requires_create_and_needs_no_blender(self):
        with (
            patch(
                "freefall.vehicle_package_layout.create_package_drawing", return_value={"output": "package.svg"}
            ) as draw,
            patch.object(workflow, "local_exe_path") as exe,
            patch("builtins.print"),
            patch("builtins.input", side_effect=["8", "hardpoints.json", "package.svg", "no"]),
        ):
            workflow.blender_menu()
            draw.assert_not_called()
            exe.assert_not_called()
        with (
            patch(
                "freefall.vehicle_package_layout.create_package_drawing", return_value={"output": "package.svg"}
            ) as draw,
            patch("builtins.print"),
            patch("builtins.input", side_effect=["8", "hardpoints.json", "package.svg", "CREATE"]),
        ):
            workflow.blender_menu()
            draw.assert_called_once_with(Path("hardpoints.json"), Path("package.svg"))

    def test_ardent_menu_routes_after_explicit_confirmation(self):
        with (
            patch.object(workflow, "local_exe_path", return_value="blender.exe"),
            patch("freefall.blender_workflow.create_ardent_gt", return_value={"verified": True}) as create,
            patch("builtins.print"),
            patch("builtins.input", side_effect=["9", "blender.exe", "gt.blend", "CREATE"]),
        ):
            workflow.blender_menu()
            create.assert_called_once_with(Path("blender.exe"), Path("gt.blend"))
        with (
            patch.object(workflow, "local_exe_path", return_value="blender.exe"),
            patch("freefall.blender_workflow.prepare_ardent_gt", return_value={"verified": True}) as prep,
            patch("builtins.print"),
            patch("builtins.input", side_effect=["10", "blender.exe", "gt.blend", "rig.blend", "PREPARE"]),
        ):
            workflow.blender_menu()
            prep.assert_called_once_with(Path("blender.exe"), Path("gt.blend"), Path("rig.blend"))

    def test_mesh_audit_menu_routes_read_only(self):
        with (
            patch.object(workflow, "local_exe_path", return_value="blender.exe"),
            patch("freefall.blender_workflow.audit_mesh", return_value={"mesh_objects": 1}) as audit,
            patch("builtins.print"),
            patch("builtins.input", side_effect=["11", "blender.exe", "asset.blend", "LOD0"]),
        ):
            workflow.blender_menu()
            audit.assert_called_once_with(Path("blender.exe"), Path("asset.blend"), "LOD0")

    def test_readiness_probe_retries_only_within_total_deadline(self):
        now = [0.0]
        seen = []

        def sleep(seconds):
            now[0] += seconds

        def timeout_probe(args, **kwargs):
            seen.append((args, kwargs["timeout"]))
            now[0] += kwargs["timeout"]
            raise workflow.subprocess.TimeoutExpired(args, kwargs["timeout"])

        with (
            patch.object(workflow.time, "monotonic", side_effect=lambda: now[0]),
            patch.object(workflow.time, "sleep", side_effect=sleep),
            patch.object(workflow.subprocess, "run", side_effect=timeout_probe),
            patch("builtins.print"),
        ):
            self.assertEqual(workflow.wait_for_verified_brain(self.client, timeout=6), 1)
        self.assertEqual(
            seen,
            [
                ([str(self.client), "--fake", "--require-owner"], 5.0),
                ([str(self.client), "--fake", "--require-owner"], 0.5),
            ],
        )
        self.assertEqual(now[0], 6.0)

    def test_readiness_only_accepts_successful_verified_probe(self):
        first = workflow.subprocess.CompletedProcess([], 1, stdout="", stderr="")
        success = workflow.subprocess.CompletedProcess([], 0, stdout="ready", stderr="")
        with (
            patch.object(workflow.subprocess, "run", side_effect=[first, success]) as run,
            patch.object(workflow.time, "sleep"),
            patch("builtins.print"),
        ):
            self.assertEqual(workflow.wait_for_verified_brain(self.client), 0)
        self.assertEqual(run.call_count, 2)
        for call in run.call_args_list:
            self.assertEqual(call.args[0], [str(self.client), "--fake", "--require-owner"])
            self.assertIs(call.kwargs["shell"], False)
            self.assertLessEqual(call.kwargs["timeout"], 5)

    def test_readiness_owner_conflict_is_not_retried(self):
        conflict = workflow.subprocess.CompletedProcess([], 3, stdout="", stderr="")
        with patch.object(workflow.subprocess, "run", return_value=conflict) as run, patch("builtins.print"):
            self.assertEqual(workflow.wait_for_verified_brain(self.client), 1)
        run.assert_called_once()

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

from unittest.mock import patch

from freefall import cli, windows_workflow as workflow


def ask(responses):
    with patch("builtins.input", side_effect=responses), patch.object(cli, "main", return_value=0) as main:
        workflow.model_council_menu()
        return main


def test_default_local_no_hosted_or_paid_flags():
    ask(["", "local planning", "PLAN"]).assert_called_once_with(
        ["council", "--text", "local planning", "--member", "ollama:qwen3:4b"]
    )


def test_hosted_decline_keeps_local_and_does_not_add_provider():
    ask(["ollama:local,chatgpt:", "task", "no", "PLAN"]).assert_called_once_with(
        ["council", "--text", "task", "--member", "ollama:local"]
    )


def test_free_route_explicit_sharing():
    ask(["openrouter:openrouter/free", "task", "SHARE", "PLAN"]).assert_called_once_with(
        [
            "council",
            "--text",
            "task",
            "--allow-hosted",
            "openrouter:openrouter/free",
            "--member",
            "openrouter:openrouter/free",
        ]
    )


def test_metered_not_authorized_by_hosted_permission():
    ask(["anthropic:claude", "task", "SHARE", "no"]).assert_not_called()


def test_metered_both_confirmations():
    ask(["gemini:flash", "task", "SHARE", "ALLOW API", "PLAN"]).assert_called_once_with(
        [
            "council",
            "--text",
            "task",
            "--allow-api",
            "gemini:flash",
            "--allow-hosted",
            "gemini:flash",
            "--member",
            "gemini:flash",
        ]
    )


def test_cancel_does_not_call_cli():
    ask(["chatgpt:", "task", "SHARE", "no"]).assert_not_called()


def test_invalid_member_duplicate_aliases_do_not_call_cli():
    ask(["codex:,chatgpt:"]).assert_not_called()
    ask(["gemini-live:flash"]).assert_not_called()


def test_windows_menu_dispatch_is_not_action_mode():
    with patch("builtins.input", side_effect=["24", "q"]), patch.object(workflow, "model_council_menu") as council:
        from pathlib import Path

        assert workflow.menu(Path("fake-freefall")) == 0
        council.assert_called_once_with()

import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "scripts/creative-instruction-pilot"
spec = importlib.util.spec_from_file_location("evaluate", ROOT / "evaluate.py")
evaluate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(evaluate)
previous = sys.modules.get("evaluate")
sys.modules["evaluate"] = evaluate
try:
    spec = importlib.util.spec_from_file_location("eval_qwen", ROOT / "evaluate_qwen.py")
    candidate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(candidate)
finally:
    if previous is None:
        sys.modules.pop("evaluate", None)
    else:
        sys.modules["evaluate"] = previous


def test_fixed_schema_uses_input_count_not_answer():
    row = {
        "role": "director",
        "input": {"project": {"asset_descriptions": ["one", "two"]}},
        "output": {"secret_reference_value": "not visible to prompt"},
    }
    schema = candidate.role_schema(row)
    assert schema["properties"]["beats"]["minItems"] == 2
    assert schema["properties"]["beats"]["maxItems"] == 2
    assert "secret_reference_value" not in candidate.prompt(row)
    assert "not visible to prompt" not in candidate.prompt(row)
    assert "minItems" not in candidate.SCHEMAS["director"]["properties"]["beats"]


def test_only_remove_known_cli_banner():
    obj = '{"x":1}'
    assert candidate.completion_text(obj + " [end of text]\n\n") == obj
    assert candidate.completion_text(obj + " extra text [end of text]") == obj + " extra text"
    assert candidate.completion_text("prefix " + obj) == "prefix " + obj
    assert json.loads(candidate.completion_text(obj + " [end of text]")) == {"x": 1}

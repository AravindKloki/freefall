import importlib.util
from pathlib import Path

path = Path(__file__).resolve().parents[1] / "scripts/creative-instruction-pilot/evaluate.py"
spec = importlib.util.spec_from_file_location("holdout_evaluate", path)
ev = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ev)


def row(role, project, output):
    return {"role": role, "input": {"project": project}, "output": output}


def test_strict_json_and_exact_narration():
    project = {"script": "Read these three words.", "language": "en"}
    item = row("voice_actor", project, {"read_exactly": project["script"], "language": "en"})
    good = ev.assess('{"read_exactly":"Read these three words.","language":"en"}', item)
    assert good["core_check"] and good["exact_output"] and good["valid_json"]
    assert not ev.assess('{"read_exactly":"Read three words.","language":"en"}', item)["core_check"]
    for malformed in ("{} trailing", "[]", '{"language":"en","language":"ta"}', '{"x": NaN}'):
        assert not ev.assess(malformed, item)["valid_json"]


def test_cutter_source_and_duration_bounds():
    project = {"asset_descriptions": ["a", "b"], "duration_seconds": 4}
    item = row("cutter", project, {"timeline": [{"asset": 0, "seconds": 4, "cut": "open"}]})
    assert ev.assess('{"timeline":[{"asset":0,"seconds":4,"cut":"open"}]}', item)["core_check"]
    for bad in (
        '{"timeline":[{"asset":9,"seconds":4}]}',
        '{"timeline":[{"asset":0,"seconds":3}]}',
        '{"timeline":[{"asset":true,"seconds":4}]}',
        '{"timeline":[{"asset":0,"seconds":1e1000}]}',
    ):
        assert not ev.assess(bad, item)["core_check"]


def test_schema_checks_distinguish_boolean_and_integer():
    assert not ev.schema_match({"a": 1}, {"a": True})
    assert not ev.schema_match({"a": [1, 2]}, {"a": [1]})
    assert not ev.schema_match({"a": 1, "b": 2}, {"a": 1})

# U84 offline manual council proof

This is a real Python CLI round trip with synthetic, deterministic replies;
it is not a real ChatGPT, Claude, Gemini or DeepSeek answer and does not claim
those models were connected or that their suggestions are correct. All four
operator-selected labels produced distinct proposal packets, four peer-review
packets, and one synthesis packet. The exact multilingual task SHA-256 matched
the final receipt. Freefall did not call a provider, open a browser, run an
action or authenticate any account. Every reply remains operator-asserted.

See `proof.json`. Reproduce the complete subprocess and partial-quota fixtures:

```sh
python -m pytest -o addopts='' -q tests/test_manual_council.py tests/test_model_council.py tests/test_council_stdio.py tests/test_windows_council.py tests/test_cutter_council.py
```

75 tests and 5 subtests passed; Ruff passed on the changed Python files.
One dependency pytest deprecation warning is not a failed test. No paid API
usage, consumer automation, login, credentials, user data or real creative
quality inference. User paste/send actions take place separately on official
provider interfaces, under their own account limits.

# U92 model inventory fixture

The local model discovery command makes one fixed loopback metadata GET;
the model list is server-reported only. No account, hosted request, model
download, inference, or action execution. The official endpoint contract:
https://docs.ollama.com/api/tags; local/cloud distinction:
https://docs.ollama.com/quickstart.

Actual three child CLI processes exercised a synthetic loopback service
with exactly three GET /api/tags requests, no Authorization headers:
two candidate local GGUF metadata rows; two known cloud/remote aliases
excluded; redirect and duplicate key refusal. All three receipts verified
independent of server body; elapsed 1.130 s in cloud. No actual Ollama daemon
or physical GPU involved. See wire-proof.json and wire_fixture.py.

Reproduce on an isolated machine with the exact development checkout and
an available localhost port 11434 (never run concurrently with a real
Ollama server on this port):

    python benchmarks/local-model-inventory-u92/wire_fixture.py /tmp/fresh-proof.json

Scoped inventory/benchmark/council stdio regression: 43 tests passed.
Ruff passed. No model loaded or paid API called. No MGC desktop UI changes
are part of this commit.

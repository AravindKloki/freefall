# Local voice tooling: U66 research and cue controls

## Goal and acceptance

Replicate useful **capabilities**, not the proprietary ElevenLabs weights, voice identities or datasets. The benchmark is intelligible, dry, expressive narration with consistent voice and correct pronunciation; latency and native Windows deployment are separate checks. [ElevenLabs model overview](https://elevenlabs.io/docs/overview/models/) and [pronunciation and delivery guidance](https://elevenlabs.io/docs/overview/capabilities/text-to-speech/best-practices) describe useful product-level goals. Their hosted service and voices are not copied, scraped, or invoked by this change.

A voice provider must be separately selected and authorized. Keep raw source text, corrected spoken text, intended language/voice and delivery choice, the resulting hash-bound WAV, actual recognition transcript and listener feedback. Do not use clean-sounding metrics, an ASR transcript, or a styled prompt as proof that a voice sounds human or emotionally appropriate. Preserve original recordings, avoid unapproved recording/cloning, never infer a user's mental state or treat voice as granting permissions. No automatic transition to a paid or different provider. Required stages: text preparation/aliases → selected model → dry generated take → objective acoustic/ASR checks → human listening → optional timeline mix; later streaming and cancellation need measured tests on the Windows device.

## Reviewed free GitHub references (read-only, pinned 29 Dec 2026)

| Source | License evidence | Useful direction and safety limits |
| --- | --- | --- |
| [stt2tts-mcp](https://github.com/pygodzilla/stt2tts-mcp/tree/48da980440deb4e5fa47b5cd9cd78eab832bed8e) | MIT | Separates voice engines, inventory, health and transcribe/speak. Do not hot-reload arbitrary config or allow unscoped paths; optional cloud adapters are not free. |
| [vox](https://github.com/rtk-ai/vox/tree/96fe9dbc3b17671c000744543edee1b885cb9495) | Apache-2.0 | Warm local model ownership, bounded idle lifetime, speech playback, Whisper and MCP. Listed local TTS defaults don't establish Tamil support; no global registration or microphone capture. |
| [Voice-analysis.mcp](https://github.com/Patience-dot-devl/Voice-analysis.mcp/tree/a817127d696cbc9213ac247d3c7161dba196206f) | No LICENSE found in checked root files | Inspect prosody/recording-quality workflow concept only; no copying or executing source. Existing PCM checks and independent ASR give an audited native alternative. |
| [local-whisper-mcp](https://github.com/laurentlemercier/local-whisper-mcp/tree/8bef2a93ed4860180f514bb4d2ba17d074600076) | AGPL-3.0 | Async status, local model cache, duration metrics. No source embedding, external URL fetching, callbacks, deletions, or exposed service. |
| [Voicebox](https://github.com/Kocoro-dev/Voice/tree/b35b90961d5bc83a8b4e96e8b6ccde2a03152ff9) | MIT | Local voice studio, capture/profile management, MCP interface. Individual model licenses and runtime requirements differ; no automatic microphone, screen, or cloned voice. |
| [chat-with-audio](https://github.com/learningtour/chat-with-audio/tree/1681e0ec1d7ccdbb7b691a75db43ae7895c832e0) | MIT | Explainable DSP, A/B and residual listening, preserve source. Prefer native FFmpeg and existing restoration workflow to adding an unverified C++ system. |
| [mcp-speech-tools](https://github.com/DomoticX/mcp-speech-tools/tree/0f76bbb50ede98a7678d04a746749c932aedeb45) | No LICENSE found in checked root files | Windows Whisper and audio format conversion design reference only. No source copy. |
| [Hugging Face speech-to-speech](https://github.com/huggingface/speech-to-speech/tree/b36689b4ca0001ddd77228e2247d77a47800eed3) | Apache-2.0 | Pipeline separation and interruption handling; weights have separate licenses. OmniVoice weights licensing must be checked separately; do not substitute automatically. |

Selected open weight candidate: [Kenpath Svara v1](https://huggingface.co/kenpath/svara-tts-v1) and publisher's [INT4 OpenVINO port](https://huggingface.co/kenpath/svara-tts-v1-openvino-int4/tree/6fed8012d610a18e4a2f8defc7d3f3f4794a6a46) are tagged Apache-2.0; upstream Llama license/model and SNAC component obligations still apply. The model card advertises Tamil, Indian English and code-mixing, but actual output must be evaluated. Maya 2 Native is also relevant, but its [reference model card](https://huggingface.co/maya-research/maya2-native) recommends at least 12 GB GPU VRAM, beyond the owner's 6 GB; no CPU support is established. Do not bypass gated Indic Parler or IndicF5 terms. No third-party binaries or servers were installed by these references.

## Implemented native MCP tools (no file/network access)

- `freefall_prepare_voice_cue`: explicit Tamil/English/mixed-script language and named voice, normalized whole-term pronunciation aliases applied once, no recursive expansion or raw model tokens, original transcript retained. This is not automatic transliteration or synthesis.
- `freefall_review_voice_evidence`: compares a supplied ASR transcript to expected spoken text using normalized Unicode character edit distance, with explicit clipping, headroom and RMS flags against supplied hash-bound PCM measurements. The reviewer warns that ASR can be wrong and does not approve training or infer emotions. No filesystem access or outbound call.

Both tools are read-only inline planning/review. Do not globally register arbitrary external servers or trust a server's tool instructions. For a live provider, add an explicit local worker with pinned model files and approval, strict error/timeout/output checks, no silent fallback, and prove actual inference before labeling the engine available. Preserve the existing transcript, audio mix and model-control boundaries.

Focused verification: 44 tests passed and one pre-existing opt-in actual eSpeak executable test skipped (including native in-memory MCP list/call/error tests, pronunciation boundaries, nonrecursive aliasing, invalid evidence, existing narration, training gates and cinematic contracts). No Windows runtime claim. Code changes require no new mandatory dependency.

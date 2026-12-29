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

## U67 candidate validation and Windows handoff (29 Dec 2026)

### Actual reference results

- Rasa v2 Tamil reference weights generated four dry emotion-conditioned audition takes (happy, sad, angry, surprise). Independent local Whisper-small Tamil recognition had 7.55–15.09% normalized character disagreement. This is a diagnostic on one reference sentence, not human listening or a production-quality finding. The original Rasa training corpus is gated; no corpus access or new expressive TTS training is claimed.
- Svara INT4 CPU probe: 4.693 s of 24 kHz mono output, 268.636 s of generation (~57.24 real-time factor), 385 valid codec tokens; no clipping. Generation resumed once from the exact saved token prefix with the random seed reset. The independent recognizer returned extra words and 117.39% normalized character disagreement on a different, short Tamil prompt. Recognizers can make errors; this is not directly comparable to the Rasa results. **Reject Svara as default/live speech on this CPU.** Do not repeat the failed slow test or present the output as an upgrade.
- Maya2 Native official public demo: zero-GPU quota exhausted; no account or payment used. The stock reference engine recommends >=12 GB GPU VRAM and is not a verified fit for 6 GB RTX 4050. An experimental quantized community port was inspected, CPU CMake configuration succeeded, but cloud reset interrupted build and model downloads; neither completed binary, verified complete model files, generated audio, recognition, nor actual GPU compatibility survived. **No Maya2 inference result; not production-ready.** A port with smaller weights is not proof of total runtime memory fit.

### Pinned experimental candidate only

- [Maya2 Native original card](https://huggingface.co/maya-research/maya2-native): original model Apache-2.0; Mimi component CC BY 4.0 (retain attribution and review applicable obligations).
- [Community quantized files](https://huggingface.co/Harsha001/Maya2-Native-GGUF/tree/f220cb9d4b8d1ab0fc0e6524e8ec847144631382), revision `f220cb9d4b8d1ab0fc0e6524e8ec847144631382`:
  - `Maya2-Native-Q8_0_ROCMFPX.gguf`, 1,890,646,176 bytes, SHA-256 `1174205ea7b8b78c940d19d22ff3760924beb59d53ef1357e3a60b7f42bd13c7`.
  - `mmproj-Maya2-Native-Q8_0.gguf`, 838,266,368 bytes, SHA-256 `74ec2714340f82b3bc2f818ff52d2fa46a952adb4dcabed5aff66e19c119fc7b`.
- [ROCmFPX source](https://github.com/HarshaVardhan3002/ROCmFPX/tree/dc91524c25a9793ff23ea9b6686e097308205528), MIT root license, pinned source commit `dc91524c25a9793ff23ea9b6686e097308205528`. The inspected tree has a Maya2 tensor loader and decoder/codec implementation; its `llama-tts` CLI is experimental. ROCmFPX-specific quantization/backends must not be assumed compatible with NVIDIA CUDA or a generic llama.cpp executable.
- The other monolithic Q8 community card requires an additional custom patch whose usable upstream implementation was not established. Do not automatically switch to it.
- [Indic-Speak](https://huggingface.co/bodhan-ai/indic-speak) is a relevant Indic classroom/STEM/code-mixing research candidate, but gated access and licensing need account-holder acceptance. Do not bypass gates, scrape protected voice libraries, use paid credits or distill restricted outputs.

### Native Windows acceptance plan (pending actual device availability)

1. Record Windows version, driver, GPU/VRAM, available disk/RAM and toolchain. Check the pinned fork's supported Windows CPU and NVIDIA/Vulkan backend for the **exact custom tensor types**. If unsupported, stop; don't force an incompatible GPU path. Obtain separate approval for system changes requiring it. Download only the pinned artifact files; verify exact sizes and SHA-256 hashes, inspect provenance/license, compile the isolated experimental target rather than run remote installers. Confirm CLI help and supported voice/language options before synthesis.
2. Start with explicitly local CPU-only, then an explicitly compatible GPU backend if verified. Bound each run to 360 seconds, 120 output codec frames for the first probe, and 6 GB VRAM with safe headroom; record cold/warm time, peak allocated/system memory and failure reason. A max-length hit, incomplete WAV, OOM, crash, unexpected words, or silent fallback is a failed sample, not a capability. Never change the default narration engine automatically.
3. Generate dry, new audition scripts with the built-in voice (Kayal for Tamil/English if supported, Siddhant for English if supported); no microphone or reference cloning. Tamil comparison: “இன்று ஒரு புதிய செய்தி வந்துள்ளது. இதை நாமே செய்து பார்க்கலாம்.” Also separate English and Tamil-English mixed-script samples. Keep original spoken text unmodified, render without BGM, EQ, reverb or loudness effects. Record exact backend, locale, voice, prompt, seed, flags, timings, output PCM SHA-256, rate, track count, duration and peak/clipping. Verify expected output via file parsing. Test explicit cancellation and failure with no silent fallback.
4. Run independent local multilingual ASR (same recognizer and normalization across the same prompt), check no added/skipped words, then conduct blind listening for naturalness, pronunciation, emotion, stable identity and room echo. Compare same-text Rasa and other legitimately available references. Gate live conversation separately on tested streaming/time-to-first-audio, sustained generation speed, endpoint and interruption. A generated file or good ASR result alone does not pass the human quality gate.
5. Only after actual successful inference and qualified listening, implement the provider behind explicit local configuration and existing U66 voice-cue and evidence tools. Keep old provider, main branch and MGC untouched. Add mocked contract tests and real opt-in Windows inference, cancellation and resource tests before enabling. A commercial/open license review remains necessary for distribution. No paid provider or voice/model cloning is authorized by this plan.

## U69 lightweight Kuyil reference (29 Dec 2026)

[Zhagaram Labs Kuyil v1.1](https://github.com/zhagaramlabs/kuyil/tree/98df58e64af9ca84e687c7027f0b84fd324c4503) is an Apache-2.0 source release of a Tamil reading model whose weights are marked CC BY 4.0. The publisher's two built-in voices were used strictly for private synthetic auditions, not impersonation, voice cloning, corpus access or training. It is not an emotion model, and its authors explicitly caution that it was trained on literary Tamil rather than conversational Tanglish; Latin English is mapped into Tamil phones and Romanized Tamil is unsupported. No default provider, runtime dependencies, main or MGC changes.

Pinned independently verified local reference files:

- [Kuyil 1.4M](https://huggingface.co/zhagaramlabs/kuyil-1.4m/tree/c77cd90cd197cb8edfe3356c3117811c8a2ad21a) acoustic ONNX SHA-256 `0efa22aa73f08740ecb476aeb88bd754fa5040db3baaf325b6a0e7a7e249073e`, 2,517,313 bytes; separate PiVo ONNX conditioning and vocoder-step files, both verified. CPU ONNX Runtime 1.23.2.
- [Kuyil 20M](https://huggingface.co/zhagaramlabs/kuyil-20m/tree/084b8a71ac35ba47268ef9f91b321b5eda10933e) acoustic safetensors SHA-256 `876cba4771c6c236645ad86a8af33802e3063a403b2b5dc2eefc7a96baa012be`, 87,354,756 bytes, strictly loaded into the pinned acoustic model with PyTorch 2.8.0+cpu. Separate identical PiVo vocoder; no claim that 20M is exported as ONNX.
- Common PiVo conditioning SHA-256 `b184d45ce06e6d9caec94430b6e07e5f7315ecd584c5c3980290a9b5286d2998`, 282,407 bytes; vocoder step SHA-256 `6f8ea48ebadbc7b737e5999ce7393619d7aa33b5b643ff48c5ebbcc3bc62b611`, 3,001,580 bytes. Notices: PiVo Apache-2.0 and Xiph/Opus BSD. Original IndicTTS IIT Madras training-data notice reserves rights despite the mirror's CC BY 4.0 label. The [dataset card](https://huggingface.co/datasets/SPRINGLab/IndicTTS_Tamil) requires agreement to the [original IndicTTS terms](https://www.iitm.ac.in/donlab/indictts/downloads/license.pdf); the original PDF was unavailable in this check. Do not download the corpus, bundle, redistribute or train from these voices for production until applicable permissions are established. Private auditions use new original text, not the training recordings.

### Actual local results

| Reference path | Takes | Audio seconds | Full-take generation seconds | Aggregate RTF | Peak process RSS |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1.4M acoustic ONNX + separate vocoder | 7 | 25.74 | 8.03 | 0.312 | 203 MiB |
| 20M acoustic PyTorch + separate vocoder | 7 | 26.58 | 12.68 | 0.477 | 486 MiB |
| 1.4M plus explicit existing Freefall U66 pronunciation aliases | 4 | 13.71 | 6.20 | 0.452 | 198 MiB |

One shared cloud CPU thread configured for synthesis. Full-take timings, not streaming first-audio latency; slow/fast runs include text frontend. Model load after importing packages 1.263 s / 0.572 s for 1.4M / 20M. 18 complete 16 kHz mono PCM takes, no raw clipping, no audio enhancement or added room effect. For the same earlier Rasa Tamil reference sentence, independent local Whisper-small (fixed revision `536b0662742c02347bc0e980a01041f333bce120`, CPU INT8, five-beam) returned exact normalized text from both 1.4M voices and the 20M female voice. The colloquial short phrase was recognized in a more literary form (21.74% character disagreement), and mixed-script words were rendered inconsistently; several recognized words differ. A second capped greedy diagnostic truncated the same Tamil sentence for **both** sizes, so do not interpret the cap as a synthesis omission or compare unlike ASR settings. The English 1.4M sample yielded "set point" rather than "checkpoint". The U66 tool preserved the original fictional dialogue and applied explicit pronunciation aliases (e.g. Vino → வினோ); actual recognizer output recovered the name after the alias, but other mixed words remained unreliable. No naturalness rating or emotion acceptance.

**Decision:** 1.4M is worth further authorized local Tamil read-aloud/listener evaluation because the compact full-take latency and same-text intelligibility are real; 20M did not establish an advantage sufficient to justify replacing it. Neither is an approved conversational/Tanglish/English narrator, licensed production distribution, streaming provider, or ElevenLabs-equivalent. Actual speech model training still requires clean authorized data. Keep source-preserving U66 cue/evidence review, and run native listener/Windows latency, consent and licensing gates before any provider enablement. No training or deployment is implied by this reference experiment.

## U70 quality-first ZONOS3-Mini comparison (29 Dec 2026)

**Listener gate:** Kuyil failed the listening quality review despite its speed and recognizer results. It is rejected as the main voice; do not count recognizer success as human naturalness, or promote a provider without explicit audition acceptance. User's current target is natural expressive Tamil, English and Tanglish delivery, clean room sound and accurate words; speed is secondary to quality in this evaluation.

The official ZONOS2 CPU archive v0.5.2 was digest-verified, but we deliberately stopped the incomplete older 4.9 GB quant download when we found the newer [ZONOS3-Mini](https://huggingface.co/Zyphra/ZONOS3-Mini), a publisher-reported 800M-total / roughly 100M-active MoE model trained for 43 languages including Tamil. Open-source runtime [MIT source commit 9d9dfaae](https://github.com/Zyphra/ZONOS3-Mini/tree/9d9dfaae33f8b8303f22966e7b047fb976f261b2) with Apache-2.0 model weights; exact model revision `8843977b1f3340c2bd8d7082692809ad5189e33c`.

### Verified actual files and execution

- `gguf/backbone-ptq.gguf`, 663,150,624 bytes, SHA-256 `66fceb6d73a8c30bde80249e4112bb308380ab7f3384fa11c8e4048115e4ceec`.
- `gguf/zac-keep2.gguf`, 452,325,440 bytes, SHA-256 `834e5b70b88294afc3c702a478487e0664dcc6b574c16fc6167d72444aabeafd`.
- `gguf/zac.gguf` full_mr decoder, 2,199,903,264 bytes, SHA-256 `9dc8e29cb681dae320bd77329c0f7a39806ad5de6c231ad111adab1a1f6774d8`.
- `gguf/steer.gguf`, 204,960 bytes, SHA-256 `6e8e3f86e89a09801ce083b9286f43263ec696acfaff72e25aca537aa9efa90c`. Publisher-distributed preset embeddings Sravya, Chaitanya and Jett used only as built-in synthetic speech presets; no external reference audio, real-person impersonation or microphone capture. No dedicated Tamil preset ships in the inspected list, so Sravya/Chaitanya are Telugu voice presets; Tamil-listener accent review remains necessary.
- GGML exact pinned submodule `a05c9922613c6a2230dbb1d0de679519ecafb4f0` and publisher patches, native CPU AVX2 build via CMake 4.3.4/Ninja 1.13.0, actual `zonos3` and `zonos3-audio` library targets compiled. Offline test CLI compiled from same source with the optional server request-JSON prompt-dump helper removed and explicitly refused (normal `--tts` and native decoder unchanged). No server, network listener, or fake request result. Offline runner digest `b5b2ca8e5d16eb5f9640b301a97d357fbac0d84c2f77c535241949c0ea7bdff5`. Full unmodified server needs Rust textnorm; isolated Rust 1.101.0 installed and compilation paused to prioritize audio. No system/native PC changes.
- [Official Voice Studio MCP](https://github.com/Zyphra/ZONOS3-Mini/tree/9d9dfaae33f8b8303f22966e7b047fb976f261b2/studio/mcp) reviewed: status, voice/controls inventory, project, voice design, speech with word-span delivery, edits and takes. The `zonos_speak` implementation can change existing lines and stores audio in projects; shared process project state and edit/clone tools include broader file/URL scope. Do not globally register or expose it. A later Freefall adapter must bind explicit local backend, selected project, exact text, allowed preset, controls, capture/auditory review and output hashes; deny arbitrary URL/file input, clone and implicit edits. No official MCP instance started or real MCP call claimed. Official ZeroGPU demo requires an account token; no gate bypass, account or paid service used.

### Actual reference takes (shared cloud CPU, full waveform elapsed)

| Take | Decoder | Speech duration | Elapsed | Valid EOS |
| --- | --- | ---: | ---: | --- |
| Tamil Sravya baseline, clean-room control | keep2 | 2.400 s | 103.04 s | yes |
| Same Tamil Sravya, conversational + expressive controls | full_mr | 2.133 s | 61.01 s | yes |
| Tamil unconditioned, conversational + expressive controls | full_mr | 3.600 s | 68.49 s | yes |
| Excited Tamil Sravya with happy control | full_mr | 4.400 s | 116.85 s | yes |
| Tamil-English mixed script, Chaitanya preset | full_mr | 4.200 s | 71.66 s | yes |
| Excited English Jett preset | full_mr | 5.000 s | 70.79 s | yes |

Six complete actual 44.1 kHz mono PCM16 takes (21.73 s total). No PCM clipping, publisher's standard soft limiter and 3 dB headroom, no added music/reverb/EQ. The room-clean control is model conditioning, not evidence that room echo is objectively absent. Generation throughput varied widely (0.6 to 14.4 frames/s under shared cloud workloads); cold model repack and full decoding increase full-take elapsed time. These results are unsuitable for live CPU conversation as-is: do not confuse backbone token speed with playback latency. Actual user RTX4050 native GPU/driver compatibility, total memory, streaming and latency remain untested. No independent ASR or human naturalness rating yet for these takes; listener comparison and explicit approval required. The two audition WAVs contain concatenated original PCM separated by 0.6 s silence only. No production provider selected, model weights bundled, acoustic training, ElevenLabs-equivalence claim, main branch change or MGC change.

## U71: explicit acoustic adaptation preparation (29 Dec 2026)

The user identified treble weakness and liked the first EQ comparison. Six
actual U70 PCM takes were measured; four matched-loudness original/EQ pairs
were rendered, with the conversational Tamil greeting's 4.5–16 kHz to
0.4–4.5 kHz energy ratio improving from -30.65 to -26.38 dB. A refined
mastering pass separately tuned the four voices, including a bounded
high-band dynamic attenuation (0–3 dB) instead of indiscriminate treble
boost. Four V1/V2 pairs retained duration and matched loudness to within
0.03 LU, below clipping; no claim that EQ changes pronunciation, removes
actual room reverb, or changes neural weights. Human review pending for V2.

The official [ZONOS3-Mini trainer](https://github.com/Zyphra/ZONOS3_finetuning/tree/95a7cf10ccf99411d9fee6f1524b41c5d1815243)
is Apache-2.0 and uses true LoRA/full model training; its source hard-requires
CUDA/ROCm for training and CUDA for preprocessing. Publisher H100 LoRA
measurement 2.7 GiB is not verified RTX 4050 compatibility. The cloud CPU
and service-centre Windows device cannot satisfy the GPU gate now.

A new [review-only corpus preparation pilot](../scripts/zonos-training-pilot/README.md)
processed two exact pinned public SLR65 shards with 1,431 source rows.
192 native read-Tamil recordings (18.41 minutes) passed the mechanical
prefilter and independent existing Freefall preflight; 144/24/24 candidate
train/validation/test records from 27/7/9 disjoint source speakers. Exact
transcript deduplication, source and audio SHA-256, no overwrite, no
fabricated listener approval. All remain review-only: zero approved, zero
optimizer updates, zero trained checkpoint. Source license CC BY-SA 4.0,
raw speech and model weights outside Git. Genuine expressive/Tanglish data
and speaker consent/listening approval remain necessary. Rasa/IndicVoices
and a conversational sample corpus require authorized access; no bypass.
Five focused preparation tests and three existing speech-preflight tests passed; this is not acoustic fine-tuning
completion.

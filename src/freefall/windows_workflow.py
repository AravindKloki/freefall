"""Interactive Windows Start menu workflow for the existing native client.

The client retains responsibility for capture consent, target binding, action
confirmation, redaction, and emergency stop. This launcher never captures a
screen or sends input itself. It passes user text as an argument, not a shell
command, preserving quotes and Unicode.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path, PureWindowsPath

MENU = """\nFreefall for Windows (preview)
  1. Preview a task (default; no input)
  2. Guide me (no input)
  3. Act inside one open app (Background)
  4. Connection and model diagnostics
  5. Open an installed Windows app
  6. Blender: inspect, edit a project copy, or create a demo car
  7. List visible Windows app instances (local only)
  8. YouTube Shorts: create and verify local clips (no upload)
  9. Quick Shorts from a local video file
  10. Review a private YouTube upload (offline only)
  11. Edit a multi-shot cinematic timeline
  12. Render a keyframed motion-graphics scene (local only)
  13. Render an original local music score (WAV, stems, MIDI)
  14. Compare normalized structural frame exports (read-only inputs)
  15. Edit exact paragraphs in a new local DOCX copy
  16. Inspect Unreal project descriptor and Content file inventory
  17. Review and export local creative training examples
  18. Prepare an editable motion template (10 original designs)
  19. Suggest a subject-following crop (local tracking review)
  20. Detect a subject and suggest crop tracking (local review)
  21. Split at hard cuts and propose tracking per scene (local review)
  22. Isolate a foreground subject as a transparent still (local review)
  23. Validate a model-proposed creative decision (local review only)
  24. Ask a free-first model council (review only, no execution)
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


# A launched desktop app does not need the agent's owner token or provider
# credentials. Preserve only normal Windows desktop/path variables; an app
# requiring specialized license variables can be opened normally by the user.
APP_ENV_NAMES = frozenset(
    {
        "ALLUSERSPROFILE",
        "APPDATA",
        "COMMONPROGRAMFILES",
        "COMMONPROGRAMFILES(X86)",
        "COMMONPROGRAMW6432",
        "COMPUTERNAME",
        "COMSPEC",
        "HOMEDRIVE",
        "HOMEPATH",
        "LOCALAPPDATA",
        "NUMBER_OF_PROCESSORS",
        "OS",
        "PATH",
        "PATHEXT",
        "PROCESSOR_ARCHITECTURE",
        "PROGRAMDATA",
        "PROGRAMFILES",
        "PROGRAMFILES(X86)",
        "PROGRAMW6432",
        "PUBLIC",
        "SESSIONNAME",
        "SYSTEMDRIVE",
        "SYSTEMROOT",
        "TEMP",
        "TMP",
        "USERDOMAIN",
        "USERNAME",
        "USERPROFILE",
        "WINDIR",
    }
)


def desktop_app_env(env: dict[str, str]) -> dict[str, str]:
    return {key: value for key, value in env.items() if key.upper() in APP_ENV_NAMES}


def local_exe_path(raw: str) -> PureWindowsPath:
    """Accept one absolute drive-qualified EXE path, never shell syntax."""
    text = raw.strip()
    if len(text) >= 2 and text.startswith('"') and text.endswith('"'):
        text = text[1:-1]
    path = PureWindowsPath(text)
    if (
        not path.is_absolute()
        or len(path.drive) != 2
        or not path.drive[0].isascii()
        or not path.drive[0].isalpha()
        or path.drive[1] != ":"
        or path.suffix.lower() != ".exe"
        or any(ord(ch) < 32 or ch in '"<>|?*' for ch in text)
        or ":" in text[2:]
    ):
        raise ValueError("Use an absolute local .exe path, without arguments")
    return path


def open_app() -> None:
    """A separate user-approved launch; no model output becomes a command."""
    if sys.platform != "win32":
        print("Opening installed apps is available on Windows only.")
        return
    raw = input("Paste the full path of an installed, trusted .exe: ")
    try:
        path = Path(local_exe_path(raw)).resolve(strict=True)
        # Revalidate after resolving junctions/symlinks and reject directories.
        local_exe_path(str(path))
        if not path.is_file():
            raise ValueError("Not a file")
    except (ValueError, OSError):
        print("No valid local executable found. Nothing was opened.")
        return
    if input(f"Open {str(path)!r} without arguments? Type YES to continue: ").strip() != "YES":
        print("Cancelled. Nothing was opened.")
        return
    try:
        subprocess.Popen(
            [str(path)],
            shell=False,
            cwd=str(path.parent),
            env=desktop_app_env(dict(os.environ)),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0),
        )
    except (OSError, ValueError) as exc:
        print(f"Application could not start: {exc}")
        return
    # Some executables forward to an existing process or hand off to a Store
    # app. A process launch is not proof that a usable window is visible.
    print(f"Launch requested for {path.name}. Wait for its window to open.")
    print("Choose 7 to find the app's exact instance, then Background. Freefall will bind and check the target.")


def list_open_apps(client: Path) -> None:
    """Local native inventory; never share the display or contact the brain."""
    try:
        result = subprocess.run(
            [str(client), "--list-apps"],
            shell=False,
            check=False,
            stdin=subprocess.DEVNULL,
            timeout=15,
        )
    except subprocess.TimeoutExpired:
        print("App listing timed out. Nothing was captured or acted on.")
        return
    except (OSError, ValueError):
        print("Could not start the native app listing. Check the installation.")
        return
    if result.returncode:
        print("App listing was unavailable. No task was started.")


def blender_menu() -> None:
    """User-selected, fixed native Blender operations; never screen clicks."""
    from . import blender_workflow

    print("Use only a trusted Blender project. Automatic Python execution is disabled.")
    choice = (
        input(
            "1. Inspect scene   2. Translate an object in a new copy   3. Sports car   4. 1990s coupe   5. Prepare Sora coupe   6. Benchmark GLB   7. Validate vehicle packaging   8. Draw package hard points   9. Ardent GT   10. Prepare Ardent GT   11. Audit mesh quality   12. Keyframe object/camera in a new copy   13. Render a native camera clip   14. Material, lights and camera in a verified copy   15. Export selected static meshes to verified GLB   Q. Back [1]: "
        )
        .strip()
        .lower()
        or "1"
    )
    if choice not in {"1", "2", "3", "4", "5", "6", "7", "8", "9", "10", "11", "12", "13", "14", "15"}:
        return
    try:
        if choice == "8":
            from .vehicle_package_layout import create_package_drawing

            source = Path(input("Full path of the hard-point JSON: ").strip().strip('"'))
            output = Path(input("New package drawing SVG path (must not exist): ").strip().strip('"'))
            if input(f"Create a new schematic at {str(output)!r}? Type CREATE: ").strip() != "CREATE":
                print("Cancelled. Nothing was created.")
                return
            print(json.dumps(create_package_drawing(source, output), indent=2))
            return
        if choice == "7":
            from .automotive_design import validate_packaging_file

            path = Path(input("Full path of the metric packaging JSON: ").strip().strip('"'))
            print(json.dumps(validate_packaging_file(path), indent=2))
            return
        if choice == "6":
            from .glb_benchmark import benchmark_glb

            path = Path(input("Full path of the GLB file: ").strip().strip('"'))
            print(json.dumps(benchmark_glb(path), indent=2))
            return
        exe = Path(local_exe_path(input("Full path of Blender's installed blender.exe: ")))
        if choice in {"3", "4", "9"}:
            output = Path(input("New .blend output path (must not exist): ").strip().strip('"'))
            label = {"3": "sports car", "4": "1990s coupe", "9": "Ardent GT"}[choice]
            if input(f"Create an original {label} at {str(output)!r}? Type CREATE: ").strip() != "CREATE":
                print("Cancelled. No project was created.")
                return
            operation = {
                "3": blender_workflow.create_sports_car,
                "4": blender_workflow.create_oem_coupe,
                "9": blender_workflow.create_ardent_gt,
            }[choice]
            print(json.dumps(operation(exe, output), indent=2))
            return
        source = Path(input("Full path of the original .blend: ").strip().strip('"'))
        if choice == "15":
            from .blender_glb import export, read_plan

            recipe = Path(input("Local static GLB export JSON: ").strip().strip('"'))
            plan, digest = read_plan(recipe)
            original = blender_workflow._digest(blender_workflow._existing_blend(source))
            print(f"Export {len(plan['objects'])} named meshes at {plan['metres_per_unit']} metres per Blender unit.")
            output = Path(input("New GLB output path: ").strip().strip('"'))
            if input("Export the reviewed selection and verify reimport? Type EXPORT: ").strip() != "EXPORT":
                print("Cancelled. Nothing was exported.")
                return
            result = export(exe, source, recipe, output, expected_plan_sha256=digest, expected_source_sha256=original)
        elif choice == "14":
            from .blender_lookdev import create_copy, read_plan

            recipe = Path(input("Local look-development JSON: ").strip().strip('"'))
            plan, digest = read_plan(recipe)
            original = blender_workflow._digest(blender_workflow._existing_blend(source))
            print(f"Recipe: {len(plan['materials'])} whole-mesh material replacements, {len(plan['lights'])} new area lights.")
            print(f"New camera: {plan['camera'] is not None}; new world: {plan['world'] is not None}. Existing original stays unchanged.")
            output = Path(input("New look-development .blend path: ").strip().strip('"'))
            if input("Apply the reviewed recipe to a separate copy? Type CREATE: ").strip() != "CREATE":
                print("Cancelled. Nothing was edited.")
                return
            result = create_copy(exe, source, recipe, output, expected_plan_sha256=digest, expected_source_sha256=original)
        elif choice == "12":
            from .blender_animation import create_copy, read_plan

            plan_path = Path(input("Local transform keyframes JSON: ").strip().strip('"'))
            plan = read_plan(plan_path)
            output = Path(input("New animated .blend path (must not exist): ").strip().strip('"'))
            if input(f"Animate {plan['object']!r} in a separate copy? Type CREATE: ").strip() != "CREATE":
                print("Cancelled. Nothing was edited.")
                return
            result = create_copy(exe, source, plan_path, output, reviewed_plan=plan)
        elif choice == "13":
            from .blender_animation import render_clip

            camera = input("Exact camera name in the active scene: ")
            first = int(input("First source frame: "))
            last = int(input("Last source frame (90 total, 180 HD): "))
            preset = input(
                "Preset (draft/preview/landscape/vertical-preview/vertical/landscape-hd/vertical-hd): "
            ).strip()
            samples = int(input("Cycles CPU samples (4–64): "))
            ffmpeg = Path(input("Trusted installed FFmpeg path: ").strip().strip('"'))
            ffprobe = Path(input("Trusted installed FFprobe path: ").strip().strip('"'))
            output = Path(input("New output directory: ").strip().strip('"'))
            if input("Render the selected trusted Blender scene locally? Type CREATE: ").strip() != "CREATE":
                print("Cancelled. Nothing was created.")
                return
            result = render_clip(exe, source, camera, first, last, preset, samples, ffmpeg, ffprobe, output)
        elif choice == "1":
            result = blender_workflow.inspect_scene(exe, source)
        elif choice == "11":
            name = input("Exact mesh object name (blank = all active-scene meshes): ")
            result = blender_workflow.audit_mesh(exe, source, name)
        elif choice in {"5", "10"}:
            output = Path(input("New prepared .blend path (must not exist): ").strip().strip('"'))
            label = "Sora coupe" if choice == "5" else "Ardent GT"
            if input(f"Prepare a separate {label} to {str(output)!r}? Type PREPARE: ").strip() != "PREPARE":
                print("Cancelled. Nothing was edited.")
                return
            operation = blender_workflow.prepare_oem_coupe if choice == "5" else blender_workflow.prepare_ardent_gt
            result = operation(exe, source, output)
        else:
            name = input("Exact object name in the active scene: ")
            values = input("Local translation in scene units (X Y Z): ").split()
            delta = blender_workflow.validate_delta(values)
            output = Path(input("New .blend output path (must not exist): ").strip().strip('"'))
            if input(f"Save a separate verified copy to {str(output)!r}? Type COPY: ").strip() != "COPY":
                print("Cancelled. Nothing was edited.")
                return
            result = blender_workflow.translate_object_copy(exe, source, output, name, delta)
        print(json.dumps(result, indent=2))
    except (OSError, RuntimeError, ValueError, KeyError, TypeError, RecursionError) as exc:
        print(f"Blender operation stopped: {exc}")


def youtube_menu() -> None:
    from .youtube_workflow import produce, read_plan

    print("Local production only. Use trusted, rights-reviewed source files. No downloads or publication.")
    try:
        manifest = Path(input("Local JSON manifest: ").strip().strip('"'))
        plan = read_plan(manifest)
        count = "automatic splitting" if plan["auto_split"] else f"{len(plan['clips'])} clip ranges"
        print(f"Validated rights declaration and {count}.")
        ffmpeg = Path(input("Trusted installed FFmpeg path: ").strip().strip('"'))
        ffprobe = Path(input("Trusted installed FFprobe path: ").strip().strip('"'))
        output = Path(input("New output directory: ").strip().strip('"'))
        if input("Create local clips? Type CREATE to continue: ").strip() != "CREATE":
            print("Cancelled. Nothing was created.")
            return
        report = produce(manifest, output, ffmpeg, ffprobe)
        print(f"Verified {len(report['clips'])} local clips. Review the videos and review.json; nothing uploaded.")
    except (ValueError, OSError, KeyError, TypeError) as exc:
        print(f"Shorts workflow stopped: {exc}")


def quick_video_menu() -> None:
    from .youtube_workflow import produce_local_file

    print("Choose your own or licensed local video file. No download or publication.")
    try:
        source = Path(input("Absolute video file path: ").strip().strip('"'))
        output = Path(input("New output directory: ").strip().strip('"'))
        ffmpeg = Path(input("Trusted installed FFmpeg path: ").strip().strip('"'))
        ffprobe = Path(input("Trusted installed FFprobe path: ").strip().strip('"'))
        seconds = float(input("Target seconds per Short [30]: ").strip() or "30")
        title = input("Base title: ").strip()
        description = input("Description and attribution: ").strip()
        rights = input("Rights (owned/licensed/public-domain/permission): ").strip()
        note = input("Rights evidence: ").strip()
        if input("You have rights to the audio too? Type YES: ").strip() != "YES":
            print("Cancelled; audio rights not confirmed.")
            return
        kids = input("Made for kids? YES or NO: ").strip()
        synthetic = input("Contains realistic synthetic media? YES or NO: ").strip()
        scenes = input("Snap cuts to nearby scene changes? YES or NO: ").strip()
        if any(value not in ("YES", "NO") for value in (kids, synthetic, scenes)):
            print("Cancelled; explicit choices are required.")
            return
        model = input("Offline draft captions: whisper:small / whisper:turbo [none]: ").strip()
        auto_caption = None
        if model and model != "none":
            language = input("Caption language (e.g. ta, hi, en, auto) [auto]: ").strip() or "auto"
            from .media_transcription import caption_spec, check_ready

            auto_caption = caption_spec({"model": model, "language": language})
            check_ready(auto_caption)
            print("Draft timing is approximate. Review before burning or publishing.")
        if input("Create local Shorts? Type CREATE: ").strip() != "CREATE":
            print("Cancelled. Nothing was created.")
            return
        report = produce_local_file(
            source,
            output,
            ffmpeg,
            ffprobe,
            seconds=seconds,
            title=title,
            description=description,
            rights=rights,
            rights_note=note,
            audio_rights_confirmed=True,
            made_for_kids=kids == "YES",
            contains_synthetic_media=synthetic == "YES",
            scene_aware=scenes == "YES",
            auto_caption=auto_caption,
        )
        print(f"Verified {len(report['clips'])} local clips. Nothing uploaded.")
    except (ValueError, OSError, KeyError, TypeError, OverflowError) as exc:
        print(f"Quick Shorts workflow stopped: {exc}")


def youtube_upload_review_menu() -> None:
    from .youtube_upload import prepare_private_upload
    from .youtube_workflow import _unique_pairs

    print("Offline review only. No Google login, network or upload.")
    try:
        source = Path(input("Absolute verified MP4 path: ").strip().strip('"'))
        package_file = Path(input("Local publishing package JSON: ").strip().strip('"'))
        with package_file.open("rb") as stream:
            data = stream.read(65537)
        if len(data) > 65536:
            raise ValueError("Publishing package exceeds 64 KiB")
        package = json.loads(data, object_pairs_hook=_unique_pairs)
        channel = input("Selected YouTube channel ID: ").strip()
        category = input("Video category ID: ").strip()
        digest = input("Verified clip SHA-256 from review.json: ").strip()
        report = prepare_private_upload(source, package, channel, category, digest)
        print(json.dumps(report, indent=2))
        print("Review receipt only. Nothing uploaded; a real account adapter is not configured.")
    except (OSError, ValueError, TypeError, KeyError, RecursionError) as exc:
        print(f"Upload review stopped: {exc}")


def editorial_timeline_menu() -> None:
    from .editorial_timeline import read_timeline, render

    print("Local edit only: hashed, rights-reviewed shots and optional narration. Source audio is omitted.")
    try:
        manifest = Path(input("Local timeline JSON: ").strip().strip('"'))
        plan = read_timeline(manifest)
        print(f"Validated {len(plan['shots'])} shots, {plan['frames'] / plan['fps']:.2f} seconds.")
        ffmpeg = Path(input("Trusted installed FFmpeg path: ").strip().strip('"'))
        ffprobe = Path(input("Trusted installed FFprobe path: ").strip().strip('"'))
        output = Path(input("New output directory: ").strip().strip('"'))
        if input("Render the local film? Type CREATE: ").strip() != "CREATE":
            print("Cancelled. Nothing was created.")
            return
        report = render(manifest, output, ffmpeg, ffprobe)
        print(f"Verified {report['frames']} frames. Review film.mp4 and review.json. Nothing uploaded.")
    except (ValueError, OSError, KeyError, TypeError, RecursionError) as exc:
        print(f"Timeline stopped: {exc}")


def subject_tracking_menu() -> None:
    from .subject_tracking import propose

    print("Read-only tracking proposal; select a subject box on the shot's first frame.")
    try:
        manifest = Path(input("Local timeline JSON: ").strip().strip('"'))
        shot = int(input("Zero-based shot index: ").strip())
        box = [int(v) for v in input("Source-pixel box x y width height: ").split()]
        ffmpeg = Path(input("Trusted installed FFmpeg path: ").strip().strip('"'))
        ffprobe = Path(input("Trusted installed FFprobe path: ").strip().strip('"'))
        if input("Analyze only this local shot? Type TRACK: ").strip() != "TRACK":
            print("Cancelled. Nothing was created.")
            return
        report = propose(manifest, shot, box, ffmpeg, ffprobe)
        print(json.dumps(report, indent=2))
        print("Review candidate keys in a new timeline before option 11. Nothing applied or uploaded.")
    except (ValueError, OSError, KeyError, TypeError, RecursionError, RuntimeError) as exc:
        print(f"Subject tracking stopped: {exc}")


def subject_detection_menu() -> None:
    from .subject_detection import CATEGORIES, detect

    print("Local visible-object proposals only; no identity detection or camera.")
    try:
        manifest = Path(input("Local timeline JSON: ").strip().strip('"'))
        shot = int(input("Zero-based shot index: ").strip())
        category = input("Subject class (" + ", ".join(sorted(CATEGORIES)) + "): ").strip()
        model = Path(input("Pinned local YOLOX ONNX path: ").strip().strip('"'))
        ffmpeg = Path(input("Trusted installed FFmpeg path: ").strip().strip('"'))
        ffprobe = Path(input("Trusted installed FFprobe path: ").strip().strip('"'))
        follow = input("Also propose crop tracking for a unique detection? Type FOLLOW (or blank): ").strip() == "FOLLOW"
        if input("Analyze only this local shot? Type DETECT: ").strip() != "DETECT":
            print("Cancelled. Nothing was created.")
            return
        report = detect(manifest, shot, category, model, ffmpeg, ffprobe, follow=follow)
        print(json.dumps(report, indent=2))
        print("Review proposed boxes and keys before option 11. Nothing applied or uploaded.")
    except (ValueError, OSError, KeyError, TypeError, RecursionError, RuntimeError) as exc:
        print(f"Subject detection stopped: {exc}")


def scene_tracking_menu() -> None:
    from .scene_tracking import propose
    from .subject_detection import CATEGORIES

    print("Review hard-cut and fresh subject-tracking proposals. Nothing is automatically applied.")
    try:
        manifest = Path(input("Local timeline JSON: ").strip().strip('"'))
        shot = int(input("Zero-based shot index: ").strip())
        category = input("Subject class (" + ", ".join(sorted(CATEGORIES)) + "): ").strip()
        model = Path(input("Pinned local YOLOX ONNX path: ").strip().strip('"'))
        ffmpeg = Path(input("Trusted installed FFmpeg path: ").strip().strip('"'))
        ffprobe = Path(input("Trusted installed FFprobe path: ").strip().strip('"'))
        if input("Analyze this local shot and cuts? Type ANALYZE: ").strip() != "ANALYZE":
            print("Cancelled. Nothing was created.")
            return
        report = propose(manifest, shot, category, model, ffmpeg, ffprobe)
        print(json.dumps(report, indent=2))
        print("Review cuts and candidate replacement shots in a new plan before option 11.")
    except (ValueError, OSError, KeyError, TypeError, RecursionError, RuntimeError) as exc:
        print(f"Scene tracking stopped: {exc}")


def subject_mask_menu() -> None:
    from .subject_masks import isolate

    print("Single-frame transparent PNG draft only; source and timeline remain unchanged.")
    try:
        manifest = Path(input("Local timeline JSON: ").strip().strip('"'))
        shot = int(input("Zero-based shot index: ").strip())
        box_text = input("Source-pixel box x y width height (blank for auto detection): ").strip()
        if box_text:
            box = [int(v) for v in box_text.split()]
            category = detector = None
        else:
            box = None
            category = input("Subject class, e.g. car: ").strip()
            detector = Path(input("Pinned local YOLOX ONNX path: ").strip().strip('"'))
        model = Path(input("Pinned local EfficientSAM ONNX path: ").strip().strip('"'))
        exclude = input("Optional background coordinates, x y pairs separated by commas: ").strip()
        points = [[int(v) for v in pair.split()] for pair in exclude.split(",")] if exclude else []
        ffmpeg = Path(input("Trusted installed FFmpeg path: ").strip().strip('"'))
        ffprobe = Path(input("Trusted installed FFprobe path: ").strip().strip('"'))
        output = Path(input("New cutout output directory: ").strip().strip('"'))
        if input("Create only this local transparent still? Type CREATE: ").strip() != "CREATE":
            print("Cancelled. Nothing was created.")
            return
        report = isolate(manifest, shot, model, output, ffmpeg, ffprobe,
                         seed_box=box, category=category, detector_model=detector, exclude_points=points)
        print(json.dumps(report, indent=2))
        print("Review subject.png, mask.png and review.json before applying effects.")
    except (ValueError, OSError, KeyError, TypeError, RecursionError, RuntimeError) as exc:
        print(f"Subject mask stopped: {exc}")



def specialist_proposal_menu() -> None:
    from .creative_specialists import ROLES
    from .specialist_proposal import input_sha256, review

    print("Review a model proposal against the exact local input. No execution, rendering or approval.")
    try:
        role = input("Creative role (" + ", ".join(ROLES) + "): ").strip()
        prompt = Path(input("Exact local role input JSON: ").strip().strip('"'))
        pinned = input_sha256(prompt)
        print("Input SHA-256:", pinned)
        given = input("Expected input SHA-256 captured before model inference (required): ").strip()
        candidate = Path(input("Local raw model candidate JSON: ").strip().strip('"'))
        if input("Review this exact pair? Type REVIEW: ").strip() != "REVIEW":
            print("Cancelled. Nothing was changed.")
            return
        print(json.dumps(review(role, prompt, candidate, given), indent=2))
    except (ValueError, OSError, TypeError, KeyError, RecursionError) as exc:
        print(f"Proposal review stopped: {exc}")


def model_council_menu() -> None:
    from .cli import main as brain_cli
    from .config import ConfigError
    from .model_council import MAX_MEMBERS, MAX_TASK, describe_member

    print("Free-first council: local model by default. No screen, files or actions. Hosted members are optional.")
    print("Examples: ollama:qwen3:4b, chatgpt:, openrouter:openrouter/free")
    try:
        raw = input("Choose 1–4 vendor:model entries separated by commas (blank = local Ollama): ").strip()
        specs = raw.split(",") if raw else ["ollama:qwen3:4b"]
        if not 1 <= len(specs) <= MAX_MEMBERS or any(not x.strip() for x in specs):
            raise ConfigError("Choose one to four distinct members.")
        members = [describe_member(spec.strip()) for spec in specs]
        if len({member.spec for member in members}) != len(members):
            raise ConfigError("Duplicate council members.")
        task = input("Describe your task (no passwords, API keys or private details for hosted use): ").strip()
        if not task or len(task) > MAX_TASK:
            raise ConfigError("Task is empty or too long.")
        args = ["council", "--text", task]
        selected = 0
        for member in members:
            if member.route != "local":
                print(f"{member.spec}: receives your task AND other selected models' proposal/review text.")
                if member.route == "chatgpt-plan":
                    print("Requires an eligible Codex ChatGPT sign-in; account limits may apply.")
                elif member.route == "free-router":
                    print("Requires your own OpenRouter API key; free model price ceiling and quota limits apply.")
                if input("Allow this particular hosted member? Type SHARE: ").strip() != "SHARE":
                    print("Skipped hosted member.")
                    continue
                if member.route == "api-may-charge":
                    print("This API route may bill your account even if the consumer chat is free.")
                    if input("Allow API use for this member? Type ALLOW API: ").strip() != "ALLOW API":
                        print("Skipped API member. No request was made.")
                        continue
                    args.extend(["--allow-api", member.spec])
                args.extend(["--allow-hosted", member.spec])
            args.extend(["--member", member.spec])
            selected += 1
        if not selected:
            print("No authorized members selected. Nothing was sent.")
            return
        print(f"Convene {selected} selected member(s). Plans are advice; nothing will execute.")
        if input("Type PLAN to proceed: ").strip() != "PLAN":
            print("Cancelled. Nothing was sent.")
            return
        # Same process, no task text in a child command line or shell. The
        # council CLI validates endpoint/permission again before any request.
        brain_cli(args)
    except (ConfigError, ValueError, OSError) as exc:
        print(f"Council stopped: {exc}")


def motion_template_menu() -> None:
    from .motion_templates import CATALOG, CONTENT_TEMPLATES, SCENE_PREFERENCES, prepare_manifest, select_template

    print("Original native motion templates; no downloaded artwork or automatic render.")
    for key, (title, description) in CATALOG.items():
        print(f"  {key}: {title} — {description}")
    try:
        name = input("Template ID (or auto): ").strip()
        if name == "auto":
            topic = input("Content type (" + ", ".join(CONTENT_TEMPLATES) + "): ").strip()
            role = input("Scene role (" + ", ".join(SCENE_PREFERENCES) + "): ").strip()
            previous = input("Previous template ID (optional): ").strip() or None
            selection = select_template(topic, role, previous=previous)
            name = selection["template"]
            print(f"Suggested {name}: {selection['description']}")
        brief = Path(input("Local template brief JSON: ").strip().strip('"'))
        profile = input("Format (vertical / vertical-hd, default vertical-hd): ").strip() or "vertical-hd"
        font_map = input("Optional local font-map JSON (blank for default): ").strip().strip('"')
        output = Path(input("New editable scene JSON: ").strip().strip('"'))
        if input("Prepare the local template? Type CREATE: ").strip() != "CREATE":
            print("Cancelled. Nothing was created.")
            return
        report = prepare_manifest(name, brief, output, format=profile, font_map=Path(font_map) if font_map else None)
        print(f"Prepared {report['template']} with {report['layers']} layers. Review and use option 12 to render.")
    except (ValueError, OSError, KeyError, TypeError, RecursionError) as exc:
        print(f"Template preparation stopped: {exc}")


def motion_graphics_menu() -> None:
    from .motion_graphics import read_scene, render

    print("Local motion design: declarative keyframes and rights-reviewed assets; no scripts or downloads.")
    try:
        manifest = Path(input("Local motion scene JSON: ").strip().strip('"'))
        plan = read_scene(manifest)
        print(f"Validated {len(plan['layers'])} layers, {plan['frames'] / plan['fps']:.2f} seconds.")
        if plan["backdrop"]:
            print("Local moving backdrop: one source frame per output frame; playback speed may change.")
        ffmpeg = Path(input("Trusted installed FFmpeg path: ").strip().strip('"'))
        ffprobe = Path(input("Trusted installed FFprobe path: ").strip().strip('"'))
        output = Path(input("New output directory: ").strip().strip('"'))
        if input("Render the local graphics clip? Type CREATE: ").strip() != "CREATE":
            print("Cancelled. Nothing was created.")
            return
        report = render(manifest, output, ffmpeg, ffprobe)
        print(f"Verified {report['frames']} frames. Review motion.mp4 and review.json. Nothing uploaded.")
    except (ValueError, OSError, KeyError, TypeError, RecursionError) as exc:
        print(f"Motion graphics stopped: {exc}")



def music_score_menu() -> None:
    from .music_score import read_score, render

    print("Local score only: original or exact user-supplied notes; no music downloads or reference reconstruction.")
    try:
        manifest = Path(input("Local score JSON: ").strip().strip('"'))
        plan = read_score(manifest)
        print(f"Validated {plan['note_count']} notes, {len(plan['tracks'])} tracks, {plan['frames'] / plan['fps']:.2f} seconds.")
        print(f"Material declaration: {plan['origin']}. Review source rights and the final sound.")
        output = Path(input("New output directory: ").strip().strip('"'))
        if input("Render the local score? Type RENDER: ").strip() != "RENDER":
            print("Cancelled. Nothing was created.")
            return
        report = render(manifest, output, expected_sha256=plan["manifest_sha256"])
        print(f"Verified {report['samples']} samples. Review music.wav, stems, score.mid and review.json. Nothing uploaded.")
    except (ValueError, OSError, KeyError, TypeError, RecursionError) as exc:
        print(f"Music score stopped: {exc}")



def structural_review_menu() -> None:
    import csv
    from .structural_review import write_report

    print("Compare local, normalized frame-object exports. Not an analysis or safety check.")
    try:
        before = Path(input("Before export directory: ").strip().strip('"'))
        after = Path(input("After export directory: ").strip().strip('"'))
        output = Path(input("New JSON report path: ").strip().strip('"'))
        if input("Read these exports and create the new report? Type REVIEW: ").strip() != "REVIEW":
            print("Cancelled. Nothing was created.")
            return
        report = write_report(before, after, output)
        for key in ("joint_changes", "frame_changes"):
            changes = report[key]
            print(f"{key}: {changes['added_count']} added, {changes['removed_count']} removed, "
                  f"{changes['changed_count']} changed.")
        print("Review the local JSON. Export identity and completeness are user-declared.")
    except (ValueError, OSError, csv.Error, RecursionError) as exc:
        print(f"Structural export review stopped: {exc}")


def document_copy_menu() -> None:
    import zipfile
    from xml.etree import ElementTree
    from xml.parsers import expat
    from .document_copy import preview, create_copy

    print("Trusted local DOCX only. Exact single-run body paragraphs; no original edits.")
    try:
        source = Path(input("Source DOCX: ").strip().strip('"'))
        recipe = Path(input("Replacement recipe JSON: ").strip().strip('"'))
        report = preview(source, recipe)
        print(json.dumps(report, indent=2, ensure_ascii=True))
        output = Path(input("New output DOCX: ").strip().strip('"'))
        if input("Create the reviewed copy? Type EDIT: ").strip() != "EDIT":
            print("Cancelled. Nothing was created.")
            return
        result = create_copy(source, recipe, output, source_sha256=report["source_sha256"],
                             recipe_sha256=report["recipe_sha256"])
        print(f"Verified new copy SHA-256: {result['output_sha256']}. Review page layout in Word.")
    except (ValueError, OSError, RuntimeError, RecursionError, zipfile.BadZipFile,
            expat.ExpatError, ElementTree.ParseError) as exc:
        print(f"Document copy stopped: {exc}")


def game_project_menu() -> None:
    from .game_project import inspect_unreal

    print("Offline descriptor and file-size inventory only; no editor or asset contents.")
    try:
        descriptor = Path(input("Local .uproject path: ").strip().strip('"'))
        print(json.dumps(inspect_unreal(descriptor), ensure_ascii=True, indent=2))
    except (OSError, ValueError, RecursionError) as exc:
        print(f"Unreal inventory stopped: {exc}")


def creative_training_menu() -> None:
    from .creative_training import inspect, export, compile_cutter

    print("Offline human-reviewed examples only. No model training, uploads or rendering.")
    try:
        corpus = Path(input("Local creative corpus JSON: ").strip().strip('"'))
        report = inspect(corpus)
        print(json.dumps(report, ensure_ascii=True, indent=2))
        choice = input("E: export dataset, C: compile Cutter timeline, Q: return: ").strip().upper()
        if choice == "E":
            output = Path(input("Fresh dataset output directory: ").strip().strip('"'))
            if input("Export this exact reviewed data locally? Type EXPORT: ").strip() != "EXPORT":
                print("Cancelled. Nothing was created.")
                return
            export(corpus, output, report["corpus_sha256"])
            print("Dataset exported locally. No model weights trained.")
        elif choice == "C":
            ident = input("Cutter record identifier: ").strip()
            mapping = Path(input("Local reviewed asset map JSON: ").strip().strip('"'))
            output = Path(input("Fresh timeline JSON beside local assets: ").strip().strip('"'))
            if input("Compile this decision without rendering? Type COMPILE: ").strip() != "COMPILE":
                print("Cancelled. Nothing was created.")
                return
            result = compile_cutter(corpus, ident, mapping, output, report["corpus_sha256"])
            print(json.dumps(result, indent=2))
            print("Open the timeline in option 11 for separate local render review.")
    except (OSError, ValueError, RecursionError, TypeError, KeyError, RuntimeError) as exc:
        print(f"Creative training review stopped: {exc}")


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
            if choice == "5":
                open_app()
                continue
            if choice == "6":
                blender_menu()
                continue
            if choice == "7":
                list_open_apps(client)
                continue
            if choice == "8":
                youtube_menu()
                continue
            if choice == "9":
                quick_video_menu()
                continue
            if choice == "10":
                youtube_upload_review_menu()
                continue
            if choice == "11":
                editorial_timeline_menu()
                continue
            if choice == "12":
                motion_graphics_menu()
                continue
            if choice == "13":
                music_score_menu()
                continue
            if choice == "14":
                structural_review_menu()
                continue
            if choice == "15":
                document_copy_menu()
                continue
            if choice == "16":
                game_project_menu()
                continue
            if choice == "17":
                creative_training_menu()
                continue
            if choice == "18":
                motion_template_menu()
                continue
            if choice == "19":
                subject_tracking_menu()
                continue
            if choice == "20":
                subject_detection_menu()
                continue
            if choice == "21":
                scene_tracking_menu()
                continue
            if choice == "22":
                subject_mask_menu()
                continue
            if choice == "23":
                specialist_proposal_menu()
                continue
            if choice == "24":
                model_council_menu()
                continue
            if choice not in MODES:
                print("Choose 1–24 or Q.")
                continue
            mode = MODES[choice]
            if mode == "background":
                app = input("Open app executable or exact pid:PID@START from option 7 (required): ").strip()
                if not app:
                    print("No app selected. Nothing was run.")
                    continue
            else:
                app = input("Open app executable or pid:PID@START (blank = whole screen): ").strip()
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
            if code == 4:
                print("Freefall needs your answer. Review its question above, then re-enter the task with the answer.")
            elif code != 0:
                print(f"Task did not complete successfully (exit {code}). Review the client's message above.")
            # Code zero also covers a user stop. Do not claim the task succeeded.
    except (EOFError, KeyboardInterrupt):
        print("\nLeaving Freefall's menu.")
        return 0


def wait_for_verified_brain(client: Path, timeout: float = 60.0) -> int:
    """Bound the whole startup wait, including connection and handshake.

    Probes use fake backends without a task, so they cannot capture or act.
    The native client verifies owner proof. A single stalled probe cannot
    extend the advertised total wait; a conflicting owner stops immediately.
    """
    deadline = time.monotonic() + timeout
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            print("The brain did not reach verified readiness within the startup time limit.")
            return 1
        try:
            probe = subprocess.run(
                [str(client), "--fake", "--require-owner"],
                shell=False,
                check=False,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                errors="replace",
                timeout=min(5.0, remaining),
            )
        except subprocess.TimeoutExpired:
            # A fake connection may be interrupted; it never sent a frame.
            pass
        except OSError:
            print("The Windows client could not start. Check the installation.")
            return 1
        else:
            if probe.returncode == 0:
                if probe.stdout:
                    print(probe.stdout.rstrip())
                return 0
            if probe.returncode in (2, 3):
                print("The brain or client refused the readiness check. Restart Freefall.")
                return 1
        remaining = deadline - time.monotonic()
        if remaining > 0:
            time.sleep(min(0.5, remaining))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--client", type=Path, required=True, help="Path to the installed freefall-windows.exe")
    parser.add_argument("--wait-ready", action="store_true", help="Check verified brain readiness without capture")
    args = parser.parse_args(argv)
    if not args.client.is_file():
        print("Windows client missing; reinstall Freefall.", file=sys.stderr)
        return 1
    if args.wait_ready:
        return wait_for_verified_brain(args.client.resolve())
    return menu(args.client.resolve())


if __name__ == "__main__":
    raise SystemExit(main())

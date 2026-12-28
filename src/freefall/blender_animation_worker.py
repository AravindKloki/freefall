"""Fixed Blender-side animation operations, never user/model Python."""

from __future__ import annotations

import math
from pathlib import Path


def animate(plan, destination):
    import bpy

    scene = bpy.context.scene
    obj = scene.objects.get(plan["object"])
    if obj is None or obj.library is not None or obj.constraints or obj.animation_data is not None:
        raise ValueError("Choose an existing local object without animation or constraints")
    if obj.type not in {"MESH", "CAMERA", "LIGHT", "EMPTY", "CURVE"}:
        raise ValueError("Unsupported object type for initial transform animation")
    if any(not scene.frame_start <= k["frame"] <= scene.frame_end for k in plan["keys"]):
        raise ValueError("Keyframes must fit the source scene range")
    staging = Path(destination)
    if staging.is_symlink() or not staging.is_file() or staging.stat().st_size:
        raise FileExistsError("Expected empty host staging file")
    # The source file is never saved; select a predictable Euler rotation mode
    # for the one explicitly named object in the separate copy.
    obj.rotation_mode = "XYZ"
    bpy.context.preferences.edit.keyframe_new_interpolation_type = plan["interpolation"]
    for key in plan["keys"]:
        obj.location = key["location"]
        obj.rotation_euler = tuple(math.radians(x) for x in key["rotation_degrees"])
        obj.scale = key["scale"]
        for prop in ("location", "rotation_euler", "scale"):
            if not obj.keyframe_insert(data_path=prop, frame=key["frame"]):
                raise RuntimeError("Blender did not insert a requested keyframe")
    scene.frame_set(plan["keys"][0]["frame"])
    bpy.context.preferences.filepaths.save_version = 0
    if "FINISHED" not in bpy.ops.wm.save_as_mainfile(
        filepath=str(staging), copy=True, relative_remap=True, check_existing=False
    ):
        raise RuntimeError("Blender did not save the animation copy")
    return {"object": obj.name, "keys": len(plan["keys"])}


def inspect_keys(plan):
    import bpy

    scene = bpy.context.scene
    obj = scene.objects.get(plan["object"])
    if obj is None or obj.animation_data is None or obj.animation_data.action is None:
        raise RuntimeError("Reopened animation is missing")
    rows = []
    for key in plan["keys"]:
        scene.frame_set(key["frame"])
        rows.append(
            dict(
                frame=key["frame"],
                location=list(obj.location),
                rotation_degrees=[math.degrees(x) for x in obj.rotation_euler],
                scale=list(obj.scale),
            )
        )
    # Inspect an interior point too, so a static endpoint-only report does not
    # masquerade as interpolation. Host verifies linear midpoint where applicable.
    a, b = plan["keys"][:2]
    mid = (a["frame"] + b["frame"]) / 2
    whole = math.floor(mid)
    scene.frame_set(whole, subframe=mid - whole)
    return dict(
        object=obj.name,
        keys=rows,
        midpoint=dict(
            frame=mid,
            location=list(obj.location),
            rotation_degrees=[math.degrees(x) for x in obj.rotation_euler],
            scale=list(obj.scale),
        ),
    )


def render_frames(camera_name, first, last, width, height, samples, destination):
    import bpy

    scene = bpy.context.scene
    camera = scene.objects.get(camera_name)
    if camera is None or camera.type != "CAMERA":
        raise ValueError("Choose an exact camera in the active scene")
    hd = (width, height) in {(1920, 1080), (1080, 1920)}
    if not scene.frame_start <= first <= last <= scene.frame_end or not 1 <= last - first + 1 <= (180 if hd else 90):
        raise ValueError("Requested interval must fit the active scene and frame limit")
    if (width, height) not in {
        (320, 180),
        (640, 360),
        (1280, 720),
        (360, 640),
        (720, 1280),
        (1920, 1080),
        (1080, 1920),
    } or not 4 <= samples <= 64:
        raise ValueError("Invalid render preset")
    folder = Path(destination)
    if not folder.is_dir() or folder.is_symlink() or any(folder.iterdir()):
        raise ValueError("Expected an empty host-created staging directory")
    fps = scene.render.fps / scene.render.fps_base
    if hd and fps != 60:
        raise ValueError("Full-HD motion requires a native 60 fps Blender scene")
    if not math.isfinite(fps) or not 12 <= fps <= 60:
        raise ValueError("Source frame rate must be 12–60 fps")
    # Only authored transforms/rigs and non-simulation geometry are accepted
    # for this initial offline renderer. Simulation caches, compositor file
    # nodes and sequencer side effects are excluded.
    for obj in scene.objects:
        if obj.particle_systems or any(
            m.type in {"CLOTH", "FLUID", "DYNAMIC_PAINT", "SOFT_BODY", "PARTICLE_SYSTEM", "NODES", "OCEAN"}
            for m in obj.modifiers
        ):
            raise ValueError("Simulation or geometry-node project needs separate review")
    if scene.rigidbody_world is not None:
        raise ValueError("Rigid body simulation needs separate review")
    render = scene.render
    render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = samples
    # Some packaged Blender builds omit the CPU denoiser entirely.
    # Probe the actual optional Cycles feature; do not claim denoising
    # or retry an arbitrary failed render with altered settings.
    try:
        import _cycles

        denoising = getattr(_cycles, "with_openimagedenoise", False) is True
    except ImportError:
        denoising = False
    scene.cycles.use_denoising = denoising
    if denoising:
        scene.cycles.denoiser = "OPENIMAGEDENOISE"
        if hasattr(scene.cycles, "denoising_use_gpu"):
            scene.cycles.denoising_use_gpu = False
    render.use_compositing = False
    render.use_sequencer = False
    render.use_border = False
    render.use_crop_to_border = False
    render.use_stamp = False
    render.use_multiview = False
    render.use_persistent_data = False
    render.use_file_extension = True
    render.film_transparent = False
    render.resolution_x, render.resolution_y = width, height
    render.resolution_percentage = 100
    render.pixel_aspect_x = render.pixel_aspect_y = 1
    render.image_settings.file_format = "PNG"
    render.image_settings.color_mode = "RGB"
    render.image_settings.color_depth = "8"
    render.threads_mode = "FIXED"
    render.threads = 4
    total = 0
    for index, frame in enumerate(range(first, last + 1)):
        scene.frame_set(frame)
        # Override marker camera switches only for this render, never save.
        scene.camera = camera
        path = folder / f"frame-{index:04d}.png"
        render.filepath = str(path)
        if "FINISHED" not in bpy.ops.render.render(write_still=True) or not path.is_file():
            raise RuntimeError("Blender failed to render a requested frame")
        total += path.stat().st_size
        if total > 420 * 1024 * 1024:
            raise RuntimeError("Render frame disk budget exceeded")
    return dict(
        blender_version=bpy.app.version_string,
        camera=camera.name,
        first=first,
        last=last,
        width=width,
        height=height,
        fps=float(fps),
        frame_bytes=total,
        samples=samples,
        renderer="Cycles CPU",
        denoising=denoising,
        compositing=False,
        sequencer=False,
    )

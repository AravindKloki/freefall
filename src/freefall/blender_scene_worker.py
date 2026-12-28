"""Fixed Blender-side operations; invoked only in a background Blender process.

No user-supplied Python, no network access requested, no arbitrary file
operations. The host chooses the input project and fresh staging paths.
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path


def main() -> None:
    import bpy

    args = sys.argv[sys.argv.index("--") + 1 :]
    operation, result_path = args[:2]
    scene = bpy.context.scene
    if operation in {"create-car", "create-coupe", "create-ardent"} and len(args) == 3:
        staging = Path(args[2])
        if staging.is_symlink() or not staging.is_file() or staging.stat().st_size != 0:
            raise FileExistsError("Expected an empty host-created staging file")
        sys.path.insert(0, str(Path(__file__).parent))
        if operation == "create-ardent":
            from blender_ardent import create_ardent

            result = create_ardent()
        elif operation == "create-coupe":
            from blender_coupe import create_coupe

            result = create_coupe()
        else:
            from blender_car import create_car

            result = create_car()
        bpy.context.preferences.filepaths.save_version = 0
        status = bpy.ops.wm.save_as_mainfile(filepath=str(staging), check_existing=False)
        if "FINISHED" not in status:
            raise RuntimeError("Blender did not save the vehicle")
    elif operation in {"prepare-coupe", "prepare-ardent"} and len(args) == 3:
        staging = Path(args[2])
        if staging.is_symlink() or not staging.is_file() or staging.stat().st_size != 0:
            raise FileExistsError("Expected an empty host-created staging file")
        sys.path.insert(0, str(Path(__file__).parent))
        if operation == "prepare-ardent":
            from blender_ardent_prep import prepare
        else:
            from blender_vehicle_prep import prepare

        result = prepare()
        bpy.context.preferences.filepaths.save_version = 0
        status = bpy.ops.wm.save_as_mainfile(filepath=str(staging), copy=True, check_existing=False)
        if "FINISHED" not in status:
            raise RuntimeError("Blender did not save the prepared vehicle")
    elif operation in {"verify-coupe", "verify-ardent"} and len(args) == 2:
        sys.path.insert(0, str(Path(__file__).parent))
        if operation == "verify-ardent":
            from blender_ardent_prep import inspect
        else:
            from blender_vehicle_prep import inspect

        result = inspect()
    elif operation == "verify-ardent-source" and len(args) == 2:
        sys.path.insert(0, str(Path(__file__).parent))
        from blender_ardent import inspect_clearance

        result = inspect_clearance()
    elif operation == "audit-mesh" and len(args) == 3:
        sys.path.insert(0, str(Path(__file__).parent))
        from blender_mesh_audit import inspect

        result = inspect(args[2])
    elif operation in {"animate-copy", "inspect-keys", "render-frames"}:
        sys.path.insert(0, str(Path(__file__).parent))
        from blender_animation_worker import animate, inspect_keys, render_frames

        if operation == "animate-copy" and len(args) == 4:
            result = animate(json.loads(args[2]), args[3])
        elif operation == "inspect-keys" and len(args) == 3:
            result = inspect_keys(json.loads(args[2]))
        elif operation == "render-frames" and len(args) == 9:
            result = render_frames(args[2], *(int(x) for x in args[3:8]), args[8])
        else:
            raise ValueError("Invalid fixed animation operation")
    elif operation in {"lookdev-copy", "lookdev-inspect"}:
        sys.path.insert(0, str(Path(__file__).parent))
        from blender_lookdev_worker import apply, snapshot

        if operation == "lookdev-copy" and len(args) == 4:
            result = apply(json.loads(args[2]), args[3])
        elif operation == "lookdev-inspect" and len(args) == 3:
            result = snapshot(json.loads(args[2]), final=True)
        else:
            raise ValueError("Invalid fixed look-development operation")
    elif operation in {"static-glb-export", "static-glb-import"}:
        sys.path.insert(0, str(Path(__file__).parent))
        from blender_glb_worker import export_selected, import_glb

        if operation == "static-glb-export" and len(args) == 4:
            result = export_selected(json.loads(args[2]), args[3])
        elif operation == "static-glb-import" and len(args) == 3:
            result = import_glb(args[2])
        else:
            raise ValueError("Invalid static GLB operation")
    elif operation == "inspect" and len(args) == 2:
        objects = list(scene.objects)
        result = {
            "blender_version": bpy.app.version_string,
            "scene": scene.name,
            "object_count": len(objects),
            "truncated": len(objects) > 200,
            "objects": [
                {"name": obj.name, "type": obj.type, "location": list(obj.location)}
                for obj in sorted(objects, key=lambda item: item.name)[:200]
            ],
        }
    elif operation == "object" and len(args) == 3:
        obj = scene.objects.get(args[2])
        if obj is None:
            raise ValueError("The named object is not in the active scene")
        result = {"name": obj.name, "location": list(obj.location)}
    elif operation == "translate-copy" and len(args) == 7:
        object_name, output = args[2:4]
        delta = tuple(float(v) for v in args[4:])
        if any(not math.isfinite(v) or abs(v) > 10000 for v in delta):
            raise ValueError("Invalid translation")
        obj = scene.objects.get(object_name)
        if obj is None or obj.library is not None:
            raise ValueError("The named object is absent or linked from a library")
        staging = Path(output)
        if staging.is_symlink() or not staging.is_file() or staging.stat().st_size != 0:
            raise FileExistsError("Expected an empty host-created staging file")
        old = list(obj.location)
        obj.location = tuple(a + b for a, b in zip(old, delta))
        if any(not math.isfinite(value) for value in obj.location):
            raise ValueError("Resulting location is not finite")
        # Disable backups for this new staging copy. Relative remapping keeps
        # linked resources pointed at their source locations when possible.
        bpy.context.preferences.filepaths.save_version = 0
        status = bpy.ops.wm.save_as_mainfile(filepath=output, copy=True, relative_remap=True, check_existing=False)
        if "FINISHED" not in status:
            raise RuntimeError("Blender did not save the requested copy")
        result = {"name": obj.name, "before": old, "location": list(obj.location)}
    else:
        raise ValueError("Unsupported Blender operation")
    Path(result_path).write_text(json.dumps(result, allow_nan=False), encoding="utf-8")


if __name__ == "__main__":
    main()

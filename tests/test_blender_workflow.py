"""Verified Blender fixture tests; never open a real user project."""

from __future__ import annotations

import hashlib
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from freefall import blender_workflow as workflow


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class TestBlenderValidation(unittest.TestCase):
    def test_rejects_invalid_delta(self):
        for value in [(float("nan"), 0, 0), (float("inf"), 0, 0), (10001, 0, 0), (1, 2)]:
            with self.subTest(delta=value), self.assertRaises(ValueError):
                workflow.validate_delta(value)

    def test_refuses_existing_output(self):
        with tempfile.TemporaryDirectory() as td:
            target = Path(td) / "existing.blend"
            target.write_bytes(b"do not replace")
            with self.assertRaises(FileExistsError):
                workflow.new_blend_path(target)
            self.assertEqual(target.read_bytes(), b"do not replace")


@unittest.skipUnless(shutil.which("blender"), "Blender is not installed on this test machine")
class TestBlenderFixture(unittest.TestCase):
    def test_mesh_audit_detects_defects_without_saving(self):
        exe = Path(shutil.which("blender"))
        with tempfile.TemporaryDirectory() as td:
            source = Path(td) / "audit.blend"
            script = Path(td) / "fixture.py"
            script.write_text(
                "import bpy\n"
                "bpy.ops.wm.read_factory_settings(use_empty=True)\n"
                "mesh = bpy.data.meshes.new('Audit mesh')\n"
                "mesh.from_pydata([(0,0,0),(1,0,0),(0,1,0),(2,0,0),(3,0,0),(4,0,0),(5,0,0)],"
                "[(5,6)],[(0,1,2),(1,3,4)])\n"
                "mesh.update()\n"
                "uv=mesh.uv_layers.new(name='Fixture UV')\n"
                "for i in range(len(uv.data)): uv.data[i].uv=(0,0)\n"
                "obj=bpy.data.objects.new('Original',mesh)\n"
                "bpy.context.scene.collection.objects.link(obj)\n"
                "copy=obj.copy()\n"
                "copy.name='Shared'\n"
                "copy.hide_render=True\n"
                "bpy.context.scene.collection.objects.link(copy)\n"
                f"bpy.ops.wm.save_as_mainfile(filepath={str(source)!r})\n",
                encoding="utf-8",
            )
            subprocess.run(
                [
                    str(exe),
                    "--background",
                    "--factory-startup",
                    "--disable-autoexec",
                    "--python-exit-code",
                    "1",
                    "--python",
                    str(script),
                ],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                timeout=90,
            )
            before = digest(source)
            one = workflow.audit_mesh(exe, source, "Original")
            row = one["objects"][0]
            self.assertEqual(row["triangles"], 2)
            self.assertEqual(row["degenerate_triangles"], 1)
            self.assertEqual(row["loose_edges"], 1)
            self.assertEqual(row["boundary_edges"], 6)
            self.assertEqual(row["faces_without_material"], 2)
            self.assertEqual(row["uv_layers"][0]["degenerate_triangles"], 2)
            all_meshes = workflow.audit_mesh(exe, source)
            self.assertEqual(all_meshes["object_triangles"], 4)
            self.assertEqual(all_meshes["unique_mesh_triangles"], 2)
            self.assertTrue(all_meshes["objects"][1]["hidden_render"])
            with self.assertRaises(RuntimeError):
                workflow.audit_mesh(exe, source, "missing")
            self.assertEqual(digest(source), before)

    def test_create_original_car_and_reopen(self):
        exe = Path(shutil.which("blender"))
        with tempfile.TemporaryDirectory() as td:
            output = Path(td) / "original-car.blend"
            report = workflow.create_sports_car(exe, output)
            self.assertTrue(report["verified"])
            self.assertGreaterEqual(report["mesh_count"], 60)
            self.assertEqual(report["wheel_pivots"], ["Wheel_FL", "Wheel_FR", "Wheel_RL", "Wheel_RR"])
            inventory = workflow.inspect_scene(exe, output)
            self.assertIn("Body | sculpted shell", {obj["name"] for obj in inventory["objects"]})
            saved_digest = digest(output)
            with self.assertRaises(FileExistsError):
                workflow.create_sports_car(exe, output)
            self.assertEqual(digest(output), saved_digest)
            copied = Path(td) / "car-copy.blend"
            transformed = workflow.translate_object_copy(exe, output, copied, "Wheel_FL", (0, 0, 0.05))
            self.assertTrue(transformed["verified"])
            self.assertAlmostEqual(transformed["location"][2], 0.415, places=5)
            self.assertEqual(digest(output), saved_digest)

    def test_create_oem_coupe_and_reopen(self):
        exe = Path(shutil.which("blender"))
        with tempfile.TemporaryDirectory() as td:
            target = Path(td) / "coupe.blend"
            result = workflow.create_oem_coupe(exe, target)
            self.assertTrue(result["verified"])
            self.assertEqual(result["name"], "Sora 98")
            self.assertEqual(result["wheel_pivots"], ["Wheel_FL", "Wheel_FR", "Wheel_RL", "Wheel_RR"])
            inventory = workflow.inspect_scene(exe, target)
            names = {obj["name"] for obj in inventory["objects"]}
            self.assertTrue(
                {"Glass | windshield", "Glass | rear window", "Roof | stamped silver", "Brake rotor_FL"} <= names
            )
            before = digest(target)
            with self.assertRaises(FileExistsError):
                workflow.create_oem_coupe(exe, target)
            self.assertEqual(digest(target), before)
            production = Path(td) / "prepared.blend"
            prepared = workflow.prepare_oem_coupe(exe, target, production)
            self.assertTrue(prepared["verified"])
            self.assertEqual(prepared["bone_names"], ["root", "Wheel_FL", "Wheel_FR", "Wheel_RL", "Wheel_RR"])
            counts = list(prepared["lod_triangles"].values())
            self.assertTrue(counts[0] > counts[1] > counts[2])
            self.assertEqual(len(prepared["collision_proxies"]), 6)
            self.assertTrue(all(v == 0 for v in prepared["geometry_degenerates"].values()))
            self.assertTrue(all(v == 0 for v in prepared["uv_degenerates"].values()))
            self.assertGreater(prepared["wheel_pose_test"]["wheel_max_displacement_m"], 0.02)
            self.assertLess(prepared["wheel_pose_test"]["other_parts_max_displacement_m"], 1e-5)
            self.assertEqual(digest(target), before)
            with self.assertRaises(FileExistsError):
                workflow.prepare_oem_coupe(exe, target, production)

    def test_inspect_and_translate_verified_copy(self):
        exe = Path(shutil.which("blender"))
        with tempfile.TemporaryDirectory() as td:
            source = Path(td) / "fixture.blend"
            asset = Path(td) / "texture.png"
            output_folder = Path(td) / "copies"
            output_folder.mkdir()
            script = Path(td) / "create_fixture.py"
            script.write_text(
                "import bpy\n"
                "bpy.ops.wm.read_factory_settings(use_empty=True)\n"
                "bpy.ops.mesh.primitive_cube_add(location=(1,2,3))\n"
                "bpy.context.object.name='Fixture Cube'\n"
                "image=bpy.data.images.new('External Texture',1,1)\n"
                f"image.filepath_raw={str(asset)!r}\n"
                "image.file_format='PNG'\n"
                "image.save()\n"
                "image.filepath='//texture.png'\n"
                "image.use_fake_user=True\n"
                f"bpy.ops.wm.save_as_mainfile(filepath={str(source)!r})\n",
                encoding="utf-8",
            )
            subprocess.run(
                [
                    str(exe),
                    "--background",
                    "--factory-startup",
                    "--disable-autoexec",
                    "--python-exit-code",
                    "1",
                    "--python",
                    str(script),
                ],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                timeout=90,
            )
            before = digest(source)
            inventory = workflow.inspect_scene(exe, source)
            self.assertEqual(inventory["object_count"], 1)
            self.assertEqual(inventory["objects"][0]["name"], "Fixture Cube")
            self.assertEqual(inventory["objects"][0]["location"], [1.0, 2.0, 3.0])
            target = output_folder / "verified-copy.blend"
            report = workflow.translate_object_copy(exe, source, target, "Fixture Cube", (2, -1, 0))
            self.assertEqual(report["location"], [3.0, 1.0, 3.0])
            self.assertTrue(report["verified"])
            self.assertEqual(digest(source), before)
            self.assertTrue(target.is_file())
            self.assertEqual(workflow.inspect_scene(exe, target)["objects"][0]["location"], [3.0, 1.0, 3.0])
            # Moving the verified file into another folder must not break
            # relative texture paths. Inspect the real reopened file.
            path_output = Path(td) / "texture-path.txt"
            check = Path(td) / "check_texture.py"
            check.write_text(
                "import bpy\n"
                "from pathlib import Path\n"
                f"Path({str(path_output)!r}).write_text(bpy.path.abspath(bpy.data.images['External Texture'].filepath),encoding='utf-8')\n",
                encoding="utf-8",
            )
            subprocess.run(
                [
                    str(exe),
                    "--background",
                    "--factory-startup",
                    "--disable-autoexec",
                    "--python-exit-code",
                    "1",
                    str(target),
                    "--python",
                    str(check),
                ],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                timeout=90,
            )
            self.assertEqual(Path(path_output.read_text(encoding="utf-8")).resolve(), asset.resolve())
            failed = output_folder / "failed.blend"
            with self.assertRaises(RuntimeError):
                workflow.translate_object_copy(exe, source, failed, "nonexistent", (1, 0, 0))
            self.assertFalse(failed.exists())
            self.assertEqual(digest(source), before)


if __name__ == "__main__":
    unittest.main()

"""GLB metadata benchmark tests; no external asset or renderer dependency."""

import json
import struct
import tempfile
import unittest
from pathlib import Path

from freefall.glb_benchmark import benchmark_glb


def write_glb(path, data):
    payload = json.dumps(data).encode("utf-8")
    payload += b" " * (-len(payload) % 4)
    path.write_bytes(struct.pack("<4sIII4s", b"glTF", 2, 20 + len(payload), len(payload), b"JSON") + payload)


class TestGLBBenchmark(unittest.TestCase):
    def fixture(self):
        return {
            "asset": {"version": "2.0"},
            "accessors": [{"count": 6}, {"count": 4}],
            "materials": [{}],
            "images": [{"uri": "local-secret.png"}, {"bufferView": 0}],
            "buffers": [{"uri": "https://example.invalid/never-fetch.bin"}],
            "meshes": [{"primitives": [{"attributes": {"POSITION": 0, "TEXCOORD_0": 0}, "indices": 0, "material": 0}]}],
            "nodes": [{"mesh": 0}, {"mesh": 0}, {"children": [0, 1]}],
            "scenes": [{"nodes": [2]}],
        }

    def test_instance_counts_and_no_external_access(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "fixture.glb"
            write_glb(p, self.fixture())
            before = p.read_bytes()
            result = benchmark_glb(p)
            self.assertEqual(result["unique_triangles"], 2)
            self.assertEqual(result["active_scene_triangles"], 4)
            self.assertEqual(result["active_scene_primitives"], 2)
            self.assertEqual(result["active_scene_mesh_instances"], 2)
            self.assertEqual(result["external_resource_count"], 2)
            self.assertTrue(result["has_uv0"])
            self.assertEqual(p.read_bytes(), before)

    def test_rejects_cyclic_scene(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "cycle.glb"
            data = self.fixture()
            data["nodes"][0]["children"] = [2]
            write_glb(p, data)
            with self.assertRaises(ValueError):
                benchmark_glb(p)

    def test_rejects_bad_header(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "bad.glb"
            write_glb(p, self.fixture())
            p.write_bytes(p.read_bytes()[:-4])
            with self.assertRaises(ValueError):
                benchmark_glb(p)

    def test_nonindexed_strip(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "strip.glb"
            data = self.fixture()
            data["meshes"][0]["primitives"][0] = {"attributes": {"POSITION": 1}, "mode": 5}
            write_glb(p, data)
            self.assertEqual(benchmark_glb(p)["active_scene_triangles"], 4)

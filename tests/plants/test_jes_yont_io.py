"""JES export for yont.io: the dequantised terrain's node transform is baked into its vertices."""

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("PIL")

from plants.jes.yont_io import bake_terrain_transform  # noqa: E402
from plants.res.yont_io import Glb  # noqa: E402


def _terrain_glb(**node) -> Glb:
    """One terrain primitive whose positions and normals share a buffer view (stride 24)."""
    positions = np.array([[0.0, 0.0, 0.0], [1.0, 0.5, 0.0], [0.0, 0.25, -1.0]], np.float32)
    normals = np.tile(np.array([0.0, 1.0, 0.0], np.float32), (3, 1))
    interleaved = np.hstack([positions, normals]).astype(np.float32)
    glb = Glb.__new__(Glb)
    glb.doc = {
        "asset": {"version": "2.0"},
        "scenes": [{"nodes": [0]}],
        "nodes": [{"mesh": 0, "extras": {"role": "terrain"}, **node}],
        "meshes": [{"primitives": [{"attributes": {"POSITION": 0, "NORMAL": 1}}]}],
        "bufferViews": [{"buffer": 0, "byteOffset": 0, "byteLength": interleaved.nbytes, "byteStride": 24}],
        "accessors": [
            {"bufferView": 0, "byteOffset": 0, "componentType": 5126, "count": 3, "type": "VEC3"},
            {"bufferView": 0, "byteOffset": 12, "componentType": 5126, "count": 3, "type": "VEC3"},
        ],
    }
    glb.binary = bytearray(interleaved.tobytes())
    return glb


def _positions(glb: Glb) -> np.ndarray:
    accessor = glb.doc["accessors"][glb.doc["meshes"][0]["primitives"][0]["attributes"]["POSITION"]]
    view = glb.doc["bufferViews"][accessor["bufferView"]]
    assert "byteStride" not in view
    start = view["byteOffset"] + accessor.get("byteOffset", 0)
    return np.frombuffer(bytes(glb.binary[start : start + 36]), np.float32).reshape(3, 3)


def test_scale_and_translation_move_into_packed_positions():
    glb = _terrain_glb(scale=[2.0, 2.0, 2.0], translation=[10.0, 150.0, -5.0])
    bake_terrain_transform(glb)
    node = glb.doc["nodes"][0]
    assert "scale" not in node and "translation" not in node
    expected = np.array([[10.0, 150.0, -5.0], [12.0, 151.0, -5.0], [10.0, 150.5, -7.0]])
    assert np.allclose(_positions(glb), expected)
    accessor = glb.doc["accessors"][glb.doc["meshes"][0]["primitives"][0]["attributes"]["POSITION"]]
    assert accessor["min"] == [10.0, 150.0, -7.0] and accessor["max"] == [12.0, 151.0, -5.0]
    # The normals stay where they were.
    assert glb.doc["meshes"][0]["primitives"][0]["attributes"]["NORMAL"] == 1


def test_untransformed_terrain_is_left_alone():
    glb = _terrain_glb()
    bake_terrain_transform(glb)
    assert glb.doc["meshes"][0]["primitives"][0]["attributes"]["POSITION"] == 0


def test_uneven_scale_is_refused():
    with pytest.raises(ValueError, match="unevenly"):
        bake_terrain_transform(_terrain_glb(scale=[1.0, 2.0, 1.0]))

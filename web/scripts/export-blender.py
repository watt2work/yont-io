"""Run with Blender's background Python using the generated metre-scale GLB."""
import sys
from pathlib import Path

import bpy

root = Path(__file__).resolve().parents[1]
asset = root / "public" / "scenes" / "powerhouse-r1.glb"
source = root / "scenes" / "powerhouse-r1.blend"
arguments = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.context.preferences.filepaths.save_version = 0
bpy.ops.import_scene.gltf(filepath=str(asset))
bpy.context.scene.unit_settings.system = "METRIC"
bpy.context.scene.unit_settings.scale_length = 1
bpy.context.scene["site"] = "hes-a"
bpy.context.scene["revision"] = "powerhouse-r1"
bpy.context.scene["geographic_reference"] = "Atlas site anchor, local metres, GLTF +Y up"
source.parent.mkdir(exist_ok=True)
bpy.ops.wm.save_as_mainfile(filepath=str(source), compress=True)
if "--export" in arguments:
    bpy.ops.export_scene.gltf(filepath=str(asset), export_format="GLB", export_extras=True,
                              export_cameras=False, export_lights=False, export_animations=False)

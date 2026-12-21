"""Build the compact metre-scale synthetic powerhouse scene as a GLB."""
import json
import math
import struct
from pathlib import Path

document = {
    "asset": {"version": "2.0", "generator": "yont.io synthetic powerhouse"},
    "scene": 0, "scenes": [{"nodes": []}], "nodes": [], "meshes": [],
    "materials": [], "buffers": [{}], "bufferViews": [], "accessors": [],
}
binary = bytearray()


def accessor(values, kind, component, fmt):
    data = struct.pack("<" + fmt * len(values), *values)
    offset = len(binary)
    binary.extend(data)
    binary.extend(b"\0" * (-len(binary) % 4))
    view = len(document["bufferViews"])
    document["bufferViews"].append({"buffer": 0, "byteOffset": offset, "byteLength": len(data)})
    dimension = 3 if kind == "VEC3" else 1
    result = {"bufferView": view, "componentType": component, "count": len(values) // dimension, "type": kind}
    if kind == "VEC3":
        result["min"] = [min(values[i::3]) for i in range(3)]
        result["max"] = [max(values[i::3]) for i in range(3)]
    document["accessors"].append(result)
    return len(document["accessors"]) - 1


def geometry(points, faces):
    positions = []
    normals = []
    for face in faces:
        a, b, c = (points[i] for i in face)
        u, v = [b[i]-a[i] for i in range(3)], [c[i]-a[i] for i in range(3)]
        normal = [u[1]*v[2]-u[2]*v[1], u[2]*v[0]-u[0]*v[2], u[0]*v[1]-u[1]*v[0]]
        length = math.sqrt(sum(x*x for x in normal))
        for index in face:
            positions.extend(points[index])
            normals.extend(x/length for x in normal)
    return {"POSITION": accessor(positions, "VEC3", 5126, "f"), "NORMAL": accessor(normals, "VEC3", 5126, "f")}


cube = [(-.5,-.5,-.5),(.5,-.5,-.5),(.5,.5,-.5),(-.5,.5,-.5),
        (-.5,-.5,.5),(.5,-.5,.5),(.5,.5,.5),(-.5,.5,.5)]
faces = [(0,2,1),(0,3,2),(4,5,6),(4,6,7),(0,1,5),(0,5,4),
         (1,2,6),(1,6,5),(2,3,7),(2,7,6),(3,0,4),(3,4,7)]
box = geometry(cube, faces)
n = 32
cyl_points = [(math.cos(2*math.pi*i/n)*.5, y, math.sin(2*math.pi*i/n)*.5)
              for y in (-.5,.5) for i in range(n)] + [(0,-.5,0),(0,.5,0)]
cyl_faces = []
for i in range(n):
    j = (i+1) % n
    cyl_faces.extend([(i,n+i,n+j),(i,n+j,j),(2*n,i,j),(2*n+1,n+j,n+i)])
cylinder = geometry(cyl_points, cyl_faces)
palette = {
    "concrete": ([.38,.45,.50,1], .02,.87),
    "wall": ([.56,.63,.67,1], .05,.87),
    "steel": ([.23,.33,.41,1], .48,.48),
    "blue": ([.055,.32,.49,1], .28,.49),
    "teal": ([.11,.53,.48,1], .24,.43),
    "yellow": ([.95,.62,.11,1], .15,.55),
    "floor": ([.14,.20,.25,1], .04,.88),
    "glass": ([.11,.24,.31,1], .28,.37),
    "cream": ([.78,.85,.81,1], .02,.65),
    "earth": ([.20,.29,.25,1], 0,.95),
    "water": ([.06,.27,.38,1], .12,.55),
    "rubber": ([.055,.075,.09,1], .08,.8),
}
for color, metal, roughness in palette.values():
    document["materials"].append({"pbrMetallicRoughness": {"baseColorFactor": color, "metallicFactor": metal, "roughnessFactor": roughness}})

meshes = {}


def piece(name, xyz, size, paint="steel", shape="box", asset=None, *, collider=False, detail=False):
    key = (paint, shape)
    if key not in meshes:
        meshes[key] = len(document["meshes"])
        document["meshes"].append({"primitives": [{"attributes": box if shape == "box" else cylinder, "material": list(palette).index(paint)}]})
    node = {"name": name, "mesh": meshes[key], "translation": xyz, "scale": size}
    extras = {}
    if asset:
        extras["equipmentId"] = asset
    if collider:
        extras["collider"] = True
    if detail:
        extras["detail"] = True
    if extras:
        node["extras"] = extras
    document["scenes"][0]["nodes"].append(len(document["nodes"]))
    document["nodes"].append(node)


piece("Arazi", [0,-.36,0], [69,.3,58], "earth")
piece("Avlu", [0,-.16,14], [28,.23,22], "concrete")
piece("Nehir", [-21,-.18,0], [12,.15,58], "water")
piece("Salon döşemesi", [0,-.11,0], [24,.22,17], "floor")
piece("Kuzey duvarı", [0,3.8,-8.6], [24,7.6,.27], "wall")
piece("Batı duvarı", [-12,3.8,0], [.28,7.6,17], "wall")
piece("Giriş cephesi batı", [-2.8,2.35,8.52], [18.3,4.7,.28], "wall", collider=True)
piece("Giriş cephesi doğu", [10.52,2.35,8.52], [2.78,4.7,.28], "wall", collider=True)
piece("Giriş lentosu", [7.78,4.02,8.52], [2.9,1.36,.32], "steel")
piece("Sol kapı sövesi", [6.39,1.65,8.54], [.15,3.3,.39], "steel")
piece("Sağ kapı sövesi", [9.13,1.65,8.54], [.15,3.3,.39], "steel")
piece("Kapı eşiği", [7.76,.04,8.52], [2.82,.08,.43], "steel")
for x in (-9,-5,0,3):
    piece("Cephe penceresi", [x,3.22,8.69], [2.1,.68,.066], "glass", detail=True)
piece("Çatı", [0,7.55,-6], [24,.22,5], "steel")
for x in range(-10, 11, 5):
    piece("Pencere", [x,5.4,-8.44], [3.8,1.4,.05], "glass")
    piece("Kuzey kolon", [x,3.6,-8.24], [.25,7.2,.33], "steel")
    piece("Aydınlatma", [x,7.34,-5.6], [1.6,.07,.28], "cream")
for z in (7.8, 1.6, -4.6, -8.3):
    piece("Doğu kolon", [11.7,3.65,z], [.3,7.3,.35], "steel", collider=True)
    piece("Çatı kirişi", [0,7.25,z], [24,.32,.26], "steel")
piece("Köprülü vinç", [0,6.45,-3.7], [23.5,.46,.53], "yellow")
piece("Vinç arabası", [-2.1,6.15,-3.7], [1.1,.27,1.1], "steel")
for x in (-10.8,10.8):
    piece("Vinç rayı", [x,6.25,0], [.22,.21,16.5], "steel")
for x in (-10.4,10.4):
    piece("Güvenlik çizgisi", [x,.011,0], [.12,.02,15.8], "yellow")
for x in (-4,4):
    piece("Ekipman platformu", [x,.13,-2], [5.8,.25,5.5], "concrete")
    piece("Temel kauçuk yatağı", [x,.27,-2], [4.36,.06,4.36], "rubber", "cylinder")
for name,x,z,color,asset in [("Jeneratör",4,-2,"blue","generator-1"),("Türbin",-4,-2,"teal","turbine-1")]:
    piece(name, [x,.87,z], [4,1.28,4], color, "cylinder", asset)
    piece("Üst gövde", [x,1.62,z], [3.4,.34,3.4], color, "cylinder",asset)
    piece("Mil", [x,1.94,z], [1.01,.44,1.01], "steel","cylinder",asset)
    piece("Üst kapak", [x,2.17,z], [.74,.1,.74], "yellow","cylinder",asset)
    piece("Terminal kutusu", [x+1.49,1.33,z+1.03], [.66,.54,.61], "steel",asset=asset, detail=True)
    piece("Kablo kanalı", [x+2.9,.14,z+1.03], [2.05,.25,.32], "rubber",detail=True)
    for i in range(10):
        angle = 2 * math.pi * i / 10
        piece("Gövde bağlantısı", [x+math.cos(angle)*1.61,1.82,z+math.sin(angle)*1.61], [.12,.14,.12], "steel", "cylinder",asset, detail=True)
for x in (5,7):
    piece("Kontrol panosu", [x,1.05,-6.7], [1.45,2.1,.75], "cream",asset="control-1")
    piece("Kontrol ekranı", [x,1.55,-6.3], [.64,.38,.04], "glass",asset="control-1")
for x in (-8,8):
    for i in range(10):
        piece("Yaya yolu", [x,.013,7+i*.71], [.12,.025,.31], "yellow")
for i in range(11):
    piece("Avlu derzi", [-12+i*2.4,-.038,14], [.029,.021,15.7], "floor")

document["buffers"][0]["byteLength"] = len(binary)
encoded = json.dumps(document, separators=(",",":")).encode()
encoded += b" " * (-len(encoded) % 4)
blob = (struct.pack("<III", 0x46546C67, 2, 28+len(encoded)+len(binary))
        + struct.pack("<II", len(encoded), 0x4E4F534A) + encoded
        + struct.pack("<II", len(binary), 0x004E4942) + binary)
target = Path(__file__).resolve().parents[1] / "public" / "scenes"
(target / "powerhouse-r1.glb").write_bytes(blob)

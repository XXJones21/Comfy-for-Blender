"""Run in a disposable Blender 5.3 profile. See README."""

import json
import unittest
import os
import struct
import sys
import tempfile
import time
import wave
import zlib
from pathlib import Path

import bpy

argv = sys.argv[sys.argv.index("--") + 1 :]
zip_path = Path(argv[0]).resolve()
assert os.environ.get("BLENDER_USER_RESOURCES"), "Use an isolated Blender profile"
assert bpy.ops.extensions.package_install_files(
    filepath=str(zip_path), repo="user_default", enable_on_install=True
) == {"FINISHED"}

from bl_ext.user_default.comfy_studio import studio, assets  # noqa: E402
from bl_ext.user_default.comfy_studio.recipes import STARTERS, IMAGE, TEXT, MAPS, HERE  # noqa: E402

from bl_ext.user_default.comfy_studio import panel, graph as browser  # noqa: E402

# Resolve all native symbols and DLL dependencies in a clean Blender process.
host = browser.load_native()
assert host.cb_frame(0, 0, 0, 0, 0, 0) != 0
host.cb_close()

assert panel.STUDIO_PT_main.bl_label == "Comfy for Blender"
assert studio.STUDIO_OT_action.bl_label == "Comfy for Blender"
suite = unittest.defaultTestLoader.discover(
    str(Path(__file__).parent), pattern="offline.py"
)
if not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful():
    raise AssertionError("SDK checks failed")

s = studio.state()


def act(action, target=""):
    assert bpy.ops.comfy_studio.action(action=action, target=target) == {"FINISHED"}, (
        s.status
    )


def wait():
    end = time.monotonic() + 180
    while studio.runtime.busy:
        studio.pump()
        assert time.monotonic() < end, s.status
        time.sleep(0.1)
    assert not s.error, s.status
    print(s.status)


def blank(path, value=20000, side=8):
    def chunk(tag, data):
        return (
            struct.pack(">I", len(data))
            + tag
            + data
            + struct.pack(">I", zlib.crc32(tag + data))
        )

    header = struct.pack(">2I5B", side, side, 16, 0, 0, 0, 0)
    rows = (b"\0" + struct.pack(">H", value) * side) * side
    path.write_bytes(
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(rows))
        + chunk(b"IEND", b"")
    )


with tempfile.TemporaryDirectory() as tmp:
    folder = Path(tmp)
    source = str(HERE / "previews" / (IMAGE + ".png"))
    for key in STARTERS:
        act("open", key)
        for item in s.fields:
            if item.kind == "File":
                assert item.path == ""
                item.path = source
        req = studio.prepare()
        assert not req["bound"].problems()
        assert req["bound"].materialize().workflow.json
    print("Validated", len(STARTERS), "native forms")
    if "--schemas" in argv:
        from comfy_sdk.integrations import BoundModel

        schemas = Path(argv[argv.index("--schemas") + 1])
        s.backend = "router"
        for f in ("gemini_nano_banana_pro_3.json", "flux_2_pro.json"):
            model = BoundModel.from_schema(
                json.loads((schemas / f).read_text(encoding="utf-8"))
            )
            s.router = model.model
            studio.load(model, "router", model.model)
            s.fields["prompt"].text = "stone"
            req = studio.prepare()
            body, used = req["bound"].body()
            assert "stone" in json.dumps(body)
            assert all("image" not in k or not v for k, v in used.items())
        print("PASS Router schema forms and bodies")
    act("open", TEXT)
    s.fields["seed"].text = "156680208700286"
    s.fields["prompt"].text = "coastal slate"
    s.maps = {"roughness", "normal"}
    s.seamless = False
    path = folder / "workflow.json"
    assert bpy.ops.comfy_studio.export(filepath=str(path)) == {"FINISHED"}, s.status
    exported = path.read_text(encoding="utf-8")
    graph = json.loads(exported)
    assert "91" in graph and "66" in graph and "69" not in graph and "121" in graph
    assert "SeamlessTiling" not in exported and "156680208700286" in exported
    assert bpy.ops.comfy_studio.open(filepath=str(path)) == {"FINISHED"}, s.status
    act("open", IMAGE)
    assert bpy.ops.comfy_studio.action(action="run") == {"CANCELLED"}
    assert "file" in s.status
    s.maps = set(MAPS)
    s.seamless = True
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 1
    scene.render.resolution_x = scene.render.resolution_y = 32
    scene.render.image_settings.file_format = "JPEG"
    old = scene.render.filepath
    act("camera", "image")
    assert (
        scene.render.filepath == old
        and scene.render.image_settings.file_format == "JPEG"
    )
    assert Path(s.fields["image"].path).read_bytes()[:4] == b"\x89PNG"
    files = []
    for spec in studio.runtime.bound.interface.outputs:
        path = folder / (spec.name + ".png")
        blank(path)
        files.append(
            dict(
                kind="Image",
                role=spec.role,
                name=spec.name,
                path=str(path),
                provenance={"test": True},
            )
        )
    blocks = assets.ingest(files, "Test", True, 2)
    mat = blocks[0]
    assert len(blocks) == 6 and mat.asset_data
    assert mat.asset_data.description.endswith("Comfy for Blender")
    nodes = mat.node_tree.nodes
    assert nodes["Repeat"].inputs["Scale"].default_value == 2
    assert nodes["Base Color"].image.colorspace_settings.name == "sRGB"
    for label in ["Roughness", "Occlusion", "Height", "Normal"]:
        assert nodes[label].image.colorspace_settings.name == "Non-Color"
    assert nodes["Height"].image.is_float
    assert all(b.packed_file for b in blocks[1:])
    assert (
        nodes["Principled BSDF"].inputs["Normal"].links[0].from_node
        == nodes["Surface relief"]
    )
    assert (
        nodes["Surface relief"].inputs["Normal"].links[0].from_node
        == nodes["Tangent normal"]
    )
    s.selected = studio.handle(mat)
    act("apply")
    assert bpy.context.object.active_material == mat
    act("texture", "image")
    assert Path(s.fields["image"].path).is_file()
    for bad in (files + [files[0]], [dict(files[-1], path=source)]):
        try:
            assets.ingest(bad, "Bad", True)
            raise AssertionError("invalid maps accepted")
        except ValueError:
            pass
    blank(Path(files[-1]["path"]), side=4)
    try:
        assets.ingest(files, "Bad", True)
        raise AssertionError("mixed dimensions accepted")
    except ValueError:
        pass
    wav = folder / "tone.wav"
    with wave.open(str(wav), "wb") as w:
        w.setparams((1, 2, 8000, 0, "NONE", ""))
        w.writeframes(bytes(800))
    sound = assets.ingest([dict(files[0], kind="Audio", path=str(wav))], "Audio")[0]
    assert sound.packed_file
    glb = folder / "cube.glb"
    bpy.ops.export_scene.gltf(
        filepath=str(glb), export_materials="NONE", use_selection=True
    )
    objs = assets.ingest([dict(files[0], kind="Mesh", path=str(glb))], "Mesh")
    assert any(o.type == "MESH" and o.get("comfy_provenance") for o in objs)
    print(
        "PASS camera, selected texture, 5-map shader, height precision, audio, GLB, export, rejection checks"
    )
    if "--live" in argv:
        # Keep the five real save nodes and replace only inference with a fixture.
        # This checks file upload, job matching, download and packing without Tatami weights.
        from comfy_sdk.integrations import BoundWorkflow
        from bl_ext.user_default.comfy_studio.recipes import recipe

        data, _ = recipe(IMAGE, MAPS)
        ui = data["comfy_interface"]
        ui["inputs"] = [i for i in ui["inputs"] if i["type"] == "File"]
        data["prompt"] = {
            key: data["prompt"][key] for key in ["99", "69", "91", "66", "79", "82"]
        }
        for spec in ui["outputs"]:
            data["prompt"][spec["node_id"]]["inputs"]["images"] = ["99", 0]
        fixture = folder / "fixture.png"
        blank(fixture, side=64)
        wf = BoundWorkflow.from_json(data)
        wf.set("image", str(fixture))
        studio.start(
            dict(
                connection=studio.connection(),
                root=str(folder / "results"),
                bound=wf,
                settings=dict(template="fixture", title="Transport test", repeat=1),
                tatami=True,
            )
        )
        wait()
        assert not studio.runtime.pending
        assert len(list((folder / "results").glob("*/*.png"))) == 5
        test_mat = next(b for b in studio.results() if studio.handle(b) == s.selected)
        assert test_mat.node_tree.nodes["Height"].image.is_float
        print("PASS local file upload and five real named Tatami saves (fixture input)")
        act("open", "seamless_texture")
        s.fields["seed"].text = "1652409"
        s.fields["steps"].integer = 20
        s.fields[
            "prompt"
        ].text = "seamless texture, polished ocean jasper marble, elegant teal blue green mineral stone with fine golden veins, close-up flat scan, detailed"
        s.repeat = 2
        act("run")
        wait()
        assert not studio.runtime.pending
        material = next(b for b in studio.results() if studio.handle(b) == s.selected)
        assert isinstance(material, bpy.types.Material)
        record = json.loads(material["comfy_provenance"])
        print("LIVE", record["job_id"], record["inputs"])
        assert record["inputs"]["seed"] == 1652409
        act("restore")
        assert s.fields["seed"].text == "1652409"
        act("apply")
        path = str(folder / "test.blend")
        bpy.ops.wm.save_as_mainfile(filepath=path)
        name = material.name
        bpy.ops.wm.open_mainfile(filepath=path)
        material = bpy.data.materials[name]
        img = material.node_tree.nodes["Base Color"].image
        assert img.packed_file and tuple(img.size) == (512, 512)
        assert material.asset_data and material["comfy_provenance"]
        print(
            "PASS live workflow, asset, assignment, settings, packed image and provenance round trip"
        )

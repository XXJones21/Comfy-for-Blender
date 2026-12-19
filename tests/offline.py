"""SDK-level checks. No Blender, requests, inference or credentials."""

import json
import sys
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch, MagicMock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "comfy_studio"))
import engine
import link
from recipes import TEXT, IMAGE, MODELS, MAPS, WORKFLOWS, recipe
from comfy_sdk.integrations import BoundWorkflow


class Recipes(unittest.TestCase):
    def test_catalog(self):
        count = 0
        original = json.dumps(MODELS)
        for model, m in MODELS.items():
            for size in ["2k", "4k"] if m["big"] else ["2k"]:
                for seamless in (False, True):
                    bundle, seed = recipe(
                        TEXT,
                        MAPS,
                        seamless,
                        model,
                        size,
                        'stone "alpha" 123456789',
                        2**40 + 123,
                    )
                    wf = BoundWorkflow.from_json(bundle)
                    self.assertEqual(seed, 123 if m["partner"] else 2**40 + 123)
                    self.assertEqual(len(wf.interface.outputs), 6)
                    self.assertFalse(wf.problems())
                    graph = wf.materialize().workflow.json
                    self.assertNotIn("__COMFY_SURFACE_PROMPT__", json.dumps(graph))
                    self.assertIn('stone "alpha" 123456789', str(graph))
                    if not seamless or not m["seamless"]:
                        self.assertFalse(
                            any(
                                n["class_type"].startswith("SeamlessTiling")
                                for n in graph.values()
                            )
                        )
                    self.assertEqual(
                        len(
                            [
                                i
                                for i in wf.interface.inputs
                                if i.name.startswith("source_")
                            ]
                        ),
                        len(m["files"]),
                    )
                    count += 1
        self.assertEqual(count, 98)
        self.assertEqual(original, json.dumps(MODELS))

    def test_maps(self):
        for mask in range(32):
            chosen = [key for i, key in enumerate(MAPS) if mask & (1 << i)]
            for template in (TEXT, IMAGE):
                if not chosen and template == IMAGE:
                    with self.assertRaises(ValueError):
                        recipe(IMAGE, [])
                    continue
                bundle, _ = recipe(template, chosen, prompt="basalt")
                wf = BoundWorkflow.from_json(bundle)
                self.assertEqual(
                    {o.name for o in wf.interface.outputs},
                    set(chosen) | ({"texture"} if template == TEXT else set()),
                )
                wf.materialize()
                for spec in wf.interface.inputs:
                    self.assertIn(spec.node_id, bundle["prompt"])


class Spending(unittest.TestCase):
    def setUp(self):
        self.bound = BoundWorkflow.from_file(WORKFLOWS / "seamless_texture.json")
        self.result = SimpleNamespace(
            ok=True,
            catalog_checked=True,
            key_ok=True,
            partner_nodes=(),
            spends_credits=True,
            messages=lambda: [],
        )
        self.session = MagicMock()
        self.session.preflight.return_value = self.result
        self.req = dict(
            connection=engine.Connection("cloud", True, "placeholder"), bound=self.bound
        )

    def test_decline_and_confirm(self):
        with (
            patch.object(engine, "Session") as cls,
            patch.object(engine, "download") as download,
        ):
            cls.return_value.__enter__.return_value = self.session
            response = engine.execute(self.req, print, threading.Event())
            self.assertIn("approval", response)
            self.assertFalse(cls.call_args.kwargs["allow_spend"])
            self.session.submit.assert_not_called()
            self.session.submit.return_value.refresh.return_value.status = "succeeded"
            engine.execute(self.req, print, threading.Event(), response["approval"])
            self.assertTrue(cls.call_args.kwargs["allow_spend"])
            self.session.submit.assert_called_once_with(self.bound, api_key=None)
            download.assert_called_once()

    def test_catalog_and_key_required(self):
        self.result.catalog_checked = False
        with self.assertRaises(ValueError):
            engine.check(self.session, self.req)
        self.result.catalog_checked = True
        self.result.key_ok = None
        with self.assertRaises(ValueError):
            engine.check(self.session, self.req)

    def test_local_partner(self):
        self.req["connection"] = engine.Connection("local", True)
        self.result.partner_nodes = ("Partner",)
        with self.assertRaises(ValueError):
            engine.check(self.session, self.req)
        self.req["connection"].key = "placeholder"
        self.assertTrue(engine.check(self.session, self.req)[0])
        self.result.partner_nodes = ()
        self.result.spends_credits = False
        self.assertEqual(engine.check(self.session, self.req), ("", False))

    def test_router_and_deployment(self):
        self.req.update(
            connection=engine.Connection("router", True, "placeholder"),
            bound=MagicMock(model="example"),
        )
        with patch.object(engine, "Session") as cls:
            self.assertIn(
                "approval", engine.execute(self.req, print, threading.Event())
            )
            cls.return_value.__enter__.return_value.run.assert_not_called()
        with self.assertRaises(ValueError):
            engine.Connection("deployment", True, url="https://example.com").remote()
        with self.assertRaises(ValueError):
            engine.Connection(
                "deployment", True, "placeholder", url="http://example.com"
            ).remote()
        with self.assertRaises(ValueError):
            engine.Connection("cloud", False, "placeholder").remote()


class Bridge(unittest.TestCase):
    def setUp(self):
        self.bound = BoundWorkflow.from_file(WORKFLOWS / "seamless_texture.json")
        self.bound.set("seed", 1234)
        self.result = link.snapshot(self.bound, "Quick texture")
        self.result["workflow"] = {"nodes": [{"id": 6, "pos": [120, 340]}], "links": []}

    def test_preserve_edits(self):
        self.result["prompt"]["3"]["inputs"]["steps"] = 12
        self.result["prompt"]["6"]["inputs"]["text"] = "Moss"
        wf, canvas = link.receive(self.bound, self.result)
        self.assertEqual(wf.get("steps"), 12)
        self.assertEqual(wf.get("prompt"), "Moss")
        self.assertEqual(wf.get("seed"), 1234)
        self.assertEqual(wf.interface.output("albedo").role, "base_color")
        self.assertEqual(canvas["nodes"][0]["pos"], [120, 340])
        self.assertEqual(self.bound.get("steps"), 20)

    def test_missing_or_rewired_bindings(self):
        graph = self.result["prompt"]
        graph["6"]["inputs"]["text"] = ["4", 0]
        with self.assertRaisesRegex(ValueError, "wired"):
            link.receive(self.bound, self.result)
        del graph["9"]
        with self.assertRaisesRegex(ValueError, "albedo"):
            link.receive(self.bound, self.result)

    def test_only_basename_in_handoff(self):
        wf = BoundWorkflow.from_file(WORKFLOWS / "texture_upscale.json")
        wf.set("image", "/private/example-folder/texture.png")
        sent = link.snapshot(wf, "Test")
        self.assertNotIn("example-folder", json.dumps(sent))
        self.assertEqual(sent["prompt"]["30"]["inputs"]["image"], "texture.png")

    def test_refuse_remote_and_missing_service(self):
        with patch.object(link, "discover_local", return_value=None):
            with self.assertRaisesRegex(ValueError, "Start"):
                link.frontend()
        for url in [
            "https://example.com",
            "http://a@127.0.0.1:8188",
            "file:///tmp/file",
        ]:
            with patch.object(
                link, "discover_local", return_value=SimpleNamespace(comfyui_url=url)
            ):
                with self.assertRaisesRegex(ValueError, "local"):
                    link.frontend()

    def test_seed_precision(self):
        self.bound.set("seed", 2**53 + 1)
        with self.assertRaisesRegex(ValueError, "too large"):
            link.snapshot(self.bound, "Test")

    def test_tatami_recipe_bindings(self):
        for key, preset in MODELS.items():
            for size in ["2k", "4k"] if preset["big"] else ["2k"]:
                bundle, _ = recipe(
                    TEXT, MAPS, model=key, size=size, prompt="Granite", seed=456
                )
                bound = BoundWorkflow.from_json(
                    link.expose_source(bundle, preset[size])
                )
                self.assertIn("Granite", bound.get("prompt"))
                self.assertEqual(bound.get("seed"), 456)
                self.assertFalse(bound.problems())


class Exchange(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        sys.path.insert(
            0, str(Path(__file__).resolve().parents[1] / "comfy_blender_bridge")
        )
        try:
            import exchange
        finally:
            sys.path.pop(0)
        self.server = exchange
        self.addCleanup(exchange.sessions.clear)

    async def send(self, op, origin=None, **fields):
        request = MagicMock(
            remote="127.0.0.1",
            scheme="http",
            host="127.0.0.1:8188",
            content_type="application/json",
            content_length=128,
            headers={"Origin": origin} if origin else {},
        )
        request.clone.return_value.json = AsyncMock(return_value=dict(op=op, **fields))
        response = await self.server.exchange(request)
        return json.loads(response.body)

    async def test_private_one_time_handoff(self):
        web = self.server.web
        payload = dict(prompt={"3": {}})
        origin = "http://127.0.0.1:8188"
        with self.assertRaises(web.HTTPForbidden):
            await self.send("open", origin, data=payload)
        keys = await self.send("open", data=payload)
        key = keys["key"]
        with self.assertRaises(web.HTTPForbidden):
            await self.send("read", "https://example.com", key=key)
        self.assertEqual(await self.send("read", origin, key=key), dict(data=payload))
        with self.assertRaises(web.HTTPForbidden):
            await self.send("read", origin, key=key)
        result = dict(workflow={}, prompt={"3": {}})
        await self.send("send", origin, key=key, data=result)
        with self.assertRaises(web.HTTPForbidden):
            await self.send("poll", key=key)
        self.assertEqual((await self.send("poll", **keys))["data"], result)
        with self.assertRaises(web.HTTPGone):
            await self.send("poll", **keys)

    async def test_absent_browser_does_not_create_session(self):
        with self.assertRaises(self.server.web.HTTPConflict):
            await self.send("open", data=dict(prompt={}), token="unavailable")
        self.assertFalse(self.server.sessions)

    async def test_idle_expiry(self):
        keys = await self.send("open", data=dict(prompt={}))
        self.server.sessions[keys["key"]]["seen"] -= 91
        with self.assertRaises(self.server.web.HTTPGone):
            await self.send("read", key=keys["key"])
        self.assertFalse(self.server.sessions)


if __name__ == "__main__":
    unittest.main()

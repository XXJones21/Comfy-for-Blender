"""SDK-level checks. No Blender, requests, inference or credentials."""

import json
import sys
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch, MagicMock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "comfy_studio"))
import engine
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


if __name__ == "__main__":
    unittest.main()

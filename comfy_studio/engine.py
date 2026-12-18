"""Network operations run on the SDK worker. Never access Blender state here."""

import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

from comfy_sdk.integrations import Backend, Session, discover_local, start_proxy


@dataclass
class Connection:
    kind: str
    online: bool
    key: str = field(default="", repr=False)
    project: str = ""
    url: str = ""

    def remote(self):
        if not self.online:
            raise ValueError(
                "Enable Allow Online Access in Blender Preferences → System."
            )
        if self.kind == "router":
            return Backend.router(api_key=self.key or None)
        if self.kind == "deployment":
            url = urlsplit(self.url)
            if (
                url.scheme != "https"
                or not url.hostname
                or url.username
                or url.query
                or url.fragment
            ):
                raise ValueError(
                    "Enter a trusted HTTPS deployment URL without credentials or query."
                )
            if not self.key:
                raise ValueError("Enter the deployment's own key.")
            return Backend.deployment(
                self.url,
                api_key=self.key,
                api_key_env=None,
                project_id=self.project or None,
            )
        if self.kind != "cloud":
            raise ValueError("Unknown service.")
        return Backend.cloud(api_key=self.key or None, project_id=self.project or None)


def schema(connection, name):
    with Session(connection.remote(), allow_spend=False) as session:
        return session.bind_model(name)


def check_models(catalog, bound):
    missing = []
    graph = bound.workflow.json
    for spec in bound.interface.inputs:
        if spec.type != "Model":
            continue
        info = catalog.nodes[graph[spec.node_id]["class_type"]].get("input", {})
        definition = info.get("required", {}).get(spec.input) or info.get(
            "optional", {}
        ).get(spec.input)
        if not definition:
            continue
        choices = definition[0]
        if choices == "COMBO" and len(definition) > 1:
            choices = definition[1].get("options")
        if isinstance(choices, list) and bound.get(spec.name) not in choices:
            missing.append(str(bound.get(spec.name)))
    if missing:
        raise ValueError("Missing local models: " + ", ".join(dict.fromkeys(missing)))


def check(session, request):
    conn, bound = request["connection"], request["bound"]
    if conn.kind == "router":
        bound.validate()
        return ("Comfy Router • " + bound.model, False)
    result = session.preflight(bound)
    if not result.ok or not result.catalog_checked:
        raise ValueError(" ".join(result.messages()) or "Cannot verify node catalog.")
    if conn.kind != "local" and result.key_ok is not True:
        raise ValueError("Could not verify the service key.")
    if conn.kind == "local":
        check_models(session.catalog(), bound)
    partner = bool(result.partner_nodes) or request.get("partner", False)
    if partner and not conn.online:
        raise ValueError("Partner Nodes require Allow Online Access.")
    if partner and conn.kind == "local" and not conn.key:
        raise ValueError(
            "Enter a Comfy key for local Partner Nodes. Only use a trusted local server."
        )
    reason = ""
    if result.spends_credits is not False or partner:
        reason = {"cloud": "Comfy Cloud", "local": "Desktop", "deployment": conn.url}[
            conn.kind
        ]
        if partner:
            reason += " • Partner Nodes " + ", ".join(result.partner_nodes)
    return reason, partner


def download(job, request, report):
    folder = Path(request["root"]) / (
        time.strftime("%Y%m%d-%H%M%S-") + uuid4().hex[:10]
    )
    folder.mkdir(parents=True, exist_ok=False)
    files = []
    groups = job.outputs_by_name()
    for spec in job.interface.outputs:
        items = groups.get(spec.name, [])
        if not items and request.get("tatami"):
            raise ValueError("Missing Tatami output: " + spec.name)
        for output in items:
            if spec.kind not in {"Image", "Audio", "Mesh", "Text", "Video"}:
                continue
            suffix = Path(output.name).suffix.lower()
            if suffix not in {
                ".png",
                ".webp",
                ".jpg",
                ".jpeg",
                ".wav",
                ".mp3",
                ".ogg",
                ".flac",
                ".glb",
                ".mp4",
                ".txt",
                ".exr",
            }:
                suffix = {
                    "image/jpeg": ".jpg",
                    "image/webp": ".webp",
                    "audio/flac": ".flac",
                    "audio/mpeg": ".mp3",
                }.get(
                    output.content_type,
                    {
                        "Image": ".png",
                        "Audio": ".wav",
                        "Mesh": ".glb",
                        "Text": ".txt",
                        "Video": ".mp4",
                    }[spec.kind],
                )
            path = folder / (str(len(files) + 1).zfill(2) + suffix)
            report("Downloading " + spec.name, 0.95)
            output.to_file(path)
            record = job.provenance(spec.name)
            record["studio"] = request["settings"]
            files.append(
                dict(
                    name=spec.name,
                    role=spec.role,
                    kind=spec.kind,
                    path=str(path),
                    provenance=record,
                )
            )
    if not files:
        raise ValueError("No supported named outputs were returned.")
    (folder / "results.json").write_text(json.dumps(files, indent=2))
    return dict(files=files)


def execute(request, report, stop, approved=None):
    """Recheck the same bound graph after explicit approval. Free runs use the SDK guard."""
    conn, bound = request["connection"], request["bound"]
    proxy = None
    try:
        if conn.kind == "local":
            install = discover_local()
            if not install:
                raise ValueError(
                    "Start Comfy Desktop or ComfyUI on port 8188 and retry."
                )
            if urlsplit(install.comfyui_url).hostname not in {
                "localhost",
                "127.0.0.1",
                "::1",
            }:
                raise ValueError("Desktop requires a local ComfyUI instance.")
            proxy = start_proxy(install.comfyui_url)
            backend = proxy.backend()
        else:
            backend = conn.remote()
        with Session(backend, allow_spend=approved is not None) as session:
            report("Checking inputs and service", 0.04)
            reason, partner = check(session, request)
            if stop.is_set():
                raise RuntimeError("Stopped before submission.")
            if reason and reason != approved:
                return dict(approval=reason)
            if approved and reason != approved:
                raise ValueError("Cost classification changed. Check again.")
            if conn.kind == "router":
                report("Running Router model", 0.2)
                return download(session.run(bound), request, report)
            key = None
            if partner:
                key = conn.key if conn.kind == "local" else backend.resolve_key()
            report("Uploading and submitting", 0.08)
            job = session.submit(bound, api_key=key)
            started = time.monotonic()
            canceled = False
            while job.refresh().status not in (
                "succeeded",
                "canceled",
                "failed",
                "expired",
            ):
                if stop.is_set() and not canceled:
                    job.cancel()
                    canceled = True
                elapsed = int(time.monotonic() - started)
                if elapsed > 7200:
                    raise TimeoutError(
                        f"Stopped polling {job.id}. Check the backend for its status."
                    )
                progress = job.job.progress
                value = (progress.value or 0) if progress else 0
                report(
                    ("Cancel requested" if canceled else job.status.title())
                    + f" • {elapsed}s",
                    max(0.1, min(value, 0.94)),
                )
                time.sleep(1)
            job.result()
            return download(job, request, report)
    finally:
        if proxy is not None:
            proxy.stop()

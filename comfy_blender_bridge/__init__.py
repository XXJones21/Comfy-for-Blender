"""ComfyUI custom node package. No inference nodes or job submission routes."""

from server import PromptServer
from .exchange import exchange

WEB_DIRECTORY = "./web"
NODE_CLASS_MAPPINGS = {}
NODE_DISPLAY_NAME_MAPPINGS = {}

PromptServer.instance.routes.post("/comfy-blender/v1")(exchange)
__all__ = ["WEB_DIRECTORY", "NODE_CLASS_MAPPINGS", "NODE_DISPLAY_NAME_MAPPINGS"]

# Comfy for Blender workflow bridge

Version 0.3.0 connects Blender 5.3 to the ComfyUI graph editor in your default browser. The two apps must be on the same machine. You can edit and return a graph without running it.

## One-time setup

1. Install **comfy_studio-0.3.0.zip** in Blender via **Edit → Preferences → Get Extensions → Install from Disk**. Enable **Comfy for Blender**. Restart Blender after updating.
2. Quit the local ComfyUI server. Extract **comfy_blender_bridge-0.3.0.zip** into the active installation’s `ComfyUI/custom_nodes/`. Check for `custom_nodes/comfy_blender_bridge/__init__.py`, `exchange.py` and `web/bridge.js` in that package. Avoid a second nested folder. No pip install is required.
3. Start that installation in Comfy Desktop or run ComfyUI locally with custom nodes enabled. Use a trusted local server with the workflow's node types installed. The bridge adds no inference nodes.

## First round trip

1. In Blender, press **N** over the 3D View. Under **Comfy**, select **Desktop** and **Home → SD 1.5 • Quick Texture**. Enter a short prompt.
2. On **Run**, click **Open in ComfyUI**. Look for a new **Blender** workflow tab in the browser. If the template gallery appears, press **Esc**. The **Open Local ComfyUI** shortcut on Home opens an ordinary session without a return link.
3. Change the positive prompt, set KSampler steps to 8, and drag the prompt node up. Click **Send to Blender** at the bottom of the page. The normal ComfyUI **Run** button separately submits a job and bypasses Blender's checks.
4. Switch back to Blender. Under **Run** check for **Edited in ComfyUI**, the new prompt and 8 steps. To try another edit, click **Open in ComfyUI** again. Check that the node stayed in its new position. Send back or disconnect.
5. Use **Save Editable Workflow** before closing Blender or switching workflows. Restore that JSON with **Home → Open Workflow JSON**. A saved .blend keeps packed results but does not keep the live editor session.
6. To generate locally, install `v1-5-pruned-emaonly-fp16.safetensors` in ComfyUI's checkpoints folder. Review the selected service and click **Run** in Blender. Select a UV-mapped mesh in Object Mode and use **Assets → Assign to Active Mesh** to preview the new material.

## What travels

- **Open Workflow JSON** reads a ComfyUI API export with a Save node, a portable `comfy_interface` bundle or a Blender editable workflow. For a plain ComfyUI canvas file, first export API format from ComfyUI. An API-only graph gets a new layout on first open.
- **Send to Blender** returns the executable prompt and editable canvas. The original input widgets and output roles remain bound to the same node IDs. You may change other nodes and links. New widgets do not automatically become Blender controls. Keep bound nodes active and their exposed inputs as widgets. Undo a conflicting change and resend.
- **Save Editable Workflow** combines the current API prompt, interface and `blender_canvas` in a Blender JSON bundle. **Save API Graph** exports just the executable prompt. On reopen Blender updates bound widgets with current values. A random seed is resolved for the handoff.
- **Text to Material** and **Image to Material** return as editable graphs. The chosen branches, source model and expanded prompt are already in the graph. Start again from Home to regenerate a different recipe.
- The handoff sends graph data, including prompt text and file names. It does not send Blender credentials or upload media. Choose local files again after receiving. Review custom node fields and embedded data before sharing. Router models have no editable graph. The editor always uses local ComfyUI, even if another execution service is selected.

## If the link stops working

- **No button** — Start from **Open in ComfyUI** in Blender. Check that the companion is installed on the running server and that its frontend extension is enabled. Restart ComfyUI after installation and refresh the browser cache before opening a fresh link.
- **Wrong tab** — Return to the linked Blender workflow in the same browser tab. Only that workflow can send back. Each link accepts one return. Refreshing the page loses the link.
- **Cancelled, expired or closed** — Click **Disconnect Editor** in Blender to keep the original form. Closing a browser tab alone may leave Blender waiting. Save unsent changes in ComfyUI first. Open a new link from Blender.
- **Missing nodes or models** — Install the required nodes on this server. For example, ComfyUI’s offline mode disables the GeminiNanoBanana3 partner node needed by Restyle Scene. Review loader selections and available weights before running. Sending a graph does not check model availability or execute it.

## How it works

The SDK discovers the local frontend URL. Blender uses a worker for a short-lived exchange with the companion at `/api/comfy-blender/v1`. A random link key travels in the browser URL fragment and is removed by the [ComfyUI extension](https://docs.comfy.org/custom-nodes/js/javascript_overview). A separate key stays in Blender for polling and closing. The server accepts loopback requests and checks browser origins. The exchange holds up to eight sessions in memory, with an 8 MiB request limit, a 30-minute lifetime and a 90-second idle timeout between Blender polls. The frontend can separately retain tabs and workflows through its normal storage.

The frontend waits for tab restoration, loads API JSON or the saved canvas, then uses `graphToPrompt` on send. Blender validates the returned graph against the original interface and updates the form on its main thread. Spend approval and execution go through the existing Blender controls. Only use workflows and frontend extensions you trust.

## Future embedding

Unreal's SComfyGraph.cpp constructs an SWebBrowser backed by IWebBrowserWindow. Blender's [Area API](https://docs.blender.org/api/current/bpy.types.Area.html) selects among existing editor types. On the tested 5.3.1 installation there is no browser in the Area type list and no HTML or web-view widget on UILayout. The file browser is a file picker. The SDK handles job execution and has no HTML renderer.

Check a target Blender build in its Python console with these expressions.

```python
import bpy
print(bpy.types.Area.bl_rna.properties["type"].enum_items.keys())
print([name for name in dir(bpy.types.UILayout) if "web" in name or "html" in name])
```

## Window options

| Option | User experience | Work and risks |
| --- | --- | --- |
| Default browser and handoff | Portable and easy to debug, with separate windows | Frontend extension, graph exchange and matching the right Blender session |
| Mac companion | Launch a separate native [WKWebView](https://developer.apple.com/documentation/webkit/wkwebview) window alongside Blender | Helper lifetime, signing and packaging, file dialogs, navigation and frontend compatibility |
| Interactive view inside a Blender area | A graph next to the model inside a split viewport | Host a browser in a separate process. Use [CEF off-screen rendering](https://github.com/chromiumembedded/cef/blob/master/include/cef_render_handler.h) to transfer frames to a GPU texture and a [Blender draw handler](https://docs.blender.org/api/current/bpy.types.Space.html) to display them. Route keyboard, pointer and focus events back to the browser. |

A draw handler overlays an existing space. A new native editor type would require deeper integration with Blender. For a docked prototype, measure pan and zoom latency with a real Tatami graph on Retina at two scales. Test resize, shortcuts, clipboard, text composition, drag and drop, popups, multi-window focus, file reload and helper crashes. Budget separately for browser updates, per-platform binaries and signing.

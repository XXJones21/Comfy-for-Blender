# Windows x64 preview

This build targets Blender 5.3 x64 on Windows 10 or 11 with Intel or AMD processors. The extension was cross-compiled and its ZIP validated on macOS. Testing Blender and WebView2 together on Windows is still pending. Windows ARM64 and Linux builds are outside this preview.

## Install

1. Install Blender 5.3 x64. For the integrated graph, install or update the [Microsoft Edge WebView2 Evergreen Runtime](https://developer.microsoft.com/en-us/microsoft-edge/webview2/#download). The ZIP includes the x64 loader. The runtime comes from Microsoft.
2. Extract the [Windows x64 download](https://github.com/XXJones21/Comfy-for-blender/releases/download/v0.6.0/Comfy-for-Blender-0.6.0-Windows-x64.zip) once. In Blender, choose **Edit → Preferences → Get Extensions → Install from Disk**. Select the inner **comfy_studio-0.6.0-windows-x64.zip** and enable **Comfy for Blender**. Keep the inner ZIP intact. Blender supplies Python and the package includes its libraries.
3. To edit workflows, copy the included **comfy_blender_bridge** folder into the active ComfyUI installation’s `custom_nodes` folder. In a portable installation, check for `ComfyUI_windows_portable\ComfyUI\custom_nodes\comfy_blender_bridge\__init__.py`. The companion is unchanged from 0.5.0. Restart ComfyUI after a fresh installation. Restart Blender after an upgrade.
4. In a 3D View, press **N**. Choose **Comfy → Home → SD 1.5 • Quick Texture → Dock Graph**. Drag the shared divider. To use a different area, choose **Editor Type → General → ComfyUI** there instead. See the [editor guide](frontend.md) for workflow storage and the browser fallback.

## Verify the Windows build

For the optional checks, use a source checkout. Place the inner **comfy_studio-0.6.0-windows-x64.zip** in a `dist` folder at the repository root or [build it yourself](../CONTRIBUTING.md#build-and-check). Open PowerShell in the repository root and run the commands below. Leave Blender in front during the test. If Blender is elsewhere, set the BLENDER environment variable to its full executable path first.

~~~powershell
.\tests\verify_windows.cmd
~~~

The script launches Blender using a fresh profile in the temporary directory. It checks the packaged extension against a tiny loopback web page. It splits the viewport, drags the divider, checks the page width, switches editors, sends a command, verifies read-only mode and resumes the same page. It needs no running ComfyUI, Python installation, model or account. Look for **PASS browser host win32**. The script prints the log location. The test profile can be deleted after Blender exits.

For a second check, start a trusted, idle local ComfyUI on port 8188 with the companion and the Quick Texture node types available. Run the following in the same directory.

~~~powershell
.\tests\verify_windows.cmd live
~~~

The second check opens Quick Texture three times, changes the prompt from Blender and sends it back from the real ComfyUI page. It checks the returned values, editor count, queue, history and saved workflow list. It never queues generation. Manual checks still matter.

- Edit a prompt using the keyboard inside the page. Drag a node, use **Send to Blender**, then **Edit Graph**. Check the node position and confirm that exactly one linked Blender tab remains. A separate initial **Unsaved Workflow** can appear.
- Try display scaling at 100% and 150%. Move the window between monitors, resize the area, hide the graph and verify that Blender shortcuts work again in the 3D View.
- Try the globe icon for **Open in Browser** if WebView2 is unavailable. For a blank view, check the runtime, restart Blender, and confirm that the selected ComfyUI installation loaded the companion. WebView2 uses an InPrivate controller under `%LOCALAPPDATA%\ComfyForBlender.WebView2`.

When reporting a failure, include Blender and Windows versions, WebView2 version, display scaling, which check failed and the relevant log excerpt. Remove personal paths and workflow contents first.

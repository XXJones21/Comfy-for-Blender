// Isolated Chromium, actual ComfyUI. The single-use URL arrives over stdin.
const assert = require("node:assert/strict");
const { chromium } = require("playwright");
const fs = require("node:fs");

async function main({ url, pass_number: pass, prompt }) {
  const browser = await chromium.launch({ headless: true });
  try {
    const page = await browser.newPage({
      viewport: { width: 1500, height: 920 },
    });
    await page.route("**/*", (route) => {
      const origin = new URL(route.request().url()).origin;
      return origin === new URL(url).origin ? route.continue() : route.abort();
    });
    await page.goto(url);
    const bar = page.locator("#comfy-blender-bridge");
    const send = bar.locator("button").first();
    await send.waitFor({ timeout: 30000 });
    // An empty browser profile can open the first-use template gallery.
    await page.waitForTimeout(1100);
    await page.keyboard.press("Escape");
    if (typeof pass === "string") {
      await send.click({ timeout: 5000 });
      await bar
        .getByText(/Sent to Blender/)
        .waitFor({ timeout: 5000 })
        .catch(async () => {
          throw new Error(pass + ": " + (await bar.innerText()));
        });
      return;
    }
    const before = await page.evaluate(() => {
      const app = window.comfyAPI.app.app;
      const root = app.rootGraph ?? app.graph;
      const node = root.getNodeById(6);
      return {
        prompt: node.widgets.find((w) => w.name === "text").value,
        position: Array.from(node.pos),
        steps: root.getNodeById(3).widgets.find((w) => w.name === "steps")
          .value,
      };
    });
    console.log("ComfyUI opened", before);
    assert.equal(before.prompt, prompt);
    if (pass === 1) {
      await page.evaluate(() => {
        const app = window.comfyAPI.app.app;
        const root = app.rootGraph ?? app.graph;
        const node = root.getNodeById(6);
        node.pos = [470, 60];
        for (const [id, name, value] of [
          [6, "text", "Teal ceramic tile, crackled glaze, flat light"],
          [3, "steps", 8],
        ]) {
          const widget = root
            .getNodeById(id)
            .widgets.find((w) => w.name === name);
          widget.value = value;
          widget.callback?.(value);
        }
        root.setDirtyCanvas(true, true);
      });
    } else {
      assert.deepEqual(before.position, [470, 60]);
      assert.equal(before.steps, 8);
    }
    if (process.env.BRIDGE_SHOTS)
      await page.screenshot({
        path: process.env.BRIDGE_SHOTS + "/graph" + pass + ".png",
      });
    if (pass === 1) {
      const setMode = (mode) =>
        page.evaluate((value) => {
          const app = window.comfyAPI.app.app;
          (app.rootGraph ?? app.graph).getNodeById(9).mode = value;
        }, mode);
      await setMode(2); // Mute the bound Save Image output.
      await send.click({ timeout: 5000 });
      await bar
        .getByText(/Restore the binding for albedo/)
        .waitFor({ timeout: 5000 });
      await setMode(0);
      console.log("Rejected muted output. Retrying in the same tab.");
    }
    await send.click({ timeout: 5000 });
    await bar.getByText(/Sent to Blender/).waitFor({ timeout: 5000 });
    console.log("Send to Blender clicked", pass);
  } finally {
    await browser.close();
  }
}
main(JSON.parse(fs.readFileSync(0, "utf8"))).catch((err) => {
  console.error(err);
  process.exitCode = 1;
});

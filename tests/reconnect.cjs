// Verify the optional system-browser path, including a conflicting unsent edit.
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const base = process.argv[2];
assert.match(base, /^http:\/\/127\.0\.0\.1:\d+$/);
const payload = JSON.parse(
  fs.readFileSync("examples/Quick Texture.blender.json"),
);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
async function exchange(op, args = {}) {
  const r = await fetch(base + "/api/comfy-blender/v1", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ op, ...args }),
  });
  assert.ok(r.ok, r.statusText);
  return r.json();
}
async function test() {
  const browser = await chromium.launch({ headless: true });
  try {
    const page = await browser.newPage();
    await page.route("**/*", (r) =>
      new URL(r.request().url()).origin === base ? r.continue() : r.abort(),
    );
    const data = {
      prompt: payload.prompt,
      workflow: payload.blender_canvas,
      changes: [],
      bindings: [],
      title: "Quick Texture",
      follow: true,
    };
    const link = await exchange("open", { data });
    await page.goto(base + "/#comfy-blender=" + link.key);
    const send = page.locator("#comfy-blender-bridge button").first();
    await send.waitFor();
    await page.keyboard.press("Escape");
    const tabs = () =>
      page.evaluate(() =>
        window.comfyAPI.app.app.extensionManager.workflow.openWorkflows.map(
          (w) => w.path,
        ),
      );
    const first = await tabs();
    const prompt = async (set) =>
      page.evaluate((text) => {
        const app = window.comfyAPI.app.app;
        const w = (app.rootGraph ?? app.graph)
          .getNodeById(6)
          .widgets.find((w) => w.name === "text");
        if (text) w.value = text;
        return w.value;
      }, set);
    let current = link;
    for (let i = 0; i < 2; i++) {
      await send.click({ timeout: 5000 });
      await send.waitFor({ state: "hidden", timeout: 5000 });
      await sleep(300);
      const result = await exchange("poll", current);
      assert.ok(result.token);
      data.workflow = result.data.workflow;
      data.prompt = result.data.prompt;
      data.changes = [{ id: "6", input: "text", value: "Blender edit" }];
      if (i) await prompt("unsent browser edit");
      current = await exchange("open", { data, token: result.token });
      assert.ok(current.reused);
      if (!i) {
        await send.waitFor({ timeout: 6000 });
        assert.equal(await prompt(), "Blender edit");
      } else {
        await page
          .getByText(/Browser workflow changed/)
          .waitFor({ timeout: 6000 });
        await sleep(200);
        assert.match(
          (await exchange("poll", current)).data.error,
          /Browser workflow changed/,
        );
        assert.equal(await prompt(), "unsent browser edit");
      }
      assert.deepEqual(await tabs(), first);
    }
    console.log("PASS browser reuse, stable tabs, unsent edit preserved");
  } finally {
    await browser.close();
  }
}
test().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});

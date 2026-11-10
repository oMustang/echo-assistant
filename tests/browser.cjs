/* Run against tests/ui_server.py. Providers are deterministic test fixtures, never production. */
const assert = require("node:assert/strict");
const { chromium } = require("playwright");
const fs = require("node:fs");
(async () => {
  const custom = process.env.IM_CHROMIUM_MODULE
    ? require(process.env.IM_CHROMIUM_MODULE).default
    : null;
  const browser = await chromium.launch(
    process.env.IM_CHROMIUM_EXECUTABLE
      ? {
          executablePath: process.env.IM_CHROMIUM_EXECUTABLE,
          args: [
            "--no-sandbox",
            "--disable-dev-shm-usage",
            "--use-gl=angle",
            "--use-angle=swiftshader",
          ],
          headless: true,
        }
      : custom
        ? {
            executablePath: await custom.executablePath(),
            args: custom.args,
            headless: true,
          }
        : { headless: true },
  );
  const page = await browser.newPage({
    viewport: { width: 1440, height: 1000 },
  });
  let assertions = 0;
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  try {
    await page.goto("http://127.0.0.1:8765");
    await page
      .getByRole("heading", { name: "A little space to think out loud." })
      .waitFor();
    await page
      .getByRole("button", { name: "◖ Auto-speak on", exact: true })
      .click();
    await page
      .getByRole("button", { name: "◖ Auto-speak off", exact: true })
      .waitFor();
    assertions++;
    await page
      .getByRole("textbox", { name: "Message Echo" })
      .fill("First browser conversation");
    await page.getByRole("button", { name: "Send message" }).click();
    await page.getByRole("button", { name: "◖ Play", exact: true }).waitFor();
    assertions++;
    assert.equal(await page.locator(".message.assistant").count(), 1);
    assertions++;
    await page
      .getByRole("textbox", { name: "Message Echo" })
      .fill("orphan marker test");
    await page.getByRole("button", { name: "Send message" }).click();
    await page
      .locator(".message.assistant")
      .last()
      .getByRole("button", { name: "◖ Play", exact: true })
      .waitFor();
    assert.equal(
      (
        await page
          .locator(".message.assistant")
          .last()
          .locator(".message-content")
          .innerText()
      ).trim(),
      "final answer only",
    );
    assertions++;
    await page.reload();
    await page
      .getByRole("navigation", { name: "Conversations" })
      .getByRole("button", { name: "First browser conversation", exact: true })
      .click();
    await page.getByText("hey, here’s the answer.", { exact: false }).waitFor();
    assertions++;
    await page
      .getByRole("combobox", { name: "Web search mode" })
      .selectOption("always");
    await page
      .getByRole("textbox", { name: "Search query override" })
      .fill("Seattle public golf courses");
    await page
      .getByRole("textbox", { name: "Message Echo" })
      .fill("Searched browser turn");
    await page.getByRole("button", { name: "Send message" }).click();
    await page.getByText("1 retrieved sources", { exact: true }).waitFor();
    assert.equal(
      await page
        .getByRole("combobox", { name: "Web search mode" })
        .inputValue(),
      "auto",
    );
    assertions++;
    const latest = page.locator(".message.assistant").last();
    assert.equal(await latest.locator(".message-content a").count(), 1);
    assertions++;
    assert.equal(
      await latest.locator(".message-content a").first().getAttribute("href"),
      "https://example.com/course",
    );
    assertions++;
    assert(
      (await latest.locator(".message-content").innerText()).includes("[99]"),
    );
    assertions++;
    await page.getByText("1 retrieved sources", { exact: true }).click();
    await page
      .getByRole("link", { name: "[1] Retrieved Seattle course ↗" })
      .waitFor();
    assertions++;
    assert.equal(
      await page
        .getByRole("combobox", { name: "Web search mode" })
        .inputValue(),
      "auto",
    );
    assertions++;
    await page
      .getByRole("textbox", { name: "Message Echo" })
      .fill("Automatic Seattle Sunday hours?");
    await page.getByRole("button", { name: "Send message" }).click();
    await page
      .locator(".message.assistant")
      .last()
      .getByRole("button", { name: "◖ Play", exact: true })
      .waitFor();
    assert.equal(
      await page
        .locator(".message.assistant")
        .last()
        .locator(".sources")
        .count(),
      1,
    );
    assertions++;
    await page.getByRole("textbox", { name: "Message Echo" }).fill("thanks");
    await page.getByRole("button", { name: "Send message" }).click();
    await page
      .locator(".message.assistant")
      .last()
      .getByRole("button", { name: "◖ Play", exact: true })
      .waitFor();
    assert.equal(
      await page
        .locator(".message.assistant")
        .last()
        .locator(".sources")
        .count(),
      0,
    );
    assertions++;
    await page.getByRole("button", { name: "Settings", exact: true }).click();
    await page.getByRole("dialog", { name: "Settings", exact: true }).waitFor();
    await page
      .getByRole("textbox", { name: "New preference" })
      .fill("Use Celsius in every reply");
    await page.getByRole("button", { name: "Add", exact: true }).click();
    await page
      .getByText("Use Celsius in every reply", { exact: true })
      .waitFor();
    assertions++;
    await page
      .getByRole("button", { name: "Delete preference", exact: true })
      .click();
    await page
      .getByText("Use Celsius in every reply", { exact: true })
      .waitFor({ state: "detached" });
    assertions++;
    await page.getByText("Echo’s personality prompt", { exact: true }).click();
    assert.equal(
      await page.locator("textarea.prompt").inputValue(),
      "FINISHED ECHO PERSONALITY",
    );
    assertions++;
    await page.getByLabel("Theme", { exact: true }).selectOption("light");
    await page
      .getByRole("button", { name: "Save settings", exact: true })
      .click();
    await page
      .getByText("Settings saved. Prompt changes are versioned.", {
        exact: true,
      })
      .waitFor();
    assertions++;
    await page
      .getByRole("button", { name: "Close settings", exact: true })
      .click();
    await page
      .locator(".message.assistant")
      .last()
      .getByRole("button", { name: "Save correction", exact: true })
      .click();
    await page
      .getByRole("dialog", { name: "Save correction", exact: true })
      .getByRole("textbox")
      .fill("Here is my corrected reply.");
    await page
      .getByRole("checkbox", { name: "Include in future training export" })
      .check();
    await page
      .getByRole("dialog", { name: "Save correction", exact: true })
      .getByRole("button", { name: "Save correction", exact: true })
      .click();
    await page
      .getByRole("dialog", { name: "Save correction", exact: true })
      .waitFor({ state: "detached" });
    assertions++;
    await page
      .getByRole("combobox", { name: "Web search mode" })
      .selectOption("off");
    await page.getByRole("textbox", { name: "Message Echo" }).fill("slow test");
    await page.getByRole("button", { name: "Send message" }).click();
    await page.getByText("A partial answer", { exact: false }).waitFor();
    await page.getByRole("button", { name: "■ Stop", exact: true }).click();
    await page.reload();
    await page
      .getByRole("navigation", { name: "Conversations" })
      .getByRole("button", { name: "First browser conversation", exact: true })
      .click();
    await page.getByText("interrupted", { exact: true }).waitFor();
    assertions++;
    // A synthesis response that arrives after a new turn must be discarded.
    let discarded = false,
      polled = false;
    await page.route("**/api/speech", async (route) => {
      await new Promise((r) => setTimeout(r, 350));
      await route.fulfill({
        json: { id: "late-test-audio", status: "queued" },
      });
    });
    page.on("request", (r) => {
      if (
        r.url().includes("/api/audio/late-test-audio") &&
        r.method() === "DELETE"
      )
        discarded = true;
      if (r.url().includes("/api/audio/late-test-audio/status")) polled = true;
    });
    await page
      .locator(".message.assistant")
      .first()
      .getByRole("button", { name: "◖ Play", exact: true })
      .click();
    await page
      .getByRole("textbox", { name: "Message Echo" })
      .fill("Interrupt pending synthesis");
    await page.getByRole("button", { name: "Send message" }).click();
    await page
      .locator(".message.assistant")
      .last()
      .getByRole("button", { name: "◖ Play", exact: true })
      .waitFor();
    await page.waitForFunction(() => !document.querySelector(".stop"));
    // Wait for the intentionally delayed response; no inference or audio device is involved.
    await new Promise((r) => setTimeout(r, 500));
    assert.equal(discarded, true);
    assert.equal(polled, false);
    assertions++;
    await page.unroute("**/api/speech");
    await page.evaluate(() => {
      navigator.mediaDevices.getUserMedia = async () => {
        throw new DOMException("Denied", "NotAllowedError");
      };
    });
    await page
      .getByRole("button", { name: "Record voice", exact: true })
      .click();
    await page
      .getByRole("alert")
      .getByText("Microphone permission denied.", { exact: false })
      .waitFor();
    assertions++;
    await page.screenshot({ path: "/tmp/im-chat.png" });
    await page.getByRole("button", { name: "+ New conversation" }).click();
    await page
      .getByRole("heading", { name: "A little space to think out loud." })
      .waitFor();
    assertions++;
    await page.getByRole("button", { name: "Settings", exact: true }).click();
    await page.getByLabel("Theme", { exact: true }).selectOption("dark");
    await page
      .getByRole("button", { name: "Save settings", exact: true })
      .click();
    await page
      .getByText("Settings saved. Prompt changes are versioned.", {
        exact: true,
      })
      .waitFor();
    await page
      .getByRole("button", { name: "Close settings", exact: true })
      .click();
    assert.equal(await page.locator("html").getAttribute("data-theme"), "dark");
    assertions++;
    await page.screenshot({ path: "/tmp/im-desktop.png" });
    await page.setViewportSize({ width: 390, height: 844 });
    await page.screenshot({ path: "/tmp/im-mobile.png" });
    assert.equal(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= window.innerWidth,
      ),
      true,
    );
    assertions++;
    await page.getByRole("button", { name: "Toggle conversations" }).click();
    await page.locator(".sidebar.open").waitFor();
    assertions++;
    assert.deepEqual(errors, []);
    assertions++;
    console.log(
      JSON.stringify(
        {
          assertions,
          pageErrors: errors,
          desktop: "1440x1000",
          mobile: "390x844",
          status: "passed",
        },
        null,
        2,
      ),
    );
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exit(1);
});

import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import { expect, test } from "@playwright/test";

/**
 * THE AGENT'S OWN. Every page the app's navigation links to opens without an error: each
 * area's own page, read from the navigation so an area added in src/agent/index.tsx is
 * covered too, and Cayu's Inbox and Developer dashboard, which `cayu serve` serves under
 * /cayu/. Add a test here for what an area of your own must show.
 */
test("every area in the navigation opens without an error", async ({ page, request }) => {
  const failures: string[] = [];
  page.on("pageerror", (error) => failures.push(`${page.url()}: ${error.message}`));
  page.on("console", (message) => {
    if (message.type() === "error") failures.push(`${page.url()}: ${message.text()}`);
  });

  await page.goto("/");
  const links = page.getByLabel("Primary").locator("a[href]");
  await expect(links.first()).toBeVisible();
  const targets = [...new Set(await links.evaluateAll((items) => items.map((item) => item.getAttribute("href") ?? "")))];
  const areas = targets.filter((href) => href.startsWith("/") && !href.startsWith("/cayu"));
  const cayu = targets.filter((href) => href.startsWith("/cayu"));
  expect(areas).toContain("/");
  expect(cayu).toEqual(expect.arrayContaining(["/cayu/inbox", "/cayu/"]));

  for (const href of areas) {
    await test.step(`the area at ${href}`, async () => {
      await page.goto(href);
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
      await page.waitForLoadState("networkidle");
      await expect(page.getByText(/Couldn't load|Content unavailable|Page not found|No access|Sign in again|Something went wrong/)).toHaveCount(0);
      await expect(page.getByRole("button", { name: "Try again" })).toHaveCount(0);
    });
  }
  for (const href of cayu) {
    await test.step(`Cayu's page at ${href}`, async () => {
      expect((await request.get(href)).status()).toBe(200);
    });
  }
  expect(failures).toEqual([]);
});

test("the Task runs page shows the Agent's schedules", async ({ page }) => {
  await page.goto("/task-runs");
  const schedules = page.getByRole("region", { name: "Schedules" });
  await expect(schedules).toBeVisible();
  await page.waitForLoadState("networkidle");
  // Its task series, or that it keeps none yet: never a failed read.
  await expect(schedules.getByText(/No task series|\d+ series/).first()).toBeVisible();
  await expect(schedules.getByText("Couldn't load the task series.")).toHaveCount(0);
});

/** A digest of the made-up company, written in memory: this test leaves the project's database alone. */
const WRITE_SAMPLE = `
import asyncio, json
from datetime import UTC, datetime
from cayu.sessions import InMemorySessionStore
from cayu.tasks import InMemoryTaskStore
from app import build_app
from configuration.digest import DIGESTS
from operations.digest import write_digest

async def main():
    async with build_app(session_store=InMemorySessionStore(), task_store=InMemoryTaskStore()) as app:
        print(json.dumps(await write_digest(app, next(iter(DIGESTS)), "smoke", now=datetime.now(UTC))))

asyncio.run(main())
`;

test("the Digest page shows the last digest", async ({ page }) => {
  // On the made-up company and without a model, whatever is configured here.
  const env = Object.fromEntries(Object.entries(process.env).filter(([name]) => !name.startsWith("DIGEST_") && name !== "CAYU_PROVIDER"));
  const written = execFileSync("uv", ["run", "--no-sync", "python", "-c", WRITE_SAMPLE], {
    cwd: fileURLToPath(new URL("../..", import.meta.url)),
    env,
    encoding: "utf8",
  });
  const last = JSON.parse(written.trim().split("\n").at(-1) ?? "");
  await page.route("**/app/digests", (route) => route.fulfill({ json: [{ name: "digest", last }] }));
  await page.goto("/");
  for (const name of ["Who needs to act", "Shipped", "Numbers"]) await expect(page.getByRole("region", { name, exact: true })).toBeVisible();
  await expect(page.getByText("This is an example with a made-up company")).toBeVisible();
  await expect(page.getByText("No model is connected")).toBeVisible();
  // No setting's name or other internal word where a person reads the digest.
  await expect(page.getByRole("main").getByText(/[A-Z]+_[A-Z]+/)).toHaveCount(0);
  const act = page.getByRole("region", { name: "Who needs to act", exact: true });
  await expect(act.getByRole("link", { name: "Move the settings page to the new layout" })).toHaveAttribute("href", "https://github.com/example/web/pull/398");
  await expect(act.getByText("Nobody has it")).toBeVisible();
  // On a phone nothing needs sideways scrolling.
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => [...document.querySelectorAll("main *")].filter((one) => one.scrollWidth > one.clientWidth + 1 && getComputedStyle(one).overflowX === "auto").length)).toBe(0);
  // None yet, or one saved before the code changed what a digest holds.
  await page.route("**/app/digests", (route) => route.fulfill({ json: [{ name: "digest", last: null }] }));
  await page.reload();
  await expect(page.getByText("ask for one more")).toBeVisible();
});

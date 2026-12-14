import { test, expect, type Page } from "@playwright/test";

function click(page: Page, name: string) {
  return page.getByRole("button", { name, exact: true }).click();
}
async function fits(page: Page) {
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBe(true);
}
test("run against the engine, inspect financial records and compare", async ({
  page,
}) => {
  const errors: string[] = [];
  page.on("pageerror", (err) => errors.push(err.message));
  await page.goto("/");
  await expect(page.locator("header")).toContainText("SIMULATED");
  await expect(
    page.getByRole("heading", { name: "Backtest overview" }),
  ).toBeVisible();
  await fits(page);
  await click(page, "Run backtest");
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Fast window").fill("5");
  await dialog.getByLabel("Target shares").fill("12");
  await dialog.getByLabel("Cost multiplier").selectOption("2");
  const result = page.waitForResponse(
    (r) => r.url().endsWith("/api/runs") && r.request().method() === "POST",
  );
  await dialog.getByRole("button", { name: "Run backtest" }).click();
  const raw = await (await result).json();
  await expect(page.getByRole("status")).toContainText(raw.id.slice(0, 10));
  expect(raw.parameters.fast).toBe(5);
  const equity = BigInt(raw.curve.at(-1).equity);
  await expect(page.locator(".stat strong").first()).toHaveText(
    "₹" +
      (equity / 100n).toLocaleString("en-IN") +
      "." +
      String(equity % 100n).padStart(2, "0"),
  );
  await click(page, "Drawdown");
  await click(page, "20D");
  await expect(
    page.getByRole("group", { name: /Drawdown by session/ }),
  ).toBeVisible();
  await page.locator(".tabs").getByText("Fills").click();
  await expect(page.getByRole("table")).toContainText(raw.fills[0].fill_id);
  await page.locator(".tabs").getByText("Timeline").click();
  await expect(page.getByRole("table")).toContainText(
    "#" + raw.timeline[0].seq,
  );
  await click(page, "Compare");
  await expect(page.getByRole("table")).toContainText("Sharpe ratio");
  await expect(page.getByLabel("Selected run")).toHaveValue(raw.id);
  await page.getByLabel("Comparison run").selectOption({ index: 1 });
  await expect(page.locator("thead")).toContainText("Buy & hold");
  await click(page, "Risk review");
  await click(page, "Run backtest");
  await dialog.getByLabel("Target shares").fill("12000");
  await dialog.getByRole("button", { name: "Run backtest" }).click();
  await expect(dialog).toBeHidden();
  await click(page, "Risk review");
  await expect(page.getByRole("table")).toContainText("MAX ORDER");
  await click(page, "Positions");
  await expect(page.getByText(/No positions/)).toBeVisible();
  expect(errors).toEqual([]);
});

test("two clients see the paper kill, cancelled order and restart", async ({
  page,
  context,
}) => {
  const other = await context.newPage();
  await Promise.all([page.goto("/"), other.goto("/")]);
  for (const tab of [page, other]) {
    await expect(tab.getByText("Engine connected")).toBeVisible();
    await click(tab, "Paper replay");
  }
  for (let i = 1; i <= 10; i++) {
    await click(page, "Next session");
    await expect(other.locator(".paper")).toContainText("Session " + i + " of");
  }
  await expect(other.locator(".paper")).toContainText("1 open order");
  await page.locator("aside").getByText("Kill switch").click();
  await click(page, "Halt paper trading");
  await expect(other.locator(".paper")).toContainText("Halted · KILL");
  await expect(other.locator(".paper")).toContainText("0 open orders");
  await expect(other.getByRole("table")).toContainText("Cancelled");
  await page.reload();
  await click(page, "Paper replay");
  await expect(page.locator(".paper")).toContainText("Halted · KILL");
  await click(page, "Reset halt");
  await expect(other.locator(".paper")).toContainText("Ready for replay");
});

test("phone navigation and error handling", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 });
  await page.goto("/");
  await expect(page.getByText("Portfolio equity")).toBeVisible();
  await fits(page);
  await click(page, "Run backtest");
  await page.getByLabel("Fast window").fill("23");
  await page
    .getByRole("dialog")
    .getByRole("button", { name: "Run backtest" })
    .click();
  await expect(page.getByRole("alert")).toContainText("shorter");
  await click(page, "Close");
  await click(page, "Open navigation");
  await click(page, "Compare runs");
  await expect(page.getByRole("table")).toBeVisible();
  await fits(page);
  await click(page, "Open navigation");
  await click(page, "Order activity");
  await expect(page.getByRole("table")).toBeVisible();
  await fits(page);
});

test("static simulated demo reads only exported data", async ({ page }) => {
  const calls: string[] = [];
  page.on("request", (r) => {
    if (r.url() !== "http://127.0.0.1:8175/" || r.method() !== "GET") {
      calls.push(r.url());
    }
  });
  page.on("websocket", (s) => calls.push(s.url()));
  await page.goto("http://127.0.0.1:8175/");
  await expect(page.getByText("Portfolio equity")).toBeVisible();
  await expect(page.locator("header")).toContainText("SIMULATED");
  await expect(page.getByText("Run backtest")).toHaveCount(0);
  await expect(page.getByText("Kill switch")).toHaveCount(0);
  await expect(page.locator("form")).toHaveCount(0);
  await expect(
    page.locator('meta[http-equiv="Content-Security-Policy"]'),
  ).toHaveAttribute("content", /connect-src 'none'/);
  await click(page, "Compare");
  await expect(page.getByRole("table")).toContainText("Sharpe ratio");
  expect(calls).toEqual([]);
});

test("downloadable HTML works offline without any server", async ({
  page,
  context,
}) => {
  const { pathToFileURL } = await import("node:url");
  const { resolve } = await import("node:path");
  await context.setOffline(true);
  await page.goto(pathToFileURL(resolve("dist-demo/index.html")).href);
  await expect(page.getByText("Portfolio equity")).toBeVisible();
  await click(page, "View all metrics");
  await expect(page.getByRole("dialog")).toContainText("SIMULATED");
  await expect(page.getByRole("dialog")).toContainText("Max drawdown");
});

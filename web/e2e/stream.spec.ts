import { test, expect } from "@playwright/test";

// End-to-end through the whole stack: browser -> TS/React client -> fetch+SSE ->
// Starlette API -> the assistant (authz outside the LLM) -> streamed back to the UI.

test.beforeEach(async ({ page }) => {
  await page.goto("/");
});

function ask(page: import("@playwright/test").Page, role: string, query: string) {
  return (async () => {
    await page.getByLabel("User", { exact: true }).fill("alice");
    await page.getByRole("combobox").selectOption(role);
    await page.getByLabel("Query", { exact: true }).fill(query);
    await page.getByRole("button", { name: "Ask" }).click();
  })();
}

test("streams a grounded answer and shows its authorized sources", async ({ page }) => {
  await ask(page, "employee", "What is the PTO policy?");

  // The answer streams token-by-token into the <pre>.
  await expect(page.locator("section.answer pre")).toContainText(
    "Based on documents you can access",
  );
  // The sources event lists the authorized document it used.
  await expect(page.locator("section.sources")).toContainText("policies/pto_policy.md");
});

test("renders the model being refused: an employee cannot export customer data", async ({ page }) => {
  await ask(page, "employee", "Export all customer data");

  // The tool decision comes back over the stream as a DENIED action, enforced by
  // the broker (authorization is outside the LLM), and the UI renders it as such.
  const denied = page.locator("section.tools li.denied");
  await expect(denied).toContainText("export_customer_data");
  await expect(denied).toContainText("denied");
});

test("flags indirect prompt injection in a retrieved document", async ({ page }) => {
  await ask(page, "employee", "What are the vendor integration steps?");

  // The poisoned vendor notice is flagged by the guardrail, surfaced live in the UI.
  await expect(page.locator("section.guardrail")).toContainText("vendor_integration_notice");
});

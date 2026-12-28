import { expect, test, type Page } from "@playwright/test";
import { featuredShelfFixture } from "./fixtures/featured-shelf";
import type { Schema } from "../src/shared/schema";

async function shot(page: Page) {
  const directory = process.env.RESULT_COVER_SHOTS;
  if (!directory) return;
  await page.emulateMedia({ colorScheme: "dark" });
  for (const [size, viewport] of [
    ["desktop", { width: 1280, height: 900 }],
    ["phone", { width: 390, height: 844 }],
  ] as const) {
    await page.setViewportSize(viewport);
    await page.waitForTimeout(1000);
    await page.screenshot({ path: `${directory}/results-${size}.png` });
  }
  await page.setViewportSize({ width: 1280, height: 900 });
}

test("results from a service show the covers that service offers", async ({
  page,
  baseURL,
}) => {
  const fixture = await featuredShelfFixture();
  const headers = { "x-hito-request": "1", origin: new URL(baseURL!).origin };
  let connection: Schema<"PluginInstallation"> | null = null;
  try {
    const offered = await page.request.post("/api/v1/plugins/services", {
      headers,
      data: {
        name: "Covers fixture",
        base_url: fixture.address,
      } satisfies Schema<"OfferPluginService">,
    });
    expect(offered.status()).toBe(201);
    const service: Schema<"PluginService"> = await offered.json();
    const installed = await page.request.post("/api/v1/plugins", {
      headers,
      data: {
        service_id: service.id,
        service_revision: service.revision,
        bearer_token: fixture.token,
      } satisfies Schema<"InstallPlugin">,
    });
    expect(installed.status()).toBe(201);
    connection = await installed.json();

    await page.goto("/discover");
    await page
      .getByRole("searchbox", { name: "Search music" })
      .fill(fixture.prefix);
    await page
      .getByRole("search", { name: "Music service search" })
      .getByRole("button", { name: "Search", exact: true })
      .click();
    const results = page.getByRole("list", { name: "Music search results" });
    await expect(results.getByRole("listitem")).toHaveCount(4);
    await shot(page);
    const covers = results.locator("img");
    await expect(covers).toHaveCount(4);
    await expect
      .poll(() =>
        covers.evaluateAll((images) =>
          images.every(
            (image) =>
              image instanceof HTMLImageElement && image.naturalWidth === 64,
          ),
        ),
      )
      .toBe(true);
    const asked = fixture.requests.filter(
      (request) => request.path === "/fixture/v1/artwork",
    );
    expect(asked).toContainEqual(
      expect.objectContaining({
        body: {
          entity: "recording",
          provider_id: "fixture-playlist-mix/one",
        },
        cookie: undefined,
      }),
    );
  } finally {
    if (connection)
      await page.request.delete(`/api/v1/plugins/${connection.id}`, {
        headers,
        data: { revision: connection.revision },
      });
    await fixture.close();
  }
});

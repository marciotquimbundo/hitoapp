import { expect, test } from "@playwright/test";
import { providerFixture } from "./fixtures/provider";
import type { Schema } from "../src/shared/schema";

test("a song played from a service search is followed by another song", async ({
  page,
  baseURL,
}) => {
  const fixture = await providerFixture("Similar", true, false, true);
  const headers = { "x-hito-request": "1", origin: new URL(baseURL!).origin };
  let connection: Schema<"PluginInstallation"> | null = null;
  try {
    const offered = await page.request.post("/api/v1/plugins/services", {
      headers,
      data: {
        name: "Similar collection",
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
    await page.getByRole("searchbox", { name: "Search music" }).fill("Similar");
    await page
      .getByRole("search", { name: "Music service search" })
      .getByRole("button", { name: "Search", exact: true })
      .click();
    await page
      .getByRole("button", {
        name: `Play ${fixture.recording.title}`,
        exact: true,
      })
      .click();
    const audio = page.locator("audio[data-hito-player]");
    const position = () =>
      audio.evaluate((element: HTMLAudioElement) => element.currentTime);
    const source = () =>
      audio.evaluate((element: HTMLAudioElement) =>
        element.getAttribute("src"),
      );
    await expect.poll(position).toBeGreaterThan(0.2);
    const chosen = await source();
    const upcoming = page.getByRole("button", {
      name: "Next track",
      exact: true,
    });
    await expect(
      page.getByRole("button", { name: "Open queue", exact: true }),
    ).toHaveText(/^Queue · ([2-9]|\d{2,})$/);
    await upcoming.click();
    await expect
      .poll(async () => {
        const current = await source();
        return current !== null && current !== chosen;
      })
      .toBe(true);
    await expect.poll(position).toBeGreaterThan(0.2);
  } finally {
    if (connection)
      await page.request.delete(`/api/v1/plugins/${connection.id}`, {
        headers,
        data: { revision: connection.revision },
      });
    await fixture.close();
  }
});

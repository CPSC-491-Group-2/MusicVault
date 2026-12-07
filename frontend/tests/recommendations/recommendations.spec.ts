import { expect, test } from "../fixtures";

const recommendation = {
  id: "test-song-1",
  title: "indie-4",
  artist: "Test Artist",
  album: null,
  spotify_track_id: null,
  spotify_url: null,
  album_image_url: null,
  popularity: 75,
  score: 0.56,
  reason: "audio",
  components: {
    audio: 0.56,
  },
};

const successfulResponse = {
  items: [recommendation],
  total: 1,
};

test.describe(
  "recommendation results",
  { tag: "@recommendations" },
  () => {
    test("displays successful recommendations", async ({
      page,
      mockApi,
    }) => {
      await mockApi("recommendations", successfulResponse);

      await page.goto("/dashboard");

      await expect(
        page.getByRole("heading", {
          name: "Recommended for you",
        }),
      ).toBeVisible();

      await expect(
        page.getByRole("heading", { name: "indie-4" }),
      ).toBeVisible();

      await expect(page.getByText("56% match")).toBeVisible();
      await expect(page.getByText("Test Artist")).toBeVisible();
      await expect(
        page.getByText("Strongest match: audio"),
      ).toBeVisible();
      await expect(
        page.getByText("Spotify popularity: 75/100"),
      ).toBeVisible();
    });

    test("displays an empty recommendation state", async ({
      page,
      mockApi,
    }) => {
      await mockApi("recommendations", {
        items: [],
        total: 0,
      });

      await page.goto("/dashboard");

      await expect(
        page.getByRole("heading", {
          name: "No recommendations yet",
        }),
      ).toBeVisible();
    });

    test("recovers from a service unavailable error", async ({
      page,
    }) => {
      let shouldFail = true;

      await page.route(
        "**/api/v1/recommendations",
        async (route) => {
          if (shouldFail) {
            await route.fulfill({
              status: 503,
              json: {
                error: "Service unavailable",
              },
            });
            return;
          }

          await route.fulfill({
            status: 200,
            json: successfulResponse,
          });
        },
      );

      await page.goto("/dashboard");

      await expect(
        page.getByText(
          "Recommendations are temporarily unavailable.",
        ),
      ).toBeVisible();

      const retryButton = page.getByRole("button", {
        name: "Try Again",
      });

      await expect(retryButton).toBeVisible();

      shouldFail = false;
      await retryButton.click();

      await expect(
        page.getByRole("heading", {
          name: "Recommended for you",
        }),
      ).toBeVisible();

      await expect(
        page.getByRole("heading", { name: "indie-4" }),
      ).toBeVisible();

      await expect(retryButton).not.toBeVisible();
    });

    test("recovers from a network failure", async ({
      page,
    }) => {
      let shouldFail = true;

      await page.route(
        "**/api/v1/recommendations",
        async (route) => {
          if (shouldFail) {
            await route.abort("failed");
            return;
          }

          await route.fulfill({
            status: 200,
            json: successfulResponse,
          });
        },
      );

      await page.goto("/dashboard");

      await expect(
        page.getByText(
          "We couldn't load recommendations. Try again.",
        ),
      ).toBeVisible();

      const retryButton = page.getByRole("button", {
        name: "Try Again",
      });

      await expect(retryButton).toBeVisible();

      shouldFail = false;
      await retryButton.click();

      await expect(
        page.getByRole("heading", {
          name: "Recommended for you",
        }),
      ).toBeVisible();

      await expect(
        page.getByRole("heading", { name: "indie-4" }),
      ).toBeVisible();

      await expect(retryButton).not.toBeVisible();
    });
  },
);

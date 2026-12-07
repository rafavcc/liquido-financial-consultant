import { expect, test } from "@playwright/test";

test("FGC: aba com os grupos do Bruto e alerta na oferta que estouraria o limite", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("navigation", { name: "Principal" }).filter({ visible: true }).getByRole("link", { name: "FGC" }).click();
  await expect(page.getByRole("heading", { name: "FGC por conglomerado" })).toBeVisible();
  const grupos = page.getByTestId("fgc-grupo");
  await expect(grupos.first()).toContainText("J&F");
  await expect(grupos.first()).toContainText("95,4%");
  await expect(page.getByTestId("sem-vinculo-Banco Gama S.A.")).toBeVisible();
  await expect(page.getByText(/Base IF\.data 06\/2026/)).toBeVisible();

  await page.getByRole("navigation", { name: "Principal" }).filter({ visible: true }).getByRole("link", { name: "Comparador" }).click();
  await page.getByLabel("Quanto você quer investir?").fill("50.000,00");
  await page.getByLabel("Preciso do dinheiro em").fill("2029-06-15");
  const alfa = page.locator("article").filter({ hasText: "Banco Alfa" }).first();
  await expect(alfa.getByText(/Estouraria o limite do FGC em J&F/)).toBeVisible();
});

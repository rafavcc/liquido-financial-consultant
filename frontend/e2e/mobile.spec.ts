import { expect, test } from "@playwright/test";

test("iPhone 13 mostra a barra de navegação inferior", async ({ page }) => {
  await page.goto("/");
  const nav = page.getByRole("navigation", { name: "Principal" }).filter({ visible: true });
  await expect(nav).toBeVisible();
  await expect(nav.getByRole("link")).toHaveCount(7);
  const box = await nav.boundingBox();
  const viewport = page.viewportSize()!;
  expect(box!.y + box!.height).toBeGreaterThan(viewport.height - 2);
  await expect(page.locator('link[rel="manifest"]')).toHaveAttribute("href", /manifest\.webmanifest/);
});

test("iPhone 13: barra com 7 itens cabe na tela e o Radar vira cartões", async ({ page }) => {
  await page.goto("/radar");
  const nav = page.getByRole("navigation", { name: "Principal" }).filter({ visible: true });
  await expect(nav.getByRole("link", { name: "Radar" })).toBeVisible();
  const viewport = page.viewportSize()!;
  for (const link of await nav.getByRole("link").all()) {
    const b = (await link.boundingBox())!;
    expect(b.x).toBeGreaterThanOrEqual(0);
    expect(b.x + b.width).toBeLessThanOrEqual(viewport.width + 1);
  }
  if (await page.getByText("Ainda não há dados").isVisible()) {
    await page.getByRole("button", { name: /Atualizar agora/ }).click();
  }
  await expect(page.getByTestId("codigo").first()).toBeVisible({ timeout: 30_000 });
  // cabeçalho de colunas da tabela some no celular
  await expect(page.getByText("Emissor e alertas").first()).toBeHidden();
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(overflow).toBeLessThanOrEqual(1);
});

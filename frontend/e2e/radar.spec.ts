import { expect, test } from "@playwright/test";

test("Radar: vazio, atualizar, lista dentro do prazo e detalhe", async ({ page }) => {
  await page.goto("/radar");
  await expect(page.getByText("Ainda não há dados. Toque em Atualizar agora.")).toBeVisible();

  await page.getByRole("button", { name: /Atualizar agora/ }).click();
  const com = page.getByRole("region", { name: /Com preço de mercado/ });
  await expect(com.getByTestId("codigo").filter({ hasText: /^NTEN11$/ })).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText(/Debêntures de 04\/12\/2026/)).toBeVisible();
  await expect(page.getByText(/Vencendo até 04\/12\/2036 \(10 anos\)/)).toBeVisible();
  // prazo máximo de 10 anos: 2050 e 13/11/2037 ficam de fora
  await expect(page.getByTestId("codigo").filter({ hasText: /^BHIAA0$/ })).toHaveCount(0);
  await expect(page.getByTestId("codigo").filter({ hasText: /^LIGHD3$/ })).toHaveCount(0);
  await expect(page.getByRole("region", { name: /Sem preço de mercado/ })).toBeVisible();
  await expect(page.getByRole("region", { name: /O que mudou/ }).getByText("RUMOA4")).toBeVisible();

  await com.getByTestId("codigo").filter({ hasText: /^NTEN11$/ }).click();
  await expect(page).toHaveURL(/\/radar\/NTEN11$/);
  await expect(page.getByText("NORTE ENERGIA S/A")).toBeVisible();
  await expect(page.getByRole("region", { name: "Preço na ANBIMA" })).toBeVisible();
  await expect(page.getByRole("img", { name: /Taxa indicativa no tempo/ })).toBeVisible();

  await page.getByRole("link", { name: /Voltar ao Radar/ }).click();
  await expect(page).toHaveURL(/\/radar$/);
  await expect(com.getByTestId("codigo").first()).toBeVisible();
});

test("Radar: enviar o arquivo de preços de CRI/CRA", async ({ page }) => {
  await page.goto("/radar");
  const arquivo = new URL("../../backend/tests/fixtures/radar/precos_cri_cra.csv", import.meta.url).pathname;
  await page.getByLabel(/Enviar preços de CRI\/CRA/).setInputFiles(arquivo);
  await expect(page.getByText("Preços de 03/12/2026 a 04/12/2026 importados (2 dias novos)")).toBeVisible();
  await expect(page.getByText(/Preços de CRI\/CRA: 04\/12\/2026/)).toBeVisible();
  const com = page.getByRole("region", { name: /Com preço de mercado/ });
  await expect(com.getByTestId("codigo").filter({ hasText: /^21H1078699$/ })).toBeVisible();
});

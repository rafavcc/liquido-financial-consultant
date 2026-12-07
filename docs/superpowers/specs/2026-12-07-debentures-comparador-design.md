# Debêntures no Comparador (importação por print + IR cupom a cupom) — design

Data: 2026-12-07 · Status: em revisão pelo usuário

## 1. Intenção

O usuário quer **comparar debêntures com os CDBs, LCIs, CRAs e CRIs pelo valor líquido na data alvo**, como
já faz com o resto. Hoje as abas "Debêntures" do BTG e da XP não entram: o Liquido não tem o tipo, e a
importação marca a linha como "tipo não suportado". O usuário quer **todas** as debêntures (isentas e
tributadas) "para ter um bom leque de possibilidades".

## 2. Objetivos, não-objetivos e anti-objetivos

### Objetivos
- Tipo de produto `DEBENTURE` no domínio, no formulário manual e na importação por print.
- Isenção de IR **por produto** (debênture incentivada, Lei 12.431, é isenta para PF; a comum não).
- Na importação, **conferir pelo código** do papel: isenção pelo SND e indexador pelo arquivo diário da
  ANBIMA (as mesmas fontes gratuitas do Radar).
- **IR cupom a cupom** (nível 2) para todo produto **tributado** que paga juros periódicos: debênture
  tributada e também CDB com juros semestrais.

### Não-objetivos
- Fluxo exato do papel (nível 3): cupom pela taxa de emissão, VNA, IPCA acumulado desde a emissão.
- IR levando em conta a amortização (a amortização devolve principal e reduz a base dos cupons seguintes;
  continua no modelo simplificado, com o alerta de hoje).
- Trazer debêntures do Radar para o Comparador (o design do Radar recusou isso; o preço é o da plataforma).
- Reinvestir cupons a outra taxa: os cupons seguem tratados como se ficassem rendendo no papel.

### Anti-objetivos (falharia mesmo "funcionando")
- Dar uma debênture como isenta sem dizer de onde veio essa informação.
- Uma divergência entre print e fonte oficial decidida em silêncio.
- API paga ou contornar CAPTCHA (regras do projeto).
- Valor líquido otimista sem aviso.

## 3. Abordagens consideradas

| | Abordagem | Troca |
|---|---|---|
| A | Só o print: "x% a.a." vira prefixado, selo "Isento IR" vira isenta, sem selo vira tributada | Simples; a isenção vale pela palavra da plataforma |
| **B** | **Print e conferência pelo código no SND e na ANBIMA** | **Escolhida pelo usuário.** Custo moderado: os parsers já existem no Radar |
| C | Debênture vem do Radar para o Comparador | Descartada: o Radar a recusou e ela perde o preço da plataforma |

IR dos cupons, três níveis apresentados ao usuário: 1 (atalho com aviso), **2 (IR por cupom, aproximado:
escolhido)**, 3 (fluxo exato: não-objetivo).

## 4. Domínio

### 4.1 Tipo e isenção
- `ProductType.DEBENTURE` (rótulo na UI: "Debênture"). Classe `Debenture(BankProduct)`, como CRA e CRI.
- `ProductData.isento_ir: bool | None`. Obrigatório (não nulo) quando `tipo == DEBENTURE`; nulo nos outros
  tipos (a isenção deles continua vindo de `Settings.ir_exempt_types`). A validação recusa o contrário.
- `apply_taxes` (`taxes.py:38`) hoje decide pelo `tipo`; passa a receber também a isenção do produto:
  isento se `tipo in ir_exempt_types` **ou** `isento_ir is True`. Ajuste todos os chamadores (bancários,
  `fund.py`, `treasury.py`). Nada de constante nova: a regra mora em `Settings` e no produto.
- IOF: debênture paga IOF regressivo em resgate antes de 30 dias, como CDB. `DEBENTURE` **não** entra em
  `iof_exempt_types`.
- Registrar o tipo em todos os lugares que o enumeram: `_DEFAULT_COVERAGE` (`base.py:84`), `_BUILDERS`
  (`factory.py:6`), `_SUPPORTED` (`interpret.py`), tipos do frontend. `_DEFAULT_COVERAGE` sem a entrada
  levanta `KeyError`.
- O código do papel continua só na nota `Código: X` (sem campo novo); `offer_key` não muda.
- Cobertura: `NENHUMA` (debênture não tem FGC), preenchida como nos outros tipos sem FGC.
- `DEBENTURE` **não** entra em `ir_exempt_types`.

### 4.2 IR cupom a cupom (nível 2)
Aplica-se quando o produto **não é isento** e tem `juros_periodicos`. Isento ou sem juros periódicos: conta
de hoje, sem mudança.

1. **Datas dos cupons:** do `data_vencimento` para trás, de N em N meses (mensal 1, trimestral 3,
   semestral 6, anual 12), enquanto a data for posterior a hoje. Cada data ajustada para o próximo dia útil
   (`cal.adjust_next`). O último cupom é o próprio vencimento. (Suposição: o calendário real do papel não
   está no print; contar para trás a partir do vencimento é a convenção usual.)
2. **Rendimento de cada período:** `valor × (f(cᵢ) − f(cᵢ₋₁))`, com `f(d)` o fator acumulado de hoje até
   `d` e `c₀` = hoje. **Atenção:** `_cumulative_factors` (`bank.py:105`) só calcula fatores nas datas da
   série do gráfico (fins de mês, desbastada), que não incluem as datas de cupom. Calcule `f(cᵢ)` com
   `accrual_factor(indexador, taxa, cᵢ₋₁, cᵢ, ctx)` encadeado. Vale para PRE, CDI e IPCA sem dado novo.
3. **IR de cada cupom com `cᵢ ≤ saída`:** rendimento do período × `ir_rate(dias corridos de hoje até cᵢ)`,
   arredondado em centavos (`ROUND_HALF_EVEN`). O ganho que sobra entre o último cupom pago e a saída paga
   a alíquota da saída.
4. **IOF:** sobre um fluxo pago em até 30 dias da aplicação, pela tabela de hoje; nos demais, zero.
5. `SimulationResult.ir` é a soma; `valor_liquido = bruto − iof − ir`, como hoje. **O `bruto` não muda**:
   só muda a alíquota aplicada a cada pedaço do ganho (o IR pago antes não reduz a base que rende).
   As alíquotas contam de hoje, que é a data da aplicação (o app não tem modo "já tenho este papel").
   Saída antes do vencimento: debênture sem liquidez diária cai no `NAO_RESGATAVEL` de hoje; marcação a
   mercado está fora do escopo.
6. **Alerta `MODELO_SIMPLIFICADO`** muda de texto quando o nível 2 se aplica: "Paga juros {periodicidade};
   IR calculado cupom a cupom, com os cupons rendendo no próprio papel". Com amortização, o texto também
   diz que a amortização não entra na conta.
7. Produto isento com juros periódicos (CRA, CRI, debênture incentivada): alerta de hoje, sem mudança.

Exemplo de teste (do diálogo com o usuário): R$ 10.000, cupom semestral de ~R$ 700. O 1º cupom (~182 dias)
paga 20%, o 2º e o 3º pagam 17,5%, e do 4º em diante 15%. O líquido fica uns R$ 70 abaixo do atalho.

## 5. Importação

### 5.1 Esquema e prompt
- `prompt_sistema.md`: `DEBENTURE` sai de `OUTRO` e vira tipo próprio. Debênture se reconhece pela aba
  ("Debêntures"), pelo código no formato de debênture (4 letras + 2 ou 3 caracteres, ex.: `ORIG22`,
  `ARTRB8`, `CEEBF3`) ou pela palavra "debênture".
- `RawOffer` ganha `selos: list[str]`: os selos de texto da linha **como aparecem** ("Isento IR",
  "Investidor Qualificado", "Sofisticado"). O modelo transcreve; quem interpreta é o `interpret.py`.
- Em debênture o nome é o próprio emissor ("ARTERIS S.A."): `emissor` = o nome, como aparece.

### 5.2 Interpretação (`interpret_offer`)
- `DEBENTURE` passa a ser suportado. Taxa: mesmas regras de hoje ("x% a.a." sem indexador é prefixado).
- Isenção pelo print: `True` se algum selo, sem acento e em minúsculas, contém "isento" ou "isenta";
  senão, `None` (desconhecida). A conferência (5.3) decide o valor final.
- **Ordem:** a isenção pelo selo é lida **antes** de `choose_rate`, e `choose_rate` passa a recebê-la
  (hoje decide por `tipo in ir_exempt_types`, `selection.py:57,73`). Debênture com selo isento se comporta
  como CRA na escolha da taxa (descarta "equivalente CDB" e o bruto equivalente); sem selo, como CDB.
- Selo de investidor qualificado: a oferta **entra normalmente** (o usuário tem mais de R$ 1 milhão
  investido; decisão de 2026-12-07), com nota `Público: investidor qualificado` e um selo informativo
  "Qualificado" no card, para lembrar que a plataforma pode pedir o termo de declaração antes da compra.
  Não é alerta de risco e não muda a ordenação. Selo de investidor **profissional** (R$ 10 milhões):
  mesmo tratamento, selo "Profissional".

### 5.3 Conferência pelo código (nova, `app/imports/conferencia.py`)
Entrada: o código, o indexador e a isenção lidos do print. Fontes: o snapshot do SND
(`parse_incentivadas`) e o arquivo diário da ANBIMA (`parse_debentures`), **reaproveitando o
`RadarService`**: antes de aplicar um item com debênture, a importação garante que o radar tenha o SND e o
ANBIMA do dia (`refresh`, no máximo uma vez por dia, fora do lock) e lê `carregar_entrada`. Falha de
rede: segue sem conferência, com nota.

| Situação | Resultado |
|---|---|
| SND tem o código | `isento_ir` = SND. Se o print disse isenta e o SND diz `N`: **falha aberta** "Isenção divergente: print diz isenta, SND diz tributada" |
| SND não tem o código, print diz isenta | isenta, nota `Importado: isenção pelo selo da plataforma, não conferida no SND` |
| SND não tem o código, print sem selo | **tributada** (o lado conservador), nota `Importado: isenção desconhecida, assumi tributada` |
| ANBIMA tem o código e o indexador difere do lido | **falha aberta** "Indexador divergente: print X, ANBIMA Y" |
| ANBIMA tem o código e taxa indicativa | nota `Taxa indicativa ANBIMA em dd/mm/aaaa: 17,20%` |
| Sem código no print | sem conferência; regras do print; nota `Importado: sem código, não conferido` |

A falha aberta usa o fluxo de hoje (`import_failures`): o usuário corrige no formulário e resolve.
- Nas falhas de divergência, o formulário vem com **o campo divergente vazio** e a mensagem mostra os dois
  valores: o usuário escolhe, nada é decidido em silêncio. `isento_ir` é obrigatório no formulário para
  debênture (a validação já recusa nulo).
- Renovação (`upsert_offer`, `service.py:188`): quando a oferta já existe e a nova leitura trouxe
  `isento_ir` conferido no SND diferente do guardado, atualiza `isento_ir` e anota a mudança em
  `observacoes`.
- Injeção: `ImportService` não conhece o `RadarService` hoje; passa a recebê-lo no `deps.py`. A chamada a
  `refresh` acontece fora do lock compartilhado (`ImportService._lock` é o mesmo do radar) e pode esperar o
  `_refresh_lock` do radar; isso é aceitável (o worker é um só).

## 6. Interface
- Tipo "Debênture" no formulário de produto, com o campo **Isenta de IR (Lei 12.431)** sim/não,
  obrigatório só para esse tipo.
- Card: selo "Isenta" ou "Tributada" ao lado do selo "Sem FGC" que já existe para produtos sem cobertura,
  **só em debênture** (nos outros tipos a isenção decorre do tipo).
- Filtros e ordenação: debênture entra onde CRA e CRI entram.

## 7. Restrições
Regras do `CLAUDE.md`: `Decimal`, taxas como fração, IR por dias corridos, valores como string na API,
alíquotas em `Settings`, testes sem rede (fixtures do SND e da ANBIMA já existem em
`tests/fixtures/radar/`), TDD, alertas `PROJECAO` onde houver projeção.

## 8. Perguntas ao usuário
Nenhuma em aberto.

## 9. Decidido pelo usuário
- Abordagem B; nível 2 de IR; todas as debêntures (isentas e tributadas).
- Ofertas para investidor qualificado entram normalmente, com selo informativo (o usuário tem o patrimônio;
  a declaração à corretora é feita por ele quando precisar).

## 10. Calls do orquestrador (corrigíveis)
- Isenção desconhecida vira tributada (não favorece a debênture).
- Nível 2 vale também para CDB tributado com juros periódicos (mesma conta, sem custo extra).
- Taxa indicativa da ANBIMA vai como nota com data, não como campo vivo (fica velha; o Radar é o lugar do
  dado atual).
- Divergência print × fonte oficial: campo vazio no formulário, os dois valores na mensagem.
- Código do papel sem campo próprio; `offer_key` igual.


# Radar de crédito privado (debêntures, CRA, CRI) — design

Data: 2026-12-06 · Status: em revisão pelo usuário

## 1. Intenção

O usuário está começando em crédito privado. Hoje o Liquido só compara o que ele cadastra ou importa de
prints; não mostra o mercado em volta. O **Radar** é uma tela para **ver o que existe e o que mudou** no
mercado de debêntures, CRA e CRI, **com os sinais de alerta à vista**, para aprender a ler o mercado e
notar oportunidades que a maioria não acompanha. O usuário não vai comprar agora: o Radar é de
observação, não de decisão de compra.

**Por quê:** "monitorar boas oportunidades, mesmo que venham com alertas", inclusive títulos que o mercado
quase não acompanha.

## 2. Objetivos, não-objetivos e anti-objetivos

### Objetivos
- Listar debêntures, CRA e CRI com taxa, vencimento, indexador, emissor e os alertas de cada um.
- Ordenar pelo **prêmio sobre o Tesouro** (quanto o título paga acima do Tesouro de prazo e indexador parecidos).
- Guardar o histórico diário e mostrar **o que mudou**: títulos novos, que saíram, taxa que subiu/caiu,
  preço que despencou, título que entrou em atraso, ofertas públicas novas.
- Tudo com **fontes gratuitas e oficiais**, e automático onde a fonte permite.

### Não-objetivos (v1)
- Calcular valor líquido na data alvo para títulos do Radar (o Comparador continua sendo o lugar disso).
- Botão "levar para o Comparador".
- Alertas por notificação no celular.
- Recomendar compra.

### Anti-objetivos (falharia mesmo "funcionando")
- **API paga**, de qualquer fornecedor, nem como opção futura (decisão do usuário: ferramenta pessoal e gratuita).
- **Contornar CAPTCHA** ou proteção anti-robô (o ANBIMA Data protege a API de CRI/CRA com reCAPTCHA).
- Mostrar dado velho sem avisar: toda linha e todo bloco mostram a **data do dado** (ANBIMA D0; CVM tem
  1–2 meses de atraso).
- Esconder o risco: taxa alta aparece junto do motivo provável (preço abaixo do par, atraso, subordinação).
- Afirmar isenção de IR que não foi confirmada.

## 3. Fontes (verificadas em 2026-12-06)

| Fonte | O que traz | Como entra | Frequência |
|---|---|---|---|
| ANBIMA — Mercado Secundário de Debêntures | ~1.260 debêntures com taxa indicativa, preço, duration | Download automático | Diária (~22h do D0) |
| CVM Dados Abertos — Informe Mensal de CRA e de CRI | Cadastro e saúde de cada CRA/CRI | Download automático | Mensal, com 1–2 meses de atraso |
| CVM Dados Abertos — Ofertas Públicas (Resolução 160) | Ofertas novas registradas (debênture, CRA, CRI) | Download automático | Contínua |
| SND (debentures.com.br, mantido pela ANBIMA) | Cadastro de todas as debêntures, com a marca **Lei 12.431** (incentivada) | Download automático | Diária (verificar 1x por dia) |
| ANBIMA Data — preços de CRI/CRA | Taxa indicativa de CRI/CRA | **Arquivo exportado pelo usuário** no navegador e enviado ao Liquido | Quando o usuário quiser |
| Tesouro Transparente (já usado) | Taxas do Tesouro | Já existe em `app/data/tesouro.py` | Diária |

### 3.1 ANBIMA debêntures
- URL: `https://www.anbima.com.br/informacoes/merc-sec-debentures/arqs/dbYYMMDD.txt`
  (o caminho documentado na página, `/merc_sec_debentures/arqs/`, dá 404).
- latin-1, separador `@`, 1ª linha título, 2ª vazia, 3ª cabeçalho:
  `Código@Nome@Repac./  Venc.@Índice/ Correção@Taxa de Compra@Taxa de Venda@Taxa Indicativa@Desvio Padrão@Intervalo Indicativo Minimo@Intervalo Indicativo Máximo@PU@% PU Par / % VNE@Duration@% Reune@Referência NTN-B`
- Taxas em % com vírgula (`0,889` = 0,889%); `--` ou vazio = sem valor. Para `DI + x%` a taxa é o spread
  sobre o DI; para `IPCA + x%`, a taxa real; para `PREFIXADO`, a taxa nominal; para `% do DI`, o percentual.
- No nome: `(*)` = tem cláusula de resgate ou amortização antecipada; `(**)` = a cláusula já está em período de
  exercício. Os marcadores saem do nome do emissor.
- Ficam online os últimos 5 dias úteis.
- **Não informa** se a debênture é incentivada (Lei 12.431, isenta de IR para PF).
- Amostra real: arquivo de 04/12/2026 (1.261 títulos: 658 IPCA+, 573 DI+, 23 PRE, 5 %DI, 1 IGP-M).

### 3.2 CVM Informe Mensal de CRA / CRI
- URL: `https://dados.cvm.gov.br/dados/SECURIT/DOC/INF_MENSAL_{CRA|CRI}/DADOS/inf_mensal_{cra|cri}_{ano}.zip`
- ZIP com 8 CSVs (`;`, latin-1). Usados no v1:
  - `classe`: `Codigo_CETIP` (código B3, chave de junção), `Codigo_ISIN`, `Data_Referencia`, `Data_Vencimento`,
    `Situacao` (`Adimplente` / `Em atraso`), `Taxa_Juros` (texto livre: `IPCA + 6,3104% a.a.`, `100,0000% CDI`),
    `Tipo_Oferta` (`Público em geral` / `Qualificados` / `Profissionais`), `Classe` (`Sênior` / `Mezanino` /
    `Subordinada`), `Classificacao_Risco_Atual`.
  - `geral`: `Companhia_Emissora` (securitizadora), `Agencia_Classificadora`, `Tipo_Lastro`, `Tipo_Segmento`.
  - `direitos_creditorios`: inadimplência por faixa (`Nao_Pagos_*`), `Maior_Devedor`, concentração
    (`Cinco_/Dez_/Vinte_Maiores_Devedores`), garantias, pré-pagamentos.
- Junção entre CSVs: `CNPJ_Emissora` + `Codigo_Identificacao_Certificado` + `Data_Referencia`.
- Usar sempre a `Data_Referencia` mais recente de cada título e a `Versao` mais alta (reenvios).
- Out/2026: 1.114 CRAs (1.023 adimplentes, 102 em atraso, 319 para público em geral); 2.493 CRIs (2.191
  adimplentes, 302 em atraso, 341 para público em geral).
- **O CRI difere do CRA**: no lugar de `direitos_creditorios` vem `creditos`, onde `Concentracao` é texto
  (`Concentrado`/`Pulverizado`) e não há `Maior_Devedor`. No CRA, `Maior_Devedor` é fração (1.00 = 100%).
  `Duration_Carteira` é texto livre. Números em ponto decimal; taxas com vírgula.
- `Codigo_CETIP` pode se repetir no mesmo mês (séries com ISIN diferentes): fica a linha de `Versao` mais alta e,
  no empate, a primeira.
- `Taxa_Juros` é texto livre e variado (`IPCA + 6,3104% a.a.`, `IPCA+ 7,5% a.a`, `6,5 a.a + IPCA`,
  `100% CDI + 8% a.a.`, `CDI + 1,5%`, `DI + 2%`, `110% do CDI`, `PRÉ 12% a.a`, `12% a.a.`, `IGP-M + 11,0%`).

### 3.3 CVM Ofertas públicas
- URL: `https://dados.cvm.gov.br/dados/OFERTA/DISTRIB/DADOS/oferta_distribuicao.zip`, arquivo `oferta_resolucao_160.csv`.
- Usados: `Numero_Processo`, `Valor_Mobiliario` (só `Debêntures`, `Certificados de Recebíveis Imobiliários`,
  `Certificados de Recebíveis do Agronegócio`), `Nome_Emissor`, `Data_Registro`, `Status_Requerimento`,
  `Publico_alvo` (`Público Geral` / `Qualificado` / `Profissional`), `Valor_Total_Registrado`,
  `Titulo_incentivado` (`S`/`N`/vazio), `Identificacao_devedores_coobrigados`.
- **Não traz taxa nem vencimento.** No Radar aparecem numa lista própria de "ofertas novas" (sem código B3 ainda).

### 3.4 SND — cadastro de debêntures (Lei 12.431)
- URL: `https://www.debentures.com.br/exploreosnd/consultaadados/emissoesdedebentures/caracteristicas_e.asp?tip_deb=publicas`
  (~6 MB, latin-1, **tab** como separador; linhas de aviso antes do cabeçalho, que começa em `Codigo do Ativo`).
- Coluna `Deb. Incent. (Lei 12.431)`: `S`/`N`. Chave: `Codigo do Ativo`, **o mesmo código do arquivo da ANBIMA**.
- Em 06/12/2026: 10.113 debêntures (4.900 registradas); as 1.260 do arquivo da ANBIMA de 04/12 casaram todas
  pelo código, 658 incentivadas.

### 3.5 ANBIMA Data — exportação manual de CRI/CRA
- A API do ANBIMA Data exige token de reCAPTCHA (401 `token cannot be blank`). **Não é contornada.**
- O usuário exporta a lista de preços de CRI/CRA no navegador e envia o arquivo numa área de upload do Radar.
- Formato (exemplo do usuário, `precos-cri-cra.csv`, exportado em 2026-12-06):
  - CSV `;`, Windows-1252, decimal com vírgula, datas `dd/mm/aaaa`. O cabeçalho tem espaços em volta dos `;`
    e um espaço no fim: `Data de Referência ; Risco de Crédito ; Emissor ; Série ; Emissão ; Código ; Vencimento ;
    Índice / Correção ; Taxa Compra ; Taxa Venda ; Taxa Indicativa ; Desvio Padrão ; PU ; % PU Par / % VNE ;
    Duration ; Referência NTNB ; % Reune`.
  - **Um arquivo traz 5 dias úteis** (30/11 a 04/12 no exemplo), uma linha por título por dia, algumas centenas
    de títulos por dia (só os que a ANBIMA precifica; a CVM lista ~3.600).
  - Não há coluna de tipo: código que começa com `CRA` é CRA; o resto é CRI.
  - `Risco de Crédito` é o devedor (Raízen, Sendas...); `Emissor` é a securitizadora. Vem com espaços nas
    pontas, nomes cortados e às vezes vazio.
  - `Índice / Correção`: `100% do DI`, `100,5% do DI`, `DI + 0,35%`, `IPCA + 6,2%`, `IPCA + 0%` ou **vazio**.
    As linhas com índice vazio têm taxas de 13–21% a.a., nível de prefixado: vazio = prefixado.
  - As taxas seguem o índice: `% do DI` → percentual do DI (`101,0402` = 101,04% do DI); `DI +` → spread;
    `IPCA +` → taxa real; prefixado → taxa nominal. Pode haver spread negativo (`-0,069`).
  - Campo sem valor = vazio. Há linhas só com PU e `% PU Par` (Raízen a 54% do par, sem taxa) e linhas sem nada.
  - `% Reune` vem com `%` (`5%`). `Referência NTNB` é data. `Vencimento` `31/12/9999` = sem vencimento.
- O parser casa as colunas pelo nome sem acento, caixa ou espaços, ignora colunas extras e reclama, em pt-BR, de
  coluna que falta. Aceita UTF-8 (com ou sem BOM) caso o arquivo seja salvo de novo no Excel.
- Junção com a CVM pelo código B3. Título que está só no arquivo entra mesmo assim, sem dados da CVM.
- Frequência: como o arquivo cobre 5 dias úteis, exportar uma vez por semana já não deixa buraco no histórico.

## 4. Abordagens consideradas

| Abordagem | Trade-off | Decisão |
|---|---|---|
| A) Régua: comparar cada oferta vista na corretora com a taxa justa da ANBIMA | Responde "esta oferta é boa?"; não ajuda a descobrir | Fica para depois |
| **B) Radar: tela de descoberta com histórico e "o que mudou"** | Mostra o mercado e as mudanças; exige guardar histórico | **Escolhida pelo usuário** |
| C) ANBIMA Feed (API oficial paga, ~R$ 778/mês só CRI/CRA) | Cobertura completa e automática; paga | Descartada pelo usuário, de forma definitiva |

Monitoramento: o usuário escolheu **tela + o que mudou** (contra só a tela, ou alertas no celular).
CRI/CRA: **estrutura e saúde pela CVM (proposta do usuário) + preço pelo arquivo exportado**; ler o ANBIMA Data
contornando o reCAPTCHA foi recusado.

## 5. Comportamento

### 5.1 Lista
Cada linha: código, tipo (DEB/CRA/CRI), emissor, vencimento, taxa (ex.: `IPCA + 7,25%`), prêmio sobre o Tesouro,
preço em % do par (quando há), IR, alertas, e o selo de mudança (novo, ↑, ↓).

```
Radar · debêntures de 04/12/2026 · CRA/CRI: CVM out/2026, preços de 01/12/2026
Código       Tipo Emissor          Venc.       Taxa          Prêmio  Preço  IR        Alertas
AEGPA4       DEB  AEGEA SANEAMENTO 25/10/2028  DI + 4,73%    +4,73   98%    tributado resgate antecip.
CRA019003V2  CRA  APARECIDA ...    16/07/2029  100% CDI      —       —      isento    só profissionais
```

### 5.2 Prêmio sobre o Tesouro
Diferença, em pontos percentuais, entre a taxa do título e a do Tesouro de mesmo indexador e vencimento mais
próximo (taxa de compra do dia, `TesouroQuote.taxa_compra`):
- IPCA + x → menos a taxa real do Tesouro IPCA+ (sem ou com juros semestrais: o de vencimento mais próximo).
- Prefixado → menos o Tesouro Prefixado de vencimento mais próximo.
- DI + x → o próprio spread `x` (o Tesouro Selic rende ~CDI).
- % do DI → `(p − 1) × CDI atual` (a partir do snapshot de mercado; sem CDI, sem prêmio).
- IGP-M ou texto que não dá para interpretar → sem prêmio, alerta "taxa não interpretada".
Taxa usada: a indicativa quando existe; senão a de emissão (CVM), com o rótulo "taxa de emissão".
**Títulos sem preço de mercado ficam num grupo separado, abaixo dos que têm**, ordenados entre si pelo prêmio
calculado com a taxa de emissão (uma emissão antiga de IPCA+9% não pode aparecer no topo como se fosse taxa de hoje).

### 5.3 IR
- CRA e CRI: "isento" (PF; já são isentos em `Settings.ir_exempt_types`).
- Debêntures: pela coluna `Deb. Incent. (Lei 12.431)` do SND, casando **só pelo código exato**:
  `S` → "isento (incentivada)"; `N` → "tributado"; código fora do SND ou SND indisponível → "verificar".
  Nada de casar por nome.

### 5.4 Alertas (cada um com explicação curta em pt-BR, para quem está aprendendo)
| Alerta | Regra |
|---|---|
| Em atraso | CVM `Situacao` = `Em atraso` |
| Só qualificados / Só profissionais | CVM `Tipo_Oferta` |
| Subordinada / Mezanino | CVM `Classe` |
| Preço abaixo do par | `% PU Par` < limite (padrão 90%) |
| Cláusula de resgate em exercício | `(**)` no nome |
| Pouco negociado | sem `% Reune` |
| Taxa incerta | desvio padrão acima do limite (padrão 0,5 p.p.) |
| Sem preço de mercado | CRA/CRI sem arquivo da ANBIMA |
| Dado antigo | data do dado mais velha que o limite (padrão: ANBIMA 3 dias úteis; arquivo exportado 7 dias) |

Os limites ficam em `Settings` (regra 5 do CLAUDE.md).

`(*)` (tem cláusula de resgate antecipado) **não é alerta**: é comum demais (a prévia com dados reais mostrou que
derrubava quase tudo). Aparece como rótulo informativo "pode ser resgatada antes".

### 5.5 Quais CRA/CRI entram
Da CVM entram os títulos cuja última `Data_Referencia` está entre os 2 meses mais recentes do arquivo (tolera quem
entrega atrasado) e cujo `Data_Vencimento` não passou. "Saíram" (CVM) = estavam no conjunto incluído pela regra acima no
informe anterior e não estão no atual (quem só atrasou a entrega continua incluído).

### 5.6 Filtros
Tipo; indexador; "vence até" (opcional, usando o horizonte do Comparador); "só os que posso comprar"
(público em geral; **desligado por padrão**, o usuário quer ver tudo); "esconder em atraso" (desligado).

**Prazo máximo (decisão do usuário, 2026-12-06):** títulos que vencem em mais de 10 anos (ou sem vencimento) não
aparecem na lista nem em "o que mudou". O limite fica em `Settings` (`radar_prazo_maximo_anos`, padrão 10) e o
cabeçalho mostra a data de corte. O detalhe de um título continua acessível pelo código.

### 5.7 O que mudou
Cada fonte é comparada com a **sua** foto anterior: ANBIMA com o dia útil anterior (e, no painel, também com
5 dias úteis antes); CVM com o informe do mês anterior; arquivo exportado com o envio anterior. O selo da linha
(novo, ↑, ↓) usa a foto anterior; o painel "O que mudou" mostra as duas janelas da ANBIMA.
- títulos novos e títulos que saíram;
- taxa indicativa que mudou mais que o limite (padrão 0,5 p.p.);
- preço que caiu mais que o limite (padrão 5%), medido em `% PU Par` (o PU cai sozinho a cada pagamento de juros e amortização);
- título que passou a `Em atraso` (entre informes da CVM);
- ofertas públicas registradas nos últimos N dias (padrão 30, em `Settings`).

### 5.8 Detalhe do título
Abre ao tocar na linha: todos os campos da fonte, os dados de saúde da CVM (inadimplência por faixa, maior
devedor, concentração, garantias), o histórico da taxa indicativa (gráfico simples) e a data de cada dado.

## 6. Arquitetura

- `app/data/anbima_debentures.py`: download e parser do arquivo diário.
- `app/data/cvm.py`: download e parser dos informes (CRA, CRI) e das ofertas.
- `app/data/snd.py`: download e parser do cadastro de debêntures (marca Lei 12.431).
- `app/data/anbima_data_drop.py`: parser do arquivo exportado.
- `app/domain/radar.py`: junção das fontes, prêmio, alertas, filtros, diferenças entre fotos. Puro, sem I/O.
- `app/data/radar_repo.py` + tabelas novas em `db.py`: fotos por (fonte, data) e títulos por foto.
- `app/api/radar.py`: lista, detalhe, histórico de um título, upload do arquivo, atualizar agora.
- Frontend: página `/radar` (rota nova e item no menu), componentes de linha, detalhe e "o que mudou".
- **Atualização**: um `liquido-radar.timer` do systemd (ao lado do `liquido.service`) chama a atualização às
  23h e às 8h (repescagem). Na primeira vez, busca os 5 dias úteis que a ANBIMA mantém. CVM e SND são baixados uma vez
  por dia e só reprocessados se o arquivo mudou. O timer usa `Persistent=true` (roda o que perdeu com a máquina desligada). Abrir o Radar não dispara download (botão "atualizar agora" sim).
- Testes com fixtures reais recortadas (arquivo ANBIMA de 04/12/2026, CSVs da CVM de out/2026, exportação do
  usuário); nenhum teste acessa a rede (regra 6).
- Taxas como fração `Decimal` no domínio (regra 2); a conversão de `%` só nos parsers; Decimal como string na API (regra 4).

## 7. Decisões do orquestrador (podem ser corrigidas pelo usuário)
- Ordenação padrão pelo prêmio sobre o Tesouro, decrescente.
- Atualização por timer do systemd às 23h e 8h, em vez de buscar ao abrir a página.
- Histórico guardado para sempre, só com os campos que o detalhe e as diferenças usam (dezenas de MB por ano).
- "Só os que posso comprar" e "esconder em atraso" desligados por padrão.
- Limites de alerta padrão: preço < 90% do par, desvio > 0,5 p.p., mudança de taxa > 0,5 p.p., queda de preço > 5%.
- Ofertas novas numa lista à parte, sem prêmio (não há taxa de mercado nem código B3 ainda), dos últimos 30 dias.
- `(*)` vira rótulo informativo, não alerta (5.4).
- Títulos sem preço de mercado num grupo separado, abaixo dos que têm (5.2).
- IR de debênture pelo SND, só por código exato (5.3).
- CDI para o prêmio de `% do DI`: `selic_meta − spread_cdi_selic` (o snapshot de mercado não tem CDI).
- Limite de "dado antigo" da CVM: 75 dias desde a `Data_Referencia` (em `Settings`).
- Os limites novos aparecem na página Configurações, numa seção "Radar".
- O Radar é uma página própria; `/mercado` (índices e Tesouro) não muda. Abrir o Radar usa só dados já guardados.

## 8. Pendências
- (nenhuma: o exemplo do arquivo exportado chegou em 2026-12-06; ver 3.5)

# FGC por conglomerado (Bruto + Liquido) — design

Data: 2026-12-07 · Status: aprovado (2026-12-07)

## 1. Intenção

O limite do FGC é de **R$ 250 mil por CPF por conglomerado** (principal + rendimento), com teto de **R$ 1 milhão
a cada 4 anos**. O usuário quer saber, sempre atualizado, **quanto tem em cada conglomerado** e, ao olhar uma
oferta de CDB/LCI/LCA no Liquido, **se ela estouraria o limite** do grupo do emissor.

- O **Bruto** (`~/dev/bruto`) é o consolidador: os saldos vêm sempre dele (decisão do usuário).
- O **Liquido** ganha uma aba **FGC** que mostra a exposição vinda do Bruto e usa os mesmos dados para alertar
  nas ofertas.
- A base de conglomerados vem do **IF.data do Banco Central** (público e gratuito), guardada localmente.

**Por quê:** diversificar dentro do FGC exige saber o grupo de cada emissor; nome parecido não garante o mesmo
grupo (e nome diferente não garante grupo diferente). Hoje o Bruto agrupa por trechos de nome numa lista fixa.

## 2. Objetivos, não-objetivos e anti-objetivos

### Objetivos
- Guardar o cadastro de instituições do IF.data com o conglomerado prudencial de cada uma; atualizar quando sair
  data-base nova (trimestral).
- Ligar cada emissor (nome como aparece no extrato do Bruto ou no print do Liquido) a um CNPJ do IF.data, **com
  a confirmação do usuário**, uma vez por nome.
- Deixar o usuário **juntar grupos** que o Banco Central separa (ex.: Original e PicPay, ambos da J&F).
- Mostrar, por conglomerado: total aplicado em produtos com FGC, % do limite, folga, posições que o compõem.
- Mostrar o total protegido contra o teto de R$ 1 milhão.
- No Comparador do Liquido, alertar quando uma oferta com FGC estouraria o limite do grupo do emissor.

### Não-objetivos (v1)
- Projetar o rendimento das posições que o usuário já tem (o saldo é o do último extrato no Bruto).
- Buscar dados no site do FGC (não há API aberta; o IF.data é a fonte oficial e legível por máquina).
- Notificações no celular.
- Decidir a regra do FGC caso a caso (o IF.data é a melhor aproximação pública; ver 3).

### Anti-objetivos (falharia mesmo "funcionando")
- Um emissor cair em grupos diferentes no Bruto e no Liquido (por isso uma base só, no Bruto).
- Vincular emissor a CNPJ **sem confirmação do usuário** (casar por nome é só sugestão).
- Mostrar a exposição sem a data dos dados (data-base do IF.data e data do extrato de cada posição).
- Liquido mostrar "dentro do limite" quando o Bruto não respondeu: sem Bruto, diz que não sabe.
- Qualquer escrita do Liquido no Bruto além de vínculos e junções (o Liquido nunca altera posições).

## 3. Fonte: IF.data (verificada em 2026-12-07)

- URL: `https://olinda.bcb.gov.br/olinda/servico/IFDATA/versao/v1/odata/IfDataCadastro(AnoMes=@AnoMes)?@AnoMes=AAAAMM&$format=json`
- Uma linha por instituição, com: `CodInst` (8 dígitos = raiz do CNPJ), `NomeInstituicao`, `SegmentoTb`, `Tcb`,
  `Uf`, `Municipio`, `CodConglomeradoPrudencial` (ex.: `C0080336`), `CodConglomeradoFinanceiro`,
  `CnpjInstituicaoLider` (8 dígitos), `Situacao` (`A` ativa / `I` inativa), `Data`.
- Data-bases trimestrais (03, 06, 09, 12), publicadas ~2 meses depois (a de 06/2026 saiu em agosto).
- Exemplos reais (06/2026): BTG Pactual, Banco Pan, Pan Financeira e Banco Sistema no mesmo prudencial
  (C0080336); Omni Banco, Omni CFI e Finsol em C0080460; **Banco Original (C0080903) e PicPay Bank (C0088022)
  em prudenciais diferentes** (mesmo controlador não financeiro, J&F); Midway, Guanabara sozinhos.
- O FGC fala em "conglomerado financeiro"; o código `CodConglomeradoFinanceiro` vem vazio para várias instituições
  (Original inclusive). **Usa-se o prudencial**; o que o BC separa e o usuário considera um grupo só, ele junta à mão.

## 4. Abordagens consideradas

| Abordagem | Trade-off | Decisão |
|---|---|---|
| **A) Bruto dono da base, dos vínculos, das junções e da exposição; Liquido consulta** | Uma fonte da verdade; Liquido depende do Bruto estar no ar | **Escolhida pelo usuário** |
| B) Liquido dono da base; Bruto consulta o Liquido | Dependência nos dois sentidos; o consolidador depende do comparador | Descartada |
| C) Cada app com sua cópia | Independentes, mas vínculos duplicados e divergentes | Descartada (anti-objetivo) |

Outras decisões do usuário (2026-12-07): vínculo emissor → CNPJ com confirmação; junção manual de grupos;
atualização da base a cada 3 meses (acompanha a publicação); saldos sempre do Bruto.

## 5. Bruto

### 5.1 Dados novos (SQLite do Bruto)
- `IfdataInstitution` — chave (`data_base`, `cod_inst`): nome, segmento, `cod_prudencial`, `cod_financeiro`,
  `cnpj_lider`, `situacao`. Guarda as data-bases baixadas (todas; são ~2.000 linhas cada).
- `IssuerLink` — chave `nome_normalizado` (sem acento, caixa, espaços repetidos e sufixos `S.A.`/`S/A`/`LTDA`):
  `cod_inst`, `nome_original`, `origem` (`bruto` | `liquido`), `confirmado_em`.
- `GroupMerge` — junção definida pelo usuário: `id`, `rotulo` (ex.: "J&F"), membros = lista de chaves de grupo
  (código prudencial, ou `INST:<cod_inst>` para instituição sem prudencial).

### 5.2 Regras
- Grupo de uma instituição = seu `cod_prudencial` na data-base mais recente; sem prudencial → ela sozinha
  (`INST:<cod_inst>`). Se o grupo está numa `GroupMerge`, vale a junção.
- Rótulo do grupo: o da junção; senão o nome da instituição líder (`cnpj_lider`) na data-base mais recente;
  senão o nome da própria instituição.
- Posição → instituição: pelo `issuer_cnpj` da posição quando houver (raiz = 8 primeiros dígitos); senão pelo
  `IssuerLink` do nome do emissor (`issuer`, ou `institution` quando o emissor está vazio, como hoje).
- Só entram posições com `fgc_covered` = verdadeiro (regra atual do Bruto), do snapshot mais recente de cada
  instituição (como `value_of` hoje). Valor = `value_of(p)`.
- Posição coberta sem vínculo: aparece num bloco "Emissores sem vínculo", contada à parte (sozinha), com sugestões.
- Sugestões de vínculo: busca por similaridade do nome normalizado contra `NomeInstituicao` das ativas
  (`Situacao = A`) da data-base mais recente; as 5 melhores.
- A lista fixa `BUILTIN_GROUPS` e o `data/conglomerates.json` deixam de ser usados para agrupar, **inclusive** no
  alerta "Risco de crédito concentrado" (`analytics/insights.py`): ele passa a agrupar pelo grupo do IF.data quando o
  emissor está vinculado e pelo nome do emissor nos demais casos (CRI, CRA e debêntures, cujos emissores são empresas,
  não instituições do IF.data). A chave dos cartões (`issuer_concentration:{grupo}`, `fgc_over:{grupo}`) usa o rótulo
  novo; cartões de bancos cujo rótulo mudar saem e voltam com a chave nova (as notas dadas neles se perdem).
- Instituição que não está na data-base mais recente ou está inativa (liquidada, incorporada, renomeada): busca e
  sugestões cobrem **todas as data-bases guardadas**, ativas e inativas; o grupo vem da data-base mais recente em que
  ela aparece, e a tela marca "não consta na data-base atual" / "inativa".
- Status por grupo: `over` (> limite), `warning` (≥ 80% do limite), `ok` (como hoje).
- Teto de 4 anos: soma de `min(total do grupo, limite)` comparada a R$ 1 milhão (como hoje).

### 5.3 Atualização da base
- Comando `bruto ifdata update`: descobre a data-base mais recente publicada (tenta o trimestre mais recente e vai
  voltando até achar dados), baixa e grava se ainda não tiver. Falha de rede: mantém o que tem e registra o erro.
- `bruto-ifdata.timer` (systemd de usuário, ao lado do `bruto-backup.timer`): uma vez por mês, `Persistent=true`.
  Só grava quando há data-base nova, então na prática muda a cada 3 meses.
- Botão "Atualizar base" na página e rota `POST /api/fgc/update`.
- Aviso de base velha: data-base com mais de 200 dias.
- Primeira carga: baixa a data-base mais recente.

### 5.4 API do Bruto (nova)
- `GET /api/fgc` → grupos (rótulo, chave, instituições-membro, total, limite, % do limite, folga, status,
  posições com nome, instituição custodiante, valor e data do extrato), emissores sem vínculo (nome, posições,
  sugestões), totais (coberto, protegido, teto 4 anos, excede?), data-base do IF.data e data da última atualização.
- `POST /api/fgc/resolve` `{nomes: [...]}` → para cada nome: `vinculado` (instituição, grupo, rótulo, total atual do
  grupo, folga) ou `sem_vinculo` (sugestões). Para o Liquido consultar as ofertas em lote.
- `PUT /api/fgc/links` `{nome, cod_inst, origem}` · `DELETE /api/fgc/links/{nome}`.
- `GET /api/fgc/merges` · `POST /api/fgc/merges` `{rotulo, membros}` · `DELETE /api/fgc/merges/{id}`.
- `GET /api/fgc/institutions?q=` → busca na data-base mais recente (para vincular à mão).
- `POST /api/fgc/update`.
- Valores Decimal como string.

### 5.5 Tela do Bruto
O cartão "Exposição ao FGC" do Dashboard passa a usar o novo agrupamento e ganha o link para vincular emissores
sem vínculo. A gestão completa (vínculos, junções) fica na aba FGC do Liquido (5.4 é a interface comum); o Bruto
não precisa de página nova.

## 6. Liquido

### 6.1 Conexão com o Bruto
- `BRUTO_BASE_URL` (padrão `http://127.0.0.1:8611`); os dois rodam na mesma máquina.
- Cliente HTTP no backend (`app/data/bruto.py`), timeout curto (2 s). O frontend fala só com o backend do Liquido
  (`/api/fgc/*` repassa ao Bruto), como o resto do app.
- Sem cache: cada abertura da aba e cada cálculo do Comparador consultam o Bruto (são dados locais e pequenos);
  é isso que mantém a aba "sempre atualizada".
- Bruto fora do ar ou erro: a aba mostra "Sem dados do Bruto (motivo)"; o Comparador volta ao alerta atual
  `FGC_LIMITE` (valor da aplicação > limite) e acrescenta o alerta "Exposição ao FGC indisponível".

### 6.2 Aba FGC (`/fgc`, item novo no menu)
```
FGC · base IF.data 06/2026 · saldos do Bruto (extratos de 30/11 a 05/12/2026)     [Atualizar base]
Protegido R$ 612.300 de R$ 1.000.000 (teto 4 anos)

J&F (Original + PicPay)      R$ 238.400   ████████████████████░  95%   folga R$ 11.600   ⚠
  CDB Original 107% CDI · XP · 30/11/2026     R$ 120.100
  ...
BTG Pactual (BTG, Pan...)    R$  80.000   ██████░░░░░░░░░░░░░░  32%   folga R$ 170.000

Emissores sem vínculo
  "Banco Gama S.A." (CDB, R$ 50.000)   sugestões: BANCO GAMA S.A. · ...      [Vincular]
  "Midway" (oferta no Comparador)       sugestões: MIDWAY S.A. - SCFI         [Vincular]

Grupos juntados à mão: J&F = C0080903 + C0088022   [Desfazer]   [Juntar grupos]
```
- Ordenação: maior % do limite primeiro.
- Limite e aviso de 80% vêm de `Settings` do Liquido (`fgc_limite`, novo `fgc_aviso_pct` = 0,80): o Liquido
  recebe os totais do Bruto e aplica os seus limites (regra 5).
- "Emissores sem vínculo" junta os do Bruto e os emissores das ofertas **ativas** do Liquido com cobertura FGC.
- Vincular: escolher uma sugestão ou buscar pelo nome/CNPJ; grava no Bruto (`PUT /api/fgc/links`, origem
  `liquido`). Juntar: escolher dois ou mais grupos e dar um rótulo.

### 6.3 Alerta no Comparador
- Para cada produto com cobertura FGC, o backend resolve o emissor no Bruto (um `POST /api/fgc/resolve` por
  cálculo, com os emissores distintos) e passa o resultado ao domínio (que segue puro, sem I/O).
- Valor da oferta para o teste = `valor_bruto` na data efetiva de saída (principal + rendimento, que é o que o FGC
  cobre). Teste: `total atual do grupo + valor_bruto > fgc_limite`.
- Alerta novo `FGC_CONGLOMERADO`: "Estouraria o limite do FGC em {rótulo}: você já tem R$ X; cabem R$ Y".
  Se já está acima sem a oferta: "Você já passou do limite do FGC em {rótulo}".
- Alerta novo `FGC_SEM_VINCULO` (informativo): "Emissor sem conglomerado vinculado: vincule na aba FGC".
- O alerta antigo `FGC_LIMITE` continua valendo (uma aplicação sozinha acima do limite).
- O saldo atual não é projetado até a data da oferta; o texto do alerta diz "saldo do extrato de dd/mm".

## 7. Testes
- Bruto: parser do IF.data com resposta gravada (recorte real de 06/2026: BTG/Pan, Omni, Original, PicPay,
  Midway, Guanabara); agrupamento com e sem prudencial, junções, vínculo por CNPJ e por nome, posições sem
  vínculo, totais e teto; rotas novas; nenhum teste acessa a rede.
- Liquido: cliente do Bruto com respostas gravadas (incluindo Bruto fora do ar); alertas `FGC_CONGLOMERADO` e
  `FGC_SEM_VINCULO` no domínio; página FGC (Vitest) e um e2e com o Bruto simulado.

## 8. Ordem de implementação
1. Bruto: plano próprio em `~/dev/bruto/docs/superpowers/plans/`, em worktree (o branch `next-session` tem
   trabalho não commitado de outra sessão). Mesclado e implantado antes do passo 2.
2. Liquido: plano próprio em `docs/superpowers/plans/`, no branch `claude/epic-einstein-30gtug`.
3. Primeira carga do IF.data e vínculo das posições atuais do Bruto (com o usuário).

## 9. Decisões do orquestrador (podem ser corrigidas pelo usuário)
- Conglomerado **prudencial** do IF.data como agrupamento (o financeiro vem vazio em vários casos).
- Rótulo do grupo = nome da instituição líder, salvo junção com rótulo próprio.
- Vínculo guardado pelo nome normalizado; vale para todas as posições e ofertas com aquele nome.
- Timer mensal que só grava quando sai data-base nova; aviso de base velha após 200 dias.
- Sem cache no Liquido; timeout de 2 s; sem Bruto, cai no alerta antigo e avisa.
- Teste da oferta com `valor_bruto` na data de saída; saldo atual sem projeção.
- Gestão de vínculos e junções na aba do Liquido; o Bruto só ajusta o cartão do Dashboard.
- `BUILTIN_GROUPS` e `conglomerates.json` deixam de agrupar, também no alerta de concentração de crédito do Bruto
  (bancos vinculados pelo grupo do IF.data, o resto pelo nome do emissor).
- Instituições inativas ou fora da data-base atual continuam vinculáveis, com o grupo da última data-base em que aparecem.

## 10. LCD (decisão do usuário, 2026-12-07)
- A LCD é emitida por bancos de desenvolvimento públicos (BNDES), que não são associados ao FGC, mas o usuário a
  considera segura **como se fosse** coberta (risco do governo). O Liquido mantém a cobertura atual da LCD no ranking
  de segurança, mas **a LCD não entra no limite por conglomerado**: não gera `FGC_CONGLOMERADO` nem
  `FGC_SEM_VINCULO` e não aparece em "Emissores sem vínculo". No Bruto, nada muda (o BNDES já fica fora do FGC).


## 11. Aba FGC enxuta (pedido do usuário, 2026-12-07)
O usuário achou a aba carregada demais: o mesmo emissor aparecia duas vezes (como grupo e na lista; carteira e
oferta com grafias diferentes) e emissores de ofertas onde ele não tem nada (ex.: Fibra) não interessam. Muda:
- **Bruto, `POST /api/fgc/resolve`:** cada nome sem vínculo traz `likely = {key, label, held}`: o grupo da 1ª
  sugestão do IF.data e quanto você já tem nele (grupos vinculados + nomes sem vínculo da carteira cujo provável é o
  mesmo grupo); `null` sem sugestão.
- **"Falta vincular"** (substitui "Emissores sem vínculo"): uma linha por grupo provável, com todas as grafias
  (carteira e ofertas). Aparece só o que toca algo que você tem: nome com saldo na carteira, ou oferta de um grupo
  onde você já tem saldo. Um clique numa sugestão vincula todos os nomes da linha (`POST /api/fgc/vinculos` com
  `nomes`). Mostra até 3 sugestões; a busca fica atrás de "outra…".
- **Grupos:** todos, com barra, um embaixo do outro (os sem vínculo com a etiqueta "sem vínculo"); a composição
  (posições, nomes vinculados) aparece ao passar o mouse (ou ao tocar, no celular). "Falta vincular" vem depois. "Juntar grupos…" abre o modo de juntar; "separar junção" fica dentro do grupo juntado. "Atualizar
  base" só aparece com a base velha ou com erro. A lista de instituições do grupo saiu.
- **Comparador:** oferta sem vínculo de um grupo onde você não tem nada não gera `FGC_SEM_VINCULO`; conta como
  exposição zero (só a oferta, rótulo = grupo provável). `FGC_SEM_VINCULO` fica para quando você já tem saldo no nome
  ou no grupo provável.

## 12. Vínculo automático quando não há dúvida (pedido do usuário, 2026-12-07)
Corrige a decisão de "todo vínculo confirmado pelo usuário" (seção 5.2) para os casos sem ambiguidade:
- **Bruto** (`ifdata.store.auto_match`): candidatos = instituições **ativas** da base mais recente, de tipos que
  emitem produto coberto pelo FGC (bancos, Caixa, SCFI, SCI, companhia hipotecária, APE; **não** DTVM, corretora, IP,
  SCD, leasing, consórcio, cooperativa — esta é do FGCoop), com uma palavra distintiva em comum com o nome. Um nome
  exatamente igual vence; senão, todos os candidatos precisam estar no **mesmo** grupo. Na dúvida, pergunta.
- Vincula com origem `auto` ao montar a exposição (`GET /api/fgc`, dashboard) e no `resolve`; o `resolve` devolve
  `auto: true` nos vinculados assim.
- Desvincular (qualquer vínculo) grava o nome em `AutoLinkBlock`: ele nunca mais é vinculado sozinho. Vincular à mão
  apaga o bloqueio.
- **Liquido:** cada grupo traz `emissores_auto`; na composição o nome aparece com "(automático)" e o × de sempre.

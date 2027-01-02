# Caixa e Reserva — documentação técnica e funcional

App de controle financeiro pessoal em **um único arquivo HTML** (`index.html`, ~1.100 linhas, JavaScript puro, sem build e sem dependências). Foi criado como Artifact do Claude e pode ser continuado no Claude Code.

- **Objetivo do usuário:** ver para onde vai o salário, perceber padrões de consumo e construir uma reserva de emergência.
- **Idioma e formatos:** interface em português do Brasil, moeda em reais (`Intl.NumberFormat("pt-BR")`), datas gravadas como `"AAAA-MM-DD"`.
- **Artifact publicado:** https://claude.ai/artifact/3t3YGdi3spYXKNZc18P18z (versão 8 na data desta documentação).
- **Última verificação:** os números abaixo são os de 06/12/2026 com os dados de exemplo (`dados-exemplo/`).

## 1. Conteúdo da pasta

| Caminho | Para que serve |
|---|---|
| `index.html` | O app inteiro (HTML + CSS + JS). |
| `DOCUMENTACAO.md` | Este arquivo. |
| `CLAUDE.md` | Resumo curto de convenções para o Claude Code ler ao abrir o projeto. |
| `dados-exemplo/seed_lanc.json` | 18 lançamentos fictícios de dezembro/2026 (total R$ 7.785,64). |
| `dados-exemplo/seed_cfg.json` | Configuração no formato **antigo** (`e1`/`e2`); serve também para testar a migração. |
| `testes/mock-db.js` | Simula o banco do Artifact (`window.claude.use("db")`) para rodar fora do Claude. |
| `testes/smoke.py` | Teste de fumaça com Playwright (Python). |
| `testes/bateria.py` | Bateria de testes de regressão (Playwright, Python). |
| `README.md` | Como usar no celular, backup e publicação no GitHub Pages. |
| `manifest.webmanifest`, `icons/` | Instalação como app (PWA). `icons/moeda.svg` é a fonte dos PNG. Ao trocar o desenho, troque também o nome dos arquivos: o Chrome só atualiza o ícone de quem já instalou se o endereço mudar. |
| `sw.js` | Service worker: abre sem internet. Página da rede primeiro; cache sem conexão ou se a rede não responder em 3 s. Guarda já na primeira visita a página, `firebase-config.js` e o SDK do Firebase (cache `caixa-reserva-externos`, que não é apagado nas atualizações). Só é registrado fora do Claude, em http(s). Troque `CACHE` ao mudar a lista de arquivos e `FB_URL` (também em `index.html`) ao mudar a versão do SDK. |

## 2. Como executar

- **Dentro do Claude (Artifact):** o app usa o banco do Artifact (`db`). Os dados ficam no servidor, compartilhados entre aparelhos do dono.
- **Nuvem (casa compartilhada):** fora do Claude, se `firebase-config.js` define `window.FIREBASE_CONFIG`, o app entra em `S.mode="nuvem"` (seção 4.3). A pessoa pode escolher "Usar só neste aparelho" (grava `caixa-reserva-modo=local` no `localStorage`).
- **GitHub Pages / celular:** mesmo modo local abaixo; instalável pela tela inicial (manifesto, ícones e `sw.js`). Veja `README.md`.
- **Fora do Claude (abrir `index.html` no navegador ou servir a pasta):** `window.claude` não existe, então o app entra em **modo local** e grava tudo em `localStorage` na chave `caixa-reserva-v1` (`{cfg, lanc, ent}`). Começa com dados vazios; os lançamentos de exemplo não são carregados sozinhos.
- **Fontes:** Inter e Space Grotesk vêm do Google Fonts. Sem internet, cai para a fonte do sistema (sem erro funcional).
- **Teste rápido:** `pip install playwright && playwright install chromium && python testes/smoke.py`.
- **Estado de carregamento:** `S.mode` vale `"db"` ou `"local"`; `S.ready` fica `true` quando as três coleções chegaram (ou imediatamente no modo local). Se o banco não responder em 10 s, aparece um aviso (`S.slow`).

## 3. Mapa do código (`index.html`)

O `<script>` está dividido por comentários `/* ====== SEÇÃO ====== */`:

| Seção | Conteúdo principal |
|---|---|
| utilidades | `brl`, `pct`, `esc` (escape de HTML, **obrigatório** para texto do usuário), `pad`, `ymd`, `parseYMD`, `todayStr`, `dim`, `fmtDM`, `sum`, `parseMoney` (aceita `1.250,50`), `moneyIn`, `uid`. Constantes `FORMAS`, `MOTIVOS`, `DIAS`, `MESES`, `MES3`. |
| configuração padrão | `DEFAULT_CFG` e `mergeCfg(saved)` (mescla e **migra** formatos antigos). |
| estado | Objeto `S` e vetor `TABS`. |
| entradas | `renda()`, `fixas()`, `extrasDoMes(y,m)`, `rendaMes(y,m)`, `entradasEm(data)`. |
| cálculos | `flowInfo(y,m)` (núcleo do fluxo de caixa), `catTotals`, `monthsWithData`. |
| persistência | `persistCfg`, `saveLanc`, `removeLanc`, `saveEnt`, `removeEnt`, `lsRead/lsWrite`, `boot`. |
| componentes | `tip` (balão), `lab`, `showPop/hidePop`, `toast(msg, desfazer)`, `ICON`, `gear`, `linha` e `linhaBarra` (itens das listas), `mesNav` (rótulo com setas e "Hoje"), `brlUn`, `tamBig`, `mesTxt`; nos formulários, `topoForm`, `valorGrande`, `campo`, `campoReais`. |
| telas | `viewHome` (Painel), `viewLanc`, `viewFluxo` (Fluxo, mês; + `graficoSaldo`), `viewPadroes` (Fluxo, ano), `viewReserva` (+ `reservaInfo`, `chegaEm`), `viewAjustes` (+ folhas `folhaMetas`, `folhaCats`, `folhaPessoa`…, montadas com `folha()`), `viewConta` (conta e casa) e `viewInicio` (primeiro uso), estas duas sem navegação (`semNav`). |
| roteamento/render | `currentView`, `navHTML`, `render`, `doRender`, `setTab`. |
| formulários | `openForm` (lançamento), `openFixaForm` (entrada do mês), `openEntForm` (entrada extra), `closeForm` e os handlers de `submit`. |
| eventos | Delegação de cliques por `data-act` e handlers de `input`/`change`. |

### Convenções

- **Renderização:** as telas são funções que devolvem string HTML; `doRender()` troca `#view.innerHTML`. `render()` adia a renderização enquanto um `input/select/textarea` dentro de `#view` tem foco (evita perder o que o usuário digita quando o banco atualiza) e também quando o foco está em trânsito (o `change` de um campo dispara ao tocar em outro); `focusout` termina o adiamento. Ao redesenhar, o foco volta ao botão equivalente (`acharDepois`).
- **Virada do dia:** `conferirDia()` roda ao voltar para o app e a cada minuto; se a data mudou, redesenha e leva para o mês novo quem estava no mês atual.
- **Eventos:** um único `click` no `document` lê `data-act` (`tab`, `sub`, `prev`, `next`, `today`, `dia`, `diaprev`, `dianext`, `edit`, `closeform`, `del`, `newfixa`, `editfixa`, `delfixa`, `newent`, `editent`, `delent`, `addcat`, `qcat`, `dset`). Para criar uma ação nova, adicione um `data-act` no HTML e um `if(a==="...")` no handler.
- **Segurança:** todo texto vindo do usuário passa por `esc()` antes de entrar em string HTML. Os balões usam `data-t="${esc(texto)}"` e `textContent`.
- **Formulários modais:** o + abre "Nova saída" com a chave Saída/Entrada (`paraent`/`parasaida`); a entrada usa `openEntForm(e,pre)`, com o campo "Confirma uma entrada prevista?" (`syncEntPrev`). `#overlay` recebe um `<form class="sheet">`; o estado fica em `S.form` (lançamento), `S.xform` (entrada do mês) ou `S.eform` (entrada extra). `closeForm()` limpa os três.
- **Tema:** variáveis CSS em `:root`. `applyTema()` sempre grava `data-tema="claro"|"escuro"` no `<html>`: a escolha de Ajustes > Aparência (`cfg.tema`) ou, em "auto", claro de dia e escuro depois do pôr do sol (`noiteAgora`, calculado para São Paulo, conferido a cada minuto). Uma cópia fica em `localStorage` (`caixa-reserva-tema`) só para pintar o tema certo antes de os dados chegarem. Tocar no título "Painel" troca dia e noite até recarregar (`temaTeste`, teste pedido pelo usuário). Não use cores fixas.
- **Telas redesenhadas (vidro):** telas com `.pnl` põem a classe `tela-painel` no `<body>`, que liga o fundo desenhado (`#fundo`) e a paleta do redesign (verde de dia, laranja à noite; **fechada com o usuário em 31/12/2026, não mudar**). As demais seguem com as cores de `:root`. Formulários novos usam `.sheet.nova`.
- **Imagem de fundo (Ajustes > Preferências):** cada aparelho pode ter a sua foto (`FOTO`). Ela é reduzida a 2000 px, regravada em JPEG (sem a localização da foto original) e guardada no IndexedDB `caixa-reserva-fundo`, fora de `S.cfg`, da nuvem e do backup; sair da conta não a apaga. `ligarFoto()` põe `com-foto` no `<body>` nas telas com `.pnl`, menos entrada e primeiro uso (`.pu`), que têm texto solto e seguem com o desenho. Vidro "cristal", escolhido pelo usuário em 02/01/2027: texto branco de dia e de noite, e `ajustarVidro()` calcula em cada caixa (`CAIXAS`) quanta luz da foto passa (`--b`), pelo trecho mais claro atrás dela, ao desenhar, rolar ou trocar dia e noite. **Com foto, todo texto precisa estar dentro de uma caixa de `CAIXAS`**; bloco novo solto na tela entra nessa lista e no CSS. O teste `foto_de_fundo_textos_legiveis_em_todas_as_telas` mede isso com fotos extremas.
- **Responsivo:** celular primeiro, barra inferior `#tabbar` (4 abas); a partir de 900 px entra a lateral `#rail` (inclui Ajustes) e o botão de engrenagem some. No celular, o botão `#fab` (+) abre novo lançamento; no computador ele some e o botão "Novo lançamento" fica no topo da lateral (`data-act="novo"`). As abas usam nomes inteiros (sem abreviação). Em Lançamentos e Fluxo, de 370 a 899 px, o mês ("dez/26") fica na linha do título (`.topo`); abaixo de 370 px ele desce para a segunda linha. Ajustes tem no celular um botão de voltar (`data-act="voltar"`) para a tela anterior (`S.volta`).
- **Gráfico:** um só, em SVG gerado à mão (`graficoSaldo`): saldo do mês em degraus; tocar ou arrastar mostra o dia em `#leitura`. Há um `ResizeObserver` que re-renderiza Painel, Fluxo e Reserva ao redimensionar.

## 4. Modelo de dados

### 4.1 Banco do Artifact (`window.claude.use("db")`)

Capability declarada na publicação: `{"db":{"rules":[{"path":"","read":"admin","write":"admin"}]}}` (só o dono/editores leem e escrevem).

| Caminho | Formato |
|---|---|
| `config/main` (documento) | Configuração, abaixo. Gravada inteira a cada mudança (`persistCfg`, encadeada em `cfgChain` para manter a ordem). Enquanto a configuração da pessoa não chegou (`S.cfgOk` falso: leitura com erro, ou sem internet e sem cópia no aparelho), `S.cfg` é só o padrão e nada é gravado; confira `cfgPronta()` antes de mudar `S.cfg`. |
| `lancamentos/<id>` | `{data, desc, cat, valor, forma, motivo, obj?}` (`obj` = id de um objetivo, ver 5.8). Gasto de todo mês: mais `{rep:"mes", dia, ate, pulos[]}`; mês mudado sozinho: mais `{serie, mes}` (ver 4.4) |
| `entradas/<id>` | Entrada lançada ou extra: `{data, desc, cat, valor, rep, ate, prev?, por?}`. `prev` = id da entrada do mês (`cfg.fixas`) que ela confirma (só com `rep:"nao"`); `cat` = tipo de entrada (`catsEntrada`). |

`id` de lançamento: `uid()` (`"l"` + tempo + aleatório). O app assina (`onSnapshot`) as três coleções no `boot()`; as mudanças locais voltam pelo snapshot.

### 4.3 Nuvem: Firebase (`bootNuvem`, `entrarNaCasa`, `ligarCasa`, `fbAdapter`)

- SDK modular 10.14.1 carregado por `import()` de `www.gstatic.com/firebasejs/` só quando há configuração. Login por **e-mail e senha** (o login Google por popup/redirect falha em PWA instalado no iPhone com domínio github.io). Firestore com cache persistente: funciona offline e as gravações sincronizam depois.
- Estrutura (ver `firestore.rules`): `usuarios/{uid}={casa}`; `casas/{id}={dono,membros[],emails[],pessoas{uid:{nome,email}},criado}`; dados em `casas/{id}/config/main`, `casas/{id}/lancamentos/{id}`, `casas/{id}/entradas/{id}`.
- `fbAdapter(casaId)` expõe a mesma interface do banco do Claude (`doc().set/delete/onSnapshot`, `collection().onSnapshot`), então `assinar(db)`, `saveLanc` etc. são os mesmos nos dois modos. As gravações não esperam o servidor: resolvem quando o aparelho guardou; se nem ele guardou, o app avisa e o formulário continua aberto.
- Estados (`NV.estado`): `carregando`, `entrar`, `semcasa`, `ok`, `erro`. Fora de `ok`, `viewConta()` substitui as telas e a navegação some. Em `semcasa` a tela pergunta "Com quem você divide as contas?" e mostra convites, confirmação do e-mail, "Levar o que há neste aparelho" e "Começar uma casa nova".
- Convite: o dono acrescenta o e-mail em `emails`; a pessoa só vê e aceita com **e-mail confirmado** (`email_verified`), acrescentando o próprio uid em `membros`. O app **não envia e-mail de convite**: "Enviar convite" (`enviarConvite`) monta uma mensagem com o link do app e o e-mail convidado e usa o compartilhamento do aparelho (WhatsApp etc.); sem ele, copia; sem cópia, abre a mensagem para copiar à mão.
- Token e confirmação: as regras olham `email_verified` **do token**. Quem confirma o e-mail pelo link e reabre o app pode ter o usuário "confirmado" com o token antigo; `prepararToken` recarrega o usuário e renova o token antes de ler a casa ou os convites (antes isso caía em "Não foi possível conectar"). `conferirDeNovo` repete a checagem ao voltar para o app e a cada 10 s na tela sem casa, então o convite aparece sozinho depois da confirmação.
- Convite para quem já está numa casa (ex.: criou uma por engano antes de confirmar o e-mail): aparece em Ajustes > Casa; a folha explica o que muda e tem "Entrar nesta casa" (`nv-trocar`); os dados da casa antiga ficam nela.
- Erros: a tela de erro só fala em internet quando o aparelho está sem conexão (ou código `unavailable`); nos outros casos mostra o código e oferece "Sair da conta". O dono remove membros (tira o uid e o e-mail); membro que não é dono pode sair. "Sair da conta" apaga o cache local do Firestore e recarrega.
- **Sem internet:** `CASA_KEY` lembra a casa da conta, e o app abre direto pelo cache do Firestore, sem esperar a rede (`entrarNaCasa(true)`); a troca de casa em outro aparelho é conferida depois. `limitarEsperaDaConta` corta em 4 s a conferência da conta na abertura. A faixa `#rede` (`mostrarRede`) mostra que está sem internet e quantas alterações faltam enviar (`PEND`). O envio só acontece com o app aberto (o iPhone não tem envio em segundo plano para apps web). "Sair da conta" com pendências pede confirmação. `migrarEntradas` (4.5) na nuvem é uma transação (`migrarNaNuvem`): só roda com internet e só grava o que falta no servidor, para uma cópia antiga não passar por cima do outro celular (`fromCache` não serve para isso: ao reabrir o app logo depois de fechar, o Firestore pode dizer que está em dia mesmo sem internet). Se `firebase-config.js` não carregar, mostra "Sem conexão" em vez de cair no modo local. Testes: `offline_*` em `testes/bateria.py`.
- `pessoas[uid].email` é gravado ao entrar (igual ao e-mail da conta) e as regras não deixam o membro trocá-lo: é por ele que o app cancela o convite de quem é removido, e sem isso a pessoa voltaria sozinha.
- Fora da casa (removida, saiu da conta ou trocando de casa) não há onde gravar: `entrarNaCasa` fecha o formulário aberto e `semCasa()` recusa a gravação, que antes caía no modo local e apagava os dados guardados ali.
- Quem lançou: `lancamentos.por = uid`; nome em `casas.pessoas[uid].nome` (`quem(l)`), mostrado só em Lançamentos (lista e edição aberta por lá; no Painel não aparece) e em Fluxo > Ano ("Quem lançou"), só quando a casa tem 2+ pessoas.
- Testes: `testes/regras.mjs` (38 casos de permissão no emulador) e os testes `nuvem_*` de `testes/bateria.py` (dois aparelhos, convite, tempo real, remoção, levar dados, sair). Rodar com `npm run test:tudo`.

### 4.2 Configuração (`S.cfg`)
Na nuvem, `persistCfg` grava só as chaves que mudaram desde a última leitura (`cfgBase`, `mergeFields`): uma mudança feita sem internet não desfaz o que a outra pessoa mudou em outra chave.

```js
{
  fixas:[{id,nome,valor,dia}],      // 1 a 4 entradas do mês PREVISTAS (salário, adiantamento…), ver 4.5
  entradasDesde:"2026-12",          // mês a partir do qual as entradas do mês precisam ser confirmadas (gravado na migração)
  ultimaCopia:"2026-12-12",          // dia da última cópia guardada, de qualquer pessoa da casa; ausente = nenhuma. Ao restaurar, vale o dia da cópia restaurada
  limite:0.7,                        // fração da renda do mês que pode ser gasta no período 1
  metas:{ess:0.6,des:0.3,fut:0.1},   // regra 60/30/10 (devem somar 100%)
  aportePct:0.1,                     // aporte sugerido = renda fixa × 10% (sem campo na tela desde 25/12/2026)
  cats:[{id,nome,tipo}],             // tipo: "Essencial" | "Desejo" | "Futuro"; 16 categorias padrão
  reservaCat:"reserva",              // id da categoria cujos lançamentos contam como aporte
  objCat:"objetivos",                // categoria "Guardar para objetivos" (tipo Futuro); mergeCfg acrescenta se faltar
  objetivos:[{id,nome,meta,prazo,guardado}], // provisões de curto prazo (até 20); meta 0 = sem meta; prazo "AAAA-MM" ou ""
  catsEntrada:[{id,nome}],           // categorias de entrada extra (13º, bônus, PPR, presente, herança…)
  reserva:{custo:null,guardado:0,aporte:300,inicio:"2027-01",colchao:1000,redirecionar:0.2,pequeno:30},
  saldo:null,                        // saldo inicial da conta: {valor,data,ja[],fora[]?}, ver 5.10
  tagCor:true,                       // etiquetas de categoria com cor própria; false = só o nome, sem cor nem ponto. Vale para a casa, como o tema
  tema:"auto"                        // "auto" (dia e noite pela hora) | "claro" | "escuro"
}
```

**Migração (`mergeCfg`):** configurações antigas com `e1`/`e2` viram `fixas` (`f1` "Entrada 1" e `f2` "Entrada 2"); `e1`/`e2` são apagadas; `fixas` é limitada a 4 itens e saneada. Se ficar vazia, volta ao padrão: uma entrada "Salário" sem valor, no dia 5 (o app não traz renda pré-preenchida; o Painel pede para informar a renda enquanto ela for zero). `reserva.inicio` fora de `AAAA-MM` (mês 01–12) volta ao padrão; o campo "Primeiro aporte" recusa texto fora desse formato (`data-kind="ym"`).

### 4.5 Entradas previstas e recebidas (`previstasDoMes`, `aReceber`, `migrarEntradas`)

- `cfg.fixas` é a **previsão**: valor e dia de sempre. A partir de `cfg.entradasDesde`, cada mês espera uma **confirmação**: uma entrada em `entradas/` com `prev` = id da previsão, data no mesmo mês, na data e no valor reais. Antes desse mês as previsões entram sozinhas no dia previsto (como antes).
- Estados de uma previsão no mês: `auto` (antes do corte), `ok` (confirmada: vale a data e o valor da entrada), `prev` (a receber), `atraso` (passou do dia, ainda conta) e `fora` (atrasada há mais de `LIMITE_ATRASO` = 5 dias: sai do cálculo até ser confirmada).
- Uma entrada confirmada sai de `extrasDoMes` e entra pela previsão: em `flowInfo` o `E` usa o dia real, então **o período começa no dia em que a entrada caiu**. `fixAte(d)` inclui o que ainda conta (projeção); `recAte(d)` só o que caiu (Painel, "Em conta hoje").
- Uma previsão é confirmada no máximo uma vez por mês. Se a previsão for excluída, a entrada que a confirmava vira entrada comum (extra).
- **Migração** (`migrarEntradas`, uma vez, quando os dados chegam): grava `entradasDesde` = mês atual e cria as entradas das previsões com valor que já caíram neste mês, na data prevista, com id fixo `m-<previsão>-<AAAA-MM>` (dois celulares migrando juntos gravam o mesmo documento). Versões antigas do app preservam `entradasDesde` (o `mergeCfg` antigo copia chaves desconhecidas), mas até atualizar contam essas entradas como extras (renda dobrada no mês atual naquele aparelho).
- **Recebi** (`receber`): um toque confirma a entrada, sem abrir formulário, com o valor previsto e a data de hoje (num mês que já passou, a data prevista). O aviso tem **Desfazer**; para corrigir valor, data ou tipo, toca-se na entrada em Lançamentos. Id fixo `m-<previsão>-<AAAA-MM>`, para dois celulares não gravarem duas. Num mês que ainda não começou, abre o formulário para conferir a data.
- **Comemoração** (`chuvaDeMoedas`): moedas estouram do botão depois que a entrada foi gravada; não aparece para quem pediu menos movimento no aparelho.
- `tipoDaPrevisao`: vale alimentação, refeição, transporte, combustível ou cultura sugere "Outras entradas"; nome com "adiant" ou "vale", "Adiantamento salarial"; senão "Salário".

### 4.3 Regras de repetição das entradas extras (`extrasDoMes`)

`rep:"nao"` (só na data), `"ano"` (todo ano, mesmo dia e mês), `"mes"` (todo mês, a partir da data). `ate` (opcional) encerra a repetição. O dia é limitado ao último dia do mês (ex.: 31 vira 30 ou 28). Entradas extras **não** geram lançamentos; são calculadas na hora.

### 4.4 Repetição de lançamentos (gastos)

No formulário de **novo** lançamento, "Repetir" oferece:
- **Não repetir:** um lançamento.
- **Parcelado:** pede quantas parcelas (2 a 60) e mostra total e mês da última. Cria um lançamento **independente** por parcela (mesmo dia e valor, `addMonths` limita ao último dia), com `(1/10)` na descrição.
- **Todo mês:** não pede quantidade. Grava **um só registro** com `rep:"mes"`, sem data final; os meses são calculados na hora por `fixosEntre` (id `<registro>~<AAAA-MM>`). `dia` guarda o dia escolhido (31 vira 28 em fevereiro e volta a 31 em março), `ate` é o último mês (vazio = sem fim) e `pulos` são os meses excluídos.

`S.lanc` tem os registros, não os meses repetidos: nas telas e cálculos use `monthLanc`, `yearLanc`, `lancEm` ou `fixosEntre`.

Ao abrir um mês de um gasto que se repete, "Mudar ou excluir" vale para Salvar e Excluir:
- **Só este mês** (padrão; "Paguei hoje" sempre usa este): grava um lançamento comum com `serie` e `mes` (id `<registro>-<AAAA-MM>`), que ocupa o lugar daquele mês. Excluir acrescenta o mês a `pulos`.
- **Este e os próximos** (`mudarProximos`, `excluirFixo`): o registro termina no mês anterior (`ate`) e outro começa no mês aberto; o passado não muda. Meses futuros já mudados sozinhos continuam mudados ao salvar e saem ao excluir. Se o gasto já tem último mês (o valor mudou depois), a mudança para nele e o aviso diz até onde vale ("de dez/26 a jan/27").

`yearLanc` (custo essencial e Fluxo > Ano) conta os gastos de todo mês só até o mês atual e nos meses que já têm outros lançamentos, para a repetição sem fim não criar meses "com dados". Repetições criadas antes desta versão são lançamentos independentes e continuam assim. Versões antigas do app mostram só o primeiro mês do gasto.

## 5. Regras de negócio

### 5.1 Renda
- `renda()` = soma de `valor` de `cfg.fixas` (renda fixa).
- `rendaMes(y,m)` = entradas do mês que contam (recebidas no valor real, a receber ou atrasadas até 5 dias no valor previsto; ver 4.5) + entradas extras do mês.

### 5.2 Fluxo de caixa e períodos (`flowInfo(y,m)`)
- As entradas fixas são ordenadas por dia (limitado ao último dia do mês). **Cada período começa no dia de uma entrada**; entradas que caem no mesmo dia (ou no mesmo dia por causa de um mês curto, ex.: 30 e 31 em fevereiro) dividem o mesmo período, cujo `nome` junta os nomes com " + "; o período 1 vai do dia 1 até o dia anterior à **segunda** entrada. Com N dias distintos de entrada há N períodos.
- Cada entrada fixa, entrada extra e lançamento pertence ao período do seu **dia** (inclusive contas ainda por pagar).
- `per[i]` = `{de, ate, nome, ent, ex, g, in, sobra}` (valores arredondados a centavos com `r2`); `sobra = entradas − gastos` **do período** (sem carregar saldo do anterior). `acum` = `anterior` + soma das sobras = caixa no fim do mês.
- `series[d].saldo` = `anterior` (saldo que veio de antes do dia 1, ver 5.10) + entradas fixas até o dia + extras até o dia − lançamentos até o dia (saldo dia a dia).
- `ini` = dia em que o saldo foi informado, se foi neste mês (senão 1). O gráfico, o menor saldo e a leitura de Fluxo > Mês começam nele: antes disso o app não sabe quanto havia na conta.
- Campos de conveniência do período 1: `g1`, `in1`, `sobra1`, `ex1`; do restante: `g2`, `in2`, `sobra2`, `ex2`; `d1`, `d2`, `n2` (nome da 2ª entrada), `temLimite` (há 2 ou mais entradas), `fixAte(d)`.
- **Limite:** `limiteR = limite × rendaMes`; `margem = limiteR − g1`; `okLimite = g1 ≤ limiteR`; `okCaixa = caixa1 ≥ 0` (`caixa1` = `anterior` + `sobra1`). O limite vale **só para o período 1** e some quando há uma única entrada.

### 5.3 "Pode gastar por dia" (`podeGastar`, Painel)
- No período 1 com limite, vale o menor valor por dia: a margem do limite até a 2ª entrada ou o caixa até a próxima entrada. Nos demais períodos: `livre = caixa`.
- Com saldo informado, nos dias antes da primeira entrada do mês o caixa vai só até a véspera dela.
- `caixa`: sem saldo informado, o saldo no fim do período. **Com saldo informado, o menor saldo de hoje até o fim do período** e, no último período, até a véspera da primeira entrada do mês seguinte (os dias divididos vão até a mesma véspera): gastar mais que isso deixaria sem dinheiro uma conta já lançada.
- `por dia = livre ÷ dias restantes do período (incluindo hoje)`. Com saldo informado, a sobra (ou a falta) do mês anterior entra na conta (decisão do usuário em 31/12/2026). Se `livre ≤ 0`, mostra R$ 0,00.
- O balão do cartão diz qual dos dois (limite ou caixa) está limitando.

### 5.4 Dias sem dinheiro (`semDinheiro`, Painel)
Primeiro trecho de dias seguidos com saldo negativo a partir de hoje: datas, quantidade de dias e quanto falta (o pior dia do trecho). Sem saldo informado, olha até o fim do mês. Com saldo, olha pelo menos 30 dias à frente, e um trecho que chega ao fim do mês continua pelo seguinte.

### 5.5 Metas 60/30/10 (Fluxo > Mês)
Soma dos lançamentos do mês por `tipo` da categoria, dividida pela **renda do mês** (com extras): Essencial e Desejo comparam com teto, Futuro com piso, em centavos. Sem renda no mês, o bloco não aparece.

### 5.6 Fluxo > Ano (`viewPadroes`)
"Gasto em <ano>" soma tudo o que saiu do caixa no ano, inclusive reserva e dinheiro guardado para objetivos; o que foi pago com objetivos fica de fora (já saiu quando foi guardado). Blocos: por mês (do mais recente ao mais antigo; tocar abre o mês), quem lançou (na casa com 2+ pessoas, pelo uid) e por motivo (sem categorias do tipo "Futuro"). Só aparece o que teve gasto. A tabela categoria × mês e a média por categoria saíram em 31/12/2026, aprovado pelo usuário. `reserva.pequeno` só fica guardado na configuração.

### 5.7 Reserva (`reservaInfo`)
- `guard = reserva.guardado + soma dos lançamentos da categoria reservaCat com data até hoje` (aportes futuros, ex.: repetidos, não contam).
- `reservaInfo(y)`: a tela Reserva e o Painel usam sempre o ano atual (a tela não troca de ano).
- Marco com meta 0 (sem custo essencial) conta como sem meta: não vira o "próximo marco" do Painel e a tela Reserva pede o custo.
- Custo essencial mensal = `reserva.custo` (se informado) ou a média mensal dos lançamentos essenciais nos meses com dados do ano. Enquanto o ano não tem um mês encerrado com dados (janeiro, ou um ano futuro), vale a média do último ano anterior com gastos essenciais (`anoDoCusto`), e a tela Reserva diz de que ano ela é.
- Marcos: colchão (`reserva.colchao`), 1, 3 e 6 meses de custo. Faltam `ceil(falta ÷ aporte)` aportes; `chegaEm(n)` diz o mês, contando do primeiro aporte (`reserva.inicio`) ou do mês atual, o que vier depois.
- `openPlanoForm` (linhas de Plano) edita aporte, início, custo essencial (em branco = média), colchão e guardado antes do app. A sugestão de aporte (`aportePct`) não aparece mais na tela.

### 5.8 Objetivos (provisões de curto prazo: `objInfo`, `pagoObj`, `doCaixa`)
Dinheiro separado para um gasto planejado (ex.: quarto das crianças). Não é investimento nem reserva de emergência.
- **Guardar:** lançamento na categoria `objCat` com `obj=<id>`. Sai do caixa (fluxo, Painel) como qualquer gasto; no 60/30/10 conta como Futuro; fica fora de "Por motivo" (tipo Futuro).
- **Pagar com o objetivo:** lançamento em outra categoria com `obj=<id>` (`pagoObj(l)`). Conta como gasto da categoria ("Para onde foi", custo essencial), mas **não** sai do caixa de novo: `doCaixa()` o tira de `flowInfo`, do Painel, das metas 60/30/10 e de Fluxo > Ano.
- **Saldo:** `guardado` inicial + guardado até hoje − pago até hoje. Lançamentos futuros só entram no "previsto". `falta = meta − saldo − usado`; com prazo, `porMes = falta ÷ meses até o prazo (incluindo o atual)`.
- "Guardar dinheiro" grava antes o que foi mudado no formulário do objetivo (`salvarObj`).
- Excluir um objetivo só é possível sem lançamentos ligados. Backup e `limpaLanc` mantêm `obj` só se for um id válido.

### 5.9 Contagem de uso (temporária: `usar`, `usoTela`, `usoEnviar`, `usoCopiar`)
- Serve para decidir o que tirar do app. Conta por `USO_DIAS` (14) a partir da primeira abertura em cada aparelho e para sozinha.
- `USO = {id, desde, n:{chave:quantidade}}`: `id` é aleatório por aparelho; as chaves são nomes fixos (`tela-…`, `bloco-…` dos `data-b`, ações de `USO_ACOES`, `salvou…`). Nunca guarda valores, descrições nem a pessoa.
- Fica em `localStorage` (`caixa-reserva-uso`) e, na nuvem ou no Claude, em `config/uso-<id>` (as regras do Firestore já permitem). O envio não passa pelo `fbAdapter`, para não aparecer como "alteração por enviar". Não entra no backup.
- Ajustes > Seus dados > "Copiar contagem de uso" soma os aparelhos da casa.
- Para remover depois da medição: a seção "contagem de uso", a linha "Copiar contagem de uso" em `viewAjustes`, as chamadas `usar`/`usoTela`, os `data-b` e os documentos `config/uso-*`.

### 5.10 Saldo inicial (`cfg.saldo`, `definirSaldo`, `saldoAnterior`, `movimentos`)
- O casal informa quanto há no banco agora (cartão "Saldo no banco hoje" no Painel; depois, tocando no número grande). Grava `{valor, data: hoje, ja}` em `config/main`; vale para os dois.
- **O valor já inclui tudo o que aconteceu até ali:** os dias anteriores e, do próprio dia, os lançamentos e entradas já lançados naquele momento (chaves em `ja`: `<id ou série>~<AAAA-MM>`). Lançar, corrigir ou excluir algo desse passado não muda o saldo. O que é lançado depois soma ou abate. Se algo do passado passa para uma data futura, conta na data nova.
- **Passa de um mês para o outro:** `flowInfo` parte de `anterior`. No mês do saldo, `anterior` é calculado para trás, para o gráfico bater com o valor informado. Meses antes do saldo, e quem não informou, continuam começando do zero.
- `f.conta(d)` = em conta no fim do dia `d`, só com o que já caiu ("Em conta hoje"). `series` é a projeção e inclui entradas atrasadas até 5 dias, também as do mês anterior.
- **Entrada prevista até hoje e não confirmada** (`semConfirmar`): o formulário pergunta se ela já está no saldo. "Já está no saldo" confirma a entrada no dia previsto, sem somar; "Ainda não caiu" mantém o **Recebi**, que soma quando cair. Sem a pergunta, o salário já depositado contaria duas vezes. As previstas para os próximos 7 dias do mês também aparecem, já em "Ainda não caiu", porque o pagamento pode cair antes: nesse caso a entrada é confirmada com a data de hoje. O registro confirmado aqui tem id fixo (`m-<entrada>-<AAAA-MM>`), para dois celulares ao mesmo tempo não criarem dois. Uma entrada do mês seguinte que cai ainda neste mês não é tratada.
- Entrada prevista do mês anterior sem confirmação continua com o aviso **Recebi** no Painel.
- `saldo.fora`: ids de entradas do mês anterior ao saldo (ou do mesmo mês) confirmadas com **Recebi** depois que ele foi informado, com data de antes dele. O dinheiro não estava no valor, então soma. Um saldo novo limpa a lista.
- Saldo negativo: opções Positivo/Negativo no formulário, porque o teclado numérico do iPhone não tem sinal de menos.
- Reserva e objetivos não devem ser somados ao saldo: o app já os tira do caixa quando são guardados.

## 6. Telas e navegação

Abas (`TABS`): **Painel**, **Lançamentos**, **Fluxo** (alterna Mês e Ano por `S.sub`, lista em `SUBS`: `caixa` = Mês, `padroes` = Ano), **Reserva** e **Ajustes** (ícone de engrenagem no celular; item na lateral no desktop). A antiga aba Análises foi unificada em Fluxo. Rotas por hash (`rotaDe`, `routeHash`, `syncHash`): `#painel`, `#lancamentos`, `#fluxo` (Mês), `#padroes` (Ano), `#reserva`, `#ajustes`; `#caixa` e as rotas antigas `#resumo` e `#analises` abrem Fluxo > Mês. Trocar de visão atualiza o hash. Tocar em Fluxo na navegação volta à última visão usada.

| Tela | O que mostra |
|---|---|
| **Painel** | Aviso para cada entrada prevista atrasada, com **Recebi**. **Em conta hoje** como o maior elemento da tela, sem cartão, com os dias sem dinheiro e quanto falta (5.4) logo abaixo; cartões para informar quanto entra por mês e o saldo (5.10) até eles existirem; "Pode gastar por dia" e a próxima conta. **Gastos do dia** (faixa de 7 dias a partir de hoje, com traço vermelho nos dias sem dinheiro; toque escolhe o dia e as setas andam 7 dias; o mês só aparece quando a faixa começa em outro mês; entradas do dia e "Em conta no fim do dia"; na casa, quem lançou). Por último, a reserva em uma linha. Medidas do Painel: grade de 8, margem lateral de 24, linhas de lista com 56, 4 tamanhos de letra (72, 28, 16, 13) e 3 pesos (400, 600, 700). O detalhe por período fica em Fluxo > Mês. |
| **Lançamentos** | Número principal: quanto falta pagar no mês (ou o gasto do mês, se não há contas a pagar). **A receber** (previsões não confirmadas, com **Recebi**, e entradas futuras), **A pagar** (3 contas e "Ver mais"; "Amanhã", "Em N dias") e **Já pagos** por dia, com quem lançou. O filtro **Tudo / Saídas / Entradas** (`S.tipoF`) fica sempre à vista, acima da lista, em um seletor de vidro (ver **Botões de vidro**), e volta a Tudo ao trocar de aba; em Entradas, o número principal é a soma das entradas lançadas e já recebidas do mês. Saídas em vermelho (`--sai`) e entradas em verde (`--entra`), cores que só existem nesta tela. A lupa abre a busca por texto e a categoria; fechar limpa os dois. Toque no item abre a edição; numa conta a pagar, **Paguei hoje** muda a data para hoje e salva. |
| **Fluxo > Mês** | Número principal: em conta no fim do mês (projeção). Gráfico do saldo dia a dia, menor saldo, saldo no início do mês ou o saldo informado, se foi neste mês (5.10) e uma linha por período; **Para onde foi** (5 maiores categorias e "Ver mais"; tocar, `vercat`, abre Lançamentos filtrado nela, e o filtro sai ao trocar de aba, `S.catVeio`); metas (5.5). O limite continua no cálculo de "Pode gastar por dia", sem cartão. |
| **Reserva** | Número principal: na reserva hoje, com quanto falta para o próximo marco. **Marcos** com o mês em que chegam; **Objetivos** (5.8) com barra; **Plano** (guardar por mês e despesas essenciais), que abre um formulário só. |
| **Fluxo > Ano** | Ver 5.6. |
| **Ajustes** | Número principal: entra por mês (`renda()`). **Entradas** (as do mês, até 4, e as extras que se repetem; as avulsas ficam só em Lançamentos e entram pelo +; as que se repetem aparecem também em Lançamentos, na data de cada mês), **Casa** (pessoas, convites, sair, remover; no modo local, "Dividir as contas"; no Claude não aparece), **Preferências** (metas, limite até a 2ª entrada em reais com a % embaixo, categorias, aparência) e **Seus dados** (guardar cópia, com o dia da última, e restaurar, trazer de planilha, contagem de uso 5.9). Cada linha abre uma folha. Metas só salvam se somarem 100%; nome e grupo das categorias gravam ao sair do campo. Remover da casa e sair dela pedem um segundo toque no mesmo botão (`armar`). |
| **Primeiro uso** | `passoInicio()` / `viewInicio()`, estado em `PU`. Aparece com a configuração já lida, sem renda e sem saldo: "Quanto entra por mês?" (até 4 entradas) e "Quanto há no banco hoje?". O saldo faz as mesmas perguntas do formulário sobre entradas que já podem ter caído (`perguntasSaldo`, 5.10). Quem já tem lançamentos vê só a pergunta da renda; quem entra numa casa que já informou não vê nenhuma. "Informar depois" vale para o aparelho (`localStorage`, `caixa-reserva-inicio`). |

**Botões de vidro.** Todos os botões usam um material só, definido em "Vidro líquido dos botões" no CSS: brilho, tom da cor do botão (`--cor`, `--tom`) e borda com luz. Salvar e outras ações principais têm mais tom; secundários e ícones, quase nenhum. Linhas de lista e o "i" de ajuda não são botões de vidro. Nos grupos (`.opcoes`, menu, faixa de dias) o vidro é o `::before` da opção com `aria-pressed="true"` ou `aria-current="page"`; a cada toque, `ondeVidro()` guarda onde ele estava e `deslizar()` anima até a opção nova (sem animação quando o aparelho pede menos movimento). Grupo de duas ou três opções usa `class="opcoes seg"` (trilho único). Grupo novo precisa de `aria-label` próprio, que é como ele é reencontrado depois de redesenhar.

Navegação de período: `S.ym` (`{y,m}`) controla o mês; em Fluxo > Ano a seta troca o **ano**. `S.dia` guarda o dia selecionado no Painel (`null` = hoje).

## 7. Comportamentos de UX já implementados

- **Campos de dinheiro** (`data-reais`, atributos em `REAIS`): os números entram pelos centavos e empurram os anteriores para a esquerda (1, 2, 3, 4 mostra 0,01, 0,12, 1,23 e 12,34); apagar faz o caminho inverso. A vírgula digitada é ignorada. Valor colado ou ditado é lido inteiro ("50" é 50,00; "1,250.00" é 1.250,00). Porcentagens, dias e parcelas não mudam.
- **Balões "i"** (`tip(texto)`): todo texto explicativo longo fica num balão clicável; um único `#pop` flutuante, preso à tela, fecha com clique fora, `Esc`, rolagem ou redimensionamento.
- **Desfazer:** excluir lançamento, entrada extra ou entrada do mês executa na hora e mostra "Desfazer" por 7 s (`toast(msg, fn)`).
- **Nova categoria:** abre uma linha vazia no topo da folha, com o teclado pronto (`S.catNova`); só é gravada quando recebe um nome. Tocar de novo com a linha vazia não cria outra.
- **Cor das categorias:** cada categoria tem uma etiqueta com cor própria (`tagCat`) no Painel, em Lançamentos e em Fluxo > "Para onde foi"; nos atalhos do formulário e em Ajustes > Categorias a cor é um ponto (`pontoCat`). `corCat(id)` escolhe a cor pelo id, sem gravar nada: as 17 categorias padrão têm cor fixa (renomear não muda), as criadas pela pessoa pegam, pela ordem, 4 cores livres e depois repetem. As cores são as variáveis `--tag`/`--tag-ink` das classes `.c0` a `.c20`, iguais de dia e de noite, com contraste mínimo de 4,5:1. "Etiquetas com cor própria", em Ajustes > Categorias (`cfg.tagCor`), desliga as cores e volta ao nome em texto simples.
- **Lançamento rápido:** o valor é o maior elemento do formulário, seguido das 5 categorias mais usadas em um toque ("Outra" abre a lista). Descrição opcional, com sugestões (`datalist` com as 40 mais usadas) e preenchimento automático (categoria, forma, motivo e valor) ao escolher uma conhecida. Forma, motivo e "Pago com" ficam em "Mais detalhes". Lembra a última forma e o último motivo; "Salvar e lançar outro". A chave Saída/Entrada no topo troca o formulário. Depois de salvar, o aviso mostra o novo "pode gastar por dia" de hoje (`efeitoHoje`), quando o lançamento cai no mês atual.
- **Minimalismo:** textos longos foram movidos para balões; informação repetida entre telas foi removida.
- **Acessibilidade:** botões reais, `aria-label`, `aria-pressed`, `aria-current`, `role="alert"` nos erros, estados nunca só por cor (ponto + texto nos chips).

### Importar lançamentos (`parseImport`, `openImportForm`, Ajustes)
- Cola linhas de planilha: separadas por tabulação (copiadas do Excel/Google Planilhas) ou por `;`. Colunas na ordem **Data, Descrição, Categoria, Valor, Forma de pagamento, Motivo** (forma e motivo opcionais: Pix e Necessidade). Uma linha de cabeçalho começando com "Data" é ignorada.
- Data `DD/MM/AAAA`, `DD/MM/AA` ou `AAAA-MM-DD` (datas impossíveis são rejeitadas). Valor via `parseMoney` (aceita `R$ 1.400,50`). Categoria, forma e motivo comparados sem acento e sem diferença de maiúsculas, pelo nome (ou id) das categorias de **Ajustes**.
- **Soma** aos lançamentos existentes (não substitui, ao contrário do backup). Repetidos (mesma data, descrição e valor) já no app são ignorados, contando quantos existem: colar de novo não duplica, mas linhas iguais na própria colagem (dois cafés iguais no mesmo dia) entram todas, menos as que já estão no app. Linhas inválidas são listadas e puladas.
- Dois passos: "Conferir" mostra quantidade, total e meses; "Adicionar N lançamentos" grava (`saveLanc`, com `por`), e o aviso tem "Desfazer" para remover só os importados.

### Backup (`backupJSON`, `parseBackup`, `importBackup`)
- Formato: `{app:"caixa-reserva", versao:1, criado, cfg, lancamentos:[{id,...}], entradas:[{id,...}]}`.
- `parseBackup` valida e saneia: ids `[\w-]{1,64}`, datas `AAAA-MM-DD` que existem no calendário (`okYMD`: mês 1–12, dia até o fim do mês), valor > 0 (itens inválidos são ignorados e contados); `cfg` passa por `mergeCfg`.
- `importBackup` substitui tudo: no banco grava `config/main`, apaga os documentos que não estão no backup e grava os do backup; no modo local troca `S` e grava no `localStorage`.
- "Copiar dados" usa a área de transferência; se o navegador recusar (como no Claude), abre o texto para copiar à mão. "Salvar arquivo" só aparece no modo local (downloads são bloqueados no Claude).

## 8. Decisões e premissas (confirmar com o usuário se mudar)

1. O limite de 70% considera a **renda do mês com extras**, e vale só para o período 1. Ainda não foi respondido se extras que chegam depois da segunda entrada devem entrar na base do limite (hoje entram).
2. A regra 60/30/10 usa a renda do mês **com** extras.
3. "Pode gastar por dia" usa o menor entre margem do limite e caixa, para nunca prometer o que o caixa não cobre.
4. "Disponível" em Gastos do dia = saldo no **fim** do dia, incluindo todos os lançamentos com data até ele.
5. Alerta de 80% do limite fixo no código.

## 9. Testes

- `testes/bateria.py` (testes de cálculos, períodos, centavos, reserva, XSS, rotas, virada do dia, foco do teclado, formulários, entradas extras, modo local, layout em 390/1200 px). Rodar `python testes/bateria.py [nome_do_teste] [-v]`.
- `testes/smoke.py` valida: migração `e1/e2 → fixas`, Painel de 06/12/2026 (sem dinheiro de 08/12 a 17/12, faltam R$ 959,64; em conta hoje R$ 3.425,00; próxima conta R$ 2.000,00; exemplo com entradas fictícias de 5.000 no dia 3 e 3.800 no dia 18) e ausência de erros JS.
- Outros cenários já verificados manualmente em navegador simulado: criar/editar/excluir de 1 a 4 entradas; 4 períodos no Painel e no Fluxo; parcelamento em 3 vezes; "Salvar e lançar outro"; desfazer exclusão; balões dentro da tela em 390 px e 1200 px; ausência de rolagem horizontal.
- Ao testar, normalize o espaço não separável (` `) que o `Intl` coloca depois de "R$".
- O console mostra erro de rede do Google Fonts em ambientes sem internet; não é bug.
- **Não verificado:** cliques na página publicada de verdade (os testes usam o banco simulado) e desempenho com milhares de lançamentos.

## 10. Backlog sugerido (em ordem)

1. Exportar lançamentos em CSV (importar de planilha e backup em JSON já existem).
2. Deslizar um item da lista para editar ou excluir; totais por forma de pagamento.
3. Editar/excluir "esta e as próximas" em compras parceladas (nos gastos de todo mês já existe, ver 4.4).
4. Configurar o limite de alerta (80%) e permitir escolher o período em que o limite vale.
5. Mostrar valores ao tocar nos pontos do gráfico de saldo.
6. Conferir contraste de textos secundários (`--ink-2`) em 12–13 px.
7. Dividir `index.html` em módulos (`dados`, `calculo`, `telas`, `estilos`) com um bundler simples, mantendo a saída em arquivo único para o Artifact.

## 11. Como continuar no Claude Code

1. Abra a pasta `caixa-reserva/` no Claude Code; ele lê `CLAUDE.md` e este arquivo.
2. Edite `index.html` (preferir mudanças pequenas e pontuais), rode `python testes/smoke.py` e, para telas novas, abra o arquivo no navegador (modo local) ou injete `testes/mock-db.js`.
3. Mantenha: `esc()` em todo texto do usuário; cores só por variáveis CSS; novas explicações em balões (`tip`); novas ações via `data-act`; datas `AAAA-MM-DD`; dinheiro como número com 2 casas.
4. **Publicar no Claude:** a ferramenta Artifact publica o mesmo caminho de arquivo e, com `url`, atualiza o mesmo link. Não é preciso redeclarar `capabilities` (a declaração do `db` é herdada). Novos campos nos documentos não exigem migração, mas leia-os com valor padrão (veja `mergeCfg`).
5. Ao mudar o formato de `config/main`, acrescente a migração em `mergeCfg` (como foi feito para `e1/e2 → fixas`), pois o documento antigo continua no banco até a próxima gravação.

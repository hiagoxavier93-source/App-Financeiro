---
name: revisao-diaria
description: Rotina diária de qualidade do “dá pra gastar?”. Corrige bugs pequenos em um PR (sem merge) e propõe 1 a 3 melhorias de UX/UI para o Hiago aprovar, mandar ao backlog ou descartar. Use na tarefa agendada da manhã, quando pedirem "rodar a revisão do app" ou quando o Hiago responder às propostas.
---

# Revisão diária do app

Objetivo: o app melhorar um pouco todo dia sem o Hiago precisar achar, anotar e pedir cada correção.
São duas partes na mesma rodada: **A. bugs** (corrige sozinho, em PR) e **B. melhorias de UX/UI** (só propõe; o Hiago decide).
Ele só precisa ler o resumo, responder às propostas e, quando quiser, dizer "pode publicar".

## Regras que não mudam
- Melhorias de UX/UI só viram código depois que o Hiago aprovar.
- **Nunca** fazer merge, publicar no GitHub Pages nem no Artifact. Isso só acontece quando o Hiago escrever "pode publicar".
- Não mexer em `firestore.rules`, `firebase-config.js` nem em nada da conta Firebase. Problemas ali vão para o backlog.
- Bugs: no máximo **um PR por dia**, com no máximo **2 correções** pequenas (o PR de melhorias aprovadas é à parte). Se já houver **3 ou mais PRs da revisão abertos** (branches `claude/revisao-*`), não abra outro: só relate.
- Antes de corrigir, confira se o assunto já está em um PR aberto ou no backlog, para não repetir.
- Siga o `CLAUDE.md` do repositório (português do Brasil, `esc()`, variáveis CSS, `flowInfo`, `mergeCfg`, testar em 390 px e 1200 px).
- Toda correção vem com um teste em `testes/bateria.py` que falha antes e passa depois.

## A. Bugs: passo a passo
1. **Preparar.** Partir da `main` atualizada. Instalar o Playwright do Python na mesma versão do Playwright do Node já instalado
   (`node -e "console.log(require('playwright/package.json').version)"`, depois `pip install playwright==<versão>`) e rodar com
   `PLAYWRIGHT_BROWSERS_PATH=/opt/pw-browsers`. Não rodar `playwright install`.
2. **Testes primeiro.** `python3 testes/smoke.py` e `python3 testes/bateria.py`. Teste que falha na `main` é o achado nº 1 do dia.
3. **Escolher o foco do dia** (para não revisar tudo, todo dia, do mesmo jeito):
   - segunda: cálculos (`flowInfo`, reserva, entradas extras, datas e meses curtos, centavos)
   - terça: dados e sincronização (três modos: Claude, nuvem, local; backup; importar; `mergeCfg`)
   - quarta: segurança (texto do usuário sem `esc()`, regras do Firestore, dados vindos de backup)
   - quinta: telas no celular (390 px) e no computador (1200 px), tema claro/escuro, acessibilidade, textos
   - sexta: formulários e validação (valores, datas, repetição, parcelado, desfazer)
   - sábado e domingo: varredura geral rápida + conferir os PRs da revisão ainda abertos (conflitos com a `main`?)
4. **Procurar de verdade.** Ler o trecho do código do foco, montar casos difíceis (dados estranhos, meses de 28 dias,
   valores com centavos, campos vazios) e confirmar o bug rodando no navegador com Playwright. Só conta como bug o que foi
   reproduzido; o resto é "melhoria" ou "suspeita".
5. **Corrigir o que for seguro.** Pequeno, local, sem mudar regra de cálculo combinada nem visual grande. Rodar a bateria inteira.
   Branch `claude/revisao-AAAA-MM-DD`, PR para `main` com: o que estava errado, como reproduzir, o que mudou, testes.
   Marcar o Hiago como responsável e revisor do PR.
6. **Anotar o resto.** Melhorias maiores, suspeitas e qualquer coisa arriscada vão para o backlog do projeto
   (memória do projeto `/backlog.md`, seção "Achados da revisão diária", uma linha por item com data). Não repetir item que já está lá.
7. Seguir para a parte B antes de avisar (um aviso só por dia).

## B. Melhorias de UX/UI: propor, não fazer
Olhar de melhoria contínua: deixar o app mais profissional, bonito e, acima de tudo, **fácil de usar**.
Inspiração de banco digital (estilo Nubank, sem copiar marca, cores ou telas). Nada desta parte vira código sem o "aprovo" do Hiago.

1. **Ler o histórico** na memória do projeto `/melhorias-ux.md` (propostas já feitas, aprovadas, descartadas) e a seção
   "Melhorias de UX no backlog" de `/backlog.md`. **Nunca repetir** uma proposta já feita, descartada ou no backlog
   (só volte a um assunto descartado se houver um motivo novo, e diga qual).
2. **Tela do dia** (rodízio para cobrir o app inteiro):
   - segunda: Painel · terça: Lançamentos (lista e formulário) · quarta: Fluxo (Caixa, Resumo, Padrões)
   - quinta: Reserva · sexta: Ajustes e primeiro uso (sem dados, informe sua renda, convite)
   - sábado: navegação e identidade visual (menu, tipografia, cores, ícones, tema escuro)
   - domingo: jornada inteira de uma tarefa comum (ex.: lançar uma conta e ver o efeito no mês), contando toques
3. **Olhar a tela de verdade.** Abrir com Playwright em 390 px (principal, é usado no iPhone) e 1200 px, com dados de exemplo
   (`dados-exemplo/` ou `testes/mock-db.js`), claro e escuro. Tirar print. Perguntas-guia:
   - Tem informação repetida ou que aparece em duas telas? Algo pode sumir ou ir para um balão `tip()`?
   - O que a pessoa mais quer ver está no topo e grande? Hierarquia: um número principal, o resto secundário.
   - Quantos toques para a tarefa comum? Dá para tirar um?
   - Textos: curtos, claros, sem jargão? Botões dizem o que fazem?
   - Alvos de toque ≥ 44 px, contraste, espaçamento e alinhamento consistentes, estados vazios que orientam.
4. **Escolher 1 a 3 propostas** (qualidade acima de quantidade; se não houver nada bom, zero). Cada uma pequena o bastante
   para caber em um PR. Redesign grande vira proposta de **um passo** dele, não do todo.
5. **Salvar os prints** em `/mnt/project-files/revisao/AAAA-MM-DD/` (ex.: `painel-390.png`) e anexar no aviso.
6. **Registrar** cada proposta em `/melhorias-ux.md` com o código `UX-AAAAMMDD-n`, título e status "proposta".

## Aviso do dia (um só, curto, em português)
```
Revisão de hoje (bugs: <foco> · UX: <tela>)
🐞 <PR aberto (link) e o que corrige, em palavras simples | nada novo, testes passando>
📌 Backlog: <títulos novos, se houver>

💡 Melhorias propostas:
1. <título> — <o que muda e por que fica melhor, 1 linha>
2. ...
Responda por número: "1 aprovo, 2 backlog, 3 descarto".

⏳ Esperando "pode publicar": <PRs ou "nenhum">
```
No máximo ~12 linhas (este formato substitui o antigo limite de 6 linhas do texto da tarefa agendada). Sem propostas no dia, tire o bloco 💡.

## Quando o Hiago responder às propostas
Ele responde na própria conversa do dia, por número (aceite variações: "aprova a 1", "1 ok", "manda a 2 pro backlog", "não quero a 3").
Proposta sem resposta continua "proposta"; não cobrar e não repetir.
- **aprovo** → implementar em PR próprio, separado do PR de bugs: branch `claude/melhoria-AAAA-MM-DD`, todas as aprovadas do
  dia juntas, com print antes/depois (390 px e 1200 px) na descrição e teste em `testes/bateria.py` quando houver comportamento.
  Seguir o `CLAUDE.md`. Status em `/melhorias-ux.md`: "aprovada (PR n)". **Não fazer merge**: publicar só com "pode publicar";
  aí status "publicada".
- **backlog** → acrescentar em `/backlog.md`, seção "Melhorias de UX no backlog", uma linha: `- AAAA-MM-DD UX-… <título>: <o que muda>`.
  Status em `/melhorias-ux.md`: "backlog".
- **descarto** → status "descartada" em `/melhorias-ux.md` (com o motivo, se ele disser). Não propor de novo.
Confirmar em uma linha o que ficou de cada número.

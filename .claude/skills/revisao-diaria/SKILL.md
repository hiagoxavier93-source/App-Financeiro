---
name: revisao-diaria
description: Rotina diária de qualidade do Caixa e Reserva. Revisa o app em busca de bugs e melhorias, corrige o que for pequeno e seguro em um PR (sem merge) e manda um resumo curto ao Hiago. Use na tarefa agendada das 7h ou quando pedirem "rodar a revisão do app".
---

# Revisão diária do app

Objetivo: o app melhorar um pouco todo dia sem o Hiago precisar achar, anotar e pedir cada correção.
Ele só precisa ler o resumo e, quando quiser, dizer "pode publicar".

## Regras que não mudam
- **Nunca** fazer merge, publicar no GitHub Pages nem no Artifact. Isso só acontece quando o Hiago escrever "pode publicar".
- Não mexer em `firestore.rules`, `firebase-config.js` nem em nada da conta Firebase. Problemas ali vão para o backlog.
- No máximo **um PR por dia**, com no máximo **2 correções** pequenas. Se já houver **3 ou mais PRs da revisão abertos** (branches `claude/revisao-*`), não abra outro: só relate.
- Antes de corrigir, confira se o assunto já está em um PR aberto ou no backlog, para não repetir.
- Siga o `CLAUDE.md` do repositório (português do Brasil, `esc()`, variáveis CSS, `flowInfo`, `mergeCfg`, testar em 390 px e 1200 px).
- Toda correção vem com um teste em `testes/bateria.py` que falha antes e passa depois.

## Passo a passo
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
7. **Avisar.** Mandar um resumo curto em português, no máximo 6 linhas:
   - "Revisão de hoje (foco: …)": PR aberto (link) e o que corrige, em palavras simples;
   - novos itens no backlog (só os títulos);
   - PRs esperando "pode publicar".
   Se não achou nada, uma linha só: "Revisão de hoje: nada novo, testes passando."

# Caixa e Reserva

App financeiro pessoal em um único arquivo (`index.html`, JS puro, sem build). Detalhes completos em `DOCUMENTACAO.md`; leia esse arquivo antes de mudar regras de cálculo.

## Regras ao editar
- Interface em português do Brasil. Datas `AAAA-MM-DD`; dinheiro como número (2 casas), formatado só na tela com `brl()`.
- Todo texto vindo do usuário passa por `esc()` antes de entrar em HTML.
- Cores apenas por variáveis CSS (há tema claro e escuro). Celular primeiro; conferir 390 px e 1200 px.
- Textos explicativos longos vão em balões: `tip("texto")`. Mantenha as telas enxutas. Formulários pequenos abrem em folhas: `folha(id, título, corpo, foco, aoSalvar)`.
- Ações novas: `data-act="..."` no HTML e um `if(a==="...")` no handler de clique do `document`.
- Configuração em `config/main`; ao mudar o formato, migrar em `mergeCfg`.
- Cálculos de caixa ficam em `flowInfo(y,m)`; não duplique essa lógica nas telas.

## Rodar e testar
- Abrir `index.html` no navegador = modo local (`localStorage`). No Claude, usa `window.claude.use("db")`.
- `python testes/smoke.py` e `python testes/bateria.py` (Playwright) com banco simulado em `testes/mock-db.js`.
- `npm install` e `npm run test:tudo`: regras do Firestore + bateria com os testes da nuvem (emulador; precisa de Java).
- Três modos: Claude (`db`), nuvem (Firebase, projeto `caixa-e-reserva` em `firebase-config.js`) e local. Testes do modo local fixam `caixa-reserva-modo=local` e rodam por http (em `file://` o localStorage some ao recarregar). Mudanças em dados devem funcionar nos três.

## Publicar no GitHub
Repositório `hiagoxavier93-source/App-Financeiro`, GitHub Pages na branch `main` (raiz). Ao mudar a lista de arquivos do app, troque `CACHE` em `sw.js`.

## Publicar no Claude
Ferramenta Artifact, mesmo caminho de arquivo + `url` https://claude.ai/artifact/3t3YGdi3spYXKNZc18P18z.

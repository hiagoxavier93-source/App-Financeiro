# Caixa e Reserva

App financeiro pessoal em um único arquivo (`index.html`, JS puro, sem build). Detalhes completos em `DOCUMENTACAO.md`; leia esse arquivo antes de mudar regras de cálculo.

## Regras ao editar
- Interface em português do Brasil. Datas `AAAA-MM-DD`; dinheiro como número (2 casas), formatado só na tela com `brl()`.
- Todo texto vindo do usuário passa por `esc()` antes de entrar em HTML.
- Cores apenas por variáveis CSS (há tema claro e escuro). Celular primeiro; conferir 390 px e 1200 px.
- Textos explicativos longos vão em balões: `tip("texto")` ou `lab(id, rótulo, texto)`. Mantenha as telas enxutas.
- Ações novas: `data-act="..."` no HTML e um `if(a==="...")` no handler de clique do `document`.
- Configuração em `config/main`; ao mudar o formato, migrar em `mergeCfg`.
- Cálculos de caixa ficam em `flowInfo(y,m)`; não duplique essa lógica nas telas.

## Rodar e testar
- Abrir `index.html` no navegador = modo local (`localStorage`). No Claude, usa `window.claude.use("db")`.
- `python testes/smoke.py` e `python testes/bateria.py` (Playwright) com banco simulado em `testes/mock-db.js`.

## Publicar no Claude
Ferramenta Artifact, mesmo caminho de arquivo + `url` https://claude.ai/artifact/3t3YGdi3spYXKNZc18P18z.

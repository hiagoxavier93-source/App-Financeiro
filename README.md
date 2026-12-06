# Caixa e Reserva

App de controle financeiro pessoal: fluxo de caixa por período, quanto dá para gastar por dia, lançamentos, análises de padrões de consumo e reserva de emergência. É um único arquivo HTML, sem build e sem servidor, e pode ser instalado no celular como um aplicativo.

## Usar no celular

1. Abra o endereço do app no celular (GitHub Pages, veja abaixo).
2. Instale na tela inicial:
   - **Android (Chrome):** menu ⋮ → **Instalar app** (ou **Adicionar à tela inicial**).
   - **iPhone (Safari):** botão Compartilhar → **Adicionar à Tela de Início**.
3. Abra pelo ícone. O app funciona sem internet depois da primeira abertura.

### Onde ficam os dados

Os dados ficam **só no aparelho**, no armazenamento do navegador. Não vão para nenhum servidor.

- Instalado na tela inicial, o app não perde os dados sozinho. Mas **limpar os dados do navegador, desinstalar o app ou trocar de celular apaga tudo**.
- Use **Ajustes → Backup** de vez em quando:
  - **Copiar dados** copia tudo como texto (cole numa nota ou mensagem para você mesmo).
  - **Salvar arquivo** baixa um arquivo `.json`.
  - **Colar dados** ou **Abrir arquivo** restauram um backup, substituindo os dados do aparelho.
- Para levar os dados de um aparelho (ou da versão no Claude) para outro: **Copiar dados** num, **Colar dados** no outro.

## Publicar no GitHub Pages

1. Envie estes arquivos para um repositório público no GitHub.
2. No repositório: **Settings → Pages → Build and deployment → Source: Deploy from a branch**, branch `main`, pasta `/ (root)` → **Save**.
3. Em um ou dois minutos o app fica em `https://SEU-USUARIO.github.io/NOME-DO-REPOSITORIO/`.

Para publicar uma nova versão, basta enviar as mudanças para a branch `main`. O app instalado recebe a atualização na próxima vez que abrir com internet.

## Arquivos

| Caminho | Para que serve |
|---|---|
| `index.html` | O app inteiro (HTML, CSS e JavaScript). |
| `manifest.webmanifest`, `icons/` | Nome, cores e ícones para instalar no celular. |
| `sw.js` | Deixa o app abrir sem internet. |
| `DOCUMENTACAO.md` | Documentação técnica e regras de cálculo. |
| `testes/` | Testes automatizados (Playwright). |
| `dados-exemplo/` | Dados fictícios usados nos testes. |

## Testes

```bash
pip install playwright && playwright install chromium
python testes/bateria.py
python testes/smoke.py
```

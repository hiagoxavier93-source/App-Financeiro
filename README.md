# dá pra gastar?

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

## Dividir as contas (casal em tempo real)

Com o Firebase configurado, cada pessoa entra com e-mail e senha, e todos os membros da "casa" veem e lançam nas mesmas contas, com atualização ao vivo. Cada lançamento mostra quem lançou. Sem configuração, o app continua funcionando só no aparelho.

### Configurar o Firebase (uma vez, uns 10 minutos, plano gratuito)

1. Acesse https://console.firebase.google.com e clique em **Criar um projeto** (pode desativar o Google Analytics).
2. **Authentication** → **Vamos começar** → **E-mail/senha** → ative a primeira opção → **Salvar**.
3. **Authentication** → **Configurações** → **Domínios autorizados** → **Adicionar domínio** → `dapragastar.com.br`.
4. **Firestore Database** → **Criar banco de dados** → local `southamerica-east1 (São Paulo)` → **modo de produção**.
5. **Firestore Database** → aba **Regras** → apague tudo, cole o conteúdo de [`firestore.rules`](firestore.rules) → **Publicar**.
6. **Configurações do projeto** (engrenagem) → **Seus apps** → ícone **</>** (Web) → apelido `Caixa` → **Registrar app** (sem Firebase Hosting).
7. Copie o objeto `firebaseConfig` mostrado e cole em [`firebase-config.js`](firebase-config.js), no lugar de `null`:
   ```js
   window.FIREBASE_CONFIG = { apiKey: "...", authDomain: "...", projectId: "...", storageBucket: "...", messagingSenderId: "...", appId: "..." };
   ```
   Esses valores não são senha: quem protege os dados são as regras do passo 5.

### Usar a dois

1. Você abre o app, toca em **Criar conta**, depois em **Criar minha casa** (pode levar os dados que já estão no aparelho).
2. Em **Ajustes → Casa compartilhada**, digite o e-mail da outra pessoa e toque em **Convidar**.
3. A outra pessoa abre o app, cria a conta **com esse mesmo e-mail**, abre o link de confirmação que chega no e-mail, toca em **Já confirmei** e depois em **Entrar nesta casa**.

Funciona sem internet: o que for lançado offline sincroniza quando a conexão voltar.

## Publicar no GitHub Pages

1. Envie estes arquivos para um repositório público no GitHub.
2. No repositório: **Settings → Pages → Build and deployment → Source: Deploy from a branch**, branch `main`, pasta `/ (root)` → **Save**.
3. Em um ou dois minutos o app fica em `https://SEU-USUARIO.github.io/NOME-DO-REPOSITORIO/`.

O endereço oficial é `https://dapragastar.com.br/`, definido no arquivo `CNAME` (não apague). No Registro.br, a zona DNS tem quatro registros A apontando para o GitHub Pages (`185.199.108.153` a `185.199.111.153`) e `www` como CNAME de `hiagoxavier93-source.github.io`.

Para publicar uma nova versão, basta enviar as mudanças para a branch `main`. O app instalado recebe a atualização na próxima vez que abrir com internet.

## Arquivos

| Caminho | Para que serve |
|---|---|
| `index.html` | O app inteiro (HTML, CSS e JavaScript). |
| `manifest.webmanifest`, `icons/` | Nome, cores e ícones para instalar no celular. |
| `sw.js` | Deixa o app abrir sem internet. |
| `firebase-config.js` | Liga a casa compartilhada (deixe `null` para usar só no aparelho). |
| `firestore.rules` | Regras de segurança do banco (quem pode ler e gravar). |
| `package.json`, `firebase.json` | Só para os testes (emulador do Firebase). O app não precisa de build. |
| `DOCUMENTACAO.md` | Documentação técnica e regras de cálculo. |
| `testes/` | Testes automatizados (Playwright). |
| `dados-exemplo/` | Dados fictícios usados nos testes. |

## Testes

```bash
pip install playwright && playwright install chromium
npm install                 # emulador e SDK do Firebase (precisa de Java 11+)
npm run test:tudo           # regras do banco + bateria completa + fumaça
```
Sem o emulador, `python testes/bateria.py` roda tudo menos os testes da nuvem.

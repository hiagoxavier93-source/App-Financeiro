"""Teste de fumaça (Playwright, Python). Rodar na pasta do projeto:  python testes/smoke.py
Carrega index.html com o banco simulado e o relógio fixado em 06/12/2026 e confere os números-chave."""
import json, asyncio, pathlib
from playwright.async_api import async_playwright
raiz = pathlib.Path(__file__).resolve().parent.parent
lanc = json.loads((raiz/"dados-exemplo/seed_lanc.json").read_text())
cfg = json.loads((raiz/"dados-exemplo/seed_cfg.json").read_text())   # formato antigo (e1/e2): testa a migração
seed = {"cfg": cfg, "lancamentos": {x["id"]: {k: v for k, v in x.items() if k != "id"} for x in lanc}, "entradas": {}}
mock = "window.__SEED=%s;\n%s" % (json.dumps(seed), (raiz/"testes/mock-db.js").read_text())

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        pg = await (await b.new_context(viewport={"width": 390, "height": 844})).new_page()
        erros = []; pg.on("pageerror", lambda e: erros.append(str(e)))
        await pg.add_init_script(mock)
        await pg.clock.install(time="2026-12-06T00:10:00")
        await pg.goto((raiz/"index.html").as_uri()); await pg.wait_for_timeout(700)
        txt = (await pg.inner_text("#view")).replace("\n", " ").replace("\u00a0", " ")
        esperado = ["Sem dinheiro de 08/12 a 17/12", "R$ 959,64", "R$ 3.425,00", "R$ 2.000,00"]
        for e in esperado: assert e in txt, f"faltou {e!r} no Painel"
        assert await pg.evaluate("S.cfg.fixas.length") == 2, "migração e1/e2 -> fixas falhou"
        assert not erros, erros
        print("OK: Painel, migração de configuração e ausência de erros JS.")
        await b.close()
asyncio.run(main())

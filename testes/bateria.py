"""Bateria de testes (Playwright, Python). Rodar na pasta do projeto:  python testes/bateria.py
Cada teste carrega index.html com o banco simulado (testes/mock-db.js) e o relógio em 06/12/2026,
exceto os de modo local, que abrem sem banco e usam localStorage."""
import json, pathlib, re, sys, traceback
from playwright.sync_api import sync_playwright

raiz = pathlib.Path(__file__).resolve().parent.parent
URL = (raiz / "index.html").as_uri()
LANC = json.loads((raiz / "dados-exemplo/seed_lanc.json").read_text())
CFG = json.loads((raiz / "dados-exemplo/seed_cfg.json").read_text())
MOCK = (raiz / "testes/mock-db.js").read_text()
HOJE = "2026-12-06T00:10:00"
NB = " "


def seed(cfg=None, lanc=None, ent=None):
    ls = LANC if lanc is None else lanc
    return {"cfg": CFG if cfg is None else cfg,
            "lancamentos": {x["id"]: {k: v for k, v in x.items() if k != "id"} for x in ls},
            "entradas": ent or {}}


class Ctx:
    def __init__(self, p, data=None, width=390, hash="", local=False, time=HOJE, url=None, inicio=False):
        self.b = p.chromium.launch()
        self.c = self.b.new_context(viewport={"width": width, "height": 844})
        self.pg = self.c.new_page()
        self.erros = []
        self.pg.on("pageerror", lambda e: self.erros.append(str(e)))
        # bloqueia Google Fonts (sem internet no teste)
        self.pg.route(re.compile(r"https://fonts\.(googleapis|gstatic)\.com/.*"), lambda r: r.abort())
        if not local:
            self.pg.add_init_script("window.__SEED=%s;\n%s" % (json.dumps(data or seed()), MOCK))
        else:
            # modo local: a pessoa escolheu "usar só neste aparelho" (há firebase-config.js real)
            self.pg.add_init_script('localStorage.setItem("caixa-reserva-modo","local");')
        if not inicio:  # os testes de primeiro uso passam inicio=True; os outros pulam as perguntas
            self.pg.add_init_script('try{localStorage.setItem("caixa-reserva-inicio","depois")}catch{}')
        if time: self.pg.clock.install(time=time)
        if local and not url: url = url_http()  # localStorage em file:// some ao recarregar no Chromium
        self.pg.goto((url or URL) + hash)
        self.pg.wait_for_function("S.ready")
        self.pg.wait_for_timeout(100)

    def ev(self, js, arg=None):
        return self.pg.evaluate(js, arg)

    def txt(self, sel="#view"):
        return self.pg.inner_text(sel).replace("\n", " ").replace(NB, " ")

    def tab(self, t):
        self.ev("t=>setTab(t)", t)
        self.pg.wait_for_timeout(50)

    def close(self):
        self.b.close()


def categoria(c, v):
    """Escolhe a categoria na lista; com atalhos na tela, ela só aparece ao tocar em Outra."""
    if not c.pg.is_visible("#f-cat"): c.pg.click("[data-act=outracat]")
    c.pg.select_option("#f-cat", v)


def tipo(c, v):
    """Tipo da entrada: atalho, ou "Outra" e a lista completa."""
    if c.pg.locator(f"[data-act=ecat][data-cat={v}]").count(): c.pg.click(f"[data-act=ecat][data-cat={v}]")
    else: c.pg.click("[data-act=eoutra]"); c.pg.select_option("#e-cat", v)


def nova_entrada(c):
    c.pg.click("#fab:visible, #rail [data-act=novo]:visible"); c.pg.click("[data-act=paraent]"); c.pg.wait_for_timeout(50)


TESTS = []
def teste(f):
    TESTS.append(f)
    return f


# ---------------------------------------------------------------- utilidades
@teste
def parse_money(p):
    c = Ctx(p)
    casos = {"49,90": 49.9, "1.250,50": 1250.5, "R$ 1.250,50": 1250.5, "1.250": 1250, "12.5": 12.5,
             "1250": 1250, "0,1": 0.1, "": None, "abc": None, " 3.500,00 ": 3500, "1.250.000,00": 1250000,
             "1,250.00": 1250, "1,250,000.50": 1250000.5}
    for s, v in casos.items():
        r = c.ev("s=>{const n=parseMoney(s);return Number.isNaN(n)?null:n}", s)
        assert r == v, f"parseMoney({s!r}) = {r}, esperado {v}"
    c.close()


@teste
def valores_entram_pelos_centavos(p):
    """Cada número digitado empurra os anteriores para a esquerda; colar e ditar leem o valor inteiro."""
    c = Ctx(p); k = c.pg.keyboard; v = lambda s: c.pg.input_value(s)
    def colar(s, t):
        c.pg.evaluate("""([s,t])=>{const d=new DataTransfer();d.setData("text",t);
          document.querySelector(s).dispatchEvent(new ClipboardEvent("paste",{clipboardData:d,bubbles:true,cancelable:true}))}""", [s, t])
    c.pg.click("#fab"); c.pg.click("#f-valor")
    for tecla, esperado in zip("1234567", ["0,01", "0,12", "1,23", "12,34", "123,45", "1.234,56", "12.345,67"]):
        k.press(tecla); assert v("#f-valor") == esperado, (tecla, v("#f-valor"))
    for esperado in ["1.234,56", "123,45", "12,34", "1,23", "0,12", "0,01", ""]:
        k.press("Backspace"); assert v("#f-valor") == esperado, (esperado, v("#f-valor"))
    for t in "49,90": k.press(t)   # quem ainda digita a vírgula chega ao mesmo valor
    k.press("a"); k.press("-"); assert v("#f-valor") == "49,90", v("#f-valor")
    c.pg.evaluate("document.querySelector('#f-valor').setSelectionRange(1,1)"); c.pg.click("#f-valor", position={"x": 5, "y": 30})
    k.press("5"); assert v("#f-valor") == "499,05", v("#f-valor")
    k.press("Control+A"); k.press("7"); assert v("#f-valor") == "0,07", v("#f-valor")
    for t, esperado in [("50", "50,00"), ("1.250", "1.250,00"), ("R$ 1.250,5", "1.250,50"), ("1,250.00", "1.250,00"), ("abc", "1.250,00"), ("1e999", "1.250,00")]:
        colar("#f-valor", t); assert v("#f-valor") == esperado, (t, v("#f-valor"))
    k.press("Control+A"); k.type("99999999999"); k.press("1"); assert v("#f-valor") == "999.999.999,99", v("#f-valor")
    for w in (320, 390):   # nenhum valor pode ficar com a ponta cortada
        c.pg.set_viewport_size({"width": w, "height": 844})
        for d in ("123456", "1234567", "12345678", "99999999999"):
            k.press("Control+A"); k.type(d); assert c.ev("(e=>e.scrollWidth<=e.clientWidth)($('#f-valor'))"), (w, v("#f-valor"))
    k.press("Control+A"); k.type("4990"); categoria(c, "mercado"); salvar(c)
    assert c.ev("S.lanc.some(l=>l.valor===49.9&&l.cat==='mercado')")
    c.ev("openEntForm()"); c.pg.click("#e-valor"); k.type("150000"); assert v("#e-valor") == "1.500,00"; c.ev("closeForm()")
    c.ev("openSaldoForm()"); c.pg.click("#s-valor"); k.press("0"); assert v("#s-valor") == "0,00"
    colar("#s-valor", "-20,5"); assert v("#s-valor") == "20,50" and c.ev("!!$('#sform.negativo')"); c.ev("closeForm()")
    c.tab("reserva"); c.pg.click("[data-act=plano] >> nth=0")
    for s in ("#r-aporte", "#r-custo", "#r-col", "#r-guard"):
        c.pg.click(s); k.press("Control+A"); k.type("200050"); assert v(s) == "2.000,50", (s, v(s))
    assert not c.erros, c.erros
    c.close()


# ---------------------------------------------------------------- cálculos
@teste
def fluxo_dezembro_seed(p):
    c = Ctx(p)
    f = c.ev("(()=>{const f=flowInfo(2026,11);return{K:f.per.length,per:f.per.map(P=>[P.de,P.ate,P.in,P.g,P.sobra]),acum:f.acum,fim:f.series.at(-1).saldo,g:sum(monthLanc(2026,11))}})()")
    assert f["K"] == 2
    assert f["per"][0][:2] == [1, 17] and f["per"][1][:2] == [18, 31], f["per"]
    assert abs(f["g"] - 7785.64) < 0.001, f["g"]
    assert abs(f["acum"] - f["fim"]) < 0.001, "caixa do fim do mês difere do saldo do último dia"
    assert abs(f["acum"] - (8800 - 7785.64)) < 0.001
    c.close()


@teste
def periodos_com_entradas_no_mesmo_dia(p):
    """Duas entradas no mesmo dia (ou 30 e 31 em fevereiro) não podem gerar período vazio 'dias 28 a 27'."""
    cfg = {"fixas": [{"id": "a", "nome": "Salário", "valor": 5000, "dia": 5},
                     {"id": "b", "nome": "Vale", "valor": 1000, "dia": 30},
                     {"id": "c", "nome": "Aluguel recebido", "valor": 800, "dia": 31}]}
    c = Ctx(p, seed(cfg=cfg, lanc=[{"id": "x", "data": "2027-02-28", "desc": "Mercado", "cat": "mercado", "valor": 100, "forma": "Pix", "motivo": "Necessidade"}]))
    f = c.ev("(()=>{const f=flowInfo(2027,1);return{per:f.per.map(P=>[P.de,P.ate,P.in,P.g]),pIdx28:f.pIdx(28)}})()")
    for de, ate, *_ in f["per"]:
        assert de <= ate, f"período inválido {de} a {ate}: {f['per']}"
    assert abs(sum(P[2] for P in f["per"]) - 6800) < 0.001
    assert abs(sum(P[3] for P in f["per"]) - 100) < 0.001
    # Painel e Fluxo de fevereiro renderizam sem erro e sem "28 a 27"
    c.ev("S.ym={y:2027,m:1}")
    c.tab("fluxo")
    assert "Dias 28 a 27" not in c.txt()
    assert not c.erros, c.erros
    c.close()


@teste
def fechar_enquanto_salva_nao_perde_parcelas(p):
    """Esc ou toque fora da janela durante a gravação parava as parcelas no meio, sem aviso."""
    c = Ctx(p, local=True)
    c.ev("(()=>{const o=saveLanc;saveLanc=async l=>{await new Promise(r=>{window.__segue=r});return o(l)}})()")
    c.ev("openForm()")
    c.pg.fill("#f-valor", "50"); c.pg.fill("#f-desc", "TV"); categoria(c, "lazer")
    c.pg.click("[data-act=fmais]"); c.pg.select_option("#f-rep", "parc"); c.pg.fill("#f-n", "3")
    c.pg.click("#lform button[type=submit]"); c.pg.wait_for_function("!!window.__segue")
    c.pg.keyboard.press("Escape")
    c.ev("__segue()"); c.pg.wait_for_timeout(60)
    # outro formulário aberto nesse meio tempo não pode ser fechado pelo primeiro
    c.ev("openForm()"); c.pg.fill("#f-valor", "77")
    for _ in range(2):
        c.ev("__segue()"); c.pg.wait_for_timeout(60)
    assert c.ev("S.lanc.filter(l=>l.desc.startsWith('TV')).map(l=>l.desc).join()") == "TV (1/3),TV (2/3),TV (3/3)", c.ev("S.lanc")
    assert "3 lançamentos criados" in c.txt("#toast")
    assert c.pg.input_value("#f-valor") == "77,00"
    assert not c.erros, c.erros
    c.close()


@teste
def atalho_de_categoria_acompanha_a_lista(p):
    c = Ctx(p)
    c.ev("openForm()")
    marcados = "[...document.querySelectorAll('[data-act=qcat][aria-pressed=true]')].map(b=>b.dataset.cat).join()"
    atalhos = c.ev("[...document.querySelectorAll('[data-act=qcat]')].map(b=>b.dataset.cat)")
    c.pg.click(f"[data-act=qcat][data-cat={atalhos[0]}]")
    assert c.ev(marcados) == atalhos[0] == c.pg.input_value("#f-cat")
    categoria(c, atalhos[1])
    assert c.ev(marcados) == atalhos[1], c.ev(marcados)
    fora = c.ev("a=>S.cfg.cats.find(k=>!a.includes(k.id)).id", atalhos)
    categoria(c, fora)
    assert c.ev(marcados) == "", c.ev(marcados)
    assert not c.erros, c.erros
    c.close()


@teste
def arredondamento_centavos(p):
    """0,10 + 0,20 de gastos contra 0,30 de entrada não pode virar 'Faltam R$ 0,00'."""
    cfg = {"fixas": [{"id": "a", "nome": "E1", "valor": 0.3, "dia": 1}, {"id": "b", "nome": "E2", "valor": 100, "dia": 20}], "limite": 1}
    ls = [{"id": "a1", "data": "2026-12-02", "desc": "A", "cat": "mercado", "valor": 0.1, "forma": "Pix", "motivo": "Necessidade"},
          {"id": "a2", "data": "2026-12-03", "desc": "B", "cat": "mercado", "valor": 0.2, "forma": "Pix", "motivo": "Necessidade"}]
    c = Ctx(p, seed(cfg=cfg, lanc=ls))
    assert c.ev("flowInfo(2026,11).okCaixa"), "sobra1 = 0,30-0,10-0,20 deveria ser >= 0"
    assert "Faltam R$ 0,00" not in c.txt()
    c.close()


@teste
def reserva_nao_conta_aportes_futuros(p):
    ls = [{"id": f"r{i}", "data": f"2026-{m:02d}-05", "desc": "Aporte", "cat": "reserva", "valor": 300, "forma": "Pix", "motivo": "Necessidade"}
          for i, m in enumerate([11, 12])] + \
         [{"id": "rf", "data": "2027-01-05", "desc": "Aporte", "cat": "reserva", "valor": 300, "forma": "Pix", "motivo": "Necessidade"}]
    c = Ctx(p, seed(lanc=ls))
    g = c.ev("reservaInfo().guard")
    assert g == 600, f"'Na reserva hoje' contou aporte futuro: {g}"
    c.close()


@teste
def painel_reserva_independe_do_ano_navegado(p):
    c = Ctx(p, seed(cfg=dict(CFG, reserva=dict(CFG["reserva"], guardado=5000))))
    antes = c.ev("reservaInfo().custo")
    c.tab("padroes"); c.pg.click("[data-act=prev]")   # vai para 2025
    assert c.ev("S.ym.y") == 2025
    c.tab("painel")
    m_antes = c.txt()
    c.ev("S.ym={y:2026,m:11}"); c.tab("painel")
    assert c.txt() == m_antes, "Painel (reserva) muda conforme o ano navegado em Padrões/Reserva"
    assert antes > 0
    c.close()


@teste
def custo_essencial_nao_zera_na_virada_do_ano(p):
    ls = [{"id": "a", "data": "2026-11-10", "desc": "Aluguel", "cat": "moradia", "valor": 1000, "forma": "Pix", "motivo": "Necessidade"},
          {"id": "b", "data": "2026-12-10", "desc": "Aluguel", "cat": "moradia", "valor": 2000, "forma": "Pix", "motivo": "Necessidade"},
          {"id": "c", "data": "2027-01-05", "desc": "Pão", "cat": "mercado", "valor": 50, "forma": "Pix", "motivo": "Necessidade"}]
    # sem mês encerrado e sem ano anterior: continua a média do próprio ano
    c = Ctx(p, seed(lanc=ls[1:]), time="2026-12-31T12:00:00")
    assert c.ev("[reservaInfo(2026).custo,reservaInfo(2026).anoCusto].join()") == "2000,2026"
    c.close()
    for hoje, lanc in (("2027-01-01T12:00:00", ls[:2]), ("2027-01-31T12:00:00", ls)):
        c = Ctx(p, seed(lanc=lanc), time=hoje)
        assert c.ev("reservaInfo(2027).custo") == 1500, (hoje, c.ev("reservaInfo(2027)"))
        c.tab("reserva"); t = c.txt()
        assert "Despesas essenciais Média dos meses lançados em 2026 R$ 1.500,00" in t and "Informe as despesas" not in t, t[:500]
        assert not c.erros, c.erros
        c.close()
    # em fevereiro, janeiro já encerrou: volta a valer o ano atual; o custo informado sempre manda
    c = Ctx(p, seed(lanc=ls), time="2027-02-01T12:00:00")
    assert c.ev("reservaInfo(2027).custo") == 50 and c.ev("reservaInfo(2026).custo") == 1500
    c.close()
    c = Ctx(p, seed(cfg=dict(CFG, reserva=dict(CFG["reserva"], custo=3000)), lanc=ls), time="2027-01-31T12:00:00")
    assert c.ev("reservaInfo(2027).custo") == 3000
    c.close()


@teste
def fluxo_sem_renda_nao_mostra_metas(p):
    cfg = dict(CFG, fixas=[{"id": "f1", "nome": "Salário", "valor": 0, "dia": 5}])
    for w in (390, 1200):
        c = Ctx(p, seed(cfg=cfg), width=w)
        c.tab("caixa"); t = c.txt()
        assert "Para onde foi" in t and "Metas" not in t and "da meta" not in t and "NaN" not in t, t[:500]
        assert not c.erros, c.erros
        c.close()


@teste
def marco_com_meta_zero(p):
    """Sem custo essencial, o marco de 1 mês não pode aparecer como 'R$ 1.000 de R$ 0,00' no Painel."""
    cfg = dict(CFG, reserva=dict(CFG["reserva"], guardado=1500))
    c = Ctx(p, seed(cfg=cfg, lanc=[]))
    t = c.txt()
    assert "de R$ 0,00" not in t, t
    c.close()


# ---------------------------------------------------------------- segurança
@teste
def xss_nome_de_entrada(p):
    cfg = {"fixas": [{"id": "a", "nome": "Sal", "valor": 5000, "dia": 1},
                     {"id": "b", "nome": "<img src=x onerror=\"window.__xss=1\">", "valor": 1000, "dia": 20}]}
    c = Ctx(p, seed(cfg=cfg, lanc=[]))
    for t in ["painel", "caixa", "padroes", "reserva", "ajustes"]:
        c.tab(t)
    c.pg.wait_for_timeout(200)
    assert c.ev("window.__xss") is None, "XSS: nome da entrada executou script"
    assert c.ev("document.querySelectorAll('#view img').length") == 0
    c.close()


@teste
def xss_descricao_e_categoria(p):
    evil = "<img src=x onerror=\"window.__xss=1\">"
    cfg = dict(CFG, cats=[{"id": "moradia", "nome": evil, "tipo": "Essencial"}, {"id": "reserva", "nome": evil, "tipo": "Futuro"}])
    ls = [{"id": "x1", "data": "2026-12-06", "desc": evil, "cat": "moradia", "valor": 10, "forma": evil, "motivo": evil}]
    ent = {"e1": {"data": "2026-12-06", "desc": evil, "cat": "e13", "valor": 50, "rep": "nao", "ate": ""}}
    c = Ctx(p, seed(cfg=cfg, lanc=ls, ent=ent))
    for t in ["painel", "lancamentos", "caixa", "padroes", "reserva", "ajustes"]:
        c.tab(t)
    c.tab("painel"); c.pg.click("#fab"); c.pg.wait_for_timeout(100)
    c.pg.wait_for_timeout(200)
    assert c.ev("window.__xss") is None, "XSS em descrição/categoria"
    c.close()


@teste
def item_estragado_no_banco_nao_quebra_telas(p):
    """Um lançamento/entrada mal gravado (sem data, valor como texto) não pode virar NaN nem deixar Ajustes em branco."""
    ls = [{"id": "x1", "data": "2026-12-06", "desc": "Mercado", "cat": "moradia", "valor": 100},
          {"id": "x2", "data": "2026-12-06", "desc": "Texto", "cat": "moradia", "valor": "10,50"},
          {"id": "x3", "desc": "Sem data", "cat": "moradia", "valor": 5},
          {"id": "x4", "data": "2026-12-06", "desc": "Sem valor", "cat": "moradia", "valor": "abc"}]
    ent = {"e1": {"desc": "Sem data", "cat": "e13", "valor": 50, "rep": "mes"},
           "e2": {"data": "2026-12-01", "desc": "Valor ruim", "cat": "e13", "valor": "abc", "rep": "mes"}}
    for local in (False, True):
        if local:
            c = Ctx(p, local=True)
            c.ev("""([l,e])=>{localStorage.setItem(LS_KEY,JSON.stringify({cfg:S.cfg,lanc:l,ent:e}))}""",
                 [[dict(x) for x in ls], [dict(id=k, **v) for k, v in ent.items()]])
            c.pg.reload(); c.pg.wait_for_function("S.ready"); c.pg.wait_for_timeout(100)
        else:
            c = Ctx(p, seed(lanc=ls, ent=ent))
        for t in ["painel", "lancamentos", "caixa", "padroes", "reserva", "ajustes"]:
            c.tab(t)
            assert "NaN" not in c.txt(), f"NaN na aba {t} (local={local})"
        assert c.ev("S.lanc.map(l=>l.id).sort().join()") == "x1,x2", c.ev("S.lanc")
        assert c.ev("S.lanc.find(l=>l.id==='x2').valor") == 10.5
        assert c.ev("S.ent.filter(e=>!e.prev).length") == 0  # só a entrada criada pela migração (salário já caiu)
        assert c.erros == [], c.erros
        c.close()


# ---------------------------------------------------------------- navegação
@teste
def rota_por_hash_ao_abrir(p):
    for h, tab, sub in [("#fluxo", "fluxo", "caixa"), ("#resumo", "fluxo", "caixa"), ("#padroes", "fluxo", "padroes"),
                        ("#analises", "fluxo", "caixa"), ("#ajustes", "ajustes", "caixa")]:
        c = Ctx(p, hash=h)
        assert c.ev("[S.tab,S.sub]") == [tab, sub], f"{h}: {c.ev('[S.tab,S.sub]')}"
        c.close()


@teste
def fluxo_unifica_analises(p):
    """Análises não é mais um menu: Fluxo tem as visões Mês e Ano."""
    for w in (390, 1200):
        c = Ctx(p, width=w)
        nav = "#tabbar" if w < 900 else "#rail"
        abas = c.ev(f"[...document.querySelectorAll('{nav} [data-act=tab]')].map(b=>b.dataset.tab)")
        assert "analises" not in abas and "fluxo" in abas, abas
        assert "Análises" not in c.txt(nav), c.txt(nav)
        c.pg.click(f"{nav} [data-tab=fluxo]")
        assert c.ev("[S.tab,S.sub]") == ["fluxo", "caixa"]
        assert c.pg.inner_text("#view h1") == "Fluxo"
        assert c.ev("[...document.querySelectorAll('[data-act=sub]')].map(b=>b.textContent)") == ["Mês", "Ano"]
        t = c.txt(); assert "Dia a dia" in t and "Para onde foi" in t and "Metas" in t, t
        c.pg.click("[data-act=sub][data-sub=padroes]")
        assert "Por motivo" in c.txt() and "Gasto em 2026" in c.txt() and c.ev("location.hash") == "#padroes" and c.pg.inner_text("#view h1") == "Fluxo"
        c.pg.click("[data-act=mesano][data-m='11']"); assert c.ev("[S.sub,S.ym.m,location.hash].join()") == "caixa,11,#fluxo"
        assert not c.erros, c.erros
        c.close()


@teste
def virada_de_dia_com_app_aberto(p):
    c = Ctx(p, time="2026-12-31T23:59:00")
    c.pg.clock.set_system_time("2027-01-01T08:00:00")
    c.ev("S.ym={y:2027,m:0}"); c.tab("fluxo")
    assert "Hoje" in c.ev("$('.graf').textContent"), "Fluxo de janeiro não reconhece que é o mês atual após a virada"
    assert c.ev("document.querySelector('[data-act=today]')") is None, "botão 'Mês atual' aparece no mês atual"
    c.close()


@teste
def lista_separa_a_pagar_e_ja_pagos_por_dia(p):
    """Lançamentos: falta pagar no número grande; A pagar mostra 3 (a mais próxima primeiro) e "Ver mais"; Já pagos por dia, do mais recente."""
    c = Ctx(p)  # hoje = 06/12/2026
    c.tab("lancamentos")
    futuros = [l for l in LANC if l["data"] > "2026-12-06"]
    t = c.txt(".livre")
    assert "Falta pagar em dezembro" in t and f"{len(futuros)} contas · próxima amanhã" in t, t
    assert c.ev("v=>brl(v)", round(sum(l["valor"] for l in futuros), 2)).replace(NB, " ") in t, t
    assert c.ev("[...document.querySelectorAll('#list>section')].map(e=>e.id)") == ["sec-areceber", "sec-apagar", "sec-pagos"]
    N = "document.querySelectorAll('#sec-apagar [data-act=edit]').length"
    assert c.ev(N) == 3 and f"Ver mais {len(futuros) - 3}" in c.txt("#sec-apagar")
    c.pg.click("[data-act=maispagar]"); assert c.ev(N) == len(futuros) and "Ver mais" not in c.txt("#sec-apagar")
    dias = c.ev("[...document.querySelectorAll('#sec-pagos .dia')].map(e=>e.textContent)")
    assert dias[0] == "Ontem" and dias[-1].endswith("03/12"), dias
    assert c.ev("document.querySelectorAll('#sec-pagos [data-act=edit]').length") == len(LANC) - len(futuros)
    # mês passado, sem contas a pagar: o número vira o gasto do mês, e "Hoje" volta ao mês atual
    c.pg.click("#view [data-act=prev]")
    assert "Gasto em novembro" in c.txt(".livre") and not c.ev("!!$('#sec-apagar')")
    c.pg.click("#view [data-act=today]"); assert "Falta pagar em dezembro" in c.txt(".livre") and not c.ev("!!$('#view [data-act=today]')")
    assert not c.erros, c.erros
    c.close()


@teste
def mes_vazio_mostra_sem_lancamentos(p):
    c = Ctx(p)
    c.ev("S.ym={y:2026,m:5}"); c.tab("lancamentos")
    assert "Sem lançamentos" in c.txt(), c.txt()
    c.close()


# ---------------------------------------------------------------- ajustes
@teste
def porcentagem_vazia_nao_vira_zero(p):
    c = Ctx(p); c.tab("ajustes")
    c.pg.click("[data-act=limite]"); c.pg.fill("#lim", ""); c.pg.click("#limform [type=submit]")
    assert "Informe de 0 a 100" in c.txt("#limr") and c.ev("S.cfg.limite") == 0.7
    c.pg.fill("#lim", "65"); assert "R$ 5.720,00" in c.txt("#limr"), c.txt("#limr")
    c.pg.click("#limform [type=submit]"); c.pg.wait_for_timeout(60); assert c.ev("S.cfg.limite") == 0.65 and "65%" in c.txt()
    # metas: só salva se as três somarem 100%
    c.pg.click("[data-act=metas]"); c.pg.fill("#m1", ""); c.pg.click("#metasform [type=submit]"); assert "0 a 100" in c.txt("#msoma")
    c.pg.fill("#m1", "55"); assert "Somam 95%" in c.txt("#msoma"), c.txt("#msoma")
    c.pg.click("#metasform [type=submit]"); assert c.pg.is_visible("#metasform") and c.ev("S.cfg.metas.ess") == 0.6
    c.pg.fill("#m3", "15"); c.pg.click("#metasform [type=submit]"); c.pg.wait_for_timeout(60)
    assert c.ev("__store.config.main.metas") == {"ess": 0.55, "des": 0.3, "fut": 0.15} and "Essencial 55%, desejo 30%, futuro 15%" in c.txt(), c.txt()
    assert not c.erros, c.erros
    c.close()


@teste
def trocar_de_campo_nao_perde_o_toque(p):
    c = Ctx(p); c.tab("ajustes"); c.pg.click("[data-act=cats]")
    c.pg.fill("input[data-cat=moradia]", "Casa")
    c.pg.click("input[data-cat=mercado]")   # o "change" do nome dispara aqui, com o foco em trânsito
    c.pg.wait_for_timeout(100)
    assert c.ev("document.activeElement.dataset.cat") == "mercado", "o campo tocado perdeu o foco (tela redesenhada)"
    c.pg.keyboard.press("Control+A"); c.pg.keyboard.type("Feira"); c.pg.keyboard.press("Tab"); c.pg.wait_for_timeout(100)
    assert c.ev("[catOf('moradia').nome,catOf('mercado').nome]") == ["Casa", "Feira"]
    c.close()


@teste
def reserva_mes_em_que_o_marco_chega(p):
    # conta do primeiro aporte ou do mês atual, o que vier depois
    c = Ctx(p)
    assert c.ev("[chegaEm(1),chegaEm(12),chegaEm(13)]") == ["janeiro de 2027", "dezembro de 2027", "janeiro de 2028"]
    c.ev("S.cfg.reserva.inicio='2026-01'"); assert c.ev("[chegaEm(1),chegaEm(2)]") == ["dezembro de 2026", "janeiro de 2027"]
    c.ev("S.cfg.reserva.aporte=0"); c.tab("reserva"); assert "Informe quanto guardar por mês" in c.txt(), c.txt()
    c.close()


@teste
def reserva_um_numero_principal_e_numeros_recolhidos(p):
    c = Ctx(p)
    c.tab("reserva")
    assert c.ev("document.querySelectorAll('#view .big').length") == 1
    t = " ".join(c.txt().split())
    assert "Na reserva hoje R$ 500,00 Faltam R$ 500,00 para o primeiro colchão" in t and "Primeiro colchão Em fevereiro de 2027" in t, t
    assert not c.pg.is_visible("#r-aporte") and "Guardar por mês A partir de janeiro de 2027 R$ 300,00" in t, t
    c.pg.click("[data-act=plano] >> nth=0")
    c.pg.fill("#r-aporte", "500,00"); c.pg.fill("#r-custo", "2.000"); c.pg.click("#pform [type=submit]"); c.pg.wait_for_timeout(100)
    assert c.ev("[S.cfg.reserva.aporte,S.cfg.reserva.custo]") == [500, 2000] and not c.pg.is_visible("#r-aporte")
    assert "R$ 500,00" in c.txt("[data-b=reserva-numeros]") and "Valor informado R$ 2.000,00" in c.txt("[data-b=reserva-numeros]"), c.txt()
    # custo em branco volta à média; a linha de despesas abre o formulário no campo dela
    c.pg.click("[data-act=plano][data-foco=r-custo]"); c.pg.wait_for_timeout(400); assert c.ev("document.activeElement.id") == "r-custo"
    c.pg.fill("#r-custo", ""); c.pg.keyboard.press("Enter"); c.pg.wait_for_timeout(100)
    assert c.ev("S.cfg.reserva.custo") is None and "Média dos meses" in c.txt()
    assert not c.erros, c.erros
    c.close()
    # sem gastos essenciais e colchão atingido: não pode dizer "reserva completa"
    cfg = dict(CFG, reserva=dict(CFG["reserva"], guardado=2000))
    c = Ctx(p, seed(cfg=cfg, lanc=[]))
    c.tab("reserva")
    t = c.txt()
    assert "Reserva completa" not in t and "Informe as despesas essenciais" in t, t
    c.close()


@teste
def entradas_do_mes_ate_4(p):
    c = Ctx(p)
    c.tab("ajustes")
    for i, (nome, v, d) in enumerate([("Vale", "500", "10"), ("Aluguel", "800,50", "25")]):
        c.pg.click("[data-act=newfixa]")
        c.pg.fill("#x-nome", nome); c.pg.fill("#x-valor", v); c.pg.fill("#x-dia", d)
        c.pg.click("#xform button[type=submit]"); c.pg.wait_for_timeout(50)
    assert c.ev("S.cfg.fixas.length") == 4
    assert c.ev("document.querySelector('[data-act=newfixa]')") is None
    assert abs(c.ev("renda()") - 10100.5) < 0.001
    f = c.ev("flowInfo(2026,11).per.map(P=>[P.de,P.ate])")
    assert f == [[1, 9], [10, 17], [18, 24], [25, 31]], f
    # validação
    c.pg.click("[data-act=editfixa][data-id=f1]"); c.pg.fill("#x-valor", "0")
    c.pg.click("#xform button[type=submit]")
    assert "maior que zero" in c.txt("#xerr")
    c.pg.fill("#x-valor", "100"); c.pg.fill("#x-dia", "32"); c.pg.click("#xform button[type=submit]")
    assert "entre 1 e 31" in c.txt("#xerr")
    c.pg.click("[data-act=closeform]")
    # excluir com desfazer
    c.pg.click("[data-act=editfixa][data-id=f2]"); c.pg.click("[data-act=delfixa]")
    assert c.ev("S.cfg.fixas.length") == 3
    c.pg.click("#toast .undo"); c.pg.wait_for_timeout(50)
    assert c.ev("S.cfg.fixas.length") == 4
    assert c.ev("__store.config.main.fixas.length") == 4
    assert not c.erros, c.erros
    c.close()


@teste
def tema_claro_escuro(p):
    bg = lambda c: c.ev("getComputedStyle(document.documentElement).backgroundColor")
    ESC, CLA = "rgb(13, 26, 29)", "rgb(127, 179, 184)"
    c = Ctx(p)
    c.tab("ajustes")
    c.pg.select_option("#tema", "escuro")
    assert bg(c) == ESC and c.ev("__store.config.main.tema") == "escuro"
    # os campos usam as cores do tema (nada de campo branco com texto claro)
    assert c.ev("(()=>{const s=getComputedStyle($('#tema'));return[s.backgroundColor,s.color,$('#tema').value]})()") == ["rgba(0, 0, 0, 0)", "rgb(255, 255, 255)", "escuro"]
    # aparelho escuro + visualizador escuro, mas usuário escolheu claro
    c.pg.emulate_media(color_scheme="dark"); c.ev("document.documentElement.dataset.theme='dark'")
    c.pg.select_option("#tema", "claro")
    assert bg(c) == CLA, bg(c)
    # Automático: claro de dia e escuro depois do pôr do sol em São Paulo (dezembro: perto de 18h45, ou 21h45 em UTC)
    c.pg.select_option("#tema", "auto")
    for hora, cor in (("2026-12-06T12:00:00Z", CLA), ("2026-12-06T21:20:00Z", CLA), ("2026-12-06T22:10:00Z", ESC), ("2026-12-07T08:40:00Z", CLA), ("2026-06-21T21:00:00Z", ESC)):
        c.pg.clock.set_system_time(hora); c.ev("conferirTema()")
        assert bg(c) == cor, (hora, bg(c))
    assert not c.erros, c.erros
    c.close()
    # escolha gravada volta ao abrir de novo
    c = Ctx(p, seed(cfg=dict(CFG, tema="escuro"))); c.tab("ajustes")  # o Painel tem fundo próprio
    assert bg(c) == ESC and c.ev("document.documentElement.dataset.tema") == "escuro"
    c.close()
    # modo local
    c = Ctx(p, local=True)
    c.tab("ajustes"); c.pg.select_option("#tema", "escuro")
    c.pg.reload(); c.pg.wait_for_function("S.ready"); c.tab("ajustes")
    assert c.ev("S.cfg.tema") == "escuro" and bg(c) == ESC
    c.close()


# ---------------------------------------------------------------- lançamentos
@teste
def lancamento_criar_validar_editar_excluir(p):
    c = Ctx(p)
    c.pg.click("#fab")
    c.pg.click("#lform button[type=submit]:not([data-again])")
    assert "maior que zero" in c.txt("#ferr")
    c.pg.fill("#f-valor", "49,90"); c.pg.click("#lform button[type=submit]:not([data-again])")
    assert "categoria" in c.txt("#ferr")
    categoria(c, "mercado"); c.pg.fill("#f-desc", "Feira")
    c.pg.click("#lform button[type=submit]:not([data-again])"); c.pg.wait_for_timeout(100)
    novos = c.ev("Object.values(__store.lancamentos).filter(l=>l.desc==='Feira')")
    assert len(novos) == 1 and novos[0]["valor"] == 49.9 and novos[0]["data"] == "2026-12-06", novos
    assert c.ev("$('#overlay').hidden")
    # editar
    lid = c.ev("S.lanc.find(l=>l.desc==='Feira').id")
    c.tab("lancamentos")
    c.pg.click(f"[data-act=edit][data-id='{lid}']"); c.pg.fill("#f-valor", "60")
    c.pg.click("#lform button[type=submit]"); c.pg.wait_for_timeout(100)
    assert c.ev("id=>__store.lancamentos[id].valor", lid) == 60
    # excluir e desfazer
    c.pg.click(f"[data-act=edit][data-id='{lid}']"); c.pg.click("[data-act=del]"); c.pg.wait_for_timeout(100)
    assert c.ev("id=>!(id in __store.lancamentos)", lid)
    c.pg.click("#toast .undo"); c.pg.wait_for_timeout(100)
    assert c.ev("id=>__store.lancamentos[id]?.valor", lid) == 60
    assert not c.erros, c.erros
    c.close()


@teste
def valor_que_vira_zero_ou_infinito_e_recusado(p):
    # 0,004 arredonda para 0 e 1e999 vira infinito: antes eram salvos ("Lançamento salvo.") e sumiam da tela
    c = Ctx(p)
    for val in ["0,004", "1e999"]:
        c.pg.click("#fab"); c.pg.fill("#f-valor", val); categoria(c, "mercado"); c.pg.fill("#f-desc", "Z")
        c.pg.click("#lform button[type=submit]:not([data-again])"); c.pg.wait_for_timeout(100)
        assert "maior que zero" in c.txt("#ferr"), f"lançamento {val} deveria ser recusado"
        c.ev("closeForm()")
    assert c.ev("Object.values(__store.lancamentos).every(l=>l.desc!=='Z')")
    c.tab("ajustes"); nova_entrada(c)
    c.pg.fill("#e-valor", "1e999"); tipo(c, "ebonus"); c.pg.click("#eform button[type=submit]")
    assert "maior que zero" in c.txt("#eerr"); c.ev("closeForm()")
    c.ev("openFixaForm(S.cfg.fixas[0])"); c.pg.fill("#x-valor", "0,001"); c.pg.click("#xform button[type=submit]")
    assert "maior que zero" in c.txt("#xerr"); c.ev("closeForm()")
    # campos de dinheiro da Reserva: infinito não é gravado
    antes = c.ev("JSON.stringify(S.cfg.reserva)"); c.tab("reserva")
    for campo in ("#r-guard", "#r-custo", "#r-aporte"):
        c.pg.click("[data-act=plano] >> nth=0"); c.pg.evaluate("s=>{document.querySelector(s).value='1e999'}", campo); c.pg.click("#pform [type=submit]")
        assert "Confira o valor" in c.txt("#perr") and c.ev("JSON.stringify(S.cfg.reserva)") == antes
        c.ev("closeForm()")
    assert not c.erros, c.erros
    c.close()


@teste
def lancamento_parcelado_fim_de_mes(p):
    c = Ctx(p, seed(lanc=[]))
    c.pg.click("#fab")
    c.pg.fill("#f-valor", "100"); c.pg.fill("#f-data", "2027-01-31"); c.pg.fill("#f-desc", "TV")
    categoria(c, "compras"); c.pg.click("[data-act=fmais]")
    c.pg.select_option("#f-rep", "parc"); c.pg.fill("#f-n", "3"); c.pg.dispatch_event("#f-n", "change")
    assert "3 parcelas" in c.txt("#f-rephint"), c.txt("#f-rephint")
    c.pg.click("#lform button[type=submit]:not([data-again])"); c.pg.wait_for_timeout(200)
    ls = sorted((l["data"], l["desc"]) for l in c.ev("Object.values(__store.lancamentos)"))
    assert ls == [("2027-01-31", "TV (1/3)"), ("2027-02-28", "TV (2/3)"), ("2027-03-31", "TV (3/3)")], ls
    assert c.ev("S.ym") == {"y": 2027, "m": 0}
    # parcelas só em 2027: o aviso não fala do "pode gastar" de hoje (dezembro/2026)
    assert c.txt("#toast").startswith("3 lançamentos criados.") and "gastar" not in c.txt("#toast"), c.txt("#toast")
    c.close()


def novo_gasto(c, valor, data, desc, cat, rep=None):
    c.ev("openForm()"); c.pg.fill("#f-valor", valor); c.pg.fill("#f-data", data); c.pg.fill("#f-desc", desc)
    categoria(c, cat)
    if rep: c.pg.click("[data-act=fmais]"); c.pg.select_option("#f-rep", rep)


def salvar(c):
    c.pg.click("#lform button[type=submit]:not([data-again])"); c.pg.wait_for_timeout(150)


def meses(c, desc, de, n):
    """[(data, valor)] de um gasto em n meses a partir de (ano, mês 0-11), como as telas veem."""
    return c.ev("([t,y,m,n])=>[...Array(n)].flatMap((_,i)=>monthLanc(y+Math.floor((m+i)/12),(m+i)%12)).filter(l=>l.desc===t).map(l=>[l.data,l.valor])", [desc, de[0], de[1], n])


def abrir_mes(c, desc, y, m):
    c.ev("([t,y,m])=>openForm(monthLanc(y,m).find(l=>l.desc===t))", [desc, y, m])


@teste
def todo_mes_repete_sem_fim_e_sem_pedir_meses(p):
    for local in (False, True):
        c = Ctx(p, seed(lanc=[]), local=local)
        novo_gasto(c, "2000", "2026-12-31", "Aluguel", "moradia", "parc")
        assert c.pg.is_visible("#f-n") and "Quantas parcelas" in c.txt("#f-nwrap")
        assert c.txt("#f-rephint") == "10 parcelas de R$ 2.000,00 · total R$ 20.000,00 · última em set/27", c.txt("#f-rephint")
        c.pg.fill("#f-n", "3")
        assert "3 parcelas" in c.txt("#f-rephint")
        c.pg.select_option("#f-rep", "mes")
        assert not c.pg.is_visible("#f-n") and "sem data final" in c.txt("#f-rephint")
        salvar(c)
        assert c.ev("S.lanc.length") == 1 and "repete todo mês" in c.txt("#toast"), c.txt("#toast")
        # sem fim, respeitando meses curtos e voltando ao dia 31
        assert meses(c, "Aluguel", (2026, 10), 5) == [["2026-12-31", 2000], ["2027-01-31", 2000], ["2027-02-28", 2000], ["2027-03-31", 2000]]
        assert meses(c, "Aluguel", (2040, 5), 1) == [["2040-06-30", 2000]]
        assert c.ev("flowInfo(2028,0).per.reduce((t,P)=>t+P.g,0)") == 2000
        # continua depois de recarregar e aparece na lista de um mês futuro
        if local:
            c.pg.reload(); c.pg.wait_for_function("S.ready")
        c.ev("S.ym={y:2027,m:4}"); c.tab("lancamentos")
        assert "Aluguel" in c.txt() and "Todo mês" in c.txt("#list"), c.txt()
        c.pg.click("#list [data-act=edit]")
        assert c.pg.input_value("#f-data") == "2027-05-31" and "Este e os próximos" in c.txt("#lform")
        assert not c.erros, c.erros
        c.close()


@teste
def todo_mes_mudar_so_um_ou_os_proximos(p):
    for local in (False, True):
        c = Ctx(p, seed(lanc=[]), local=local)
        novo_gasto(c, "2000", "2026-12-31", "Aluguel", "moradia", "mes"); salvar(c)
        # só fevereiro
        abrir_mes(c, "Aluguel", 2027, 1); c.pg.fill("#f-valor", "2100"); salvar(c)
        assert [v for _, v in meses(c, "Aluguel", (2026, 11), 4)] == [2000, 2000, 2100, 2000]
        # junho sozinho, depois reajuste de março em diante: junho continua mudado e não duplica; o passado fica
        abrir_mes(c, "Aluguel", 2027, 5); c.pg.fill("#f-valor", "999"); salvar(c)
        abrir_mes(c, "Aluguel", 2027, 2); c.pg.fill("#f-valor", "2200"); c.pg.click("[data-act=escopo][data-v=prox]"); salvar(c)
        assert "de mar/27 em diante" in c.txt("#toast"), c.txt("#toast")
        assert [v for _, v in meses(c, "Aluguel", (2026, 11), 8)] == [2000, 2000, 2100, 2200, 2200, 2200, 999, 2200]
        # a partir de fevereiro (dia 28) sem mexer na data: volta a cair no dia 31
        assert meses(c, "Aluguel", (2027, 6), 1)[0][0] == "2027-07-31"
        # data antes do mês aberto não pode valer para os próximos
        abrir_mes(c, "Aluguel", 2027, 7); c.pg.fill("#f-data", "2027-05-10"); c.pg.click("[data-act=escopo][data-v=prox]"); salvar(c)
        assert "ago/27 em diante" in c.txt("#ferr"), c.txt("#ferr")
        c.ev("closeForm()")
        # mudar todos a partir do primeiro mês não cria outro registro
        n = c.ev("S.lanc.length")
        abrir_mes(c, "Aluguel", 2026, 11); c.pg.fill("#f-desc", "Casa"); c.pg.click("[data-act=escopo][data-v=prox]"); salvar(c)
        assert c.ev("S.lanc.length") == n and len(meses(c, "Casa", (2026, 11), 3)) == 2
        assert not c.erros, c.erros
        c.close()


@teste
def todo_mes_excluir_e_desfazer(p):
    for local in (False, True):
        c = Ctx(p, seed(lanc=[]), local=local)
        novo_gasto(c, "50", "2026-12-10", "Internet", "contas", "mes"); salvar(c)
        ver = lambda: [int(d[5:7]) for d, _ in meses(c, "Internet", (2026, 11), 6)]
        assert ver() == [12, 1, 2, 3, 4, 5]
        abrir_mes(c, "Internet", 2027, 1); c.pg.click("#lform [data-act=del]"); c.pg.wait_for_timeout(100)
        assert ver() == [12, 1, 3, 4, 5], ver()
        c.pg.click("#toast button"); c.pg.wait_for_timeout(100); assert ver() == [12, 1, 2, 3, 4, 5]
        # mês mudado sozinho e depois excluído não traz de volta o valor de sempre
        abrir_mes(c, "Internet", 2027, 1); c.pg.fill("#f-valor", "70"); salvar(c)
        abrir_mes(c, "Internet", 2027, 1); assert "Este e os próximos" not in c.txt("#lform")
        c.pg.click("#lform [data-act=del]"); c.pg.wait_for_timeout(100); assert ver() == [12, 1, 3, 4, 5], ver()
        c.pg.click("#toast button"); c.pg.wait_for_timeout(100)
        assert [v for _, v in meses(c, "Internet", (2026, 11), 4)] == [50, 50, 70, 50]
        # parar de janeiro em diante leva junto o fevereiro mudado; desfazer devolve tudo
        abrir_mes(c, "Internet", 2027, 0); c.pg.click("[data-act=escopo][data-v=prox]"); c.pg.click("#lform [data-act=del]"); c.pg.wait_for_timeout(100)
        assert ver() == [12] and "a partir de jan/27" in c.txt("#toast"), (ver(), c.txt("#toast"))
        c.pg.click("#toast button"); c.pg.wait_for_timeout(150); assert ver() == [12, 1, 2, 3, 4, 5]
        # desde o primeiro mês: some por completo
        abrir_mes(c, "Internet", 2026, 11); c.pg.click("[data-act=escopo][data-v=prox]"); c.pg.click("#lform [data-act=del]"); c.pg.wait_for_timeout(100)
        assert ver() == [] and c.ev("S.lanc.length") == 0
        assert not c.erros, c.erros
        c.close()


@teste
def todo_mes_com_ultimo_mes_diz_ate_onde_vale(p):
    """Mudar de fevereiro em diante deixa o gasto antigo até janeiro. Mexer nele por dezembro dizia "não se repete mais
    a partir de dez/26" (ou "de dez/26 em diante"), mas o valor novo continuava de fevereiro em diante."""
    fixo = {"id": "alu", "data": "2026-12-10", "desc": "Aluguel", "cat": "moradia", "valor": 1000, "forma": "Pix",
            "motivo": "Necessidade", "rep": "mes", "dia": 10, "ate": "", "pulos": []}
    for acao in ("excluir", "mudar"):
        c = Ctx(p, seed(lanc=[fixo]))
        abrir_mes(c, "Aluguel", 2027, 1)
        c.pg.fill("#f-valor", "1100"); c.pg.click("[data-act=escopo][data-v=prox]"); salvar(c)
        assert "de fev/27 em diante" in c.txt("#toast"), c.txt("#toast")
        abrir_mes(c, "Aluguel", 2026, 11)
        c.pg.click("[data-act=escopo][data-v=prox]")
        if acao == "excluir":
            c.pg.click("[data-act=del]"); c.pg.wait_for_timeout(150)
        else:
            c.pg.fill("#f-valor", "900"); salvar(c)
        t = c.txt("#toast")
        assert "de dez/26 a jan/27" in t and "a partir de" not in t and "em diante" not in t, t
        assert c.ev("monthLanc(2027,1).map(l=>l.valor)") == [1100]
        assert not c.erros, c.erros
        c.close()


@teste
def paguei_hoje_que_falhou_nao_muda_o_proximo_salvar(p):
    """"Paguei hoje" com o valor vazio dá erro; depois disso, "Este e os próximos" + Salvar mudava só um mês, sem avisar."""
    c = Ctx(p, seed(lanc=[{"id": "alu", "data": "2026-12-10", "desc": "Aluguel", "cat": "moradia", "valor": 1000, "forma": "Pix",
                          "motivo": "Necessidade", "rep": "mes", "dia": 10, "ate": "", "pulos": []}]))
    abrir_mes(c, "Aluguel", 2026, 11)
    c.pg.fill("#f-valor", ""); c.pg.click("[data-act=pagohoje]")
    assert "Informe um valor" in c.txt("#ferr")
    c.pg.fill("#f-valor", "1200"); c.pg.fill("#f-data", "2026-12-10")
    c.pg.click("[data-act=escopo][data-v=prox]"); salvar(c)
    assert c.ev("[monthLanc(2026,11),monthLanc(2027,0),monthLanc(2027,5)].map(a=>a.map(l=>l.valor))") == [[1200]] * 3
    assert "em diante" in c.txt("#toast"), c.txt("#toast")
    assert not c.erros, c.erros
    c.close()


@teste
def todo_mes_paguei_hoje_backup_e_importar(p):
    c = Ctx(p, seed(lanc=[]))
    novo_gasto(c, "2000", "2026-12-10", "Aluguel", "moradia", "mes"); salvar(c)
    # pagar adiantado muda só este mês, mesmo com "Este e os próximos" marcado
    abrir_mes(c, "Aluguel", 2026, 11); c.pg.click("[data-act=escopo][data-v=prox]"); c.pg.click("[data-act=pagohoje]"); c.pg.wait_for_timeout(150)
    esperado = [["2026-12-06", 2000], ["2027-01-10", 2000], ["2027-02-10", 2000]]
    assert meses(c, "Aluguel", (2026, 11), 3) == esperado, meses(c, "Aluguel", (2026, 11), 3)
    # pagar janeiro ainda em dezembro: janeiro não aparece de novo
    abrir_mes(c, "Aluguel", 2027, 0); c.pg.click("[data-act=pagohoje]"); c.pg.wait_for_timeout(150)
    esperado = [["2026-12-06", 2000], ["2026-12-06", 2000], ["2027-02-10", 2000]]
    assert meses(c, "Aluguel", (2026, 11), 3) == esperado
    # backup leva a repetição
    assert c.ev("(async()=>{const b=parseBackup(backupJSON());await importBackup(b);return b.ignorados})()") == 0
    assert meses(c, "Aluguel", (2026, 11), 3) == esperado
    # planilha com um mês que o app já repete não duplica
    r = c.ev("(()=>{const r=parseImport('10/03/2027;Aluguel;Moradia;2000,00\\n10/03/2027;Outro;Moradia;5,00');return[r.itens.length,r.dup]})()")
    assert r == [1, 1], r
    assert not c.erros, c.erros
    c.close()


@teste
def todo_mes_nao_derruba_as_medias(p):
    """Em janeiro, um aluguel sem fim não pode criar 12 meses 'com dados' e dividir o mercado por 12."""
    m = {"id": "m1", "data": "2027-01-05", "desc": "Mercado", "cat": "mercado", "valor": 600, "forma": "Pix", "motivo": "Necessidade"}
    c = Ctx(p, seed(lanc=[m]), time="2027-01-20T12:00:00")
    novo_gasto(c, "2000", "2027-01-10", "Aluguel", "moradia", "mes"); salvar(c)
    assert c.ev("reservaInfo(2027).custo") == 2600
    # com uma compra parcelada (meses futuros com dados, regra antiga), a média do aluguel continua certa
    novo_gasto(c, "100", "2027-01-15", "TV", "compras", "parc"); salvar(c)
    assert c.ev("yearLanc(2027).filter(l=>l.cat==='moradia').length/monthsWithData(2027).length") == 1
    # reserva e objetivos: só o que já venceu conta como guardado
    novo_gasto(c, "300", "2027-01-10", "Aporte", "reserva", "mes"); salvar(c)
    assert c.ev("reservaInfo(2027).guard") == 300
    c.ev("(()=>{S.cfg.objetivos=[{id:'o1',nome:'Quarto',meta:900,prazo:'2027-03',guardado:0}];persistCfg()})()")
    novo_gasto(c, "300", "2027-01-10", "Quarto", "objetivos", "mes"); c.pg.select_option("#f-obj", "o1"); salvar(c)
    I = c.ev("objInfo(objOf('o1'))"); assert I["saldo"] == 300 and I["previsto"] == 900, I
    for t in ("painel", "lancamentos", "fluxo", "padroes", "reserva", "ajustes"): c.tab(t)
    assert not c.erros, c.erros
    c.close()


@teste
def formulario_valor_em_destaque_e_opcoes_recolhidas(p):
    for w in (390, 1200):
        c = Ctx(p, width=w)
        c.pg.click("#fab" if w < 900 else "#rail [data-act=novo]"); c.pg.wait_for_timeout(100)
        # valor grande no topo
        fs = c.ev("parseFloat(getComputedStyle(document.querySelector('#f-valor')).fontSize)")
        assert fs >= 32, f"{w}px: valor com fonte {fs}px"
        assert c.ev("document.querySelector('#lform input,#lform select').id") == "f-valor"
        # forma e motivo recolhidos em Mais detalhes; a categoria é um toque, e a lista só abre em Outra
        assert not c.pg.is_visible("#f-forma") and not c.pg.is_visible("#f-mot") and c.pg.is_visible("#f-rep")
        assert c.txt("#f-resumo") == "Pix · Necessidade" and not c.pg.is_visible("#f-cat"), c.txt("#f-resumo")
        alto = c.ev("document.querySelector('[data-act=fmais]').getBoundingClientRect().height")
        assert alto >= 44, f"Mais detalhes com {alto}px"
        # no celular o formulário cabe sem rolar
        assert c.ev("(()=>{const f=document.querySelector('#lform');return f.scrollHeight<=f.clientHeight+1})()"), f"{w}px: formulário rola"
        c.pg.click("[data-act=fmais]")
        assert c.pg.is_visible("#f-forma") and c.ev("document.querySelector('[data-act=fmais]').getAttribute('aria-expanded')") == "true"
        c.pg.select_option("#f-forma", "Crédito")
        assert c.txt("#f-resumo").startswith("Crédito · "), c.txt("#f-resumo")
        c.close()
    # categoria fora dos atalhos (pela descrição ou ao editar): a lista aparece e Outra fica marcada
    c = Ctx(p, seed(lanc=LANC + [{"id": "v", "data": "2026-10-10", "desc": "Hotel", "cat": "viagens", "valor": 300, "forma": "Crédito", "motivo": "Social"}]))
    c.pg.click("#fab"); c.pg.fill("#f-desc", "Hotel"); c.pg.press("#f-desc", "Tab"); c.pg.wait_for_timeout(50)
    assert c.pg.input_value("#f-cat") == "viagens" and c.pg.is_visible("#f-cat") and c.pg.get_attribute("[data-act=outracat]", "aria-pressed") == "true"
    c.close()
    c = Ctx(p)
    c.ev("openForm(S.lanc[0])"); c.pg.wait_for_timeout(50)
    assert "repetir" not in c.txt("#f-resumo").lower(), c.txt("#f-resumo")
    c.close()


@teste
def formulario_prende_o_foco_e_devolve_ao_fechar(p):
    """Com o formulário aberto, Tab não pode levar o foco para a tela de trás; ao fechar, o foco volta ao botão +."""
    c = Ctx(p)
    c.pg.focus("#fab"); c.pg.keyboard.press("Enter"); c.pg.wait_for_timeout(150)
    for i in range(40):
        c.pg.keyboard.press("Tab")
        # passar do último campo pode ir para a barra do navegador (body), mas nunca para um botão de trás
        fora = c.ev("(a=>a!==document.body&&!a.closest('#overlay'))(document.activeElement)")
        assert not fora, f"Tab {i+1} saiu do formulário: " + c.ev("document.activeElement.outerHTML.slice(0,80)")
    c.pg.keyboard.press("Escape"); c.pg.wait_for_timeout(100)
    assert c.ev("document.activeElement.id") == "fab", "o foco deveria voltar ao botão +"
    assert not c.ev("$('#shell').inert||$('#tabbar').inert||$('#fab').inert"), "a tela deveria voltar a responder"
    c.tab("lancamentos")
    c.pg.locator("#view .linha[data-act=edit]").first.click(); c.pg.wait_for_timeout(100)
    assert c.pg.is_visible("#f-valor") and c.ev("$('#shell').inert")
    c.pg.click("[data-act=closeform]"); c.pg.wait_for_timeout(100)
    assert c.ev("!!document.activeElement.closest('#view .linha')"), "o foco deveria voltar ao lançamento aberto"
    assert not c.erros, c.erros
    c.close()


@teste
def aviso_depois_de_salvar_mostra_o_efeito(p):
    # sem gastos e renda de 5.000: o aviso traz o novo "pode gastar por dia", igual ao do Painel
    c = Ctx(p, seed(lanc=[]))
    c.pg.click("#fab")
    c.pg.fill("#f-valor", "100"); categoria(c, "compras")
    c.pg.click("#lform button[type=submit]:not([data-again])"); c.pg.wait_for_timeout(200)
    t = c.txt("#toast"); hero = c.txt("[data-b=painel-realizado] .linha .v")
    assert t.startswith("Lançamento salvo. Agora pode gastar ") and t.endswith(" por dia."), t
    assert hero in t, (hero, t)
    # sem folga: o aviso diz até quando
    c.ev("openForm()"); c.pg.fill("#f-valor", "99999"); categoria(c, "compras")
    c.pg.click("#lform button[type=submit]:not([data-again])"); c.pg.wait_for_timeout(200)
    assert "Sem folga até" in c.txt("#toast"), c.txt("#toast")
    c.close()


@teste
def salvar_e_lancar_outro_e_autopreenchimento(p):
    c = Ctx(p)
    c.pg.click("#fab")
    c.pg.fill("#f-desc", "Aluguel"); c.pg.dispatch_event("#f-desc", "change")
    assert c.ev("$('#f-cat').value") == "moradia" and c.ev("$('#f-valor').value") == "2.000,00"
    c.pg.fill("#f-data", "2026-12-20")
    c.pg.click("#lform button[data-again]"); c.pg.wait_for_timeout(150)
    assert not c.ev("$('#overlay').hidden"), "formulário deveria continuar aberto"
    assert c.ev("$('#f-data').value") == "2026-12-20" and c.ev("$('#f-valor').value") == ""
    c.close()


@teste
def busca_e_filtro(p):
    c = Ctx(p)
    c.tab("lancamentos")
    c.pg.click("[data-act=busca]"); c.pg.fill("#q", "saúde")
    n = c.ev("filteredLanc().length")
    assert n == c.ev("monthLanc(2026,11).filter(l=>l.cat==='saude').length") and n > 0
    c.pg.fill("#q", ""); c.pg.select_option("#catf", "moradia")
    assert c.ev("filteredLanc().every(l=>l.cat==='moradia')")
    c.close()


# ---------------------------------------------------------------- entradas extras
@teste
def busca_sem_resultado_tem_saida_e_a_receber_sem_repetir_valor(p):
    c = Ctx(p); c.tab("lancamentos")
    # uma entrada só: o valor aparece uma vez (na linha), não no título também
    assert c.ev("document.querySelectorAll('#list .rec').length") == 1
    assert c.txt("#list").count("3.800,00") == 1, c.txt("#list")
    # busca sem resultado: "A receber" não fica na tela e há como voltar
    c.pg.click("[data-act=busca]"); c.pg.fill("#q", "<b>zzz")
    t = c.txt("#list")
    assert "Nada encontrado para “<b>zzz”" in t and "A receber" not in t, t
    c.pg.click("[data-act=limparbusca]")
    assert c.ev("$('#q').value") == "" and c.ev("document.activeElement.id") == "q" and "Aluguel" in c.txt("#list")
    # busca que acha só a entrada prevista: ela aparece, sem "Nada encontrado"
    c.pg.fill("#q", "entrada 2"); t = c.txt("#list")
    assert "Entrada 2" in t and "Nada encontrado" not in t, t
    c.pg.fill("#q", "aluguel"); assert not c.ev("!!$('#sec-areceber')") and "Aluguel" in c.txt("#list")
    # entrada lançada com data futura também fica em A receber
    c.pg.fill("#q", ""); c.pg.evaluate("saveEnt({id:'x1',data:'2026-12-20',desc:'13º',cat:'e13',valor:1000,rep:'nao',ate:''})"); c.pg.wait_for_timeout(100)
    c.tab("lancamentos"); t = c.txt("#sec-areceber"); assert "+R$ 1.000,00" in t and "Em 14 dias" in t, c.txt("#sec-areceber")
    assert not c.erros, c.erros
    c.close()


@teste
def entrada_extra_repeticao(p):
    c = Ctx(p, seed(lanc=[]))
    c.tab("ajustes"); nova_entrada(c)
    c.pg.fill("#e-valor", "1.000"); c.pg.fill("#e-data", "2026-01-31")
    tipo(c, "ebonus"); c.pg.select_option("#e-rep", "mes"); c.pg.fill("#e-ate", "2026-06-30")
    c.pg.click("#eform button[type=submit]"); c.pg.wait_for_timeout(100)
    assert c.ev("extrasDoMes(2026,1)[0].data") == "2026-02-28"
    assert c.ev("extrasDoMes(2026,6).length") == 0
    assert c.ev("rendaMes(2026,3)") == 9800
    # data final antes da inicial
    nova_entrada(c); c.pg.fill("#e-valor", "10"); c.pg.fill("#e-data", "2026-05-10")
    tipo(c, "ebonus"); c.pg.select_option("#e-rep", "ano"); c.pg.fill("#e-ate", "2026-01-01")
    c.pg.click("#eform button[type=submit]")
    assert "depois" in c.txt("#eerr")
    c.close()



@teste
def data_com_ano_errado_e_recusada(p):
    """O campo de data do computador deixa digitar 5 dígitos no ano ("20266-12-18") ou ano curto ("0226").
    Antes o lançamento era salvo, ficava invisível em todas as telas e o app pulava para o ano 20266."""
    c = Ctx(p, seed(lanc=[]), width=1200)
    def digita_data(sel, digitos):
        c.pg.focus(sel); c.pg.locator(sel).press_sequentially(digitos, delay=10)
    c.pg.click("#rail [data-act=novo]"); c.pg.fill("#f-valor", "50"); categoria(c, "mercado")
    digita_data("#f-data", "181220266")
    assert c.ev("$('#f-data').value").startswith("20266-"), c.ev("$('#f-data').value")
    c.pg.click("#lform button[type=submit]:not([data-again])"); c.pg.wait_for_timeout(100)
    assert "ano" in c.txt("#ferr"), c.txt("#ferr")
    assert c.ev("Object.keys(__store.lancamentos).length") == 0 and c.ev("S.ym.y") == 2026
    c.pg.fill("#f-data", "0226-12-18"); c.pg.click("#lform button[type=submit]:not([data-again])"); c.pg.wait_for_timeout(100)
    assert "ano" in c.txt("#ferr") and c.ev("Object.keys(__store.lancamentos).length") == 0
    c.pg.fill("#f-data", "2026-12-18"); c.pg.click("#lform button[type=submit]:not([data-again])"); c.pg.wait_for_timeout(100)
    assert c.ev("Object.values(__store.lancamentos).map(l=>l.data)") == ["2026-12-18"]
    # entrada extra: data e data final
    c.tab("ajustes"); nova_entrada(c)
    c.pg.fill("#e-valor", "100"); tipo(c, "ebonus"); c.pg.select_option("#e-rep", "mes")
    digita_data("#e-data", "181220266")
    c.pg.click("#eform button[type=submit]"); c.pg.wait_for_timeout(100)
    assert "ano" in c.txt("#eerr"), c.txt("#eerr")
    c.pg.fill("#e-data", "2026-12-18"); digita_data("#e-ate", "181220266")
    c.pg.click("#eform button[type=submit]"); c.pg.wait_for_timeout(100)
    assert "data final" in c.txt("#eerr"), c.txt("#eerr")
    assert c.ev("Object.values(__store.entradas).filter(e=>!e.prev).length") == 0
    assert not c.erros, c.erros
    c.close()

# ---------------------------------------------------------------- modo local
@teste
def modo_local_persiste(p):
    c = Ctx(p, local=True)
    assert c.ev("S.mode") == "local"
    c.pg.click("#fab"); c.pg.fill("#f-valor", "12,34"); categoria(c, "lazer")
    c.pg.click("#lform button[type=submit]:not([data-again])"); c.pg.wait_for_timeout(100)
    c.pg.reload(); c.pg.wait_for_function("S.ready")
    assert c.ev("S.lanc.map(l=>l.valor)") == [12.34]
    assert not c.erros, c.erros
    c.close()


@teste
def modo_local_duas_abas_nao_perdem_lancamento(p):
    # cada aba grava a lista inteira: a segunda apagava o que a primeira tinha acabado de salvar
    c = Ctx(p, local=True)
    b = c.c.new_page(); b.on("pageerror", lambda e: c.erros.append(str(e)))
    b.goto(url_http()); b.wait_for_function("S.ready")
    def lancar(pg, desc):
        pg.evaluate("openForm()"); pg.fill("#f-valor", "10"); pg.fill("#f-desc", desc)
        if not pg.is_visible("#f-cat"): pg.click("[data-act=outracat]")
        pg.select_option("#f-cat", "mercado")
        pg.click("#lform button[type=submit]:not([data-again])"); pg.wait_for_function("$('#overlay').hidden")
    lancar(c.pg, "Aba A"); b.wait_for_function("S.lanc.length===1")
    lancar(b, "Aba B"); c.pg.wait_for_function("S.lanc.length===2")
    # configuração mudada numa aba também vale na outra, sem apagar lançamentos
    c.ev("S.cfg.fixas[0].valor=5000;persistCfg()"); b.wait_for_function("S.cfg.fixas[0].valor===5000")
    # formulário aberto não se perde quando a outra aba grava
    b.evaluate("openForm()"); b.fill("#f-valor", "77")
    lancar(c.pg, "Aba A de novo"); b.wait_for_function("S.lanc.length===3")
    assert b.input_value("#f-valor") == "77,00"
    assert sorted(c.ev("lsRead().lanc.map(l=>l.desc)")) == ["Aba A", "Aba A de novo", "Aba B"]
    assert not c.erros, c.erros
    c.close()


@teste
def app_novo_sem_renda_pre_preenchida(p):
    c = Ctx(p, local=True)   # a pessoa tocou em "Informar depois"
    assert c.ev("S.cfg.fixas") == [{"id": "f1", "nome": "Salário", "valor": 0, "dia": 5}]
    t = c.txt()
    assert "Quanto entra por mês" in t and "Sem folga" not in t and "5.900" not in t and "2.900" not in t
    c.pg.click("#view [data-act=editfixa]")
    assert c.ev("$('#x-valor').value") == ""
    c.pg.wait_for_function("document.activeElement.id==='x-valor'")
    c.pg.keyboard.type("300000"); c.pg.click("#xform [type=submit]")
    c.pg.wait_for_function("!document.body.innerText.includes('Quanto entra por mês')")
    assert "Em conta hoje" in c.txt() and "Falta confirmar Salário" in c.txt() and "R$ 115,38" in c.txt(), c.txt()
    assert not c.erros, c.erros
    c.close()


@teste
def ajustes_renda_sem_valor_e_extras_vazias(p):
    """Entrada do mês sem valor mostra "Informar"; só as entradas que se repetem aparecem em Ajustes."""
    cfg = dict(CFG); cfg["fixas"] = [{"id": "f1", "nome": "Salário", "valor": 0, "dia": 5}]
    c = Ctx(p, seed(cfg=cfg, lanc=[]))
    c.tab("ajustes"); t = c.txt()
    assert "Salário Todo dia 5 Informar" in " ".join(t.split()) and "Gastar até" not in t, t
    c.pg.click("#view [data-act=editfixa]"); c.pg.fill("#x-valor", "3000"); c.pg.click("#xform [type=submit]")
    c.pg.wait_for_timeout(100); t = c.txt()
    assert "Informar" not in t and c.txt(".livre .big") == "R$ 3.000,00", t
    nova_entrada(c); c.pg.fill("#e-valor", "500"); c.pg.fill("#e-data", "2026-12-20")
    tipo(c, "ebonus"); c.pg.click("#eform button[type=submit]"); c.pg.wait_for_timeout(100)
    assert "500,00" not in c.txt()
    nova_entrada(c); c.pg.fill("#e-valor", "700"); c.pg.fill("#e-data", "2026-12-20"); tipo(c, "ebonus"); c.pg.select_option("#e-rep", "mes")
    c.pg.click("#eform button[type=submit]"); c.pg.wait_for_timeout(100)
    assert "700,00" in c.txt("#view .bloco") and "Todo mês" in c.txt(), c.txt()
    c.pg.click("#view [data-act=editent]"); assert c.pg.input_value("#e-valor").startswith("700")
    assert not c.erros, c.erros
    c.close()


# ---------------------------------------------------------------- backup
@teste
def primeiro_uso_renda_e_saldo(p):
    for w, hoje in ((320, "2026-12-06"), (1200, "2026-12-05")):
        c = Ctx(p, local=True, width=w, time=hoje + "T12:00:00", inicio=True)
        assert "1 de 2" in c.txt() and "Quanto entra por mês?" in c.txt(), c.txt()
        assert not c.pg.is_visible("#tabbar") and not c.pg.is_visible("#rail") and not c.pg.is_visible("#fab")
        assert c.ev("document.documentElement.scrollWidth") <= w
        c.pg.click("#puform [type=submit]"); assert "Informe quanto entra" in c.txt("#puerr")
        c.pg.fill("#pu-valor", "3.000"); c.pg.fill("#pu-dia", "40"); c.pg.click("#puform [type=submit]"); assert "entre 1 e 31" in c.txt("#puerr")
        c.pg.fill("#pu-dia", "5"); c.ev("doRender()"); assert c.pg.input_value("#pu-valor") == "3.000,00", "redesenhar apagou o que foi digitado"
        # segunda entrada do mês
        c.pg.click("[data-act=pumais]"); assert "Salário" in c.txt("#puform .linhas") and c.pg.input_value("#pu-nome") == "Entrada 2"
        c.pg.fill("#pu-valor", "1000"); c.pg.fill("#pu-nome", "Vale"); c.pg.click("#puform [type=submit]")
        assert "2 de 2" in c.txt() and "Salário de 05/12" in c.txt(), c.txt()
        assert c.ev("S.cfg.fixas.map(f=>[f.nome,f.valor,f.dia])") == [["Salário", 3000, 5], ["Vale", 1000, 20]]
        c.pg.click("#puform [type=submit]"); assert "Informe quanto há" in c.txt("#puerr")
        c.pg.fill("#s-valor", "2500"); c.pg.click("#puform [type=submit]"); assert "Diga se Salário" in c.txt("#puerr")
        c.pg.select_option("#s-ja0", "1"); c.ev("doRender()"); assert c.pg.input_value("#s-ja0") == "1"
        c.pg.click("#puform [type=submit]"); c.pg.wait_for_timeout(100)
        assert c.ev("S.tab") == "painel" and "2.500,00" in c.txt(".conta-hoje .big"), c.txt()
        # o salário que já está no saldo não pede "Recebi" nem soma de novo
        assert c.ev("[semConfirmar().length,flowInfo(2026,11).conta(31),flowInfo(2026,11).series[30].saldo]") == [0, 2500, 3500]
        c.pg.reload(); c.pg.wait_for_function("S.ready"); assert "Em conta hoje" in c.txt()
        assert not c.erros, c.erros
        c.close()


@teste
def primeiro_uso_depois_negativo_e_quem_ja_lanca(p):
    c = Ctx(p, local=True, inicio=True)
    c.pg.click("[data-act=pudepois]"); assert "Quanto entra por mês" in c.txt() and c.pg.is_visible("#fab") and "Saldo no banco hoje" in c.txt(), c.txt()
    c.pg.reload(); c.pg.wait_for_function("S.ready"); assert "1 de 2" not in c.txt(), "Informar depois precisa valer ao abrir de novo"
    c.close()
    c = Ctx(p, local=True, inicio=True)
    c.pg.fill("#pu-valor", "3000"); c.pg.fill("#pu-dia", "20"); c.pg.click("#puform [type=submit]")
    assert not c.pg.is_visible("#s-ja0")
    c.pg.click("[data-act=sinal][data-v='-1']"); c.pg.fill("#s-valor", "150"); c.ev("doRender()")
    assert c.pg.input_value("#s-valor") == "150,00" and c.ev("$('[data-act=sinal][data-v=\"-1\"]').getAttribute('aria-pressed')") == "true"
    c.pg.click("#puform [type=submit]"); c.pg.wait_for_timeout(100); assert c.ev("S.cfg.saldo.valor") == -150
    c.close()
    # quem já tem lançamentos vê só a pergunta da renda; se a outra pessoa da casa informar antes, a pergunta sai
    cfg = dict(CFG, fixas=[{"id": "f1", "nome": "Salário", "valor": 0, "dia": 5}])
    c = Ctx(p, seed(cfg=cfg), inicio=True); assert "Quanto entra por mês?" in c.txt() and "1 de 2" not in c.txt()
    c.pg.fill("#pu-valor", "3000"); c.pg.click("#puform [type=submit]"); assert "Em conta hoje" in c.txt(), c.txt(); c.close()
    c = Ctx(p, seed(cfg=cfg), inicio=True); c.ev("()=>{S.cfg.fixas[0].valor=10;doRender()}"); assert "Em conta hoje" in c.txt(); c.close()


@teste
def ajustes_mostra_a_ultima_copia(p):
    c = Ctx(p, seed(cfg=dict(CFG)))
    linha = lambda: " ".join(c.txt("[data-act=guardar]").split())
    c.tab("ajustes"); assert linha() == "Guardar cópia Nenhuma ainda", linha()
    # copiar recusado pelo navegador: só conta quando a pessoa copia o texto
    c.ev("void(navigator.clipboard.writeText=()=>Promise.reject())")
    c.pg.click("[data-act=guardar]"); c.pg.click("[data-act=bkcopy]"); c.pg.wait_for_selector("#b-txt")
    assert c.ev("S.cfg.ultimaCopia") is None
    c.pg.focus("#b-txt"); c.pg.keyboard.press("Control+a"); c.pg.keyboard.press("Control+c"); c.pg.wait_for_timeout(50)
    assert c.ev("S.cfg.ultimaCopia") == "2026-12-06"
    c.ev("closeForm()"); assert linha() == "Guardar cópia Última hoje", linha()
    assert c.ev("__store.config.main.ultimaCopia") == "2026-12-06", "a data precisa ser gravada"
    c.ev("S.cfg.ultimaCopia='2026-12-01';doRender()"); assert linha() == "Guardar cópia Última em 01/12", linha()
    c.ev("S.cfg.ultimaCopia='2025-11-30';doRender()"); assert linha() == "Guardar cópia Última em 30/11/2025", linha()
    # restaurar: vale o dia em que aquela cópia foi feita; data estragada fica de fora
    bk = "s=>parseBackup(JSON.stringify({app:BK_APP,criado:s,cfg:{ultimaCopia:'2026-99-99'},lancamentos:[],entradas:[]})).cfg.ultimaCopia??null"
    assert c.ev(bk, "2026-10-05T15:00:00Z") == "2026-10-05" and c.ev(bk, "lixo") is None
    assert not c.erros, c.erros
    c.close()
    # modo local: salvar arquivo anota e continua depois de recarregar
    c = Ctx(p, local=True)
    c.ev("S.cfg.fixas[0].valor=5000;persistCfg();doRender()"); c.tab("ajustes")
    assert "dados só neste aparelho" in linha(), linha()
    c.pg.click("[data-act=guardar]")
    with c.pg.expect_download(): c.pg.click("[data-act=bksave]")
    c.ev("closeForm()"); assert "Última hoje" in linha(), linha()
    c.pg.reload(); c.pg.wait_for_function("S.ready"); c.tab("ajustes"); assert "Última hoje" in linha(), linha()
    c.close()


@teste
def ajustes_limite_em_reais(p):
    c = Ctx(p, seed(cfg=cfg_entradas(None)))
    c.tab("ajustes"); t = " ".join(c.txt("[data-act=limite]").split())
    assert t == "Gastar até Adiantamento No máximo 70% da renda R$ 6.160,00", t
    c.ev("S.cfg.fixas.forEach(x=>x.valor=0);doRender()")
    assert "R$" not in c.txt("[data-act=limite]"), "sem renda não mostra R$ 0,00"
    c.close()


@teste
def ajustes_categorias_em_folha(p):
    c = Ctx(p); c.tab("ajustes")
    assert c.ev("document.querySelectorAll('input[data-cat]').length") == 0 and "17 categorias" in c.txt()
    c.pg.click("[data-act=cats]")
    assert c.ev("document.querySelectorAll('input[data-cat]').length") == c.ev("S.cfg.cats.length")
    c.pg.fill("input[data-cat=moradia]", "Casa"); c.pg.press("input[data-cat=moradia]", "Tab")
    assert c.ev("catOf('moradia').nome") == "Casa"
    c.pg.select_option("select[data-cat=moradia]", "Desejo"); assert c.ev("catOf('moradia').tipo") == "Desejo" and c.pg.is_visible("#catform")
    # adicionar já deixa o nome pronto para trocar
    c.pg.click("[data-act=addcat]"); c.pg.keyboard.type("Pets"); c.pg.keyboard.press("Enter"); c.pg.wait_for_timeout(120)
    assert "18 categorias" in c.txt()
    assert not c.erros, c.erros
    c.close()


@teste
def backup_copiar_e_restaurar(p):
    ent = {"e1": {"data": "2026-12-15", "desc": "13º", "cat": "e13", "valor": 2000, "rep": "nao", "ate": ""}}
    c = Ctx(p, seed(cfg=dict(CFG, tema="escuro"), ent=ent))
    c.tab("ajustes")
    c.pg.click("[data-act=guardar]"); c.pg.click("[data-act=bkcopy]"); c.pg.wait_for_timeout(100)
    # sem permissão de área de transferência (file://), abre o texto para copiar à mão
    texto = c.ev("$('#b-txt')?.value") or c.ev("backupJSON()")
    c.close()
    # restaurar no modo local (celular), colando
    c = Ctx(p, local=True)
    c.tab("ajustes"); c.pg.click("[data-act=restaurar]"); c.pg.click("[data-act=bkpaste]")
    c.pg.fill("#b-txt", "não é json"); c.pg.click("#bgo")
    assert "não é um backup" in c.txt("#berr")
    c.pg.fill("#b-txt", texto); c.pg.click("#bgo")
    assert "18 lançamentos e 2 entradas" in c.txt("#bsum"), c.txt("#bsum")
    c.pg.click("#bgo"); c.pg.wait_for_timeout(100)
    assert c.ev("S.lanc.length") == 18 and c.ev("S.ent.length") == 2 and c.ev("S.cfg.tema") == "escuro"
    assert c.ev("S.cfg.fixas.length") == 2
    c.pg.reload(); c.pg.wait_for_function("S.ready")
    assert c.ev("S.lanc.length") == 18, "backup restaurado não ficou salvo no aparelho"
    c.tab("painel")
    t = c.txt()
    for e in ["R$ 86,70", "Sem dinheiro de 08/12 a 14/12"]:  # a entrada extra de 2.000 no dia 15 encurta os dias sem dinheiro
        assert e in t, f"faltou {e} após restaurar: {t[:300]}"
    assert not c.erros, c.erros
    c.close()


@teste
def backup_restaura_no_banco_e_rejeita_lixo(p):
    c = Ctx(p)
    b = {"app": "caixa-reserva", "versao": 1, "cfg": {"fixas": [{"id": "a", "nome": "Salário", "valor": 3000, "dia": 5}]},
         "lancamentos": [{"id": "ok1", "data": "2026-12-01", "desc": "Pão", "cat": "mercado", "valor": 10},
                         {"id": "../x", "data": "2026-12-01", "desc": "id ruim", "cat": "mercado", "valor": 10},
                         {"id": "ok2", "data": "ontem", "desc": "data ruim", "cat": "mercado", "valor": 10},
                         {"id": "ok3", "data": "2026-12-01", "desc": "valor ruim", "cat": "mercado", "valor": -5}],
         "entradas": []}
    c.tab("ajustes"); c.pg.click("[data-act=restaurar]"); c.pg.click("[data-act=bkpaste]")
    c.pg.fill("#b-txt", json.dumps(b)); c.pg.click("#bgo")
    assert "3 itens inválidos ignorados" in c.txt("#bsum"), c.txt("#bsum")
    c.pg.click("#bgo"); c.pg.wait_for_timeout(200)
    assert c.ev("Object.keys(__store.lancamentos)") == ["ok1"], "lançamentos antigos deviam ser substituídos"
    assert c.ev("__store.config.main.fixas[0].nome") == "Salário"
    assert c.ev("S.lanc.length") == 1
    assert not c.erros, c.erros
    c.close()


@teste
def configuracao_estragada_nao_quebra_o_app(p):
    ruins = [dict(CFG, cats=None), dict(CFG, cats=[None, {"id": "mercado", "nome": "Mercado", "tipo": "x"}]),
             dict(CFG, catsEntrada="x", reserva=None), dict(CFG, metas={"ess": "abc"}, limite="y", reserva={"aporte": -3})]
    for cfg in ruins:
        c = Ctx(p, seed(cfg=cfg))
        for t in ["painel", "lancamentos", "fluxo", "reserva", "ajustes"]: c.tab(t)
        assert not c.erros, (cfg, c.erros)
        assert c.ev("S.cfg.cats.every(k=>k&&k.id&&['Essencial','Desejo','Futuro'].includes(k.tipo))")
        assert c.ev("typeof S.cfg.reserva.aporte==='number'&&S.cfg.reserva.aporte>=0&&S.cfg.metas.ess>=0&&S.cfg.limite>=0")
        c.close()


@teste
def fluxo_sem_linhas_zeradas(p):
    c = Ctx(p)
    for t in ("caixa", "padroes"):
        c.tab(t); x = c.ev("[...document.querySelectorAll('.linha.barra .v')].map(e=>e.textContent)")
        assert x and not [v for v in x if v.replace(NB, " ") == "R$ 0,00"], x
    # cinco maiores categorias e "Ver mais" com o resto
    c.tab("caixa"); n = "document.querySelectorAll('[data-act=vercat]').length"
    assert c.ev(n) == 5; c.pg.click("[data-act=maiscat]"); assert c.ev(n) == 9 and not c.pg.query_selector("[data-act=maiscat]")
    c.tab("painel"); c.tab("caixa"); assert c.ev(n) == 5
    assert not c.erros, c.erros
    c.close()


@teste
def fluxo_ano_so_com_meses_com_gasto(p):
    extra = [{"id": "o1", "data": "2026-10-10", "desc": "Mercado", "cat": "mercado", "valor": 400, "forma": "Pix", "motivo": "Necessidade"}]
    c = Ctx(p, seed(lanc=LANC + extra)); c.tab("padroes")
    assert c.ev("[...document.querySelectorAll('[data-act=mesano]')].map(x=>x.innerText.replace(/\\s+/g,' ').trim())") == ["Dezembro R$ 7.785,64", "Outubro R$ 400,00"]
    assert "R$ 8.185,64" in c.txt(".livre .big"), c.txt()
    c.pg.click("#view [data-act=prev]"); t = c.txt()
    assert "Gasto em 2025" in t and "Nenhum gasto em 2025" in t and not c.pg.query_selector(".linha.barra"), t
    c.pg.click("#view [data-act=today]"); assert "Gasto em 2026" in c.txt()
    assert not c.erros, c.erros
    c.close()


@teste
def fluxo_do_mes_numero_principal_e_dia_no_grafico(p):
    c = Ctx(p); c.tab("caixa")
    blocos = "[...document.querySelectorAll('#view [data-b]')].map(x=>x.dataset.b)"
    assert c.ev(blocos) == ["caixa-saldo", "resumo-categorias", "resumo-metas"], c.ev(blocos)
    assert c.txt(".livre .big") == "R$ 1.014,36" and "Dia 17/12 Menor saldo do mês -R$ 959,64" in c.txt(), c.txt()
    # tocar no gráfico mostra o saldo daquele dia (o mesmo do cálculo)
    b = c.pg.locator(".graf").bounding_box(); w = b["width"] / 31
    for d in (1, 6, 31):
        c.pg.mouse.move(b["x"] + (d - .5) * w, b["y"] + 60)
        assert f"Dia {d:02d}/12 Em conta no fim do dia" in c.txt("#leitura"), c.txt("#leitura")
        assert c.ev("d=>brl(flowInfo(2026,11).series[d-1].saldo)", d).replace(NB, " ") in c.txt("#leitura")
    c.pg.click("#view [data-act=next]"); assert "Hoje" not in c.ev("$('.graf').textContent"), "em outro mês não existe 'hoje'"
    assert not c.erros, c.erros
    c.close()


@teste
def fluxo_resumo_categoria_abre_lancamentos_filtrados(p):
    nov = [{"id": "n1", "data": "2026-11-10", "desc": "Feira de novembro", "cat": "mercado", "valor": 400, "forma": "Pix", "motivo": "Necessidade"},
           {"id": "n2", "data": "2026-11-11", "desc": "Passeio", "cat": "viagens", "valor": 90, "forma": "Pix", "motivo": "Social"}]
    c = Ctx(p, seed(cfg=cfg_entradas(), lanc=LANC + nov)); c.tab("lancamentos")
    c.pg.click("[data-act=busca]"); c.pg.fill("#q", "nada disso"); c.pg.click("[data-act=tipof][data-v=ent]")
    c.tab("caixa")
    assert not c.ev("!!document.querySelector('[data-act=vercat][data-cat=viagens]')"), "sem gasto no mês não abre lista vazia"
    b = "[data-act=vercat][data-cat=mercado]"
    assert c.ev("s=>document.querySelector(s).getBoundingClientRect().height", b) >= 44
    c.pg.click(b); c.pg.wait_for_timeout(50)
    assert c.ev("[S.tab,S.catF,S.q,S.tipoF,$('#catf').value,scrollY]") == ["lancamentos", "mercado", "", "", "mercado", 0]
    t = c.txt("#list")
    assert "Feira de novembro" not in t and "A receber" not in t, t
    assert "R$ 1.000,00" in c.txt("#lsum"), c.txt("#lsum")   # o mesmo valor mostrado no Resumo
    # sair pela barra tira o filtro que veio do Resumo; Fluxo volta ao Resumo
    c.pg.click("#tabbar [data-tab=fluxo]"); assert c.ev("S.sub") == "caixa"
    c.pg.click("#tabbar [data-tab=lancamentos]"); assert c.ev("S.catF") == ""
    # filtro escolhido na própria lista continua valendo, como antes
    c.pg.click("[data-act=busca]"); c.pg.select_option("#catf", "saude"); c.pg.click("#tabbar [data-tab=painel]"); c.pg.click("#tabbar [data-tab=lancamentos]")
    assert c.ev("S.catF") == "saude"
    assert not c.erros, c.erros
    c.close()


@teste
def primeiro_aporte_fora_do_formato_nao_quebra_a_reserva(p):
    # backup editado ou navegador sem seletor de mês (Firefox no computador) podiam gravar "janeiro" e a Reserva quebrava
    for ruim in ["janeiro", "2027-13", "2027-1", ""]:
        c = Ctx(p, seed(cfg=dict(CFG, reserva=dict(CFG.get("reserva") or {}, inicio=ruim))))
        c.tab("reserva")
        assert not c.erros, (ruim, c.erros)
        assert c.ev("/^\\d{4}-(0[1-9]|1[0-2])$/.test(S.cfg.reserva.inicio)"), (ruim, c.ev("S.cfg.reserva.inicio"))
        c.close()
    c = Ctx(p)
    c.tab("reserva"); antes = c.ev("S.cfg.reserva.inicio"); c.pg.click("[data-act=plano] >> nth=0")
    c.ev("()=>{const i=$('#r-inicio');i.type='text';i.value='março'}"); c.pg.click("#pform [type=submit]")
    assert c.ev("S.cfg.reserva.inicio") == antes and "mês" in c.txt("#perr"), c.txt("#perr")
    c.pg.click("[data-act=closeform]")
    c.tab("painel"); c.tab("reserva")
    assert not c.erros, c.erros
    c.close()


@teste
def resumo_em_centavos_na_borda(p):
    """Gastar exatamente a renda (ou a meta) não é passar dela: a soma com sobras de 0,0000000000001 acusava."""
    cfg = {"fixas": [{"id": "a", "nome": "Salário", "valor": 1000, "dia": 5}]}
    L = lambda i, cat, v: {"id": i, "data": "2026-12-05", "desc": i, "cat": cat, "valor": v, "forma": "Pix", "motivo": "Necessidade"}
    M = "[data-b=resumo-metas]"
    c = Ctx(p, seed(cfg=cfg, lanc=[L("a", "lazer", 122.66), L("b", "lazer", 166.05), L("c", "lazer", 11.29)]))
    c.tab("caixa"); assert "Desejo Dentro da meta de 30% 30%" in c.txt(M), c.txt(M)
    c.close()
    # um centavo a mais continua sendo "acima"
    c = Ctx(p, seed(cfg=cfg, lanc=[L("a", "lazer", 300.01), L("b", "mercado", 700)]))
    c.tab("caixa"); assert c.txt(M).count("Acima da meta") == 2, c.txt(M)
    assert not c.erros, c.erros
    c.close()


@teste
def filtro_de_categoria_sai_de_entradas(p):
    """Com "Entradas" marcado, escolher uma categoria (que é de gasto) deixava a lista sempre vazia."""
    c = Ctx(p)
    c.tab("lancamentos"); c.pg.click("[data-act=busca]"); c.pg.click("[data-act=tipof][data-v=ent]"); c.pg.select_option("#catf", "mercado")
    assert "Nada encontrado" not in c.txt("#list") and c.pg.query_selector("#list [data-act=edit]"), c.txt("#list")
    assert c.pg.get_attribute("[data-act=tipof][data-v='']", "aria-pressed") == "true"
    assert c.pg.get_attribute("[data-act=tipof][data-v=ent]", "aria-pressed") == "false"
    # voltar a "Entradas" limpa a categoria, como antes; com "Saídas" o filtro não muda o tipo
    c.pg.click("[data-act=tipof][data-v=ent]"); assert c.ev("[S.tipoF,S.catF]") == ["ent", ""]
    c.pg.click("[data-act=tipof][data-v=sai]"); c.pg.select_option("#catf", "mercado")
    assert c.ev("[S.tipoF,S.catF]") == ["sai", "mercado"]
    assert not c.erros, c.erros
    c.close()


@teste
def backup_recusa_datas_impossiveis(p):
    # o formato AAAA-MM-DD batia, mas o item ficava invisível em todas as telas
    c = Ctx(p)
    b = {"app": "caixa-reserva", "versao": 1, "cfg": {},
         "lancamentos": [{"id": "ok1", "data": "2026-12-01", "desc": "Pão", "cat": "mercado", "valor": 10},
                         {"id": "ok2", "data": "2028-02-29", "desc": "bissexto", "cat": "mercado", "valor": 10},
                         {"id": "r1", "data": "2026-13-40", "desc": "mês 13", "cat": "mercado", "valor": 10},
                         {"id": "r2", "data": "2026-02-30", "desc": "30 de fev", "cat": "mercado", "valor": 10},
                         {"id": "r3", "data": "2026-00-10", "desc": "mês 0", "cat": "mercado", "valor": 10}],
         "entradas": [{"id": "e1", "data": "2026-12-99", "desc": "Bônus", "cat": "outros", "valor": 50},
                      {"id": "e2", "data": "2026-12-10", "desc": "Extra", "cat": "outros", "valor": 50, "ate": "2027-02-31"}]}
    c.tab("ajustes"); c.pg.click("[data-act=restaurar]"); c.pg.click("[data-act=bkpaste]")
    c.pg.fill("#b-txt", json.dumps(b)); c.pg.click("#bgo")
    assert "4 itens inválidos ignorados" in c.txt("#bsum"), c.txt("#bsum")
    c.pg.click("#bgo"); c.pg.wait_for_timeout(200)
    assert sorted(c.ev("Object.keys(__store.lancamentos)")) == ["ok1", "ok2"], c.ev("Object.keys(__store.lancamentos)")
    assert c.ev("Object.keys(__store.entradas)") == ["e2"]
    assert c.ev("__store.entradas.e2.ate") == "", "data final impossível devia virar sem fim"
    assert not c.erros, c.erros
    c.close()


@teste
def backup_recusa_valor_infinito(p):
    # 1e999 no JSON vira Infinity: o backup dizia "1 lançamento" e o item era gravado com valor null e sumia
    c = Ctx(p)
    txt = ('{"app":"caixa-reserva","versao":1,'
           '"cfg":{"fixas":[{"id":"a","nome":"Salário","valor":1e999,"dia":5},{"id":"b","nome":"Extra","valor":100,"dia":20}],'
           '"reserva":{"aporte":1e999,"guardado":-1e999,"custo":1e999}},'
           '"lancamentos":[{"id":"ok1","data":"2026-12-01","desc":"Pão","cat":"mercado","valor":10},'
           '{"id":"x1","data":"2026-12-02","desc":"Infinito","cat":"mercado","valor":1e999}],'
           '"entradas":[{"id":"e1","data":"2026-12-03","desc":"Bônus","cat":"outros","valor":1e999}]}')
    c.tab("ajustes"); c.pg.click("[data-act=restaurar]"); c.pg.click("[data-act=bkpaste]")
    c.pg.fill("#b-txt", txt); c.pg.click("#bgo")
    assert "2 itens inválidos ignorados" in c.txt("#bsum"), c.txt("#bsum")
    c.pg.click("#bgo"); c.pg.wait_for_timeout(200)
    assert c.ev("Object.keys(__store.lancamentos)") == ["ok1"], c.ev("Object.keys(__store.lancamentos)")
    assert c.ev("Object.keys(__store.entradas)") == []
    cfg = c.ev("__store.config.main")
    assert [f["nome"] for f in cfg["fixas"]] == ["Extra"], cfg["fixas"]
    assert cfg["reserva"]["aporte"] == c.ev("DEFAULT_CFG.reserva.aporte") and cfg["reserva"]["guardado"] == 0 and cfg["reserva"]["custo"] is None, cfg["reserva"]
    assert not c.erros, c.erros
    c.close()


@teste
def backup_nao_altera_objetos_do_app(p):
    """Uma chave "__proto__" na configuração do backup valia para todos os objetos: os lançamentos pareciam
    pagos com objetivo e sumiam do caixa só de conferir o backup, antes de confirmar."""
    c = Ctx(p)
    antes = c.ev("flowInfo(2026,11).acum")
    txt = c.ev("backupJSON()").replace('"cfg":{', '"cfg":{"__proto__":{"obj":"x1"},', 1)
    assert "__proto__" in txt
    c.tab("ajustes")
    c.pg.click("[data-act=restaurar]"); c.pg.click("[data-act=bkpaste]")
    c.pg.fill("#b-txt", txt)
    c.pg.click("#bgo"); c.pg.wait_for_timeout(50)
    assert "18 lançamentos" in c.txt("#bsum"), c.txt("#bsum")
    assert c.ev("({}).obj===undefined"), "o backup alterou todos os objetos do app"
    assert c.ev("flowInfo(2026,11).acum") == antes, "o caixa mudou só de conferir o backup"
    assert not c.erros, c.erros
    c.close()


# ---------------------------------------------------------------- importar lançamentos
@teste
def importar_categoria_com_nome_interno_e_recusada(p):
    """"constructor" existe em todo objeto do JavaScript: passava como categoria válida (lançamento sem categoria)
    ou, sem descrição, travava o botão Conferir."""
    c = Ctx(p)
    c.tab("ajustes")
    c.pg.click("[data-act=impabrir]")
    c.pg.fill("#i-txt", "07/12/2026;Teste;constructor;10,00\n07/12/2026;;constructor;10,00")
    c.pg.click("#igo"); c.pg.wait_for_timeout(50)
    t = c.txt("#ierr")
    assert "2 linhas não entram" in t and 'categoria "constructor" não existe' in t, t
    assert c.txt("#igo") == "Conferir"
    assert not c.erros, c.erros
    c.close()


@teste
def importar_lancamentos_da_planilha(p):
    c = Ctx(p, seed(lanc=[{"id": "x1", "data": "2026-12-07", "desc": "Aluguel", "cat": "moradia", "valor": 2000, "forma": "Pix", "motivo": "Necessidade"}]))
    txt = "\n".join([
        "Data;Descrição;Categoria;Valor;Forma de pagamento;Motivo",
        "07/12/2026;Aluguel;Moradia;2000,00;Pix;Necessidade",          # já existe: ignorado
        "10/12/2026;Condomínio;moradia;384,64;pix;necessidade",        # maiúsculas/minúsculas
        "05/12/2026;Luz;Contas e servicos;R$ 1.400,50;Débito;",        # sem acento, R$, milhar, motivo vazio
        "2026-12-19\tCabelo\tCuidados pessoais\t600\tCrédito\tSocial",  # colado do Excel (tabulação)
        ";Seguro do carro;;;Pix;",                                    # incompleta
        "31/02/2026;Data impossível;Mercado;10;Pix;Necessidade",
        "05/12/2026;Coisa;Categoria Nova;10;Pix;Necessidade",
    ])
    c.tab("ajustes"); c.pg.click("[data-act=impabrir]")
    c.pg.fill("#i-txt", txt); c.pg.click("#igo")
    soma = c.txt("#isum")
    assert "3 lançamentos" in soma and "R$ 2.385,14" in soma and "1 já estava no app" in soma, soma
    e = c.txt("#ierr")
    assert "3 linhas não entram" in e and "Seguro do carro" in e and "Categoria Nova" in e and "Data impossível" in e, e
    c.pg.click("#igo"); c.pg.wait_for_timeout(200)
    ls = c.ev("S.lanc.filter(l=>l.id!=='x1').map(l=>[l.data,l.desc,l.cat,l.valor,l.forma,l.motivo]).sort()")
    assert ls == [["2026-12-05", "Luz", "contas", 1400.5, "Débito", "Necessidade"],
                  ["2026-12-10", "Condomínio", "moradia", 384.64, "Pix", "Necessidade"],
                  ["2026-12-19", "Cabelo", "cuidados", 600, "Crédito", "Social"]], ls
    assert c.ev("Object.keys(__store.lancamentos).length") == 4
    # importar de novo não duplica
    c.pg.click("[data-act=impabrir]"); c.pg.fill("#i-txt", txt); c.pg.click("#igo")
    assert "já estão no app" in c.txt("#isum"), c.txt("#isum")
    c.pg.click("#overlay [data-act=closeform]")
    # desfazer remove só os importados
    c.pg.click("[data-act=impabrir]"); c.pg.fill("#i-txt", "01/12/2026;Pão;Mercado;7,50;Pix;Hábito/rotina"); c.pg.click("#igo"); c.pg.click("#igo")
    c.pg.wait_for_timeout(200); assert c.ev("S.lanc.length") == 5
    c.pg.click("#toast .undo"); c.pg.wait_for_timeout(200)
    assert c.ev("S.lanc.length") == 4 and not c.ev("S.lanc.some(l=>l.desc==='Pão')")
    assert c.ev("window.__xss") is None and not c.erros, c.erros
    c.close()


@teste
def importar_recusa_ano_errado_e_valor_infinito(p):
    # antes: "1 lançamento adicionado", mas o item sumia e o app pulava para o ano 226
    c = Ctx(p, seed(lanc=[]))
    c.tab("ajustes"); c.pg.click("[data-act=impabrir]")
    c.pg.fill("#i-txt", "\n".join(["0226-12-07;Ano errado;Moradia;50,00", "07/12/2026;Infinito;Moradia;1e999",
                                   "30/02/2026;Não existe;Moradia;50,00", "07/12/2026;Quase zero;Moradia;0,004",
                                   "07/12/26;Aluguel;Moradia;2.000,00"]))
    c.pg.click("#igo")
    err = c.txt("#ierr")
    assert "4 linhas não entram" in err and "Linha 1 (Ano errado): data" in err and "Linha 2 (Infinito): valor" in err, err
    assert "Linha 3 (Não existe): data" in err and "Linha 4 (Quase zero): valor" in err, err
    assert "1 lançamento" in c.txt("#isum") and "R$ 2.000,00" in c.txt("#isum"), c.txt("#isum")
    c.pg.click("#igo"); c.pg.wait_for_timeout(200)
    assert c.ev("S.lanc.map(l=>[l.data,l.valor])") == [["2026-12-07", 2000]] and c.ev("S.ym") == {"y": 2026, "m": 11}
    assert not c.erros, c.erros
    c.close()


@teste
def importar_que_falhou_no_meio_nao_duplica(p):
    """Se a gravação falhava no meio, tocar de novo em Adicionar repetia os que já tinham entrado."""
    c = Ctx(p); c.tab("ajustes"); antes = c.ev("S.lanc.length")
    c.ev("""()=>{const doc=DB.doc;let n=0;DB.doc=p=>{const r=doc(p);
        return p.startsWith('lancamentos/')?{...r,set:x=>++n===3?Promise.reject(new Error('sem conexão')):r.set(x)}:r}}""")
    c.pg.click("[data-act=impabrir]")
    c.pg.fill("#i-txt", "\n".join(f"0{i}/12/2026;Teste {i};Mercado;1{i},00" for i in range(1, 6)))
    c.pg.click("#igo"); c.pg.click("#igo"); c.pg.wait_for_timeout(200)
    assert "2 de 5" in c.txt("#toast") and "3 que faltam" in c.txt("#igo"), (c.txt("#toast"), c.txt("#igo"))
    c.pg.click("#igo"); c.pg.wait_for_timeout(200)
    nomes = c.ev("S.lanc.filter(l=>l.desc.startsWith('Teste')).map(l=>l.desc).sort()")
    assert nomes == [f"Teste {i}" for i in range(1, 6)], nomes
    assert c.ev("$('#overlay').hidden") and "5 lançamentos adicionados" in c.txt("#toast"), c.txt("#toast")
    c.pg.click("#toast .undo"); c.pg.wait_for_timeout(200)
    assert c.ev("S.lanc.length") == antes
    assert not c.erros, c.erros
    c.close()


@teste
def configuracao_que_nao_chegou_nao_e_apagada(p):
    """A leitura da configuração falhou: o app abre com o padrão, mas não pode gravar esse padrão por cima da que existe."""
    mock = MOCK.replace("onSnapshot(n) { const f = () => n(snapDoc", "onSnapshot(n, erro) { if (p === 'config/main') { setTimeout(() => erro(new Error('x')), 0); return () => {}; } const f = () => n(snapDoc")
    assert mock != MOCK
    c = Ctx(p); original = c.ev("JSON.stringify(window.__SEED.cfg)"); c.close()
    global_mock = globals()["MOCK"]; globals()["MOCK"] = mock
    try: c = Ctx(p)
    finally: globals()["MOCK"] = global_mock
    c.pg.wait_for_timeout(200)
    assert c.ev("JSON.stringify(__store.config.main)") == original, "abrir o app já trocou a configuração pelo padrão"
    c.tab("ajustes"); c.pg.click("[data-act=editfixa]"); c.pg.fill("#x-valor", "5000"); c.pg.click("#xform [type=submit]"); c.pg.wait_for_timeout(200)
    assert "ainda não chegaram" in c.txt("#toast") and c.ev("$('#x-valor').value") == "5.000,00", c.txt("#toast")
    c.pg.keyboard.press("Escape"); c.pg.select_option("#tema", "escuro"); c.pg.wait_for_timeout(200)
    assert c.ev("JSON.stringify(__store.config.main)") == original
    assert not c.erros, c.erros
    c.close()


@teste
def importar_compras_iguais_no_mesmo_dia(p):
    # duas compras iguais no mesmo dia (dois cafés) entram as duas; colar de novo não duplica
    c = Ctx(p, seed(lanc=[]))
    cafe = "06/12/2026;Café;Restaurantes e delivery;8,50;Pix;Hábito/rotina"
    txt = "\n".join([cafe, cafe, "06/12/2026;Pão;Mercado;7,50;Pix;Necessidade"])
    c.tab("ajustes"); c.pg.click("[data-act=impabrir]")
    c.pg.fill("#i-txt", txt); c.pg.click("#igo")
    soma = c.txt("#isum")
    assert "3 lançamentos" in soma and "R$ 24,50" in soma and "já estava" not in soma, soma
    c.pg.click("#igo"); c.pg.wait_for_timeout(200)
    assert c.ev("S.lanc.filter(l=>l.desc==='Café').length") == 2
    # a mesma planilha de novo: nada entra
    c.pg.click("[data-act=impabrir]"); c.pg.fill("#i-txt", txt); c.pg.click("#igo")
    assert "Todos os 3 lançamentos já estão no app" in c.txt("#isum"), c.txt("#isum")
    # com um café a mais na planilha, só o novo entra
    c.pg.fill("#i-txt", txt + "\n" + cafe); c.pg.click("#igo")
    soma = c.txt("#isum")
    assert "1 lançamento" in soma and "R$ 8,50" in soma and "3 já estavam" in soma, soma
    assert not c.erros, c.erros
    c.close()


# ---------------------------------------------------------------- instalação (PWA)
@teste
def instala_e_abre_sem_internet(p):
    import http.server, threading, functools
    h = functools.partial(_Quieto, directory=str(raiz))
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), h)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        url = f"http://127.0.0.1:{srv.server_address[1]}/"
        c = Ctx(p, local=True, time=None, url=url)
        m = c.ev("fetch('manifest.webmanifest').then(r=>r.json())")
        assert m["display"] == "standalone" and len(m["icons"]) >= 2
        for i in m["icons"]:
            assert c.ev("u=>fetch(u).then(r=>r.ok&&r.headers.get('content-type').includes('png'))", i["src"]), i["src"]
        c.pg.wait_for_function("navigator.serviceWorker.controller||navigator.serviceWorker.ready.then(()=>true)")
        c.ev("navigator.serviceWorker.ready")
        c.pg.reload(); c.pg.wait_for_function("S.ready")
        assert c.ev("!!navigator.serviceWorker.controller"), "service worker não assumiu a página"
        c.pg.click("#fab"); c.pg.fill("#f-valor", "5"); categoria(c, "lazer")
        c.pg.click("#lform button[type=submit]:not([data-again])"); c.pg.wait_for_timeout(100)
        c.c.set_offline(True)
        c.pg.reload(); c.pg.wait_for_function("S.ready")
        assert c.ev("S.lanc.length") == 1 and "Painel" in c.txt(), "app não abriu sem internet"
        assert not c.erros, c.erros
        c.close()
    finally:
        srv.shutdown()


# ---------------------------------------------------------------- nuvem (casal) com o emulador do Firebase
# Só roda com os emuladores ligados:  npm run test:tudo   (ou firebase emulators:exec ... "python3 testes/bateria.py")
import socket, urllib.request, contextlib, http.server, threading, functools, tempfile, time as time_
FB_PROJ = "demo-caixa"
FB_SDK = raiz / "node_modules/firebase"

def emulador_ligado():
    try:
        socket.create_connection(("127.0.0.1", 8080), 0.5).close(); socket.create_connection(("127.0.0.1", 9099), 0.5).close(); return True
    except OSError:
        return False

def req(metodo, url):
    with urllib.request.urlopen(urllib.request.Request(url, method=metodo), timeout=10) as r:
        return r.read()

def limpar_emulador():
    req("DELETE", f"http://127.0.0.1:8080/emulator/v1/projects/{FB_PROJ}/databases/(default)/documents")
    req("DELETE", f"http://127.0.0.1:9099/emulator/v1/projects/{FB_PROJ}/accounts")

def confirmar_email(email):
    codes = json.loads(req("GET", f"http://127.0.0.1:9099/emulator/v1/projects/{FB_PROJ}/oobCodes"))["oobCodes"]
    link = [c for c in codes if c["email"] == email and c["requestType"] == "VERIFY_EMAIL"][-1]["oobLink"]
    req("GET", link)

_SRV = []
def url_http():
    """Servidor http único (o app real roda em https; em file:// o localStorage não é confiável)."""
    if not _SRV:
        _SRV.append(servidor()); _SRV.append(_SRV[0].__enter__())
    return _SRV[1]

class _Quieto(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass

@contextlib.contextmanager
def servidor():
    h = functools.partial(_Quieto, directory=str(raiz))
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), h)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try: yield f"http://127.0.0.1:{srv.server_address[1]}/"
    finally: srv.shutdown()

class Nuvem:
    """Um aparelho (contexto de navegador separado) com o app ligado ao emulador."""
    def __init__(self, b, url, width=390):
        self.c = b.new_context(viewport={"width": width, "height": 844}, service_workers="block")
        self.pg = self.c.new_page(); self.erros = []
        self.pg.on("pageerror", lambda e: self.erros.append(str(e)))
        self.pg.route(re.compile(r"https://fonts\.(googleapis|gstatic)\.com/.*"), lambda r: r.abort())
        self.pg.route(re.compile(r"https://www\.gstatic\.com/firebasejs/[^/]+/(.+)"), lambda r: r.fulfill(
            path=str(FB_SDK / r.request.url.rsplit("/", 1)[1]), headers={"content-type": "application/javascript", "access-control-allow-origin": "*"}))
        self.pg.route("**/firebase-config.js", lambda r: r.fulfill(content_type="application/javascript",
            body='window.FIREBASE_CONFIG={apiKey:"demo-key",authDomain:"demo-caixa.firebaseapp.com",projectId:"demo-caixa",appId:"1:1:web:1"};'))
        self.pg.add_init_script('try{localStorage.setItem("caixa-reserva-inicio","depois")}catch{}')
        self.pg.add_init_script('window.FIREBASE_EMULATOR={auth:"http://127.0.0.1:9099",host:"127.0.0.1",port:8080};')
        self.pg.goto(url)
    def ev(self, js, arg=None): return self.pg.evaluate(js, arg)
    def txt(self, sel="#view"): return self.pg.inner_text(sel).replace("\n", " ").replace(NB, " ")
    def esperar(self, js, ms=15000): self.pg.wait_for_function(js, timeout=ms)
    def criar_conta(self, nome, email, senha="segredo123"):
        self.esperar("NV.estado==='entrar'")
        self.pg.click("[data-act=nv-tela]"); self.pg.fill("#nv-nome", nome); self.pg.fill("#nv-mail", email); self.pg.fill("#nv-senha", senha)
        self.pg.click("#nvform [type=submit]"); self.esperar("NV.estado==='semcasa'")

def convidar(x, email):
    """Ajustes, Convidar pessoa. A área de transferência é simulada, para a mensagem do convite não ficar aberta."""
    x.ev("window.__convite='';Object.defineProperty(navigator,'share',{value:undefined,configurable:true});Object.defineProperty(navigator,'clipboard',{value:{writeText:async t=>{window.__convite=t}},configurable:true})")
    x.pg.click("[data-act=convidar]"); x.pg.fill("#nv-convite", email); x.pg.click("#convform [type=submit]")
    x.esperar("$('#overlay').hidden&&!!window.__convite")


def remover(x):
    x.pg.click("[data-act=pessoa] >> nth=1"); x.pg.click("[data-act=nv-remover]"); x.pg.click("[data-act=nv-remover]")


def sair(x):
    if not x.pg.is_visible("[data-act=nv-logout]"): x.pg.click("[data-act=pessoa] >> nth=0")
    x.pg.click("[data-act=nv-logout]")


def nuvem_teste(f):
    def w(p):
        if not emulador_ligado():
            print(f"pulado {f.__name__} (emuladores do Firebase desligados)"); return
        if not FB_SDK.exists():
            raise AssertionError("rode npm install para ter o SDK do Firebase em node_modules")
        limpar_emulador()
        with servidor() as url:
            b = p.chromium.launch()
            try: f(b, url)
            finally: b.close()
    w.__name__ = f.__name__
    return teste(w)


@nuvem_teste
def nuvem_casal_em_tempo_real(b, url):
    a = Nuvem(b, url)
    assert a.ev("$('#tabbar').hidden") and not a.pg.is_visible("#fab"), "abas e botão + deveriam ficar escondidos antes de entrar"
    a.pg.click("#nvform [type=submit]"); assert "e-mail válido" in a.txt("#nverr")
    a.criar_conta("Hiago", "hiago@x.com")
    assert "Com quem você divide as contas?" in a.txt()
    a.pg.click("[data-act=nv-criar]"); a.esperar("NV.estado==='ok'&&S.ready")
    assert not a.ev("$('#tabbar').hidden")
    a.ev("setTab('ajustes')")
    convidar(a, "Ana@X.com")
    a.esperar("(NV.casa.emails||[]).includes('ana@x.com')")
    assert "ana@x.com" in a.txt() and "Ainda não entrou" in a.txt()
    # Enviar convite: sem compartilhar nem área de transferência, abre a mensagem pronta para copiar
    a.ev("(()=>{Object.defineProperty(navigator,'share',{value:undefined,configurable:true});Object.defineProperty(navigator,'clipboard',{value:{writeText:async()=>{throw new Error('sem permissão')}},configurable:true})})()")
    a.pg.click("[data-act=convpendente]"); a.pg.click("[data-act=nv-enviar]"); a.esperar("!!document.querySelector('#t-txt')")
    msg = a.ev("$('#t-txt').value")
    assert "ana@x.com" in msg and url in msg and 'toque em "Entrar"' in msg, msg
    a.pg.click("#overlay [data-act=closeform]")

    bb = Nuvem(b, url)
    bb.criar_conta("Ana", "ana@x.com")
    assert "Confirme seu e-mail" in bb.txt() and "convidou você" not in bb.txt(), "convite não pode aparecer sem e-mail confirmado: " + bb.txt()
    bb.pg.click("[data-act=nv-verifiquei]"); bb.pg.wait_for_timeout(500)
    assert bb.ev("NV.estado") == "semcasa"
    confirmar_email("ana@x.com")
    bb.pg.click("[data-act=nv-verifiquei]"); bb.esperar("NV.convites.length===1")
    assert "Hiago convidou você" in bb.txt()
    bb.pg.click("[data-act=nv-aceitar]"); bb.esperar("NV.estado==='ok'&&S.ready")
    a.esperar("NV.casa.membros.length===2")
    assert "Ana" in a.txt() and "Ainda não entrou" not in a.txt()

    # Hiago lança; Ana vê em tempo real, com o nome de quem lançou
    a.ev("setTab('painel')"); a.pg.click("#fab"); a.pg.fill("#f-valor", "123,45"); a.pg.fill("#f-desc", "Feira do casal"); categoria(a, "mercado")
    a.pg.click("#lform button[type=submit]:not([data-again])")
    bb.esperar("S.lanc.some(l=>l.desc==='Feira do casal')", 5000)
    l = bb.ev("S.lanc.find(l=>l.desc==='Feira do casal')")
    assert l["valor"] == 123.45 and l["por"] == a.ev("NV.user.uid")
    bb.ev("setTab('lancamentos')")
    assert "Feira do casal Hiago · Mercado" in bb.txt(), bb.txt()
    # gasto de todo mês: Hiago cria, Ana muda só um mês, Hiago vê os dois valores
    novo_gasto(a, "2000", "2027-01-10", "Aluguel", "moradia", "mes"); a.pg.click("#lform button[type=submit]:not([data-again])")
    bb.esperar("monthLanc(2028,4).some(l=>l.desc==='Aluguel')", 5000)
    abrir_mes(bb, "Aluguel", 2027, 2); bb.pg.fill("#f-valor", "2100"); bb.pg.click("#lform button[type=submit]")
    a.esperar("monthLanc(2027,2).filter(l=>l.desc==='Aluguel').map(l=>l.valor).join()==='2100'", 5000)
    assert meses(a, "Aluguel", (2027, 1), 3) == [["2027-02-10", 2000], ["2027-03-10", 2100], ["2027-04-10", 2000]]
    abrir_mes(a, "Aluguel", 2027, 1); a.pg.click("[data-act=escopo][data-v=prox]"); a.pg.click("#lform [data-act=del]")
    bb.esperar("monthLanc(2027,1).concat(monthLanc(2027,2),monthLanc(2030,1)).length===0&&monthLanc(2027,0).filter(l=>l.desc==='Aluguel').length===1", 5000)
    bb.ev("(()=>{const t=new Date();S.ym={y:t.getFullYear(),m:t.getMonth()}})()")   # salvar levou Ana para março/2027
    # Ana muda uma configuração; Hiago recebe
    bb.ev("setTab('ajustes')"); bb.pg.click("[data-act=metas]"); bb.pg.fill("#m1", "55"); bb.pg.fill("#m2", "35"); bb.pg.click("#metasform [type=submit]")
    a.esperar("S.cfg.metas.ess===0.55", 5000)
    # a contagem de uso soma os dois celulares e não aparece como alteração por enviar
    for x in (a, bb): x.ev("usoEnviar()")
    a.esperar("FB.F.getDocs(FB.F.collection(FB.db,`casas/${NV.casaId}/config`)).then(q=>q.docs.filter(d=>d.id.startsWith('uso-')).length===2)", 10000)
    a.ev("usoLer();navigator.clipboard.writeText=async t=>{window.__uso=t}"); a.ev("usoCopiar()")
    t = json.loads(a.ev("window.__uso"))
    assert len(t["aparelhos"]) == 2 and t["n"]["tela-ajustes"] == a.ev("USO.n['tela-ajustes']||0") + bb.ev("USO.n['tela-ajustes']||0"), t
    # Ana muda o próprio nome
    bb.pg.click("[data-act=pessoa] >> nth=0"); bb.pg.fill("#nv-meunome", "Ana Paula"); bb.pg.click("#pessoaform [type=submit]")
    a.esperar("NV.casa.pessoas[Object.keys(NV.casa.pessoas).find(k=>k!==NV.user.uid)].nome==='Ana Paula'", 5000)
    # Ana apaga o lançamento; some para Hiago
    bb.ev("setTab('lancamentos')"); bb.pg.click("[data-act=edit]:has-text('Feira do casal')"); bb.pg.click("[data-act=del]")
    a.esperar("!S.lanc.some(l=>l.desc==='Feira do casal')", 5000)
    # Hiago remove Ana (dois toques); Ana volta para a tela sem casa e não vê mais os dados
    a.ev("setTab('ajustes')")
    remover(a)
    bb.esperar("NV.estado==='semcasa'", 10000)
    assert bb.ev("S.lanc.length") == 0 and bb.ev("NV.convites.length") == 0
    assert not a.erros and not bb.erros, (a.erros, bb.erros)


@nuvem_teste
def nuvem_primeiro_uso_so_para_quem_cria_a_casa(b, url):
    SEM = "localStorage.removeItem('caixa-reserva-inicio')"
    a = Nuvem(b, url); a.criar_conta("Hiago", "hiago@x.com"); a.ev(SEM)
    a.pg.click("[data-act=nv-criar]"); a.esperar("!!$('#pu-valor')")
    a.pg.fill("#pu-valor", "3000"); a.pg.click("#puform [type=submit]"); a.pg.fill("#s-valor", "700")
    if a.pg.is_visible("#s-ja0"): a.pg.select_option("#s-ja0", "0")
    a.pg.click("#puform [type=submit]")
    a.esperar("!$('#puform')&&S.cfg.saldo.valor===700"); a.ev("setTab('ajustes')"); convidar(a, "ana@x.com")
    a.pg.click("[data-act=convpendente]"); a.pg.click("[data-act=nv-cancelar]"); a.esperar("!NV.casa.emails.includes('ana@x.com')")
    convidar(a, "ana@x.com"); a.esperar("NV.casa.emails.includes('ana@x.com')")
    bb = Nuvem(b, url); bb.criar_conta("Ana", "ana@x.com"); confirmar_email("ana@x.com"); bb.ev(SEM)
    bb.pg.click("[data-act=nv-verifiquei]"); bb.esperar("NV.convites.length===1")
    bb.pg.click("[data-act=nv-aceitar]"); bb.esperar("NV.estado==='ok'&&S.ready&&S.cfgOk"); bb.pg.wait_for_timeout(300)
    assert "Quanto" not in bb.txt() and bb.ev("S.cfg.saldo.valor") == 700, bb.txt()
    # Ana sai da casa (dois toques)
    bb.ev("setTab('ajustes')"); bb.pg.click("[data-act=pessoa] >> nth=0"); bb.pg.click("[data-act=nv-sair]"); bb.pg.click("[data-act=nv-sair]")
    bb.esperar("NV.estado==='semcasa'"); a.esperar("NV.casa.membros.length===1")
    assert not a.erros and not bb.erros, (a.erros, bb.erros)


@nuvem_teste
def nuvem_os_dois_informam_o_saldo_ao_mesmo_tempo(b, url):
    """Os dois no passo do saldo, com o salário de hoje já no saldo: fica uma entrada só."""
    a = Nuvem(b, url); a.criar_conta("Hiago", "hiago@x.com"); a.pg.click("[data-act=nv-criar]"); a.esperar("NV.estado==='ok'&&S.ready&&S.cfgOk")
    a.ev("setTab('ajustes')"); convidar(a, "ana@x.com"); a.esperar("NV.casa.emails.includes('ana@x.com')")
    bb = Nuvem(b, url); bb.criar_conta("Ana", "ana@x.com"); confirmar_email("ana@x.com"); bb.pg.click("[data-act=nv-verifiquei]"); bb.esperar("NV.convites.length===1")
    bb.pg.click("[data-act=nv-aceitar]"); bb.esperar("NV.estado==='ok'&&S.ready&&S.cfgOk")
    a.ev("()=>{S.cfg.fixas=[{id:'f1',nome:'Salário',valor:5000,dia:parseYMD(todayStr()).d}];persistCfg()}")
    for x in (a, bb):
        x.esperar("S.cfg.fixas[0].valor===5000"); x.ev("()=>{PU={t:'saldo',fx:[],r:{}};doRender()}")
        x.pg.fill("#s-valor", "6000"); x.pg.select_option("#s-ja0", "1")
    for x in (a, bb): x.ev("$('#puform').requestSubmit()")
    for x in (a, bb):
        x.esperar("!pendentes()&&S.cfg.saldo&&S.ent.length>0"); x.pg.wait_for_timeout(500)
        r = x.ev("(()=>{const p=parseYMD(todayStr());return[flowInfo(p.y,p.m).conta(p.d),rendaMes(p.y,p.m),S.ent.length]})()"); assert r == [6000, 5000, 1], r
    assert not a.erros and not bb.erros, (a.erros, bb.erros)


@nuvem_teste
def nuvem_removida_com_formulario_aberto_nao_grava(b, url):
    """Quem é removido da casa com um formulário aberto não pode continuar salvando: o app dizia "Lançamento salvo" e
    gravava por cima dos dados do modo local guardados no mesmo aparelho."""
    a = Nuvem(b, url); a.criar_conta("Hiago", "hiago@x.com")
    a.pg.click("[data-act=nv-criar]"); a.esperar("NV.estado==='ok'&&S.ready")
    a.ev("setTab('ajustes')"); convidar(a, "ana@x.com")
    a.esperar("(NV.casa.emails||[]).includes('ana@x.com')")
    bb = Nuvem(b, url); bb.criar_conta("Ana", "ana@x.com"); confirmar_email("ana@x.com")
    bb.pg.click("[data-act=nv-verifiquei]"); bb.esperar("NV.convites.length===1")
    bb.pg.click("[data-act=nv-aceitar]"); bb.esperar("NV.estado==='ok'&&S.ready"); a.esperar("NV.casa.membros.length===2")
    # dados que Ana já tinha no aparelho, de quando usava sem conta
    bb.ev("""localStorage.setItem(LS_KEY,JSON.stringify({cfg:clone(DEFAULT_CFG),lanc:[{id:"velho",data:"2026-01-05",desc:"Antigo",cat:"lazer",valor:10}],ent:[]}))""")
    local = bb.ev("localStorage.getItem(LS_KEY)")
    bb.pg.click("#fab"); bb.pg.fill("#f-valor", "50"); categoria(bb, "mercado")
    remover(a)
    bb.esperar("NV.estado==='semcasa'", 10000)
    assert bb.ev("$('#overlay').hidden"), "o formulário da casa antiga continuou aberto"
    # e, se algo ainda tentar gravar sem casa (parcelas no meio, desfazer), não vai para o modo local nem diz que salvou
    r = bb.ev("""async()=>[await saveLanc({id:"x1",data:todayStr(),desc:"x",cat:"lazer",valor:5,forma:"Pix",motivo:""}),await removeLanc("velho"),
      await saveEnt({id:"e1",data:todayStr(),desc:"x",cat:"esalario",valor:5,rep:"nao"}),cfgPronta(),await importBackup({cfg:clone(DEFAULT_CFG),lanc:[],ent:[]})]""")
    assert r == [False] * 5, r
    bb.ev("persistCfg()")
    assert bb.ev("localStorage.getItem(LS_KEY)") == local, "gravou por cima dos dados do modo local"
    assert "casa" in bb.txt("#toast"), bb.txt("#toast")
    assert not a.erros and not bb.erros, (a.erros, bb.erros)


@nuvem_teste
def nuvem_saldo_inicial_vale_nos_dois_celulares(b, url):
    a = Nuvem(b, url); a.criar_conta("Hiago", "hiago@x.com")
    a.pg.click("[data-act=nv-criar]"); a.esperar("NV.estado==='ok'&&S.ready")
    a.ev("setTab('ajustes')"); convidar(a, "ana@x.com")
    a.esperar("(NV.casa.emails||[]).includes('ana@x.com')")
    bb = Nuvem(b, url); bb.criar_conta("Ana", "ana@x.com"); confirmar_email("ana@x.com")
    bb.pg.click("[data-act=nv-verifiquei]"); bb.esperar("NV.convites.length===1")
    bb.pg.click("[data-act=nv-aceitar]"); bb.esperar("NV.estado==='ok'&&S.ready"); a.esperar("NV.casa.membros.length===2")
    conta = "(()=>{const p=parseYMD(todayStr());return flowInfo(p.y,p.m).conta(p.d)})()"
    gasto = "v=>saveLanc({id:uid(),data:todayStr(),desc:'x',cat:'mercado',valor:v,forma:'Pix',motivo:'',por:meuUid()})"
    a.ev(gasto, 40); bb.esperar("S.lanc.length===1")
    a.ev("setTab('painel');openSaldoForm()"); assert "vocês dois" in a.txt("#sform")
    a.pg.fill("#s-valor", "800"); a.pg.click("#sform [type=submit]")
    bb.esperar("S.cfg.saldo&&S.cfg.saldo.valor===800"); assert bb.ev(conta) == 800
    bb.ev(gasto, 25); a.esperar("S.lanc.length===2"); assert a.ev(conta) == bb.ev(conta) == 775
    # Ana troca o tema sem internet enquanto Hiago corrige o saldo: ao voltar, cada mudança fica (só a chave mudada é gravada)
    bb.c.set_offline(True); bb.pg.wait_for_timeout(300); bb.ev("S.cfg.tema='escuro';persistCfg()"); bb.pg.wait_for_timeout(300)
    a.ev("definirSaldo(2000)"); a.pg.wait_for_timeout(700); bb.c.set_offline(False)
    for x in (a, bb): x.esperar("S.cfg.tema==='escuro'&&S.cfg.saldo.valor===2000&&S.cfg.cats.length>3", 30000)
    assert not a.erros and not bb.erros, (a.erros, bb.erros)


@nuvem_teste
def nuvem_email_confirmado_fora_do_app(b, url):
    """Caso real: a pessoa confirma o e-mail pelo link e depois abre o app de novo (sem tocar em Já confirmei).
    O app não pode cair em 'Não foi possível conectar' e precisa mostrar o convite sozinho."""
    a = Nuvem(b, url)
    a.criar_conta("Hiago", "hiago@x.com")
    a.pg.click("[data-act=nv-criar]"); a.esperar("NV.estado==='ok'&&S.ready")
    a.ev("setTab('ajustes')"); convidar(a, "ana@x.com")
    a.esperar("(NV.casa.emails||[]).includes('ana@x.com')")
    bb = Nuvem(b, url)
    bb.criar_conta("Ana", "ana@x.com")
    confirmar_email("ana@x.com")
    bb.pg.reload()
    bb.esperar("NV.estado==='semcasa'||NV.estado==='erro'")
    assert bb.ev("NV.estado") == "semcasa", "caiu em erro: " + bb.txt()
    bb.esperar("NV.convites.length===1", 10000)
    bb.pg.click("[data-act=nv-aceitar]"); bb.esperar("NV.estado==='ok'&&S.ready")
    a.esperar("NV.casa.membros.length===2")
    assert not a.erros and not bb.erros, (a.erros, bb.erros)


@nuvem_teste
def nuvem_criou_casa_por_engano_e_troca(b, url):
    """A pessoa convidada criou a própria casa antes de confirmar o e-mail. O convite tem que aparecer em Ajustes."""
    a = Nuvem(b, url)
    a.criar_conta("Hiago", "hiago@x.com")
    a.pg.click("[data-act=nv-criar]"); a.esperar("NV.estado==='ok'&&S.ready")
    a.ev("setTab('ajustes')"); convidar(a, "ana@x.com")
    a.esperar("(NV.casa.emails||[]).includes('ana@x.com')")
    bb = Nuvem(b, url)
    bb.criar_conta("Ana", "ana@x.com")
    bb.pg.click("[data-act=nv-criar]"); bb.esperar("NV.estado==='ok'&&S.ready")
    casa_errada = bb.ev("NV.casaId")
    confirmar_email("ana@x.com")
    bb.pg.reload(); bb.esperar("NV.estado==='ok'&&S.ready")
    bb.ev("setTab('ajustes')"); bb.esperar("NV.convites.length===1", 10000); bb.ev("doRender()")
    assert "Hiago convidou você Para as contas de outra casa" in bb.txt(), bb.txt()[:400]
    bb.pg.click("[data-act=convrecebido]"); bb.pg.click("[data-act=nv-trocar]")
    bb.esperar("NV.casaId!==%r&&NV.estado==='ok'&&S.ready" % casa_errada)
    a.esperar("NV.casa.membros.length===2")
    bb.pg.reload(); bb.esperar("NV.estado==='ok'&&S.ready")
    assert bb.ev("NV.casaId") == a.ev("NV.casaId"), "depois de recarregar voltou para a casa errada"
    assert not a.erros and not bb.erros, (a.erros, bb.erros)


@nuvem_teste
def nuvem_leva_dados_do_aparelho_e_sai_da_conta(b, url):
    a = Nuvem(b, url)
    a.esperar("NV.estado==='entrar'")
    # dados já existentes no modo local deste aparelho
    a.ev("d=>localStorage.setItem('caixa-reserva-v1',JSON.stringify(d))", {"cfg": CFG, "lanc": LANC, "ent": []})
    a.criar_conta("Hiago", "hiago@x.com")
    assert "18 lançamentos e os ajustes vão para a casa nova" in a.txt()
    a.pg.click("[data-act=nv-criar]"); a.esperar("NV.estado==='ok'&&S.ready&&S.lanc.length===18", 15000)
    assert a.ev("S.lanc.every(l=>l.por===NV.user.uid)")
    # sai da conta: volta para a tela de entrada e não sobra nada na tela
    a.ev("setTab('ajustes')")
    with a.pg.expect_navigation(timeout=15000): sair(a)  # sair recarrega a página
    a.esperar("S.mode==='nuvem'&&NV.estado==='entrar'", 15000)
    assert a.ev("S.lanc.length") == 0
    # entra de novo em outro "aparelho": a casa e os dados estão lá
    c2 = Nuvem(b, url); c2.esperar("NV.estado==='entrar'")
    c2.pg.fill("#nv-mail", "hiago@x.com"); c2.pg.fill("#nv-senha", "errada1"); c2.pg.click("#nvform [type=submit]")
    c2.pg.wait_for_function("$('#nverr').textContent.length>0")
    assert "incorretos" in c2.txt("#nverr")
    c2.pg.fill("#nv-senha", "segredo123"); c2.pg.click("#nvform [type=submit]")
    c2.esperar("NV.estado==='ok'&&S.ready&&S.lanc.length===18", 15000)
    # usar sem conta continua possível
    c2.ev("setTab('ajustes')")
    with c2.pg.expect_navigation(timeout=15000): sair(c2)
    c2.esperar("NV.estado==='entrar'", 15000)
    with c2.pg.expect_navigation(timeout=15000): c2.pg.click("[data-act=nv-local]")
    c2.pg.wait_for_function("S.mode==='local'&&S.ready")
    assert "Entrar ou criar conta" in c2.txt() if c2.ev("setTab('ajustes')") is None else True
    assert not a.erros and not c2.erros, (a.erros, c2.erros)


@nuvem_teste
def nuvem_tela_de_entrada_usa_a_largura(b, url):
    # sem o menu lateral, o formulário não pode ficar preso na coluna de 200 px do menu
    for w in (390, 1200):
        a = Nuvem(b, url, width=w); a.esperar("NV.estado==='entrar'")
        a.pg.click("[data-act=nv-tela]")
        larg = a.ev("$('.pu').getBoundingClientRect().width")
        assert larg >= min(w - 48, 400), f"{w}px: formulário com {larg}px"
        assert a.ev("document.documentElement.scrollWidth") <= w
        assert not a.erros, a.erros


@nuvem_teste
def nuvem_senha_visivel_e_criterios(b, url):
    a = Nuvem(b, url); a.esperar("NV.estado==='entrar'")
    # entrar: tem o olho, não tem a lista de critérios
    assert a.ev("!!$('.olho')") and not a.ev("!!$('#nv-crit')")
    a.pg.click("[data-act=nv-tela]")
    ok = lambda: a.ev("[...document.querySelectorAll('#nv-crit [data-c]')].map(l=>l.dataset.c+':'+l.classList.contains('ok'))")
    assert ok() == ["tam:false", "letra:false", "num:false"]
    a.pg.click("#nv-senha"); a.pg.keyboard.type("abc")
    assert ok() == ["tam:false", "letra:true", "num:false"], ok()
    # mostrar/ocultar sem perder o foco nem o que foi digitado
    a.pg.click(".olho")
    assert a.ev("[$('#nv-senha').type,$('#nv-senha').value,document.activeElement.id,$('.olho').getAttribute('aria-pressed')]") == ["text", "abc", "nv-senha", "true"]
    a.pg.click(".olho"); assert a.ev("$('#nv-senha').type") == "password"
    # senha fraca não cria conta
    a.pg.fill("#nv-nome", "Ana"); a.pg.fill("#nv-mail", "ana@x.com"); a.pg.fill("#nv-senha", "abcdef1 ")
    a.pg.click("#nvform [type=submit]"); a.pg.wait_for_timeout(300)
    assert "nenhum espaço no início ou no fim" in a.txt("#nverr") and a.ev("NV.estado") == "entrar"
    assert ok() == ["tam:true", "letra:true", "num:true"]
    a.pg.fill("#nv-senha", "abcdef12"); assert all(x.endswith("true") for x in ok())
    a.pg.click("#nvform [type=submit]"); a.esperar("NV.estado==='semcasa'")
    assert not a.erros, a.erros


# ---------------------------------------------------------------- layout
CONTRASTE_JS = r"""sel=>{
  const rgb=c=>{const m=c.match(/[\d.]+/g).map(Number);return c.startsWith("color(")?m.slice(0,3).map(v=>v*255):m.slice(0,3)};
  const L=c=>{const a=c.map(v=>{v/=255;return v<=.03928?v/12.92:((v+.055)/1.055)**2.4});return .2126*a[0]+.7152*a[1]+.0722*a[2]};
  const fundo=e=>{while(e){const c=getComputedStyle(e).backgroundColor;if(c!=="rgba(0, 0, 0, 0)"&&c!=="transparent")return rgb(c);e=e.parentElement}return[255,255,255]};
  return [...document.querySelectorAll(sel)].filter(e=>e.innerText.trim()).map(e=>{
    const a=L(rgb(getComputedStyle(e).color)),b=L(fundo(e));
    return [e.innerText.trim().slice(0,30),+((Math.max(a,b)+.05)/(Math.min(a,b)+.05)).toFixed(2)]})}"""


# ---------------------------------------------------------------- sem internet (nuvem)
def iphone(p, url, pasta, offline=False, travado=(), antes=None):
    """Aparelho que guarda os dados em disco: fechar e abrir de novo é como fechar o app no iPhone.
    Service worker ligado. `travado`: endereços que nunca respondem (sinal fraco: tem rede, mas nada chega)."""
    c = p.chromium.launch_persistent_context(str(pasta), viewport={"width": 390, "height": 844})
    # só os endereços necessários: interceptar o canal do Firestore seguraria as respostas dele
    c.route(re.compile(r"https://fonts\."), lambda r: r.abort())
    c.route(re.compile(r"/firebasejs/"), lambda r: r.fulfill(path=str(FB_SDK / r.request.url.rsplit("/", 1)[1]),
        headers={"content-type": "application/javascript", "access-control-allow-origin": "*"}))
    c.route("**/firebase-config.js", lambda r: r.fulfill(content_type="application/javascript",
        body='window.FIREBASE_CONFIG={apiKey:"demo-key",authDomain:"demo-caixa.firebaseapp.com",projectId:"demo-caixa",appId:"1:1:web:1"};'))
    for t in travado: c.route(re.compile(re.escape(t)), lambda r: None)  # fica pendurado
    a = Nuvem.__new__(Nuvem); a.c = c; a.pg = c.pages[0] if c.pages else c.new_page(); a.erros = []
    a.pg.on("pageerror", lambda e: a.erros.append(str(e)))
    a.pg.add_init_script('window.FIREBASE_EMULATOR={auth:"http://127.0.0.1:9099",host:"127.0.0.1",port:8080};')
    a.pg.add_init_script('try{localStorage.setItem("caixa-reserva-inicio","depois")}catch{}')
    if antes: a.pg.add_init_script(antes)
    if offline: c.set_offline(True)
    a.pg.goto(url, wait_until="commit")
    a.esperar("typeof S!=='undefined'&&typeof NV!=='undefined'")
    return a

def lancar(a, valor, desc):
    a.ev("setTab('painel')"); a.pg.click("#fab"); a.pg.fill("#f-valor", valor); a.pg.fill("#f-desc", desc); categoria(a, "mercado")
    a.pg.click("#lform button[type=submit]:not([data-again])"); a.esperar("$('#overlay').hidden", 6000)

def na_nuvem(casa):
    """Descrições dos lançamentos que já estão no servidor (sem passar pelo app)."""
    q = urllib.request.Request(f"http://127.0.0.1:8080/v1/projects/{FB_PROJ}/databases/(default)/documents/casas/{casa}/lancamentos?pageSize=200", headers={"Authorization": "Bearer owner"})
    d = json.loads(urllib.request.urlopen(q, timeout=10).read())
    return sorted(x["fields"]["desc"]["stringValue"] for x in d.get("documents", []))

def esperar_nuvem(casa, descs, s=20):
    fim = time_.time() + s
    while na_nuvem(casa) != sorted(descs):
        assert time_.time() < fim, f"na nuvem: {na_nuvem(casa)}, esperado {sorted(descs)}"
        time_.sleep(0.3)

def casa_nova(p, url, pasta):
    a = iphone(p, url, pasta)
    a.criar_conta("Hiago", "hiago@x.com")
    a.pg.click("[data-act=nv-criar]"); a.esperar("NV.estado==='ok'&&S.ready&&!!NV.casa")
    a.ev("navigator.serviceWorker.ready.then(()=>true)"); a.pg.wait_for_timeout(1200)
    return a

def offline_teste(f):
    def w(b, url):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d: f(w.p, url, pathlib.Path(d))
    w.__name__ = f.__name__
    t = nuvem_teste(w); TESTS.remove(t)
    def z(p): w.p = p; t(p)
    z.__name__ = f.__name__
    return teste(z)


@offline_teste
def offline_abre_lanca_fecha_e_sincroniza(p, url, pasta):
    """Caso do Hiago: abriu o app uma vez com internet; depois, sem internet, abre, lança, fecha, abre, lança de novo.
    Tudo continua no aparelho e vai para a nuvem sozinho quando a conexão volta."""
    a = casa_nova(p, url, pasta); casa = a.ev("NV.casaId"); lancar(a, "10", "Com internet"); esperar_nuvem(casa, ["Com internet"]); a.esperar("!pendentes()"); a.pg.wait_for_timeout(300); a.c.close()
    a = iphone(p, url, pasta, offline=True)
    a.esperar("S.ready", 6000)
    assert a.ev("S.mode") == "nuvem" and a.ev("NV.estado") == "ok", (a.ev("S.mode"), a.ev("NV.estado"), a.txt())
    a.esperar("S.lanc.length===1")
    lancar(a, "20", "No mercado")
    assert "neste aparelho" in a.txt("#toast"), a.txt("#toast")
    a.esperar("!$('#rede').hidden"); assert "1 alteração" in a.txt("#rede"), a.txt("#rede")
    a.c.close()
    a = iphone(p, url, pasta, offline=True)
    a.esperar("S.ready&&S.lanc.some(l=>l.desc==='No mercado')", 6000)
    lancar(a, "30", "Na farmácia"); a.esperar("$('#rede').textContent.includes('2 alterações')")
    assert na_nuvem(casa) == ["Com internet"]
    a.c.set_offline(False)
    esperar_nuvem(casa, ["Com internet", "No mercado", "Na farmácia"])
    a.esperar("$('#rede').hidden")
    assert not a.erros, a.erros
    a.c.close()


@offline_teste
def offline_exclusao_e_reabertura_com_internet(p, url, pasta):
    """Lança e exclui sem internet, fecha; ao abrir com internet, as pendências vão sozinhas."""
    a = casa_nova(p, url, pasta); casa = a.ev("NV.casaId"); lancar(a, "10", "Apagar"); esperar_nuvem(casa, ["Apagar"])
    a.c.set_offline(True); lancar(a, "20", "Novo")
    a.ev("removeLanc(S.lanc.find(l=>l.desc==='Apagar').id)"); a.esperar("S.lanc.length===1")
    a.pg.wait_for_timeout(300); a.c.close()
    a = iphone(p, url, pasta)
    esperar_nuvem(casa, ["Novo"])
    a.esperar("S.ready&&S.lanc.length===1"); assert not a.erros, a.erros
    a.c.close()


@offline_teste
def offline_sem_configuracao_nao_vira_modo_local(p, url, pasta):
    """Se firebase-config.js não carrega, o app não pode abrir no modo "só neste aparelho": o que fosse lançado
    ali ficaria fora da casa para sempre."""
    a = iphone(p, url, pasta, travado=(), antes=None)
    a.c.route("**/firebase-config.js", lambda r: r.abort()); a.ev("navigator.serviceWorker.getRegistrations().then(rs=>Promise.all(rs.map(r=>r.unregister()))).then(()=>caches.keys()).then(ks=>Promise.all(ks.map(k=>caches.delete(k))))")
    a.pg.reload(); a.esperar("S.mode!=='carregando'&&(S.ready||NV.estado==='erro')", 6000)
    assert a.ev("S.mode") == "nuvem" and "Sem conexão" in a.txt(), (a.ev("S.mode"), a.txt())
    a.c.close()


@offline_teste
def offline_sinal_fraco_abre_rapido(p, url, pasta):
    """Tem sinal, mas nada responde (mercado, garagem): o app abre com o que está guardado e aceita lançamento."""
    a = casa_nova(p, url, pasta); a.ev("persistCfg()"); lancar(a, "10", "Antes"); a.esperar("!pendentes()"); a.pg.wait_for_timeout(300); a.c.close()
    t0 = time_.time()
    a = iphone(p, url, pasta, travado=(url, ":9099", ":8080"))
    a.esperar("S.ready&&S.lanc.length===1", 15000)
    dt = time_.time() - t0
    assert dt < 12, f"levou {dt:.0f} s para abrir"
    lancar(a, "20", "Sinal fraco"); a.esperar("S.lanc.length===2")
    a.c.close()


@offline_teste
def offline_sair_da_conta_nao_apaga_pendencias(p, url, pasta):
    a = casa_nova(p, url, pasta); casa = a.ev("NV.casaId")
    a.c.set_offline(True); lancar(a, "20", "Pendente")
    a.ev("setTab('ajustes')"); sair(a)
    a.esperar("$('#overlay').innerText.includes('para a nuvem')", 8000)
    assert "não foi tudo para a nuvem" in a.txt("#overlay"), a.txt("#overlay")
    a.pg.click("#overlay [data-act=closeform]")
    assert a.ev("NV.estado") == "ok" and a.ev("S.lanc.length") == 1
    a.c.set_offline(False); esperar_nuvem(casa, ["Pendente"])
    with a.pg.expect_navigation(timeout=15000): sair(a)
    a.esperar("NV.estado==='entrar'")
    a.c.close()


def doc_nuvem(caminho, campos=None):
    """Lê ou muda um documento direto no servidor, como se fosse o outro celular."""
    u = f"http://127.0.0.1:8080/v1/projects/{FB_PROJ}/databases/(default)/documents/{caminho}"
    corpo = None
    if campos:
        u += "?" + "&".join("updateMask.fieldPaths=" + k for k in campos)
        corpo = json.dumps({"fields": {k: {"integerValue": str(v)} if isinstance(v, int) else {"stringValue": v} for k, v in campos.items()}}).encode()
    q = urllib.request.Request(u, data=corpo, method="PATCH" if campos else "GET", headers={"Authorization": "Bearer owner", "Content-Type": "application/json"})
    d = json.loads(urllib.request.urlopen(q, timeout=10).read())
    return {k: list(v.values())[0] for k, v in d.get("fields", {}).items()}

CFG_SAL = "S.cfg.fixas=[{id:'sal',nome:'Salário',valor:5000,dia:1}];"

@offline_teste
def offline_entrada_confirmada_leva_previsao_e_autor(p, url, pasta):
    """Recebi sem internet: a entrada guarda `prev` e `por`, sobrevive a fechar o app e chega inteira à nuvem."""
    a = casa_nova(p, url, pasta); casa = a.ev("NV.casaId"); uid = a.ev("NV.user.uid")
    a.esperar("!!S.cfg.entradasDesde"); a.ev(CFG_SAL + "persistCfg();render()")
    a.esperar("!pendentes()"); assert doc_nuvem(f"casas/{casa}/config/main")["entradasDesde"]
    a.pg.wait_for_timeout(300); a.c.set_offline(True)
    a.ev("setTab('lancamentos')"); a.pg.click("[data-act=recebi][data-id=sal]")
    a.esperar("$('#overlay').hidden&&S.ent.length===1")
    assert "neste aparelho" in a.txt("#toast"), a.txt("#toast")
    eid = a.ev("S.ent[0].id"); a.c.close()
    a = iphone(p, url, pasta, offline=True); a.esperar("S.ready&&S.ent.length===1", 6000)
    assert a.ev("[S.ent[0].prev,S.ent[0].por]") == ["sal", uid]
    a.c.set_offline(False); a.esperar("!pendentes()", 20000)
    d = doc_nuvem(f"casas/{casa}/entradas/{eid}")
    assert d["prev"] == "sal" and d["por"] == uid, d
    assert not a.erros, a.erros
    a.c.close()


@offline_teste
def offline_sem_copia_nao_apaga_configuracoes_da_nuvem(p, url, pasta):
    """Aparelho sem cópia dos dados abre sem internet: S.cfg é só o padrão. Mudar um ajuste ali gravava a configuração
    inteira e, quando a conexão voltava, apagava o salário e as categorias da casa."""
    a = casa_nova(p, url, pasta); casa = a.ev("NV.casaId"); a.esperar("!!S.cfg.entradasDesde")
    a.ev(CFG_SAL + "S.cfg.aportePct=0.25;persistCfg()"); a.esperar("!pendentes()"); a.pg.wait_for_timeout(300)
    assert doc_nuvem(f"casas/{casa}/config/main")["aportePct"] == 0.25
    # o aparelho perde a cópia do Firestore, mas continua com a conta e a casa lembradas
    a.pg.goto(url + "manifest.webmanifest")
    assert a.ev("""async()=>{const ns=(await indexedDB.databases()).map(d=>d.name).filter(n=>n.startsWith('firestore'));
        for(const n of ns)await new Promise(ok=>{const r=indexedDB.deleteDatabase(n);r.onsuccess=ok;r.onerror=ok;r.onblocked=ok});return ns.length}""") >= 1
    a.c.close()
    a = iphone(p, url, pasta, offline=True); a.esperar("S.ready", 20000)
    assert a.ev("S.cfg.fixas[0].valor") == 0, "o teste precisa do aparelho sem a configuração"
    a.ev("setTab('ajustes')"); a.pg.select_option("#tema", "escuro"); a.pg.wait_for_timeout(300)
    aviso = a.txt("#toast")
    a.c.set_offline(False); a.pg.wait_for_timeout(1000); a.esperar("!pendentes()", 20000); a.pg.wait_for_timeout(1000)
    d = doc_nuvem(f"casas/{casa}/config/main")
    assert d["aportePct"] == 0.25, f"a configuração da casa foi apagada: {d}"
    assert "ainda não chegaram" in aviso, aviso
    # com a configuração de volta, os ajustes funcionam e guardam tudo
    a.esperar("S.cfg.fixas[0].valor===5000", 20000)
    a.pg.select_option("#tema", "escuro"); a.esperar("!pendentes()"); a.pg.wait_for_timeout(300)
    d = doc_nuvem(f"casas/{casa}/config/main"); assert d["tema"] == "escuro" and d["aportePct"] == 0.25, d
    assert not a.erros, a.erros
    a.c.close()


@offline_teste
def offline_migracao_espera_a_nuvem(p, url, pasta):
    """Aparelho com cópia antiga abre sem internet depois que o outro celular já confirmou o salário com outro valor:
    a migração não pode passar por cima."""
    a = casa_nova(p, url, pasta); casa = a.ev("NV.casaId"); a.esperar("!!S.cfg.entradasDesde")
    a.ev(CFG_SAL + "migrou=true;delete S.cfg.entradasDesde;persistCfg()"); a.esperar("!pendentes()&&!S.cfg.entradasDesde"); a.pg.wait_for_timeout(300)
    mes = a.ev("todayStr().slice(0,7)"); a.c.close()
    a = iphone(p, url, pasta, offline=True); a.esperar("S.ready"); a.pg.wait_for_timeout(1000)
    assert not a.ev("S.cfg.entradasDesde||''") and a.ev("S.ent.length") == 0, "migrou sem falar com a nuvem"
    doc_nuvem(f"casas/{casa}/config/main", {"entradasDesde": mes})
    doc_nuvem(f"casas/{casa}/entradas/m-sal-{mes}", {"data": mes + "-01", "desc": "Salário", "cat": "esalario", "valor": 777, "rep": "nao", "ate": "", "prev": "sal"})
    a.c.set_offline(False); a.esperar("S.ent.length===1&&!!S.cfg.entradasDesde", 20000); a.pg.wait_for_timeout(1000)
    assert doc_nuvem(f"casas/{casa}/entradas/m-sal-{mes}")["valor"] == "777", "a migração sobrescreveu o outro celular"
    assert not a.erros, a.erros
    a.c.close()


@teste
def modo_local_sem_espaco_avisa_e_nao_finge_que_salvou(p):
    c = Ctx(p, local=True)
    c.ev("void(Storage.prototype.setItem=()=>{throw new DOMException('cheio','QuotaExceededError')})")
    c.pg.click("#fab"); c.pg.fill("#f-valor", "5"); categoria(c, "lazer")
    c.pg.click("#lform button[type=submit]:not([data-again])"); c.pg.wait_for_timeout(200)
    t = c.txt("#toast")
    assert "Não foi possível" in t and "salvo" not in t, t
    assert not c.ev("$('#overlay').hidden") and c.ev("$('#f-valor').value") == "0,05", "o formulário deveria continuar aberto para tentar de novo"
    assert c.ev("S.lanc.length") == 0
    c.close()


# ---------------------------------------------------------------- objetivos (provisões)
def cfg_obj(objetivos=None):
    cfg = json.loads(json.dumps(CFG))
    cfg["objetivos"] = objetivos if objetivos is not None else [
        {"id": "oq", "nome": "Quarto das crianças", "meta": 5000, "prazo": "2027-06", "guardado": 0}]
    return cfg


@teste
def objetivo_guardar_sai_do_caixa_e_usar_nao_sai_de_novo(p):
    extra = [{"id": "ap1", "data": "2026-12-03", "desc": "Guardar quarto", "cat": "objetivos", "valor": 2000, "forma": "Pix", "motivo": "Planejado", "obj": "oq"},
             {"id": "us1", "data": "2026-12-05", "desc": "Cama", "cat": "moradia", "valor": 1500, "forma": "Pix", "motivo": "Planejado", "obj": "oq"},
             {"id": "fu1", "data": "2026-12-20", "desc": "Guardar mais", "cat": "objetivos", "valor": 300, "forma": "Pix", "motivo": "Planejado", "obj": "oq"}]
    base = Ctx(p)
    g0 = base.ev("flowInfo(2026,11).per.reduce((t,P)=>t+P.g,0)"); mor0 = base.ev("catTotals(2026,11).moradia||0")
    base.close()
    c = Ctx(p, seed(cfg=cfg_obj(), lanc=LANC + extra))
    r = c.ev("""(()=>{const f=flowInfo(2026,11),I=objInfo(S.cfg.objetivos[0]);
      return{g:f.per.reduce((t,P)=>t+P.g,0),mor:catTotals(2026,11).moradia,I}})()""")
    assert round(r["g"] - g0, 2) == 2300, r          # guardar sai do caixa; a cama paga com o objetivo, não
    assert round(r["mor"] - mor0, 2) == 1500, r       # mas a cama conta como gasto da categoria
    I = r["I"]
    assert I["saldo"] == 500 and I["usado"] == 1500 and I["previsto"] == 800, I  # o aporte do dia 20 ainda não conta
    assert I["falta"] == 3000 and I["meses"] == 7 and abs(I["porMes"] - 428.57) < 0.01, I
    c.tab("reserva")
    t = c.txt()
    assert "Quarto das crianças" in t and "R$ 500,00" in t and "Faltam R$ 3.000,00" in t and "R$ 428,57 por mês" in t, t
    c.tab("lancamentos")
    t = c.txt()
    assert "pago com Quarto das crianças" in t and "para Quarto das crianças" in t, t
    assert not c.erros, c.erros
    c.close()


@teste
def objetivo_criado_no_formulario_e_pago_com_ele(p):
    c = Ctx(p)
    assert c.ev("S.cfg.cats.some(k=>k.id==='objetivos'&&k.tipo==='Futuro')"), "configuração antiga ganha a categoria"
    c.pg.click("#fab"); c.pg.fill("#f-valor", "2.000,00"); categoria(c, "objetivos")
    assert c.pg.is_visible("#f-objnome") and not c.pg.query_selector("#f-obj")
    c.pg.click("#lform button[type=submit]:not([data-again])")
    assert "nome" in c.txt("#ferr")
    c.pg.fill("#f-objnome", "Quarto das crianças")
    c.pg.click("#lform button[type=submit]:not([data-again])"); c.pg.wait_for_timeout(150)
    o = c.ev("__store.config.main.objetivos")
    assert len(o) == 1 and o[0]["nome"] == "Quarto das crianças", o
    l = c.ev("Object.values(__store.lancamentos).find(l=>l.cat==='objetivos')")
    assert l["obj"] == o[0]["id"] and l["valor"] == 2000 and l["desc"] == "Guardar: Quarto das crianças", l
    # compra paga com o objetivo: "Pago com" fica recolhido e aparece no resumo
    c.pg.click("#fab"); c.pg.fill("#f-valor", "800"); categoria(c, "moradia")
    assert not c.pg.is_visible("#f-objwrap")
    c.pg.click("[data-act=fmais]"); c.pg.select_option("#f-pag", o[0]["id"])
    assert "Pago com Quarto das crianças" in c.txt("#f-resumo")
    c.pg.fill("#f-desc", "Guarda-roupa"); c.pg.click("#lform button[type=submit]:not([data-again])"); c.pg.wait_for_timeout(150)
    u = c.ev("Object.values(__store.lancamentos).find(l=>l.desc==='Guarda-roupa')")
    assert u["obj"] == o[0]["id"] and u["cat"] == "moradia", u
    # editar mantém o vínculo; voltar para "Dinheiro do mês" tira
    lid = c.ev("S.lanc.find(l=>l.desc==='Guarda-roupa').id")
    c.ev("id=>openForm(S.lanc.find(l=>l.id===id))", lid)
    assert "Pago com Quarto das crianças" in c.txt("#f-resumo")
    c.pg.fill("#f-valor", "850"); c.pg.click("#lform button[type=submit]"); c.pg.wait_for_timeout(150)
    assert c.ev("id=>__store.lancamentos[id]", lid)["obj"] == o[0]["id"]
    c.ev("id=>openForm(S.lanc.find(l=>l.id===id))", lid)
    c.pg.click("[data-act=fmais]"); c.pg.select_option("#f-pag", ""); c.pg.click("#lform button[type=submit]"); c.pg.wait_for_timeout(150)
    assert "obj" not in c.ev("id=>__store.lancamentos[id]", lid)
    # objetivo com lançamentos não é excluído
    c.tab("reserva"); c.pg.click("[data-act=editobj]"); c.pg.click("[data-act=delobj]")
    assert "lançamento ligado" in c.txt("#oerr")
    assert not c.erros, c.erros
    c.close()


@teste
def objetivo_editar_meta_prazo_e_excluir(p):
    c = Ctx(p)
    c.tab("reserva")
    assert not c.pg.query_selector("[data-act=editobj]")
    c.pg.click("[data-act=newobj]"); c.pg.click("#oform button[type=submit]")
    assert "nome" in c.txt("#oerr")
    c.pg.fill("#o-nome", "Viagem"); c.pg.fill("#o-meta", "3.000,00"); c.pg.fill("#o-prazo", "2027-05"); c.pg.fill("#o-guard", "600")
    c.pg.click("#oform button[type=submit]"); c.pg.wait_for_timeout(150)
    o = c.ev("__store.config.main.objetivos[0]")
    assert o["nome"] == "Viagem" and o["meta"] == 3000 and o["prazo"] == "2027-05" and o["guardado"] == 600, o
    t = c.txt()
    assert "R$ 600,00" in t and "Faltam R$ 2.400,00 · R$ 400,00 por mês" in t, t
    # "Guardar dinheiro" abre o lançamento já com a categoria e o objetivo
    # e antes grava o que foi mudado no formulário; com erro, fica nele
    c.pg.click("[data-act=editobj]"); c.pg.fill("#o-nome", ""); c.pg.click("[data-act=objguardar]"); assert "nome" in c.txt("#oerr")
    c.pg.fill("#o-nome", "Viagem"); c.pg.fill("#o-meta", "3.500"); c.pg.click("[data-act=objguardar]"); c.pg.wait_for_timeout(50)
    assert c.ev("__store.config.main.objetivos[0].meta") == 3500
    assert c.ev("$('#f-cat').value") == "objetivos" and c.ev("$('#f-obj').value") == o["id"]
    c.pg.click("[data-act=closeform]")
    c.pg.click("[data-act=editobj]"); c.pg.click("[data-act=delobj]"); c.pg.wait_for_timeout(100)
    assert c.ev("__store.config.main.objetivos.length") == 0
    c.pg.click("#toast .undo"); c.pg.wait_for_timeout(100)
    assert c.ev("__store.config.main.objetivos.length") == 1
    assert not c.erros, c.erros
    c.close()


@teste
def objetivo_saneado_no_backup_e_no_modo_local(p):
    c = Ctx(p)
    r = c.ev("""(()=>{const c=mergeCfg({objetivos:[{id:"a",nome:"<b>x</b>",meta:"1e999",prazo:"2027-13",guardado:-5},{nome:"sem id"},null,"lixo"]});
      return{o:c.objetivos,l:limpaLanc({id:"x",data:"2026-12-01",valor:10,cat:"mercado",obj:{a:1}})}})()""")
    assert r["o"] == [{"id": "a", "nome": "<b>x</b>", "meta": 0, "prazo": "", "guardado": 0}], r
    assert "obj" not in r["l"], r
    c.close()
    c = Ctx(p, local=True)
    c.ev("""S.cfg.objetivos=[{id:"oq",nome:"Quarto",meta:0,prazo:"",guardado:0}];persistCfg()""")
    c.pg.click("#fab"); c.pg.fill("#f-valor", "100"); categoria(c, "objetivos"); c.pg.select_option("#f-obj", "oq")
    c.pg.click("#lform button[type=submit]:not([data-again])"); c.pg.wait_for_timeout(100)
    c.pg.reload(); c.pg.wait_for_function("S.ready")
    assert c.ev("S.lanc.map(l=>l.obj)") == ["oq"] and c.ev("objInfo(S.cfg.objetivos[0]).saldo") == 100
    b = c.ev("parseBackup(backupJSON())")
    assert b["lanc"][0]["obj"] == "oq" and b["cfg"]["objetivos"][0]["nome"] == "Quarto", b
    assert not c.erros, c.erros
    c.close()


@teste
def contraste_textos_pequenos_nos_dois_temas(p):
    """Selos (a pagar, caixa ok...) precisam de contraste 4,5:1 (texto pequeno)."""
    for tema in ("claro", "escuro"):
        c = Ctx(p)
        c.ev("t=>{S.cfg.tema=t;applyTema(t)}", tema)
        ruins = []
        for t, sel in (("painel", "#view .chip"),):
            c.tab(t)
            if t == "painel": c.pg.click(".dchip:nth-child(3)")  # hoje não tem selo: repetiria o número do topo
            achados = c.ev(CONTRASTE_JS, sel)
            assert achados, f"nada encontrado para {sel} em {t}"
            ruins += [(t, *x) for x in achados if x[1] < 4.5]
        c.close()
        assert not ruins, f"tema {tema}: contraste abaixo de 4,5: {ruins[:4]}"


@teste
def graficos_sem_texto_cortado(p):
    """Rótulos dos gráficos ficam inteiros dentro do desenho."""
    for w in (390, 1200):
        c = Ctx(p, width=w)
        for t in ("caixa",):
            c.tab(t)
            fora = c.ev("""[...document.querySelectorAll('#view svg.graf')].flatMap(s=>{const W=s.viewBox.baseVal.width;
                return [...s.querySelectorAll('text')].filter(x=>{const b=x.getBBox();return b.x<-0.5||b.x+b.width>W+0.5}).map(x=>x.textContent)})""")
            assert not fora, f"{t} @ {w}px: rótulo cortado {fora}"
        c.close()


@teste
def grafico_do_saldo_rotulos_sem_sobrepor(p):
    """"Hoje" não encosta nos números dos dias nem sai do desenho, em qualquer dia do mês."""
    for w in (320, 390, 1200):
        c = Ctx(p, width=w, time="2026-12-01T12:00:00"); c.tab("caixa")
        for d in range(1, 32):
            ruins = c.ev("""d=>{const b=document.createElement('div');b.style.width='300px';const v=graficoSaldo(flowInfo(2026,11),11,d);$('.graf').outerHTML=v;
              const W=$('.graf').viewBox.baseVal.width,q=[...document.querySelectorAll('.graf text')].map(t=>{const r=t.getBBox();return[r.x,r.x+r.width,t.textContent]}).sort((a,b)=>a[0]-b[0]);
              return q.filter((r,i)=>r[0]<-.5||r[1]>W+.5||i&&r[0]<q[i-1][1]+2)}""", d)
            assert not ruins, (w, d, ruins)
        c.close()


@teste
def layout_sem_rolagem_horizontal_e_sem_erros(p):
    ent = {"e1": {"data": "2026-12-15", "desc": "13º", "cat": "e13", "valor": 2000, "rep": "nao", "ate": ""}}
    for w in (390, 1200):
        c = Ctx(p, seed(ent=ent), width=w)
        for t in ["painel", "lancamentos", "caixa", "padroes", "reserva", "ajustes"]:
            c.ev("usoEnviar=()=>{}"); c.tab(t)  # o envio da contagem redesenha a tela e fecharia o balão aberto
            sw = c.ev("document.documentElement.scrollWidth")
            assert sw <= w, f"{t} @ {w}px: scrollWidth {sw}"
            n = min(6, c.ev("document.querySelectorAll('#view .info').length"))
            for i in range(n):
                b = c.pg.locator("#view .info").nth(i)
                b.scroll_into_view_if_needed(); b.click()
                r = c.ev("(()=>{const r=$('#pop').getBoundingClientRect();return[r.left,r.right,$('#pop').hidden]})()")
                assert not r[2] and r[0] >= 0 and r[1] <= w, f"balão fora da tela em {t} @ {w}: {r}"
                c.pg.keyboard.press("Escape")
        assert not c.erros, c.erros
        c.close()


@teste
def navegacao_nomes_inteiros_e_novo_no_menu(p):
    # celular (até 320 px): "Lançamentos" por extenso, sem cortar; Ajustes com engrenagem
    for w in (320, 390):
        c = Ctx(p, width=w)
        abas = c.ev("[...document.querySelectorAll('#tabbar .tab span')].map(s=>[s.textContent,s.scrollWidth<=s.clientWidth])")
        assert [a[0] for a in abas] == ["Painel", "Lançamentos", "Fluxo", "Reserva"], abas
        assert all(a[1] for a in abas), f"nome cortado em {w}px: {abas}"
        assert c.ev("!!document.querySelector('#view .gear svg circle[r=\"3\"]')"), "Ajustes deveria usar a engrenagem"
        assert c.pg.is_visible("#fab")
        c.close()
    # computador: "Novo lançamento" no menu lateral no lugar do + flutuante; sem o mês repetido
    c = Ctx(p, width=1200)
    assert not c.pg.is_visible("#fab"), "o + flutuante não deve aparecer no computador"
    assert c.txt("#rail .brand") == "dá pra gastar?"
    c.pg.click("#rail [data-act=novo]"); c.pg.wait_for_timeout(100)
    assert c.pg.is_visible("#f-valor"), "Novo lançamento deveria abrir o formulário"
    assert not c.erros, c.erros
    c.close()


@teste
def botao_mais_nao_cobre_o_fim_da_tela(p):
    """Rolando até o fim, o botão + (fixo) não pode ficar por cima de texto da tela."""
    for w in (390, 1000):
        c = Ctx(p, width=w)
        for t in ["painel", "lancamentos", "caixa", "padroes", "reserva"]:
            c.tab(t)
            c.ev("window.scrollTo(0,1e6)")
            c.pg.wait_for_timeout(50)
            cobre = c.ev("""(()=>{const f=$('#fab').getBoundingClientRect(),out=[];
              document.querySelectorAll('#view *').forEach(e=>{if(e.children.length||!e.textContent.trim())return;
                const r=e.getBoundingClientRect();if(!r.width)return;
                if(r.right>f.left&&r.left<f.right&&r.bottom>f.top&&r.top<f.bottom)out.push(e.textContent.trim().slice(0,40))});
              return out})()""")
            assert not cobre, f"{t} @ {w}px: botão + cobre {cobre}"
        c.close()



# ---------------------------------------------------------------- saldo inicial da conta
def gasto(i, data, valor, **k):
    return {"id": i, "data": data, "desc": i, "cat": "mercado", "valor": valor, "forma": "Pix", "motivo": "Necessidade", **k}


CONTA = "(()=>{const p=parseYMD(todayStr());return flowInfo(p.y,p.m).conta(p.d)})()"


@teste
def saldo_inicial_vale_o_que_ja_aconteceu(p):
    c = Ctx(p, seed(cfg=cfg_entradas(), ent=dict(SAL_OK), lanc=[gasto("antes", "2026-12-05", 100), gasto("hoje", "2026-12-10", 50), gasto("depois", "2026-12-15", 300)]),
            time="2026-12-10T12:00:00")
    antes = c.ev("[flowInfo(2026,11).anterior,flowInfo(2026,11).conta(10)]")
    assert antes[0] == 0
    c.ev("definirSaldo(1000)")
    assert c.ev("__store.config.main.saldo") == {"valor": 1000, "data": "2026-12-10", "ja": ["hoje~2026-12"]}, c.ev("__store.config.main.saldo")
    assert c.ev(CONTA) == 1000
    s = c.ev("(()=>{const f=flowInfo(2026,11);return{d10:f.series[9].saldo,d15:f.series[14].saldo,fim:f.series.at(-1).saldo,acum:f.acum,jan:flowInfo(2027,0).anterior,nov:flowInfo(2026,10).anterior}})()")
    assert s["d10"] == 1000 and s["d15"] == 700 and s["fim"] == s["acum"] == s["jan"] == 4500 and s["nov"] == 0, s
    salvar = "l=>saveLanc({desc:l.id,cat:'mercado',forma:'Pix',motivo:'',...l})"
    c.ev(salvar, {"id": "novo", "data": "2026-12-10", "valor": 30}); assert c.ev(CONTA) == 970      # gasto de hoje, depois de informar
    c.ev(salvar, {"id": "esquecido", "data": "2026-12-08", "valor": 77}); assert c.ev(CONTA) == 970  # já tinha saído da conta
    c.ev(salvar, {"id": "antes", "data": "2026-12-05", "valor": 120}); assert c.ev(CONTA) == 970     # corrigir o passado não mexe no saldo
    c.ev("removeLanc('hoje')"); assert c.ev(CONTA) == 970
    c.ev(salvar, {"id": "depois", "data": "2026-12-10", "valor": 300}); assert c.ev(CONTA) == 670    # "Paguei hoje"
    # um gasto que estava no saldo e na verdade ainda vai sair passa a contar no dia novo
    c.ev(salvar, {"id": "antes", "data": "2026-12-20", "valor": 120})
    assert c.ev(CONTA) == 670 and c.ev("flowInfo(2026,11).series[19].saldo") == 670 + 3800 - 120
    # Painel e Fluxo usam o mesmo número
    c.tab("painel"); assert "R$ 670,00" in c.txt(".conta-hoje .big"), c.txt()
    c.tab("fluxo"); assert c.ev("flowInfo(2026,11).conta(10)") == 670 and "Saldo informado em 10/12 R$ 1.000,00" in c.txt() and "Saldo no início" not in c.txt(), c.txt()
    c.ev("definirSaldo(null)"); assert c.ev("[S.cfg.saldo,flowInfo(2026,11).temSaldo]") == [None, False]
    assert not c.erros, c.erros
    c.close()


@teste
def saldo_passa_de_um_mes_para_o_outro(p):
    # adiantamento de dezembro atrasado: não está em conta em janeiro, mas ainda é esperado e o Painel cobra a confirmação
    cfg = cfg_entradas()
    c = Ctx(p, seed(cfg=dict(cfg, saldo={"valor": 200, "data": "2026-12-15", "ja": []}, fixas=[dict(x, dia=30) if x["id"] == "adi" else x for x in cfg["fixas"]]),
                    ent=dict(SAL_OK), lanc=[gasto("a", "2026-12-20", 150), gasto("aluguel", "2027-01-02", 90)]), time="2027-01-01T12:00:00")
    f = c.ev("(()=>{const f=flowInfo(2027,0);return[f.anterior,f.conta(1),f.series[0].saldo]})()")
    assert f == [3850, 50, 3850], f
    t = c.txt(); assert "R$ 50,00" in t and "Adiantamento previsto para 30/12 ainda não foi lançado" in t, t
    c.pg.click("#view [data-act=recebi]"); c.pg.wait_for_timeout(200)
    assert c.ev("flowInfo(2027,0).conta(1)") == 3850 and "ainda não foi lançado" not in c.txt(), c.txt()
    assert not c.erros, c.erros
    c.close()


@teste
def dias_sem_dinheiro_atravessam_o_mes(p):
    cfg = dict(CFG, fixas=[{"id": "sal", "nome": "Salário", "valor": 3000, "dia": 5}], entradasDesde="2026-12")
    c = Ctx(p, seed(cfg=dict(cfg, saldo={"valor": 100, "data": "2026-12-28", "ja": []}), lanc=[gasto("luz", "2026-12-30", 180)]), time="2026-12-28T12:00:00")
    t = c.txt(); assert "Sem dinheiro de 30/12 a 04/01" in t and "Faltam R$ 80,00 para cobrir esses 6 dias" in t, t
    assert c.ev("document.querySelectorAll('.dchip.sem-din').length") == 5, "30/12 a 03/01 na faixa"
    c.close()
    # sem saldo informado, janeiro começa do zero: não dá para dizer que faltará dinheiro nele
    c = Ctx(p, seed(cfg=cfg, ent={"s": {"data": "2026-12-05", "desc": "Salário", "cat": "esalario", "valor": 3000, "rep": "nao", "ate": "", "prev": "sal"}}, lanc=[gasto("luz", "2027-01-02", 180)]), time="2026-12-28T12:00:00")
    assert "O dinheiro chega até o fim do mês" in c.txt() and c.ev("document.querySelectorAll('.dchip.sem-din').length") == 0, c.txt()
    c.close()


@teste
def saldo_e_gasto_de_todo_mes(p):
    # aluguel de hoje já está no saldo; mudar "este e os próximos" troca o registro, mas não pode abater o mês de novo
    c = Ctx(p, seed(cfg=cfg_entradas(), ent=dict(SAL_OK), lanc=[gasto("alug", "2026-11-10", 900, rep="mes", dia=10, ate="", pulos=[])]), time="2026-12-10T12:00:00")
    c.ev("definirSaldo(500)"); assert c.ev("S.cfg.saldo.ja") == ["alug~2026-12"]
    c.ev("(()=>{const o=lancPor('alug~2026-12');return mudarProximos(o,{data:o.data,desc:o.desc,cat:o.cat,valor:950,forma:'Pix',motivo:''})})()")
    c.pg.wait_for_timeout(50)
    assert c.ev(CONTA) == 500 and c.ev("monthLanc(2026,11).map(l=>l.valor)") == [950], c.ev("S.cfg.saldo")
    assert c.ev("flowInfo(2027,0).series[9].saldo-flowInfo(2027,0).series[8].saldo") == -950
    c.close()


@teste
def saldo_estragado_e_ignorado_e_configuracao_antiga_nao_muda(p):
    c = Ctx(p)
    assert c.ev("S.cfg.saldo") is None and c.ev("flowInfo(2027,0).anterior") == 0
    for ruim in ("x", {"valor": "abc", "data": "2026-12-01"}, {"valor": None, "data": "2026-12-01"}, {"valor": 10, "data": "2026-13-01"}, []):
        assert c.ev("v=>mergeCfg({saldo:v}).saldo", ruim) is None, ruim
    assert c.ev("mergeCfg({saldo:{valor:-50.129,data:'2026-12-01'}}).saldo") == {"valor": -50.13, "data": "2026-12-01", "ja": []}
    # o saldo vai no backup e volta
    c.ev("definirSaldo(321)"); assert c.ev("parseBackup(backupJSON()).cfg.saldo.valor") == 321
    c.close()


@teste
def saldo_com_salario_ja_dentro_nao_conta_em_dobro(p):
    cfg = dict(CFG, entradasDesde="2026-12", fixas=[{"id": "sal", "nome": "Salário", "valor": 3000, "dia": 5}])
    for hoje in ("2026-12-05", "2026-12-06", "2026-12-20"):   # no dia, atrasado e fora do prazo
        for ja in ("1", "0"):
            c = Ctx(p, seed(cfg=cfg, lanc=[]), time=hoje + "T12:00:00")
            c.pg.click(".conta-hoje .tocar"); c.pg.fill("#s-valor", "3100" if ja == "1" else "100"); c.pg.select_option("#s-ja0", ja)
            c.pg.click("#sform [type=submit]"); c.pg.wait_for_timeout(80)
            if ja == "0":   # caiu depois: "Recebi" soma uma vez só
                assert "R$ 100,00" in c.txt(".conta-hoje .big"), c.txt()
                c.ev("()=>{const p=semConfirmar()[0];openEntForm(null,{prev:p.id,valor:p.prevista,data:todayStr(),desc:p.nome,cat:'esalario'})}")
                c.pg.click("#eform [type=submit]"); c.pg.wait_for_timeout(80)
            assert c.ev("(()=>{const f=flowInfo(2026,11);return[f.conta(31),f.series[30].saldo,semConfirmar().length]})()") == [3100, 3100, 0], (hoje, ja, c.txt())
            assert not c.erros, c.erros
            c.close()


@teste
def saldo_com_entrada_que_caiu_antes_do_dia(p):
    """Adiantamento previsto para 18/12 que caiu no dia 17 e já está no saldo: confirmar não pode somar de novo."""
    c = Ctx(p, seed(cfg=cfg_entradas(), ent=dict(SAL_OK), lanc=[]), time="2026-12-17T12:00:00")
    c.pg.click(".conta-hoje .tocar"); assert c.pg.input_value("#s-ja0") == "0" and "Adiantamento de 18/12" in c.txt("#sform")
    c.pg.fill("#s-valor", "4000"); c.pg.select_option("#s-ja0", "1"); c.pg.click("#sform [type=submit]"); c.pg.wait_for_timeout(80)
    assert c.ev("[...new Set([17,18,31].map(d=>flowInfo(2026,11).conta(d)))].concat(semConfirmar(7).length)") == [4000, 0]
    assert c.ev("Object.values(__store.entradas).find(e=>e.prev==='adi').data") == "2026-12-17"
    c.close()
    # sem responder, vale "Ainda não caiu"; longe do dia, não pergunta
    c = Ctx(p, seed(cfg=cfg_entradas(), ent=dict(SAL_OK), lanc=[]), time="2026-12-17T12:00:00")
    c.ev("openSaldoForm()"); c.pg.fill("#s-valor", "100"); c.pg.click("#sform [type=submit]"); c.pg.wait_for_timeout(80)
    assert c.ev("[flowInfo(2026,11).conta(31),flowInfo(2026,11).series[30].saldo]") == [100, 3900]; c.close()
    c = Ctx(p, seed(cfg=cfg_entradas(), ent=dict(SAL_OK), lanc=[]), time="2026-12-10T12:00:00")
    c.ev("openSaldoForm()"); assert not c.pg.is_visible("#s-ja0"); c.close()


@teste
def primeiro_uso_salario_antes_ou_depois_do_dia(p):
    for hoje, ja, fim in (("2026-12-03", "1", 5200), ("2026-12-03", "0", 10200), ("2026-12-05", "1", 5200), ("2026-12-05", "0", 10200)):
        c = Ctx(p, local=True, time=hoje + "T12:00:00", inicio=True)
        c.pg.fill("#pu-valor", "5000"); c.pg.click("#puform [type=submit]"); c.pg.fill("#s-valor", "5200"); c.pg.select_option("#s-ja0", ja)
        c.pg.click("#puform [type=submit]"); c.pg.wait_for_timeout(80)
        assert c.ev("[flowInfo(2026,11).series[30].saldo,rendaMes(2026,11),semConfirmar(7).length]") == [fim, 5000, 0 if ja == "1" else 1], (hoje, ja)
        # o outro celular confirmando a mesma entrada não cria uma segunda
        if ja == "1": assert c.ev("S.ent.map(e=>e.id)") == ["m-f1-2026-12"]
        assert not c.erros, c.erros
        c.close()


@teste
def pode_gastar_antes_do_primeiro_salario_do_mes(p):
    ent = {"s": {"data": "2026-12-05", "desc": "Salário", "cat": "esalario", "valor": 3000, "rep": "nao", "ate": "", "prev": "sal"}}
    uma = [{"id": "sal", "nome": "Salário", "valor": 3000, "dia": 5}]; duas = uma + [{"id": "adi", "nome": "Adiantamento", "valor": 1000, "dia": 18}]
    JS = "(()=>{const d=parseYMD(todayStr()),g=podeGastar(flowInfo(d.y,d.m),d.d);return[g.livre,g.dias,g.ate]})()"
    for fx in (uma, duas):
        cfg = dict(CFG, entradasDesde="2026-12", fixas=fx, saldo={"valor": 500, "data": "2026-12-31", "ja": []})
        for hoje, dias in (("2026-12-31", 5), ("2027-01-01", 4), ("2027-01-04", 1)):
            c = Ctx(p, seed(cfg=cfg, lanc=[], ent=ent), time=hoje + "T12:00:00")
            certo = [2800, 14, "até Adiantamento"] if fx is duas and dias == 1 else [500, dias, "até Salário"]  # véspera: 500 num dia passaria do limite (200)
            assert c.ev(JS) == certo, (hoje, len(fx), c.ev(JS)); assert not c.erros, c.erros; c.close()
    # limite pequeno manda mais que o caixa
    c = Ctx(p, seed(cfg=dict(cfg, limite=0.1), lanc=[], ent=ent), time="2027-01-01T12:00:00")
    assert c.ev(JS) == [400, 17, "até Adiantamento"], c.ev(JS); c.close()


@teste
def fluxo_do_mes_do_saldo_comeca_na_data_dele(p):
    ls = [{"id": "a", "data": "2026-12-02", "desc": "Aluguel", "cat": "moradia", "valor": 2500, "forma": "Pix", "motivo": "Necessidade"}]
    cfg = cfg_entradas(); cfg["saldo"] = {"valor": 2000, "data": "2026-12-12", "ja": []}
    c = Ctx(p, seed(cfg=cfg, lanc=ls, ent=dict(SAL_OK)), time="2026-12-12T12:00:00"); c.tab("caixa")
    assert "Dia 12/12 Menor saldo do mês R$ 2.000,00" in c.txt("#leitura") and not c.ev("!!$('#leitura .neg')"), c.txt()
    g = c.pg.locator(".graf").bounding_box(); c.pg.mouse.move(g["x"] + 3, g["y"] + 40)   # antes do saldo: fica no primeiro dia conhecido
    assert "Dia 12/12" in c.txt("#leitura"); c.pg.mouse.move(g["x"] + g["width"] - 3, g["y"] + 40); assert "Dia 31/12" in c.txt("#leitura") and "5.800,00" in c.txt("#leitura"), c.txt("#leitura")
    assert not c.erros, c.erros
    c.close()


@teste
def aviso_de_falta_de_dinheiro_atravessa_o_mes(p):
    """Com saldo: a conta de 02/01 maior que o que há aparece já em 31/12, e o valor por dia não manda gastar o que vai faltar."""
    sal = [{"id": "sal", "nome": "Salário", "valor": 3000, "dia": 5}]
    alug = [{"id": "al", "data": "2027-01-02", "desc": "Aluguel", "cat": "moradia", "valor": 900, "forma": "Pix", "motivo": "Necessidade"}]
    ent = {"s": {"data": "2026-12-05", "desc": "Salário", "cat": "esalario", "valor": 3000, "rep": "nao", "ate": "", "prev": "sal"}}
    cfg = dict(CFG, entradasDesde="2026-12", fixas=sal, saldo={"valor": 500, "data": "2026-12-31", "ja": []})
    for hoje in ("2026-12-31", "2027-01-01"):
        c = Ctx(p, seed(cfg=cfg, lanc=alug, ent=ent), time=hoje + "T12:00:00"); t = " ".join(c.txt().split())
        assert "Sem dinheiro de 02/01 a 04/01 Faltam R$ 400,00" in t and re.search(r"Pode gastar por dia.*?R\$ 0,00", t), (hoje, t[:400])
        assert not c.erros, c.erros
        c.close()
    # sem a conta: dá para gastar; longe do dia (mais de 30 dias), não avisa
    c = Ctx(p, seed(cfg=cfg, lanc=[], ent=ent), time="2026-12-31T12:00:00"); assert "chega até o fim do mês" in c.txt() and "Até Salário R$ 100,00" in c.txt(".linhas"), c.txt(".linhas"); c.close()  # 31/12 a 04/01: 5 dias
    cfg2 = dict(cfg, saldo={"valor": 500, "data": "2026-12-06", "ja": []}); longe = [dict(alug[0], data="2027-01-31", valor=9000)]
    c = Ctx(p, seed(cfg=cfg2, lanc=longe, ent=ent), time="2026-12-06T12:00:00"); assert "chega até o fim do mês" in c.txt(), c.txt()[:300]; c.close()


@teste
def informar_e_corrigir_o_saldo_no_painel(p):
    c = Ctx(p, local=True)
    c.ev("(()=>{S.cfg.fixas[0].valor=3000;lsWrite();doRender()})()")
    assert "Saldo no banco hoje" in c.txt(), c.txt()
    c.pg.click(".aviso:last-of-type [data-act=saldo], .aviso [data-act=saldo]"); c.pg.click("#sform [type=submit]")
    assert "Informe quanto há na conta" in c.txt("#sform") and c.ev("S.cfg.saldo") is None
    assert "O app calcula R$ 0,00" in c.txt("#sform")
    # o salário de 05/12 não foi confirmado: precisa dizer se já está no valor
    c.pg.fill("#s-valor", "1.234,56"); c.pg.click("#sform [type=submit]"); assert "Diga se Salário já está" in c.txt("#serr") and c.ev("S.cfg.saldo") is None
    c.pg.select_option("#s-ja0", "1"); c.pg.click("#sform [type=submit]"); c.pg.wait_for_timeout(50)
    assert c.ev("S.ent.map(e=>[e.prev,e.data,e.valor].join()).join()").endswith("2026-12-05,3000") and "Recebi" not in c.txt()
    assert "R$ 1.234,56" in c.txt(".conta-hoje .big") and "Saldo no banco hoje" not in c.txt(), c.txt()
    # conta no negativo sem sinal no teclado: a opção Negativo; um "-" colado também marca
    c.pg.click(".conta-hoje .tocar"); c.pg.click("[data-act=sinal][data-v='-1']"); c.pg.keyboard.type("35000"); c.pg.click("#sform [type=submit]"); c.pg.wait_for_timeout(50)
    assert c.ev("S.cfg.saldo.valor") == -350 and "-R$ 350,00" in c.txt(".conta-hoje .big"), c.txt()
    c.pg.click(".conta-hoje .tocar"); assert c.pg.get_attribute("[data-act=sinal][data-v='-1']", "aria-pressed") == "true"
    c.pg.click("[data-act=sinal][data-v='1']"); c.pg.fill("#s-valor", "-20,5")
    assert c.pg.input_value("#s-valor") == "20,50" and c.pg.get_attribute("[data-act=sinal][data-v='-1']", "aria-pressed") == "true"
    c.pg.click("#sform [type=submit]"); c.pg.wait_for_timeout(50); assert c.ev("S.cfg.saldo.valor") == -20.5
    c.pg.click(".conta-hoje .tocar"); c.pg.click("[data-act=sinal][data-v='1']"); c.pg.fill("#s-valor", "0"); c.pg.click("#sform [type=submit]"); c.pg.wait_for_timeout(50)
    assert "R$ 0,00" in c.txt(".conta-hoje .big"), c.txt()
    c.pg.reload(); c.pg.wait_for_function("S.ready"); assert c.ev("S.cfg.saldo.valor") == 0 and "Saldo no banco hoje" not in c.txt()
    c.close()
    # qualquer valor cabe na tela
    for w in (320, 390, 1200):
        c = Ctx(p, width=w)
        for v in (9876.54, -9876.54, 98765.43, -98765.43, 876543.21):
            c.ev("v=>{definirSaldo(v);doRender()}", v)
            r = c.ev("[$('.tocar').getBoundingClientRect().right,document.documentElement.scrollWidth,$('.tocar').getClientRects().length]")
            assert r[0] <= w - 16 and r[1] <= w and r[2] == 1, (w, v, r)
        assert not c.erros, c.erros
        c.close()


@teste
def painel_dia_e_noite(p):
    c = Ctx(p, time="2026-12-06T15:00:00")
    cor = "getComputedStyle(document.body).getPropertyValue('--accent').trim()"
    assert c.ev("document.documentElement.dataset.tema") == "claro"
    dia = c.ev(cor)
    c.pg.click(".pnl-topo h1"); assert c.ev("document.documentElement.dataset.tema") == "escuro"
    c.pg.clock.run_for(1700); c.pg.wait_for_timeout(1700)
    assert c.ev(cor) != dia and c.ev("$('meta[name=theme-color]').content") == "#0D1A1D"
    # o fundo desenhado é só das telas novas
    assert c.ev("getComputedStyle($('#fundo')).display") == "block"
    c.tab("reserva"); assert c.ev("getComputedStyle($('#fundo')).display") == "block"
    # escolher em Ajustes desfaz o teste do título
    c.tab("ajustes"); c.pg.select_option("#tema", "claro"); assert c.ev("document.documentElement.dataset.tema") == "claro"
    assert not c.erros, c.erros
    c.close()


@teste
def painel_grade_de_8_e_4_tamanhos_de_letra(p):
    # blocos e linhas em múltiplos de 8, margem lateral de 24, 4 tamanhos de letra e no máximo 3 pesos (com e sem folga, com entrada atrasada)
    for w, t in ((390, "2026-12-06T10:00:00"), (390, "2026-12-20T10:00:00"), (320, "2026-12-20T10:00:00"), (1200, "2026-12-20T10:00:00")):
        c = Ctx(p, width=w, time=t)
        r = c.ev("""(()=>{const fora=[],tam=new Set(),peso=new Set();
          for(const e of document.querySelectorAll('.pnl>*,.livre>*,.linhas,.linha,.dia-topo,.strip,.dchip,.painel-dia .chips')){const q=e.getBoundingClientRect();if(q.height%8||(q.top+scrollY)%8)fora.push([e.className,q.top+scrollY,q.height])}
          const n=document.createTreeWalker(document.querySelector('#shell'),NodeFilter.SHOW_TEXT);
          while(n.nextNode()){const e=n.currentNode.parentElement;if(!n.currentNode.data.trim()||!e.getClientRects().length)continue;const g=getComputedStyle(e);tam.add(parseFloat(g.fontSize));peso.add(g.fontWeight)}
          const v=document.querySelector('.pnl').getBoundingClientRect();
          return{fora,tam:[...tam].sort((a,b)=>a-b),peso:peso.size,esq:v.left,dir:innerWidth-v.right,larg:document.documentElement.scrollWidth,
            icone:Math.max(...[...document.querySelectorAll('.pnl svg')].map(e=>e.getBoundingClientRect().right))-v.right}})()""")
        assert not r["fora"] and r["tam"] == [13, 16, 28, 72] and r["peso"] <= 3 and r["larg"] <= w and r["icone"] <= 0, (w, t, r)
        assert w == 1200 or (r["esq"] == 24 and r["dir"] == 24), (w, r)
        assert not c.erros, c.erros
        c.close()


@teste
def painel_gastos_do_dia_antes_da_reserva(p):
    for w in (390, 1200):
        c = Ctx(p, width=w)
        ordem = c.ev("[...document.querySelectorAll('#view [data-b]')].map(e=>e.dataset.b)")
        assert ordem == ["painel-realizado", "painel-dia", "painel-reserva"], ordem
        c.pg.click("[data-act=dianext]"); c.pg.click("[data-act=tab][data-tab=reserva]:visible >> nth=0")
        assert not c.erros, c.erros
        c.close()


@teste
def setas_trocam_o_mes_sem_sair_do_lugar(p):
    """Lançamentos e Fluxo: rótulo do número principal e setas numa linha só; "Hoje" aparece fora do mês atual e as setas ficam paradas."""
    for w in (320, 360, 375, 390, 1200):
        c = Ctx(p, width=w)
        for tela in ("lancamentos", "caixa", "padroes"):
            c.tab(tela); x = "$('.mesnav [data-act=next]').getBoundingClientRect().x+','+$('.mesnav').getBoundingClientRect().height"
            antes = c.ev(x); c.pg.click("[data-act=next]")
            if tela != "padroes": c.pg.click("[data-act=next]")
            assert c.pg.is_visible("[data-act=today]") and c.ev(x) == antes and c.ev("document.documentElement.scrollWidth<=innerWidth"), (w, tela)
            r = c.ev("(()=>{const r=$('.mesnav .rot');return[r.scrollWidth<=r.clientWidth,r.innerText]})()"); assert r[0], (w, tela, r)
            c.pg.click("[data-act=today]"); assert not c.pg.query_selector("[data-act=today]")
        assert not c.erros, c.erros
        c.close()


@teste
def ajustes_volta_para_a_tela_anterior(p):
    c = Ctx(p)
    for rota in ("painel", "lancamentos", "fluxo", "padroes", "reserva"):
        c.tab(rota); antes = c.ev("hashAtual()")
        c.pg.click("#view .gear[data-tab=ajustes]"); assert c.ev("S.tab") == "ajustes"
        c.pg.click("[data-act=voltar]"); assert c.ev("hashAtual()") == antes, rota
    # o filtro que veio do Resumo continua ao voltar, mas não fica preso ao trocar de aba
    c.tab("caixa"); c.pg.click("[data-act=vercat] >> nth=0"); cat = c.ev("S.catF"); assert cat
    c.pg.click("#view .gear[data-tab=ajustes]"); c.pg.click("[data-act=voltar]"); assert c.ev("[S.tab,S.catF]") == ["lancamentos", cat]
    c.pg.click("#view .gear[data-tab=ajustes]"); c.pg.click("#tabbar [data-tab=lancamentos]"); assert c.ev("S.catF") == ""
    c.close()
    c = Ctx(p, hash="#ajustes")   # aberto direto em Ajustes: volta ao Painel
    c.pg.click("[data-act=voltar]"); assert c.ev("S.tab") == "painel"
    assert not c.erros, c.erros
    c.close()
    c = Ctx(p, width=1200); c.tab("ajustes"); assert not c.pg.is_visible("[data-act=voltar]")
    c.close()


@teste
def painel_numero_principal_em_negrito(p):
    c = Ctx(p)
    e = c.ev("(()=>{const g=getComputedStyle(document.querySelector('.livre .big'));return[g.fontWeight,g.fontFamily]})()")
    assert e[0] == "700" and "Space Grotesk" in e[1], e
    c.close()


@teste
def mais_no_meio_da_barra(p):
    # no celular o + fica no meio da barra de abas (os cartões Realizado e Disponível viraram linhas da lista)
    c = Ctx(p)
    for t in ["painel", "lancamentos", "fluxo", "reserva"]:
        c.tab(t)
        r = c.ev("""(()=>{const f=$('#fab').getBoundingClientRect(),b=$('#tabbar').getBoundingClientRect();
          const tabs=[...document.querySelectorAll('#tabbar .tab')].map(e=>e.getBoundingClientRect());
          return {dentro:f.top>=b.top&&f.bottom<=b.bottom,centro:Math.abs((f.left+f.right)/2-innerWidth/2),
            cobre:tabs.some(x=>x.right>f.left&&x.left<f.right),abas:tabs.length}})()""")
        assert r["dentro"] and r["centro"] < 2 and not r["cobre"] and r["abas"] == 4, (t, r)
    c.tab("ajustes")
    assert c.pg.is_visible("#fab") and c.ev("document.querySelectorAll('#tabbar .tab-vao').length") == 1, "o + também fica em Ajustes"
    assert not c.erros, c.erros
    c.close()

@teste
def centavos_somados_nao_deixam_resto(p):
    # 106,85+298,34+594,81 = 999,9999999999999 em ponto flutuante: o colchão de R$ 1.000 aparecia "faltam R$ 0,00 · ~1 mês"
    ls = [{"id": f"a{i}", "data": f"2026-{m:02d}-05", "desc": "Aporte", "cat": "reserva", "valor": v, "forma": "Pix", "motivo": "Necessidade"}
          for i, (m, v) in enumerate([(9, 106.85), (10, 298.34), (11, 594.81)])]
    c = Ctx(p, seed(cfg=dict(CFG, reserva=dict(CFG["reserva"], guardado=0, colchao=1000)), lanc=ls))
    k = c.ev("reservaInfo().marcos[0]")
    assert k["falta"] == 0 and k["meses"] == 0 and k["p"] == 1, k
    c.tab("reserva")
    t = c.txt()
    assert "faltam R$ 0,00" not in t and "Faltam R$ 0,00" not in t and "Atingido" in t, t[:400]
    c.close()
    # 450,30+300,10+249,60 = 1000,0000000000001: com R$ 1.000 recebidos, "Disponível hoje" ficava vermelho em R$ 0,00
    ls = [{"id": f"g{i}", "data": f"2026-12-0{d}", "desc": "Gasto", "cat": "mercado", "valor": v, "forma": "Pix", "motivo": "Necessidade"}
          for i, (d, v) in enumerate([(1, 450.3), (2, 300.1), (3, 249.6)])]
    cfg = dict(CFG, fixas=[{"id": "f1", "nome": "Salário", "valor": 1000, "dia": 1}, {"id": "f2", "nome": "Vale", "valor": 500, "dia": 20}])
    c = Ctx(p, seed(cfg=cfg, lanc=ls))
    cls = c.ev("[...document.querySelectorAll('.linha .v')].map(e=>e.className)")
    assert cls and not any("neg" in x for x in cls), cls
    assert not c.erros, c.erros
    c.close()

@teste
def barras_finas_aparecem(p):
    c = Ctx(p, seed(cfg=cfg_obj()))
    for t in ("caixa", "padroes", "reserva"):
        c.tab(t)
        r = c.ev("[...document.querySelectorAll('.trilho')].map(m=>{const a=m.getBoundingClientRect(),b=m.firstChild.getBoundingClientRect();return[a.height,b.height,a.width,b.width]})")
        assert r and all(x[0] == 4 and x[1] == 4 and x[2] > 200 and 0 <= x[3] <= x[2] + .1 for x in r), (t, r)
    c.close()


@teste
def a_pagar_paguei_hoje(p):
    c = Ctx(p)  # hoje = 06/12/2026 (domingo)
    c.tab("lancamentos"); c.pg.click("[data-act=maispagar]")
    quando = c.ev("[...document.querySelectorAll('#sec-apagar [data-act=edit] .det')].map(e=>e.textContent.split(' · ')[0])")
    assert quando[:3] == ["Amanhã"] * 3 and "Em 2 dias" in quando and "Em 4 dias" in quando, quando
    assert c.ev("diasEntre('2027-02-28','2027-03-01')") == 1 and c.ev("diasEntre('2026-12-31','2027-01-01')") == 1
    # conta futura: "Paguei hoje" leva a conta para hoje com um toque
    c.pg.click("#sec-apagar [data-act=edit] >> nth=0")
    assert "Vence amanhã" in c.txt("#overlay"), c.txt("#overlay")
    id_ = c.ev("S.form.id")
    c.pg.click("[data-act=pagohoje]"); c.pg.wait_for_timeout(300)
    assert c.ev("$('#overlay').hidden")
    assert c.ev("i=>S.lanc.find(x=>x.id===i).data", id_) == "2026-12-06"
    assert c.txt("#toast").startswith("Aluguel marcado como pago hoje."), c.txt("#toast")
    assert c.ev("document.querySelectorAll('#sec-apagar [data-act=edit]').length") == len(quando) - 1
    # conta que já passou e lançamento novo: sem o botão
    c.pg.click("#sec-pagos [data-act=edit] >> nth=-1")
    assert c.ev("document.querySelectorAll('[data-act=pagohoje]').length") == 0
    c.ev("closeForm()"); c.ev("openForm()")
    assert c.ev("document.querySelectorAll('[data-act=pagohoje]').length") == 0
    assert not c.erros, c.erros
    c.close()


@teste
def busca_abre_na_lupa_e_fechar_limpa_os_filtros(p):
    c = Ctx(p); c.tab("lancamentos")
    assert not c.pg.query_selector("#q")
    c.pg.click("[data-act=busca]"); assert c.ev("document.activeElement.id") == "q"
    c.pg.fill("#q", "aluguel"); c.pg.click("[data-act=tipof][data-v=sai]")
    assert c.ev("[S.q,S.tipoF]") == ["aluguel", "sai"]
    c.pg.click("[data-act=busca]"); assert c.ev("[S.q,S.tipoF,S.catF]") == ["", "sai", ""] and "Falta pagar" in c.txt()  # o filtro de tipo fica à vista, fora da busca
    assert not c.erros, c.erros
    c.close()


# quantas animações o vidro da opção escolhida tem logo depois do toque e, terminadas, onde ele para
VIDRO = """async s=>{const b=document.querySelector(s+' [aria-pressed="true"],'+s+' [aria-current="page"]'),an=b.getAnimations({subtree:true}).filter(a=>a.effect.pseudoElement==="::before");
  an.forEach(a=>a.finish());const g=getComputedStyle(b,"::before");return[an.length,g.content==='""'?g.inset:"sem vidro"]}"""


@teste
def vidro_desliza_em_todos_os_grupos_de_opcoes(p):
    c = Ctx(p); toque = lambda s, g: (c.ev("s=>document.querySelector(s).click()", s), c.ev(VIDRO, g))[1]
    assert toque("#tabbar [data-tab=fluxo]", "#tabbar") == [1, "0px"]
    assert toque("[data-act=sub][data-sub=padroes]", ".fluxo .opcoes") == [1, "0px"]
    assert toque("#tabbar [data-tab=painel]", "#tabbar") == [1, "0px"]
    assert toque(".strip button:nth-child(3)", ".strip") == [1, "0px"]
    assert toque(".strip button:nth-child(3)", ".strip") == [0, "0px"], "tocar na mesma opção não anima"
    c.pg.click("#fab")
    assert toque("[data-act=paraent]", ".nova-topo .opcoes") == [1, "0px"]
    assert toque("#overlay [data-act=ecat]:nth-child(2)", "[aria-label='Tipo de entrada']") in ([0, "0px"], [1, "0px"])
    assert toque("[data-act=parasaida]", ".nova-topo .opcoes") == [1, "0px"]
    c.pg.click("#overlay [data-act=closeform]")
    c.pg.emulate_media(reduced_motion="reduce"); assert toque("#tabbar [data-tab=reserva]", "#tabbar") == [0, "0px"]
    assert not c.erros, c.erros
    c.close()


@teste
def filtro_de_entradas_e_saidas_a_vista_com_cores(p):
    ent = {"x1": {"data": "2026-12-04", "desc": "Presente", "cat": "eoutras", "valor": 500, "rep": "nao", "ate": ""}}
    for tema in ("claro", "escuro"):
        c = Ctx(p, seed(cfg=cfg_entradas(), ent=dict(SAL_OK, **ent))); c.ev("t=>document.documentElement.dataset.tema=t", tema); c.tab("lancamentos")
        assert not c.pg.query_selector("#q"), "o filtro aparece sem abrir a busca"
        rgb = lambda s: [int(x) for x in re.findall(r"\d+", c.ev("s=>getComputedStyle(document.querySelector(s)).color", s))[:3]]
        r, g, _ = rgb("#list [data-act=edit] .v"); assert r > g + 60, (tema, "saída em vermelho", r, g)
        r, g, _ = rgb("#list [data-act=editent] .v"); assert g > r + 60, (tema, "entrada em verde", r, g)
        c.pg.click("[data-act=tipof][data-v=ent]")
        assert c.ev(VIDRO, ".tipos") == [1, "0px"], "o vidro desliza e para sobre a opção escolhida"
        assert c.ev("getComputedStyle($('[data-act=tipof][data-v=ent]')).backgroundColor") == "rgba(0, 0, 0, 0)", "o botão não cobre o vidro"
        assert "Entradas em dezembro" in c.txt() and "5.500,00" in c.txt(".livre") and "2 recebidas · falta receber R$ 3.800,00" in c.txt(".livre"), c.txt(".livre")
        assert c.ev("document.querySelectorAll('#list [data-act=edit]').length") == 0 and c.ev("document.querySelectorAll('#list [data-act=editent]').length") == 2
        c.pg.click("[data-act=tipof][data-v=sai]")
        assert c.ev("document.querySelectorAll('#list [data-act=editent]').length") == 0 and not c.pg.query_selector("#sec-areceber")
        # salvar algo do outro tipo volta a Tudo; trocar de aba também
        c.pg.click("[data-act=tipof][data-v=ent]"); novo_gasto(c, "10", "2026-12-06", "Pão", "mercado"); salvar(c)
        assert c.ev("S.tipoF") == "" and "Pão" in c.txt("#list")
        c.pg.click("[data-act=tipof][data-v=ent]"); c.tab("painel"); c.tab("lancamentos"); assert c.ev("S.tipoF") == ""
        # mês sem entradas diz isso, e não "nada encontrado"
        c.pg.click("[data-act=prev]"); c.pg.click("[data-act=tipof][data-v=ent]"); assert "Sem entradas neste mês" in c.txt("#list")
        assert not c.erros, c.erros
        c.close()


# ---------- entradas confirmadas (previsão x recebida) ----------
def cfg_entradas(desde="2026-12"):
    c = {"fixas": [{"id": "sal", "nome": "Salário", "valor": 5000, "dia": 5},
                   {"id": "adi", "nome": "Adiantamento", "valor": 3800, "dia": 18}],
         "limite": 0.7, "reservaCat": "reserva"}
    if desde: c["entradasDesde"] = desde
    return c
# formulário de entrada já ligado a uma previsão (o botão Recebi confirma direto, sem abrir)
ABRIR_PREV = "id=>{const p=aReceber(S.ym.y,S.ym.m).find(z=>z.id===id);openEntForm(null,{prev:p.id,valor:p.prevista,data:todayStr(),desc:p.nome,cat:tipoDaPrevisao(p)})}"
SAL_OK = {"m-sal-2026-12": {"data": "2026-12-05", "desc": "Salário", "cat": "esalario", "valor": 5000, "rep": "nao", "ate": "", "prev": "sal"}}


@teste
def adiantamento_que_caiu_antes_muda_periodo_e_painel(p):
    # caso real: adiantamento previsto para 18/12 caiu em 17/12
    c = Ctx(p, seed(cfg=cfg_entradas(), ent=dict(SAL_OK)), time="2026-12-17T09:00:00")
    t = c.txt()
    assert "Sem dinheiro em 17/12" in t and "Faltam R$ 959,64 para cobrir esse dia" in t, t[:300]
    assert c.ev("flowInfo(2026,11).per[1].de") == 18
    c.tab("lancamentos")
    assert "Adiantamento" in c.txt("#sec-areceber")
    c.ev(ABRIR_PREV, "adi"); c.pg.wait_for_timeout(100)
    assert c.ev("$('#e-prev').value") == "adi" and c.ev("$('#e-data').value") == "2026-12-17"
    assert c.ev("$('#e-valor').value") == "3.800,00" and c.ev("$('#e-cat').value") == "eadiant"
    c.pg.fill("#e-valor", "3700"); c.pg.dispatch_event("#e-valor", "input")
    assert "R$ 100,00 abaixo do previsto" in c.txt("#e-dif"), c.txt("#e-dif")
    c.pg.fill("#e-valor", "3800"); c.pg.click("#eform button[type=submit]"); c.pg.wait_for_timeout(200)
    assert "Adiantamento confirmado em 17/12" in c.txt("#toast"), c.txt("#toast")
    e = c.ev("Object.values(__store.entradas).find(e=>e.prev==='adi')")
    assert e and e["data"] == "2026-12-17" and e["valor"] == 3800, e
    assert c.ev("flowInfo(2026,11).per[1].de") == 17, "o período 2 deveria começar no dia em que caiu"
    assert c.ev("aReceber(2026,11).length") == 0 and not c.ev("!!document.querySelector('#sec-areceber')")
    # aparece em verde na lista, e o filtro Entradas mostra só ela e o salário
    c.pg.click("[data-act=busca]")
    c.pg.click("[data-act=tipof][data-v=ent]"); c.pg.wait_for_timeout(50)
    assert c.ev("document.querySelectorAll('#list .linha[data-act=edit]').length") == 0
    assert c.ev("document.querySelectorAll('#list .linha[data-act=editent]').length") == 2
    c.tab("painel")
    t = c.txt()
    assert "R$ 67,62" in t and "Em conta hoje" in t and "R$ 2.840,36" in t, t[:400]
    assert not c.erros, c.erros
    c.close()


@teste
def entrada_pelo_mais_liga_na_previsao_e_excluir_devolve(p):
    c = Ctx(p, seed(cfg=cfg_entradas(), ent=dict(SAL_OK)), time="2026-12-17T09:00:00")
    c.pg.click("#fab"); c.pg.click("[data-act=paraent]"); c.pg.wait_for_timeout(50)
    assert c.pg.is_visible("#eform") and c.ev("$('#et').textContent")=="Nova entrada"
    tipo(c, "eadiant"); c.pg.wait_for_timeout(50)
    assert c.ev("$('#e-prev').value") == "adi", "o tipo adiantamento deveria sugerir a previsão do mês"
    c.pg.fill("#e-valor", "3800"); c.pg.click("#eform button[type=submit]"); c.pg.wait_for_timeout(200)
    assert c.ev("aReceber(2026,11).length") == 0
    assert c.ev("rendaMes(2026,11)") == 8800, "não pode contar duas vezes"
    # entrada que não é prevista não liga em nada
    c.pg.click("#fab"); c.pg.click("[data-act=paraent]"); tipo(c, "epresente")
    assert c.ev("$('#e-prevwrap').hidden"), "sem previsão aberta, o campo some"
    c.pg.fill("#e-valor", "150"); c.pg.click("#eform button[type=submit]"); c.pg.wait_for_timeout(200)
    assert c.ev("rendaMes(2026,11)") == 8950
    # excluir a confirmação: o adiantamento volta para A receber
    c.tab("lancamentos")
    eid = c.ev("Object.entries(__store.entradas).find(([k,e])=>e.prev==='adi')[0]")
    c.pg.click(f"#list [data-act=editent][data-id='{eid}']"); c.pg.wait_for_timeout(50)
    c.pg.click("[data-act=delent]"); c.pg.wait_for_timeout(200)
    assert c.ev("aReceber(2026,11).map(p=>p.id).join()") == "adi"
    assert "Adiantamento" in c.txt("#sec-areceber")
    assert not c.erros, c.erros
    c.close()


@teste
def confirmar_entrada_digitando_a_data_nao_perde_a_previsao(p):
    """No computador, digitar a data passa por valores provisórios (ano 0002). A ligação com o salário se perdia e ele contava duas vezes."""
    c = Ctx(p, seed(cfg=cfg_entradas(), lanc=[]), width=1200)
    c.tab("lancamentos")
    c.ev(ABRIR_PREV, "sal")
    assert c.ev("$('#e-prev').value") == "sal"
    c.pg.focus("#e-data")
    for k in "12042026": c.pg.keyboard.press(k)
    assert c.ev("[$('#e-data').value,$('#e-prev').value]") == ["2026-12-04", "sal"]
    c.pg.fill("#e-data", ""); c.pg.fill("#e-data", "2026-12-04")
    assert c.ev("$('#e-prev').value") == "sal", "apagar a data e digitar de novo mantém a ligação"
    c.pg.click("#eform button[type=submit]"); c.pg.wait_for_timeout(200)
    assert c.ev("[S.ent.length,S.ent[0].prev,rendaMes(2026,11)]") == [1, "sal", 8800], c.ev("[S.ent,rendaMes(2026,11)]")
    # quem escolhe "Não, é outra entrada" continua com essa escolha depois de mudar a data
    c.ev("openEntForm(null,{prev:'adi',valor:100,data:'2026-12-06',cat:'eoutros'})")
    c.pg.select_option("#e-prev", ""); c.pg.fill("#e-data", "2026-12-07")
    assert c.ev("$('#e-prev').value") == ""
    assert not c.erros, c.erros
    c.close()


@teste
def selecionar_texto_arrastando_para_fora_nao_fecha_o_formulario(p):
    c = Ctx(p, width=1200)
    c.ev("openForm()"); c.pg.wait_for_timeout(60)
    c.pg.fill("#f-valor", "150"); c.pg.fill("#f-desc", "Mercado da semana")
    b, s = c.pg.locator("#f-desc").bounding_box(), c.pg.locator("#lform").bounding_box()
    c.pg.mouse.move(b["x"] + b["width"] - 60, b["y"] + 10); c.pg.mouse.down()
    c.pg.mouse.move(s["x"] - 40, b["y"] + 10, steps=4); c.pg.mouse.up()
    assert not c.ev("$('#overlay').hidden"), "o formulário fechou e o que foi digitado se perdeu"
    c.pg.mouse.click(s["x"] - 40, b["y"] + 10)
    assert c.ev("$('#overlay').hidden"), "clicar fora continua fechando"
    c.close()


@teste
def entrada_atrasada_avisa_e_sai_do_calculo_depois_de_5_dias(p):
    c = Ctx(p, seed(cfg=cfg_entradas(), ent=dict(SAL_OK)), time="2026-12-19T09:00:00")
    t = c.txt()
    assert "Adiantamento previsto para 18/12 ainda não foi lançado" in t and "Falta confirmar Adiantamento" in t, t[:400]
    assert c.ev("rendaMes(2026,11)") == 8800
    c.close()
    c = Ctx(p, seed(cfg=cfg_entradas(), ent=dict(SAL_OK)), time="2026-12-24T09:00:00")
    t = c.txt()
    assert "ainda não foi lançado" in t and "Falta confirmar Adiantamento" in t, t[:400]
    assert c.ev("rendaMes(2026,11)") == 5000
    c.pg.click("#view [data-act=recebi]"); c.pg.wait_for_timeout(150)
    assert c.ev("S.ent.find(e=>e.prev==='adi').data") == "2026-12-24" and c.ev("rendaMes(2026,11)") == 8800
    # meses antes do corte não pedem confirmação
    assert c.ev("aReceber(2026,10).length") == 0 and c.ev("rendaMes(2026,10)") == 8800
    assert not c.erros, c.erros
    c.close()


@teste
def recebi_confirma_com_um_toque_comemora_e_desfaz(p):
    cfg = dict(cfg_entradas(), saldo={"valor": 200, "data": "2026-12-15", "ja": []})
    for largura in (390, 1200):
        c = Ctx(p, seed(cfg=cfg, ent=dict(SAL_OK), lanc=[]), width=largura, time="2026-12-17T09:00:00")
        c.tab("lancamentos")
        c.ev("()=>{const b=document.querySelector('[data-act=recebi]');b.click();b.click()}")   # dois toques: uma entrada só
        c.pg.wait_for_timeout(150)
        assert c.ev("$('#overlay').hidden") and c.ev("document.querySelectorAll('.moedas i').length") > 20
        assert c.ev("document.documentElement.scrollWidth<=innerWidth"), "as moedas não criam rolagem"
        assert c.ev("S.ent.filter(e=>e.prev==='adi').map(e=>[e.id,e.data,e.valor,e.cat].join()).join('|')") == "m-adi-2026-12,2026-12-17,3800,eadiant"
        assert c.ev("[flowInfo(2026,11).conta(17),rendaMes(2026,11),aReceber(2026,11).length]") == [4000, 8800, 0]
        assert "Recebido: Adiantamento, R$ 3.800,00" in c.txt("#toast"), c.txt("#toast")
        c.pg.click("#toast .undo"); c.pg.wait_for_timeout(100)
        assert c.ev("[flowInfo(2026,11).conta(17),aReceber(2026,11).length]") == [200, 1]
        c.pg.wait_for_function("!document.querySelector('.moedas')", timeout=8000)
        assert not c.erros, c.erros
        c.close()
    # quem pediu menos movimento não vê moedas; num mês que ainda não começou, o formulário abre para conferir a data
    c = Ctx(p, seed(cfg=cfg, ent=dict(SAL_OK), lanc=[]), time="2026-12-17T09:00:00")
    c.pg.emulate_media(reduced_motion="reduce"); c.tab("lancamentos")
    c.pg.click("[data-act=recebi]"); c.pg.wait_for_timeout(100)
    assert c.ev("aReceber(2026,11).length") == 0 and not c.ev("!!document.querySelector('.moedas')")
    c.pg.click("[data-act=next]"); c.pg.locator("[data-act=recebi]").first.click()
    assert c.pg.is_visible("#eform") and c.ev("S.ent.length") == 2
    assert c.ev("['Vale','Vale alimentação','Adiantamento','Salário'].map(nome=>tipoDaPrevisao({nome})).join()") == "eadiant,eoutros,eadiant,esalario"
    c.close()


@teste
def recebi_do_mes_passado_entra_no_saldo_informado_depois(p):
    """Previsto para 18/12, não tinha caído quando o saldo foi informado: ao receber em janeiro, precisa somar."""
    for dia in ("2026-12-30", "2027-01-01"):
        cfg = dict(cfg_entradas(), saldo={"valor": 200, "data": dia, "ja": []})
        c = Ctx(p, seed(cfg=cfg, ent=dict(SAL_OK), lanc=[]), time="2027-01-02T12:00:00")
        assert c.ev("flowInfo(2027,0).conta(2)") == 200
        c.tab("lancamentos"); c.pg.click("[data-act=prev]"); c.pg.click("[data-act=recebi][data-id=adi]"); c.pg.wait_for_timeout(200)
        assert c.ev("[flowInfo(2027,0).conta(2),rendaMes(2026,11)]") == [4000, 8800], dia
        assert c.ev("mergeCfg(JSON.parse(JSON.stringify(__store.config.main))).saldo.fora") == ["m-adi-2026-12"]
        c.pg.click("#toast .undo"); c.pg.wait_for_timeout(100)
        assert c.ev("flowInfo(2027,0).conta(2)") == 200, dia
        # um saldo novo já inclui tudo
        c.ev("definirSaldo(500)"); assert c.ev("[S.cfg.saldo.fora===undefined,flowInfo(2027,0).conta(2)]") == [True, 500]
        assert not c.erros, c.erros
        c.close()


@teste
def migracao_cria_entradas_que_ja_cairam_sem_duplicar(p):
    c = Ctx(p, seed(cfg=cfg_entradas(desde=None)), time="2026-12-20T09:00:00")
    c.pg.wait_for_timeout(200)
    assert c.ev("S.cfg.entradasDesde") == "2026-12"
    assert c.ev("__store.config.main.entradasDesde") == "2026-12", "o corte precisa ir para o banco (outro celular)"
    ids = c.ev("Object.keys(__store.entradas).sort().join()")
    assert ids == "m-adi-2026-12,m-sal-2026-12", ids
    assert c.ev("__store.entradas['m-adi-2026-12'].data") == "2026-12-18"
    assert c.ev("rendaMes(2026,11)") == 8800 and c.ev("aReceber(2026,11).length") == 0
    # o outro celular migrando ao mesmo tempo grava os mesmos documentos
    c.ev("migrou=false;S.cfg.entradasDesde=undefined;migrarEntradas()"); c.pg.wait_for_timeout(200)
    assert c.ev("Object.keys(__store.entradas).length") == 2
    # Ajustes não lista as confirmações como entradas extras
    c.tab("ajustes")
    assert c.ev("document.querySelectorAll('#view [data-act=editent]').length") == 0, c.txt()[:600]
    assert not c.erros, c.erros
    c.close()


@teste
def entradas_lancadas_no_modo_local(p):
    c = Ctx(p, local=True, time="2026-12-17T09:00:00")
    c.ev("S.cfg.fixas=[{id:'sal',nome:'Salário',valor:5000,dia:5},{id:'adi',nome:'Adiantamento',valor:3800,dia:18}];persistCfg();render()")
    c.tab("lancamentos")
    c.pg.click("[data-act=recebi][data-id=sal]"); c.pg.wait_for_timeout(100)
    c.pg.reload(); c.pg.wait_for_function("S.ready")
    assert c.ev("S.ent.filter(e=>e.prev==='sal').length") == 1 and c.ev("aReceber(2026,11).map(p=>p.id).join()") == "adi"
    assert not c.erros, c.erros
    c.close()


@teste
def virada_do_dia_atualiza_a_tela(p):
    """App aberto na memória do celular: ao voltar no outro dia, Painel e mês não podem continuar nos de ontem."""
    VOLTAR = "document.dispatchEvent(new Event('visibilitychange'))"
    c = Ctx(p, time="2026-12-30T22:00:00")
    assert "30 de dezembro" in c.txt()
    c.ev("S.dia='2026-12-31'")
    c.pg.clock.set_fixed_time("2027-01-02T09:00:00")
    c.ev(VOLTAR); c.pg.wait_for_timeout(100)
    assert "2 de janeiro" in c.txt() and "30 de dezembro" not in c.txt(), c.txt()[:200]
    assert c.ev("S.dia") is None and c.ev("[S.ym.y,S.ym.m]") == [2027, 0]
    # quem estava olhando outro mês continua nele
    c.ev("S.ym={y:2026,m:9}"); c.tab("lancamentos")
    c.pg.clock.set_fixed_time("2027-01-03T09:00:00")
    c.ev(VOLTAR); c.pg.wait_for_timeout(100)
    assert "Gasto em outubro/26" in c.txt(), c.txt()[:80]
    assert not c.erros, c.erros
    c.close()
    # app aberto na tela à meia-noite, sem sair dele; o que está sendo digitado no formulário fica
    c = Ctx(p, time="2026-12-30T23:58:30")
    c.pg.click("#fab"); c.pg.fill("#f-valor", "12,34")
    c.pg.clock.run_for(180000); c.pg.wait_for_timeout(100)
    assert "31 de dezembro" in c.txt(), c.txt()[:80]
    assert c.pg.input_value("#f-valor") == "12,34"
    assert not c.erros, c.erros
    c.close()


@teste
def foco_continua_no_botao_depois_de_redesenhar(p):
    """Teclado e leitor de tela: tocar num botão redesenha a tela e o foco não pode voltar ao começo da página."""
    c = Ctx(p, width=1200)
    for t, s in (("lancamentos", "#view [data-act=prev]"), ("lancamentos", "#view [data-act=tipof][data-v=sai]"),
                 ("caixa", "#view [data-act=sub][data-sub=padroes]"), ("caixa", "#view [data-act=next]"),
                 ("painel", "#rail [data-tab=fluxo]")):
        c.tab(t)
        if "tipof" in s: c.pg.click("[data-act=busca]")
        c.pg.focus(s); c.pg.keyboard.press("Enter"); c.pg.wait_for_timeout(50)
        assert c.ev("s=>document.activeElement===document.querySelector(s)", s), f"{t}: foco saiu de {s}"
    # fechar uma folha de Ajustes devolve o foco à linha
    c.tab("ajustes"); c.pg.focus("#view [data-act=metas]"); c.pg.keyboard.press("Enter"); c.pg.wait_for_timeout(50); c.pg.keyboard.press("Escape"); c.pg.wait_for_timeout(50)
    assert c.ev("document.activeElement.dataset.act") == "metas"
    # salvar um lançamento devolve o foco ao item que abriu o formulário
    c.ev("S.tipoF='';S.ym={y:2026,m:11}"); c.tab("lancamentos")
    i = c.ev("document.querySelector('#view [data-act=edit]').dataset.id")
    c.pg.focus(f"#view [data-act=edit][data-id='{i}']"); c.pg.keyboard.press("Enter"); c.pg.wait_for_timeout(100)
    c.pg.keyboard.press("Enter"); c.pg.wait_for_timeout(200)
    assert c.ev("$('#overlay').hidden") and c.ev("document.activeElement.dataset.id") == i
    # com o mouse, o contorno de foco não aparece
    c.tab("lancamentos"); c.pg.click("#view [data-act=prev]")
    assert not c.ev("document.activeElement.matches(':focus-visible')"), "contorno de foco apareceu no clique"
    assert not c.erros, c.erros
    c.close()


@teste
def telas_enxutas_sem_blocos_repetidos(p):
    # cortes aprovados em 25/12 (mapa de uso); os dados das configurações antigas continuam guardados
    c = Ctx(p, seed(cfg=cfg_entradas("2027-01")), time="2026-12-19T12:00:00")
    t = c.txt()
    assert "Gastos do dia" in t and "Período 1" not in t and "Pode gastar por dia" in t.replace("PODE GASTAR POR DIA", "Pode gastar por dia"), t
    # Gastos do dia voltou a pedido do Hiago: 7 dias, saldo no fim do dia e entradas do dia
    assert c.ev("document.querySelectorAll('.dchip').length") == 7
    c.pg.click(".dchip:nth-child(3)")
    t = c.txt()
    assert "21 de dezembro" not in t and "Dentista" in t, t
    assert "Em conta no fim do dia · " + c.ev("brl(flowInfo(2026,11).series[20].saldo)").replace(NB, " ") in t, t
    # as setas andam 7 dias e mantêm o dia da semana; o dia escolhido fica sempre à vista
    DIAS = "[...document.querySelectorAll('.dchip b')].map(b=>b.textContent).join()"
    SEL = "document.querySelector('.dchip[aria-pressed=true]').dataset.d"
    assert c.ev(DIAS) == "19,20,21,22,23,24,25" and not c.ev("!!document.querySelector('.painel-dia .chips .linkdia')")
    SETA = "document.querySelector('[data-act=dianext]').getBoundingClientRect().y+scrollY"; y0 = c.ev(SETA)
    c.pg.click("[data-act=dianext]")
    assert c.ev(SETA) == y0, "a seta mudou de lugar"
    assert c.ev(DIAS) == "26,27,28,29,30,31,1" and c.ev(SEL) == "2026-12-28", c.ev(SEL)
    c.pg.click("[data-act=dianext]")
    assert "Jan" in c.txt(".dia-topo") and c.ev(SEL) == "2027-01-04", c.txt(".dia-topo")
    c.pg.click(".painel-dia .chips .linkdia"); assert c.ev(SEL) == "2026-12-19" and "Salão de beleza" in c.txt(".painel-dia"), c.txt()
    c.pg.click("[data-act=diaprev]")
    assert c.ev(DIAS) == "12,13,14,15,16,17,18" and c.ev(SEL) == "2026-12-12" and "lançados" in c.txt()
    c.pg.click(".dchip:nth-child(7)"); assert c.ev(DIAS) == "12,13,14,15,16,17,18" and c.ev(SEL) == "2026-12-18"
    c.tab("padroes"); t = c.txt()
    assert "Por dia da semana" not in t and "Por forma de pagamento" not in t and "O que seus números dizem" not in t, t
    assert "Por motivo" in t and "Por mês" in t, t
    c.tab("reserva"); c.pg.click("[data-act=plano] >> nth=0"); assert "Por onde começar" not in c.txt() and "Gasto pequeno" not in c.txt() and c.pg.is_visible("#r-col"); c.ev("closeForm()")
    c.tab("ajustes"); t = c.txt()
    assert "Aporte sugerido" not in t and "Categorias de entrada" not in t, t
    c.pg.click("[data-act=cats]"); c.pg.click("[data-act=addcat]"); c.pg.keyboard.type("Pets"); c.pg.keyboard.press("Enter"); c.pg.wait_for_timeout(80)
    assert c.ev("__store.config.main.aportePct") == 0.1 and c.ev("__store.config.main.catsEntrada.length") >= 8
    assert not c.erros, c.erros
    c.close()


@teste
def contagem_de_uso_so_nomes_e_quantidades(p):
    c = Ctx(p, time="2026-12-19T12:00:00")
    c.tab("reserva"); c.tab("reserva"); c.tab("caixa"); c.tab("painel")
    c.pg.click("#fab"); c.pg.fill("#f-valor", "49,90"); c.pg.fill("#f-desc", "Segredo da casa"); categoria(c, "mercado")
    c.pg.click("[data-act=fmais]"); c.pg.select_option("#f-forma", "Crédito")
    c.pg.click("#lform button[type=submit]"); c.pg.wait_for_timeout(200)
    c.tab("reserva"); c.pg.clock.run_for(4000)
    n = c.ev("USO.n")
    assert n["tela-reserva"] == 2 and n["tela-caixa"] == 1 and n["tela-painel"] == 2, n
    assert n["novo"] == 1 and n["fmais"] == 1 and n["salvou"] == 1 and n["salvou-sem-ser-pix"] == 1 and "salvou-repetido" not in n, n
    assert n["bloco-reserva-marcos"] == 1 and n["bloco-reserva-numeros"] == 1, n
    c.pg.clock.run_for(6000)
    doc = c.ev("Object.entries(__store.config).filter(([k])=>k.startsWith('uso-'))")
    assert len(doc) == 1 and doc[0][1]["n"] == c.ev("USO.n"), doc
    assert set(doc[0][1]) == {"id", "desde", "n"} and "Segredo" not in json.dumps(doc) and "49" not in json.dumps(doc[0][1]["n"]), doc
    # acaba sozinha depois de 14 dias (19/12 a 01/01)
    c.pg.clock.set_system_time("2027-01-01T12:00:00"); assert c.ev("usoAtivo()")
    c.pg.clock.set_system_time("2027-01-02T00:01:00")
    antes = c.ev("JSON.stringify(USO.n)"); c.tab("ajustes")
    assert c.ev("JSON.stringify(USO.n)") == antes and "Terminou em 01/01" in c.txt(), c.txt()[-400:]
    assert not c.erros, c.erros
    c.close()
    # modo local: continua depois de recarregar, e uma cópia estragada não quebra o app
    c = Ctx(p, local=True, time="2026-12-19T12:00:00")
    c.tab("reserva"); c.pg.reload(); c.pg.wait_for_function("S.ready"); c.pg.wait_for_timeout(100)
    assert c.ev("USO.n['tela-reserva']") >= 1, c.ev("USO.n")
    c.ev("localStorage.setItem('caixa-reserva-uso','{\"id\":1}')"); c.pg.reload(); c.pg.wait_for_function("S.ready")
    c.tab("ajustes"); assert "contagem de uso" in c.txt() and not c.erros, c.erros
    c.close()


@teste
def etiquetas_de_categoria_com_cor_propria(p):
    cats = [{"id": f"novo{i}", "nome": f"Nova {i}", "tipo": "Desejo"} for i in range(5)]
    base = Ctx(p); cfg = base.ev("S.cfg"); base.close()
    cfg["cats"] += cats; cfg["cats"][-5]["nome"] = "<b>Pets</b>"
    lanc = [{"id": "a", "data": "2026-12-06", "desc": "Aluguel", "cat": "moradia", "valor": 900, "forma": "Pix", "motivo": "Necessidade", "por": "u1"},
            {"id": "b", "data": "2026-12-06", "desc": "Ração", "cat": "novo0", "valor": 80, "forma": "Pix", "motivo": "Necessidade", "por": "u2"},
            {"id": "x", "data": "2026-12-06", "desc": "Antigo", "cat": "sumiu", "valor": 10, "forma": "Pix", "motivo": "Necessidade", "por": "u1"}]
    c = Ctx(p, seed(cfg=cfg, lanc=lanc))
    # cada categoria padrão e as quatro primeiras criadas têm cor diferente, legível, e renomear não muda a cor
    cores = c.ev("""S.cfg.cats.map(k=>{const e=document.createElement('span');e.className='tag '+corCat(k.id);document.body.append(e);const s=getComputedStyle(e),r=[s.backgroundColor,s.color];e.remove();return r})""")
    assert len({x[0] for x in cores[:21]}) == 21, cores
    def lum(s):
        v = [int(x) / 255 for x in re.findall(r"\d+", s)[:3]]
        v = [x / 12.92 if x <= .03928 else ((x + .055) / 1.055) ** 2.4 for x in v]
        return .2126 * v[0] + .7152 * v[1] + .0722 * v[2]
    for f, t in cores:
        a, b = sorted((lum(f), lum(t)))
        assert (b + .05) / (a + .05) >= 4.5, f"etiqueta ilegível: {t} sobre {f}"
    assert c.ev("(()=>{const a=corCat('moradia');catOf('moradia').nome='Casa';const b=corCat('moradia');catOf('moradia').nome='Moradia';return a===b})()")
    # casa com duas pessoas: o Painel não mostra quem lançou, nem ao abrir o lançamento; Lançamentos e o total do ano mostram
    c.ev("(()=>{NV.estado='ok';NV.user={uid:'u1'};NV.casa={membros:['u1','u2'],emails:[],pessoas:{u1:{nome:'Hiago'},u2:{nome:'Ana'}}};S.mode='nuvem';setTab('painel')})()")
    t = c.txt(".painel-dia")
    assert "Hiago" not in t and "Ana" not in t and "Moradia" in t and "<b>Pets</b>" in t and "Sem categoria" in t, t
    assert c.ev("document.querySelectorAll('.painel-dia .tag').length") == 2
    c.pg.click(".painel-dia [data-act=edit][data-id=a]"); assert "Lançado por" not in c.txt("#lform")
    assert c.ev("!!document.querySelector('[data-act=qcat][data-cat=moradia] .cor.c0')"); c.ev("closeForm()")
    c.tab("lancamentos"); t = c.txt("#sec-pagos"); assert "Hiago · Moradia" in t and "Ana · <b>Pets</b>" in t, t
    c.pg.click("#sec-pagos [data-act=edit][data-id=a]"); assert "Lançado por Hiago" in c.txt("#lform"); c.ev("closeForm()")
    c.tab("padroes"); t = c.txt("[data-b=padroes-pessoa]"); assert "Quem lançou" in t and "Hiago" in t and "Ana" in t, t
    assert not c.erros, c.erros
    c.close()


@teste
def etiquetas_com_ou_sem_cor_em_ajustes(p):
    N = "document.querySelectorAll('#view .tag,#overlay .cor').length"
    c = Ctx(p, local=True)
    c.ev("saveLanc({id:'a',data:todayStr(),desc:'Aluguel',cat:'moradia',valor:900,forma:'Pix',motivo:'Necessidade'}).then(render)")
    c.tab("painel"); assert c.ev(N) == 1, "configuração sem a escolha começa com cores"
    c.tab("ajustes"); c.pg.click("[data-act=cats]"); assert c.pg.is_checked("#tagcor") and c.ev(N) >= 17
    # botão liga e desliga: desliza até o lado certo, mesmo com a folha redesenhada
    X = "getComputedStyle(document.querySelector('#tagcor'),'::before').translate"
    assert c.ev(X) == "20px" and c.pg.get_by_role("switch", name="Etiquetas com cor própria").is_checked()
    m = c.ev("(()=>{document.querySelector('#tagcor').click();return " + X + "})()"); assert m == "20px", f"não desliza: {m}"
    c.pg.wait_for_timeout(500); assert c.ev(X) in ("none", "0px"), c.ev(X)
    c.pg.wait_for_timeout(50)
    assert not c.pg.is_checked("#tagcor") and c.ev(N) == 0 and c.ev("document.activeElement.id") == "tagcor"
    x = c.ev("(()=>{const a=document.querySelector('.linha.cat'),i=a.querySelector('input');return i.getBoundingClientRect().x-a.getBoundingClientRect().x})()"); assert x == 0, x
    c.pg.reload(); c.pg.wait_for_function("S.ready"); c.pg.wait_for_timeout(100)
    for t in ("painel", "lancamentos", "caixa"):
        c.tab(t); assert c.ev(N) == 0 and "Moradia" in c.txt(), t
    c.tab("painel"); c.pg.click("[data-act=edit][data-id=a]"); assert c.ev(N) == 0; c.ev("closeForm()")
    c.tab("ajustes"); c.pg.click("[data-act=cats]"); c.pg.click("#tagcor"); c.pg.wait_for_timeout(50); c.ev("closeForm()")
    c.tab("painel"); assert c.ev(N) == 1
    assert not c.erros, c.erros
    c.close()


@teste
def nova_categoria_abre_pronta_e_so_grava_com_nome(p):
    """Antes, a linha nova ficava escondida no fim da lista e cada toque criava mais uma "Nova categoria"."""
    for w in (390, 1200):
        c = Ctx(p, width=w); c.tab("ajustes"); c.pg.click("[data-act=cats]")
        N = "__store.config.main.cats?.length||17"; G = "S.cfg.cats.length"; n = c.ev(G)
        c.ev("document.querySelector('.rola').scrollTop=9999")
        for _ in range(3): c.pg.click("[data-act=addcat]")
        v = c.ev("(()=>{const i=document.activeElement,a=i.getBoundingClientRect(),b=document.querySelector('.rola').getBoundingClientRect();return [i.dataset.field,i.value,a.top>=b.top&&a.bottom<=b.bottom,document.querySelectorAll('.linha.cat').length]})()")
        assert v == ["nome", "", True, n + 1] and c.ev(G) == n, v
        # digitar e tocar direto em "Nova categoria": grava a primeira e abre outra vazia, num toque só
        cor = c.ev("document.querySelector('.linha.cat .cor').className")
        c.pg.keyboard.type("  Pets "); c.pg.click("[data-act=addcat]")
        assert c.ev("S.cfg.cats.at(-1).nome") == "Pets" and c.ev(G) == n + 1 and c.ev(N) == n + 1 and c.ev("document.activeElement.value") == ""
        assert cor == "cor " + c.ev("corCat(S.cfg.cats.at(-1).id)")
        # o grupo pode vir antes do nome
        c.pg.select_option(".linha.cat >> nth=0 >> select", "Futuro"); assert c.ev(G) == n + 1
        c.pg.fill(".linha.cat >> nth=0 >> input", "Carro"); c.pg.keyboard.press("Enter")
        assert c.ev("[S.cfg.cats.at(-1).nome,S.cfg.cats.at(-1).tipo]") == ["Carro", "Futuro"] and c.ev("document.activeElement.tagName") != "INPUT"
        # depois de gravada, mudar o grupo continua valendo; só espaços ou fechar sem nome não cria nada
        c.pg.select_option(".linha.cat >> nth=0 >> select", "Essencial"); assert c.ev("S.cfg.cats.at(-1).tipo") == "Essencial"
        c.pg.click("[data-act=addcat]"); c.pg.keyboard.type("   "); c.pg.click("#catform .fechar"); assert c.ev(G) == n + 2
        c.pg.click("[data-act=cats]"); assert c.pg.locator(".linha.cat").count() == n + 2
        assert not c.erros, c.erros
        c.close()


# ---------------------------------------------------------------- foto de fundo
def foto_teste(nome="xadrez", tam=(1200, 1800)):
    """Imagem feita na própria página: xadrez com os extremos (branco, preto, laranja e verde) ou uma cor só."""
    return """async([nome,w,h])=>{const c=document.createElement('canvas');c.width=w;c.height=h;const g=c.getContext('2d'),k=['#fff','#000','#FFB061','#1D6B73'];
      if(nome==='xadrez')for(let y=0;y*200<h;y++)for(let x=0;x*200<w;x++){g.fillStyle=k[(x+y*3)%4];g.fillRect(x*200,y*200,200,200)}
      else{g.fillStyle=nome;g.fillRect(0,0,w,h)}
      const b=await new Promise(r=>c.toBlob(r,'image/png'));return[...new Uint8Array(await b.arrayBuffer())]}""", [nome, *tam]


def por_foto(c, nome="xadrez", tam=(1200, 1800)):
    c.tab("ajustes"); c.pg.click("[data-act=fundo]")
    js, arg = foto_teste(nome, tam)
    c.pg.set_input_files("#fundoarq", {"name": "foto.png", "mimeType": "image/png", "buffer": bytes(c.ev(js, arg))})
    c.pg.wait_for_selector(".fquadro"); c.pg.click("#fundoform [type=submit]")
    c.pg.wait_for_function("document.body.classList.contains('com-foto')&&!$('#toast').hidden")


# contraste medido na tela: cor de cada texto contra os pontos da captura atrás dele, com os textos apagados
TEXTOS_JS = """()=>{const o=[],w=document.createTreeWalker(document.body,4),g=document.createElement('canvas').getContext('2d');let n;
  const barra=$('#tabbar').getBoundingClientRect(),folha=!$('#overlay').hidden;
  while(n=w.nextNode()){const p=n.parentElement;if(!n.data.trim()||p.closest('script,style,svg,.sr,option,.info,.tag,#toast'))continue;
    const r=document.createRange();r.selectNodeContents(n);const q=r.getBoundingClientRect();
    if(q.width<3||q.height<3||q.top<0||q.bottom>innerHeight||q.left<0||q.right>innerWidth)continue;
    if(barra.height&&!p.closest('#tabbar,#overlay')&&q.bottom>barra.top)continue;
    if(folha&&!p.closest('#overlay'))continue;
    const s=getComputedStyle(p),t=parseFloat(s.fontSize);g.clearRect(0,0,1,1);g.fillStyle=s.color;g.fillRect(0,0,1,1);const d=g.getImageData(0,0,1,1).data;
    o.push({t:n.data.trim().slice(0,30),x:q.x,y:q.y,w:q.width,h:q.height,c:[d[0],d[1],d[2]],min:t>=24||t>=18.66&&+s.fontWeight>=700?3:4.5,
      solto:!p.closest(CAIXAS+',#tabbar,.linkbtn2,.btn,.banner,.fquadro')})}return o}"""
MEDIR_JS = """async([ts,b64])=>{const im=new Image();im.src='data:image/png;base64,'+b64;await im.decode();const c=document.createElement('canvas');c.width=im.width;c.height=im.height;
  const g=c.getContext('2d',{willReadFrequently:true});g.drawImage(im,0,0);
  return ts.map(t=>{const d=g.getImageData(t.x,t.y,t.w,t.h).data,R=[];for(let i=0;i<d.length;i+=4)R.push(contraste([d[i],d[i+1],d[i+2]],t.c));R.sort((a,b)=>a-b);return[t.t,+R[Math.floor(R.length*.02)].toFixed(2),t.min,t.solto]})}"""


def ler_contraste(c):
    import base64
    ts = c.ev(TEXTOS_JS)
    c.ev("()=>{const s=document.createElement('style');s.id='apaga';s.textContent='*{color:transparent!important;text-shadow:none!important;caret-color:transparent!important}';document.head.append(s)}")
    c.pg.wait_for_timeout(60); b = base64.b64encode(c.pg.screenshot()).decode(); c.ev("$('#apaga').remove()")
    return c.ev(MEDIR_JS, [ts, b])


@teste
def foto_de_fundo_textos_legiveis_em_todas_as_telas(p):
    """Com fotos extremas, todo texto fica dentro de um vidro e com contraste 4,5:1 (3:1 nos grandes), de dia e de noite."""
    ruins, n = [], 0
    for nome in ("xadrez", "#ffffff", "#000000"):
        c = Ctx(p, seed(ent={"x1": {"data": "2026-12-02", "valor": 50, "desc": "Extra", "cat": "eoutros", "rep": "nao"}}))
        c.pg.emulate_media(reduced_motion="reduce"); por_foto(c, nome)
        for tema in ("claro", "escuro"):
            c.ev("t=>{S.cfg.tema=t;applyTema(t);$('#toast').hidden=true}", tema)
            for tela in ("painel", "lancamentos", "fluxo", "padroes", "reserva", "ajustes"):
                c.ev("t=>{S.sub=t==='padroes'?'padroes':'resumo';setTab(t==='padroes'?'fluxo':t)}", tela); c.pg.wait_for_timeout(40)
                for y in ((0, 500) if nome == "xadrez" else (0,)):
                    c.ev("y=>scrollTo(0,y)", y); c.pg.wait_for_timeout(60)
                    m = ler_contraste(c); n += len(m)
                    ruins += [(nome, tema, tela, y, *x) for x in m if x[1] < x[2] or x[3]]
            if nome != "xadrez": continue
            for act in ("fundo", "cats", "metas", "editfixa"):
                c.tab("ajustes"); c.pg.click(f"[data-act={act}] >> nth=0"); c.pg.wait_for_timeout(60)
                m = ler_contraste(c); n += len(m); ruins += [(nome, tema, act, 0, *x) for x in m if x[1] < x[2]]
                c.ev("closeForm()")
            c.ev("openForm&&$('#fab').click()"); c.pg.wait_for_timeout(60)
            m = ler_contraste(c); n += len(m); ruins += [(nome, tema, "novo", 0, *x) for x in m if x[1] < x[2]]; c.ev("closeForm()")
        assert not c.erros, c.erros
        c.close()
    assert n > 800, n
    assert not ruins, f"{len(ruins)} textos ruins: {ruins[:12]}"


@teste
def foto_de_fundo_escolher_enquadrar_guardar_e_tirar(p):
    c = Ctx(p, local=True)
    c.tab("ajustes"); assert "Nenhuma" in c.txt("[data-act=fundo]")
    c.pg.click("[data-act=fundo]")  # arquivo que não é imagem: avisa e continua na folha
    c.pg.set_input_files("#fundoarq", {"name": "x.jpg", "mimeType": "image/jpeg", "buffer": b"nada"})
    c.pg.wait_for_function("$('#toast').textContent.includes('abrir essa imagem')"); assert c.ev("!FOTO&&!$('.fquadro')"); c.ev("closeForm()")
    c.ev("$('#toast').hidden=true"); js, arg = foto_teste("xadrez", (3000, 1500))
    c.pg.click("[data-act=fundo]"); c.pg.set_input_files("#fundoarq", {"name": "f.png", "mimeType": "image/png", "buffer": bytes(c.ev(js, arg))})
    c.pg.wait_for_selector(".fquadro"); q = c.pg.locator(".fquadro").bounding_box()
    c.pg.mouse.move(q["x"] + 100, q["y"] + 100); c.pg.mouse.down(); c.pg.mouse.move(q["x"] + 50, q["y"] + 100); c.pg.mouse.up()
    x = c.ev("FNOVA.x"); assert 50 < x < 70 and c.ev("FNOVA.y") == 50, x  # a foto só sobra na largura
    c.pg.focus(".fquadro"); c.pg.keyboard.press("ArrowRight"); assert abs(c.ev("FNOVA.x") - x - 5) < .01
    c.pg.click("#fundoform [type=submit]"); c.pg.wait_for_function("$('#toast').textContent==='Imagem de fundo salva.'")
    assert c.ev("FOTO.iw") == 2000 and c.ev("!!$('[data-act=fundo] .mini')")
    # nada da foto vai para os dados da casa nem para o backup
    assert "fundo" not in c.ev("JSON.stringify(S.cfg)") and "blob:" not in c.ev("localStorage.getItem('caixa-reserva-v1')||JSON.stringify({...localStorage})")
    c.pg.reload(); c.pg.wait_for_function("S.ready&&FOTO&&document.body.classList.contains('com-foto')"); assert abs(c.ev("FOTO.x") - x - 5) < .01
    # mudar só o enquadramento mantém a foto; fechar sem salvar não muda nada
    c.tab("ajustes"); c.pg.click("[data-act=fundo]"); c.pg.focus(".fquadro"); c.pg.keyboard.press("ArrowLeft"); c.pg.click("#fundoform .fechar")
    assert abs(c.ev("FOTO.x") - x - 5) < .01
    c.pg.click("[data-act=fundo]"); c.pg.focus(".fquadro"); c.pg.keyboard.press("ArrowLeft"); c.pg.click("#fundoform [type=submit]"); c.pg.wait_for_timeout(150)
    assert abs(c.ev("FOTO.x") - x) < .01 and c.ev("fetch(FOTO.url).then(r=>r.ok)"), "a foto em uso foi solta"
    c.pg.click("[data-act=fundo]"); c.pg.click("[data-act=fundotirar]"); c.pg.wait_for_function("$('#toast').textContent==='Fundo original de volta.'")
    assert c.ev("!FOTO&&!document.body.classList.contains('com-foto')") and "Nenhuma" in c.txt("[data-act=fundo]")
    c.pg.reload(); c.pg.wait_for_function("S.ready"); c.pg.wait_for_timeout(200); assert c.ev("!FOTO")
    assert not c.erros, c.erros
    c.close()


@teste
def foto_de_fundo_cabe_em_320_e_no_computador_e_sem_espaco_avisa(p):
    for w in (320, 390, 1200):
        c = Ctx(p, width=w)
        c.ev("()=>{IDBObjectStore.prototype.put=()=>{throw new DOMException('x','QuotaExceededError')}}")
        por_foto(c, "xadrez", (900, 600)); assert "some ao fechar" in c.txt("#toast")
        for t in ("painel", "lancamentos", "fluxo", "reserva", "ajustes"):
            c.tab(t); assert c.ev("document.documentElement.scrollWidth<=innerWidth"), (w, t)
        c.pg.click("[data-act=fundo]"); assert c.ev("$('#fundoform').scrollWidth<=$('#fundoform').clientWidth"), w
        assert not c.erros, c.erros
        c.close()


@teste
def entrada_que_se_repete_aparece_em_lancamentos(p):
    """A entrada extra de todo mês somava no caixa, mas Lançamentos > Entradas dizia R$ 0,00 e ela sumia ao ser salva."""
    c = Ctx(p, seed(cfg=cfg_entradas(), lanc=[], ent=dict(SAL_OK)), time="2027-01-02T09:00:00")
    c.tab("lancamentos"); nova_entrada(c); c.pg.fill("#e-valor", "700,00"); tipo(c, "ebonus")
    c.pg.select_option("#e-rep", "mes"); c.pg.click("#eform [type=submit]"); c.pg.wait_for_timeout(100)
    assert "Todo mês" in c.txt("#sec-pagos") and "700,00" in c.txt("#sec-pagos"), c.txt()
    c.pg.click("[data-act=tipof][data-v=ent]"); assert c.txt(".livre .big") == "R$ 700,00" and "1 recebida ·" in c.txt(".livre"), c.txt()
    c.pg.click("[data-act=next]"); t = c.txt()  # mês que vem: ainda a receber, na data de lá
    assert c.txt(".livre .big") == "R$ 0,00" and "falta receber R$ 9.500,00" in t and "700,00" in c.txt("#sec-areceber"), t
    c.pg.click("#sec-areceber [data-act=editent]"); assert c.pg.input_value("#e-data") == "2027-01-02"  # abre a original
    c.pg.keyboard.press("Escape"); c.pg.click("[data-act=today]"); c.pg.click("[data-act=prev]")
    assert "700,00" not in c.txt(), c.txt()  # antes de começar, nada
    assert not c.erros, c.erros
    c.close()


@teste
def valor_sugerido_pela_descricao_cabe_na_tela(p):
    for w in (320, 390):
        c = Ctx(p, seed(lanc=[gasto("Carro", "2026-12-01", 123456.78)]), width=w)
        c.pg.click("#fab"); c.pg.fill("#f-desc", "carro"); c.pg.press("#f-desc", "Tab"); c.pg.wait_for_timeout(100)
        assert c.pg.input_value("#f-valor") == "123.456,78"
        assert c.ev("$('#f-valor').scrollWidth<=$('#f-valor').clientWidth"), w
        assert not c.erros, c.erros
        c.close()


def main():
    so = sys.argv[1:]
    falhas = 0
    with sync_playwright() as p:
        for t in TESTS:
            if so and t.__name__ not in so:
                continue
            try:
                t(p); print(f"ok    {t.__name__}")
            except Exception as e:
                falhas += 1
                print(f"FALHA {t.__name__}: {e}")
                if "-v" in so: traceback.print_exc()
    print(f"\n{len(TESTS) - falhas if not so else '?'} ok, {falhas} falha(s)")
    sys.exit(1 if falhas else 0)


if __name__ == "__main__":
    main()

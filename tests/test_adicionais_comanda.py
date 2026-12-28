# Adicionais da comanda maiores / em negrito (v5.90, aba Impressao > Comanda). Autocontido.
# Uso: venv_build\Scripts\python.exe tests\test_adicionais_comanda.py [caminho\agente_local.py]
#   AGENTE_ANTERIOR=<agente_local.py da v5.89> compara tambem com a versao anterior: com os
#   ajustes novos DESLIGADOS o texto e os bytes ESC/POS tem que ser IDENTICOS (cupom de caixa,
#   retirada, entrega, cozinha e bar; 32/42/48 colunas; fonte 0..3; nome do produto; negritos),
#   e com eles LIGADOS o cupom do CLIENTE continua identico (o ajuste e so da comanda).
#
# Interpretador ESC/POS por TRECHO (cada pedaco da linha com o seu tamanho) sobre o payload
# REAL valida, nos dois caminhos da comanda (texto: fonte base normal; bytes: fonte base maior):
#   1. Media: '+ adicional' 2x mais alto, mesma largura; nome, observacao e cabecalho intactos;
#   2. Grande: 2x2, adicional comprido quebra NA PALAVRA com recuo sob o texto;
#   3. negrito: so o '+ adicional' fica em negrito (e com 'cupom inteiro' nada muda);
#   4. depois do adicional a impressora volta ao normal (a observacao e o pontilhado nao
#      herdam o tamanho);
#   5. NENHUMA linha passa da largura fisica em nenhuma combinacao (58/76/80 mm, fonte da
#      impressora, nome do produto, adicional de setor 'BAR').
import importlib.util, sys, io, os, contextlib, tempfile, copy
from pathlib import Path

os.environ["LOCALAPPDATA"] = tempfile.mkdtemp(prefix="agente_teste_adicionais_")   # DATA_DIR isolado

def load(path, name):
    spec = importlib.util.spec_from_file_location(name, str(path))
    m = importlib.util.module_from_spec(spec)
    with contextlib.redirect_stdout(io.StringIO()):
        spec.loader.exec_module(m)
    return m

SRC = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent / "agente_local.py"
A = load(SRC, "agente_590")
ANT = load(Path(os.environ["AGENTE_ANTERIOR"]), "agente_anterior") if os.environ.get("AGENTE_ANTERIOR") else None

CHAVES = ("font_size","fonte_secoes","negrito_cupom","mais_escuro","espaco_linhas","corte","avanco_linhas",
          "vias_cupom","paper_width_cols","codepage","negrito_obs","valores_mercado","fonte_nome_produto",
          "formato_delivery","loja_na_comanda","fonte_adicionais","negrito_adicionais")
def reset(mod, **kw):
    for k in CHAVES: mod.cfg.pop(k, None)
    mod.cfg["restaurant_name"] = "Loja Pareada"
    mod.cfg.update(kw)

# ── interpretador ESC/POS por trecho ─────────────────────────────────────────────────────
TABELAS = {0: "cp437", 2: "cp850", 3: "cp860", 16: "cp1252", 19: "cp858"}

def simular(payload):
    """Linhas do papel: dict(trechos=[(texto, wmul, hmul, negrito)], alin). ESC ! 0 zera o
    tamanho e o negrito (como Epson e clones); GS ! n define largura/altura."""
    linhas=[]; gs=0; bold=False; alin=0; tab=0; i=0; n=len(payload)
    tre=[]; buf=bytearray(); est=None; alin_lin=None
    def fecha_trecho():
        nonlocal buf, est
        if buf:
            tre.append((buf.decode(TABELAS.get(tab,"cp850"),"replace"),)+est)
        buf=bytearray(); est=None
    while i < n:
        b=payload[i]
        if b==0x1c and i+1<n and payload[i+1]==0x2e: i+=2; continue
        if b==0x1b:
            c=payload[i+1]
            if c==0x40: fecha_trecho(); gs=0; bold=False; alin=0; i+=2; continue
            if c==0x45: fecha_trecho(); bold = payload[i+2]==1; i+=3; continue
            if c==0x21: fecha_trecho(); gs = 0 if payload[i+2]==0 else gs; bold = bool(payload[i+2] & 0x08) or (bold and payload[i+2]!=0); i+=3; continue
            if c==0x61: alin=payload[i+2]; i+=3; continue
            if c==0x74: tab=payload[i+2]; i+=3; continue
            if c in (0x64,0x33,0x47,0x4d): i+=3; continue
            i+=2; continue
        if b==0x1d:
            c=payload[i+1]
            if c==0x21: fecha_trecho(); gs=payload[i+2]; i+=3; continue
            if c==0x56: i+=3; continue
            if c in (0x68,0x77,0x48,0x66): i+=3; continue
            if c==0x6b: ln=payload[i+3]; i+=4+ln; continue
            i+=3; continue
        if b==0x0a:
            fecha_trecho()
            if any(t.strip() for t,*_ in tre):
                linhas.append(dict(trechos=tre, alin=alin_lin if alin_lin is not None else alin))
            tre=[]; alin_lin=None; i+=1; continue
        if alin_lin is None: alin_lin=alin
        st=((gs>>4 & 0x7)+1, (gs & 0x7)+1, bold)
        if est is not None and st!=est: fecha_trecho()
        if est is None: est=st
        buf.append(b); i+=1
    return linhas

def texto(l): return "".join(t for t,*_ in l["trechos"])
def largura(l): return sum(len(t)*wm for t,wm,_,_ in l["trechos"])
def estilo(l):
    """(wmul, hmul, negrito) do texto visivel da linha (ignora espacos de recuo)."""
    for t,wm,hm,bo in l["trechos"]:
        if t.strip(): return (wm,hm,bo)
    return (1,1,False)

def bruto(mod, content, jt, pt, imp=None):
    imp = imp or {}
    with mod._usar_codepage(mod._cp_da_impressora(imp)), mod._usar_fonte(mod._fonte_da_impressora(imp)):
        out = mod._fmt(copy.deepcopy(content), jt, pt, imp)
        if isinstance(out, str):
            pay = mod._escpos_cp() + mod._escpos_font_prefix() + mod._substituir_marcadores_escpos(out) + mod._escpos_sufixo()
        else:
            pay = out
    return out, pay

def papel(content, jt="kitchen", pt="kitchen", cols=48, imp=None, mod=None):
    imp = dict(imp or {}, colunas=cols)
    return simular(bruto(mod or A, content, jt, pt, imp)[1])

def nenhuma_estoura(ls, w_fis, ctx=""):
    for l in ls:
        assert largura(l) <= w_fis, f"[{ctx}] linha estoura {w_fis} col: {estilo(l)} '{texto(l)}' ({largura(l)})"

# ── pedidos de exemplo (o da foto da loja + casos de borda) ──────────────────────────────
PASTEL = {"nome":"Monte seu pastel 3 recheios","qtd":1,"preco_cents":1800,
          "adicionais":[{"nome":"Carne","preco_cents":0},{"nome":"Queijo","preco_cents":0},
                        {"nome":"Alho Poró","preco_cents":0}]}
AGUA = {"nome":"Agua Com Gás","qtd":1,"preco_cents":500}
LONGO = {"nome":"X-Burger Artesanal","qtd":2,"preco_cents":3290,
         "adicionais":[{"nome":"Molho especial da casa com ervas finas e alho assado","preco_cents":250},
                       {"nome":"Bacon","preco_cents":400}],
         "notes":"sem cebola, pao bem tostado"}
PIZZA = {"nome":"Pizza Calabresa","tamanho":"G","qtd":1,"preco_cents":4500,
         "adicionais":[{"nome":"G","preco_cents":0},{"nome":"Borda catupiry","preco_cents":800}]}
COZ = {"type":"kitchen","numero":"1","order_type":"counter","created_at":"2026-12-28T13:04:00Z",
       "itens":[PASTEL, AGUA, LONGO, PIZZA],"notes":"Cliente aguardando no balcao"}
BAR = dict(COZ, type="bar", itens=[{"nome":"Caipirinha de Limao","qtd":2,"preco_cents":0,
            "adicionais":[{"nome":"Pouco acucar","preco_cents":0},{"nome":"Vodka","preco_cents":0,"setor":"bar"}],
            "notes":"pouco gelo"}])
CLIENTE = dict(COZ, type="order", customer_name="Maria", subtotal_cents=20000, total_cents=20000,
               payment_method="cash")
NOMES_ADD = ("Carne","Queijo","Alho Poró","Molho especial","ervas finas","alho assado","Bacon","Borda catupiry",
             "Pouco acucar","Vodka")

def eh_adicional(l):
    t = texto(l).strip()
    return t.startswith("+ ") or (any(x in t for x in NOMES_ADD) and not t.startswith(("[", ">>", "OBS")))

LARGURAS = (32, 42, 48)
BASES = [dict(), dict(font_size=1), dict(font_size=2), dict(font_size=3),
         dict(fonte_nome_produto=1), dict(fonte_nome_produto=2), dict(negrito_obs=True),
         dict(negrito_cupom=True, mais_escuro=True), dict(font_size=2, fonte_nome_produto=2, negrito_obs=True)]
IMPS = [dict(), dict(font_size=0), dict(font_size=2)]   # fonte POR impressora tambem leva o caminho bytes
NOVOS = [dict(fonte_adicionais=1), dict(fonte_adicionais=2), dict(negrito_adicionais=True),
         dict(fonte_adicionais=1, negrito_adicionais=True), dict(fonte_adicionais=2, negrito_adicionais=True)]
ok = 0

# ── 0. sem ajustes novos = v5.89 byte a byte; cupom do cliente nunca muda ────────────────
if ANT:
    for base in BASES:
        for cols in LARGURAS:
            for imp in IMPS:
                for ct, jt, pt in ((COZ,"kitchen","kitchen"), (BAR,"bar","bar"), (CLIENTE,"order","receipt")):
                    reset(A, **base); reset(ANT, **base)
                    i2 = dict(imp, colunas=cols)
                    novo = bruto(A, ct, jt, pt, i2); velho = bruto(ANT, ct, jt, pt, i2)
                    assert novo == velho, f"sem ajuste mudou: {base} {cols} {imp} {jt}"
                    if jt == "order":
                        for nv in NOVOS:
                            reset(A, **base, **nv)
                            assert bruto(A, ct, jt, pt, i2) == velho, f"cupom do cliente mudou com {nv}"
                    ok += 1
    print(f"OK 0: sem os ajustes a comanda e o cupom saem identicos a v5.89 ({ok} combinacoes); "
          f"com eles o cupom do cliente nao muda")

# ── 1. Media: adicional 2x mais alto, mesma largura; resto intacto ───────────────────────
for imp in IMPS:
    reset(A, fonte_adicionais=1)
    ls = papel(COZ, cols=48, imp=imp)
    adds = [l for l in ls if eh_adicional(l)]
    assert len(adds) >= 7, [texto(l) for l in adds]
    for l in adds:
        assert estilo(l)[:2] == (1,2), f"Media: adicional fora do tamanho {estilo(l)} '{texto(l)}'"
    for l in ls:
        t = texto(l).strip()
        if t.startswith((">>", "OBS:", "....", "Hora:", "** ", "----")):
            assert estilo(l)[:2] == (1,1), f"Media vazou para '{t}' {estilo(l)}"
    # Media nao muda as colunas: o texto do adicional e o mesmo de antes
    reset(A); antes = [texto(l) for l in papel(COZ, cols=48, imp=imp) if eh_adicional(l)]
    assert [texto(l) for l in adds] == antes, "Media mudou a quebra do adicional"
    ok += 1
print("OK 1: Media = adicional 2x mais alto, mesmas colunas, observacao/cabecalho/pontilhado em normal")

# ── 2. Grande: 2x2, quebra na palavra com recuo, nada estoura ────────────────────────────
for imp in IMPS:
    reset(A, fonte_adicionais=2)
    ls = papel(COZ, cols=32, imp=imp)
    adds = [l for l in ls if eh_adicional(l)]
    for l in adds:
        assert estilo(l)[:2] == (2,2), f"Grande: {estilo(l)} '{texto(l)}'"
    tx = [texto(l) for l in adds]
    assert "  + Carne" in tx and "  + Alho Poró" in tx, tx
    i = next(k for k,t in enumerate(tx) if "Molho" in t)
    assert tx[i].startswith("  + Molho") and tx[i+1].startswith("    ") and not tx[i+1].strip().startswith("+"), tx[i:i+4]
    for t in tx:
        for pal in t.split():
            assert pal in " ".join(x.get("nome","") for it in COZ["itens"] for x in it.get("adicionais",[])) or pal == "+", \
                f"palavra cortada no meio: '{pal}' em {tx}"
    nenhuma_estoura(ls, 32, f"grande 58mm {imp}")
    ok += 1
print("OK 2: Grande = 2x2, adicional comprido quebra na palavra com recuo, nenhuma linha estoura 58 mm")

# ── 3. negrito: so o adicional ───────────────────────────────────────────────────────────
for imp in IMPS:
    reset(A); antes = papel(COZ, cols=48, imp=imp)
    reset(A, negrito_adicionais=True)
    ls = papel(COZ, cols=48, imp=imp)
    assert [texto(l) for l in ls] == [texto(l) for l in antes], "negrito mudou o texto da comanda"
    for l, l0 in zip(ls, antes):
        wm,hm,bo = estilo(l)
        if eh_adicional(l):
            assert bo and (wm,hm)==(1,1), f"adicional sem negrito ou com tamanho: {estilo(l)} '{texto(l)}'"
        else:
            assert estilo(l) == estilo(l0), f"negrito vazou: '{texto(l)}' {estilo(l0)} -> {estilo(l)}"
    ok += 1
reset(A, negrito_adicionais=True, negrito_cupom=True)
com = bruto(A, COZ, "kitchen", "kitchen", {"colunas":48}); reset(A, negrito_cupom=True)
assert com == bruto(A, COZ, "kitchen", "kitchen", {"colunas":48}), "com negrito no cupom inteiro o ajuste nao acrescenta nada"
print("OK 3: negrito so no '+ adicional'; com 'cupom inteiro' em negrito nada muda")

# ── 4. depois do adicional volta ao normal (caminho texto e bytes) ───────────────────────
for imp in IMPS:
    for nv in NOVOS:
        reset(A, **nv)
        ls = papel(COZ, cols=42, imp=imp)
        for k,l in enumerate(ls):
            t = texto(l).strip()
            if t.startswith(("....", ">>", "OBS:", "----")):
                assert estilo(l) == (1,1,False), f"{nv} {imp}: '{t}' herdou {estilo(l)}"
        ok += 1
print("OK 4: pontilhado, observacao e OBS do pedido voltam ao normal depois dos adicionais")

# ── 5. nada estoura em nenhuma combinacao ────────────────────────────────────────────────
n5 = 0
for base in BASES:
    for nv in NOVOS:
        for cols in LARGURAS:
            for imp in IMPS:
                for ct, jt in ((COZ,"kitchen"), (BAR,"bar")):
                    reset(A, **base, **nv)
                    nenhuma_estoura(papel(ct, jt, jt, cols=cols, imp=imp), cols, f"{base} {nv} {cols} {imp} {jt}")
                    n5 += 1
ok += n5
print(f"OK 5: nenhuma linha passa da largura do papel ({n5} combinacoes)")

# ── 6. sufixo de setor do adicional continua junto ───────────────────────────────────────
reset(A, fonte_adicionais=2)
tx = [texto(l) for l in papel(BAR, "bar", "bar", cols=48)]
assert any("Vodka" in t for t in tx), tx
print("OK 6: adicional com setor (bar) continua impresso com o tamanho novo")

print(f"\nTODOS OS TESTES PASSARAM ({ok} verificacoes)")

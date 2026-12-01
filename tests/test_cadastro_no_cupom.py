# Cadastro do cliente no cupom (v5.89, COMP-681), com o codigo REAL do agente e o papel interpretado
# byte a byte.
# Uso: venv_build\Scripts\python.exe tests\test_cadastro_no_cupom.py [caminho\agente_local.py]
#   AGENTE_ANTERIOR=<agente_local.py da v5.88> compara tambem com a versao anterior: pedido SEM
#   customer_registration sai IDENTICO, e com ele so troca a linha "CPF na nota:" pelo bloco.
#
# Formato REAL que o servidor manda (repo ComprouTai, gatilho enrich_print_content_with_schedule):
#   content.customer_registration = {nome, cpf (digitos), telefone, email, endereco (frase pronta),
#   endereco_partes {rua, numero, complemento, bairro, cidade, uf, cep}} — so nas lojas com a chave
#   "Cadastro do cliente" ligada e quando o pedido tem cliente com cadastro. content.customer_cpf
#   continua vindo como na v5.86 (o gatilho do pedido copia o CPF da ficha para orders.customer_cpf).
import importlib.util, sys, io, contextlib, copy, os
from pathlib import Path

AQUI = Path(__file__).resolve().parent
SRC = Path(sys.argv[1]) if len(sys.argv) > 1 else AQUI.parent / "agente_local.py"

def load(path, name):
    spec = importlib.util.spec_from_file_location(name, str(path))
    m = importlib.util.module_from_spec(spec)
    with contextlib.redirect_stdout(io.StringIO()):
        spec.loader.exec_module(m)
    return m

A = load(SRC, "agente_sob_teste_cad")
SIM = load(AQUI / "simular_impressao.py", "sim_cad")
ANT = load(Path(os.environ["AGENTE_ANTERIOR"]), "agente_anterior_cad") if os.environ.get("AGENTE_ANTERIOR") else None

CPF, CPF_FMT = "52998224725", "529.982.247-25"
CNPJ, CNPJ_FMT = "11222333000181", "11.222.333/0001-81"
LINHA_NOTA = f"CPF na nota: {CPF_FMT}"
TEL = "16999990000"
ENDERECO = "Av. São João, 1250, Apto 32 - Centro - Araraquara/SP - CEP 14801-000"
REG = {
    "nome": "Maria Fernanda Souza",
    "cpf": CPF,
    "telefone": "16991234567",
    "email": "maria@email.com",
    "endereco": ENDERECO,
    "endereco_partes": {"rua": "Av. São João", "numero": "1250", "complemento": "Apto 32",
                        "bairro": "Centro", "cidade": "Araraquara", "uf": "SP", "cep": "14801000"},
}

def item():
    return {"name": "Perfume Floral", "quantity": 1, "unit_price_cents": 12990, "notes": None, "addons": [],
            "printer_destinations": ["kitchen"]}

def content_banco(**extra):
    c = {"type": "order", "order_id": "fd8a8761-0000-0000-0000-000000000003", "order_number": "77",
         "order_type": "pickup", "customer_name": "Maria", "customer_phone": TEL,
         "payment_method": "pix", "notes": None, "items": [item()], "subtotal_cents": 12990,
         "discount_cents": 0, "delivery_fee_cents": 0, "total_cents": 12990,
         "delivery_address": "Rua A, 1", "created_at": "2026-11-30T17:00:00+00:00"}
    c.update(extra)
    return c

def linhas(mod, content, jt, pt, font_size=0, formato=None):
    mod.cfg["font_size"] = font_size
    if formato: mod.cfg["formato_delivery"] = formato
    else: mod.cfg.pop("formato_delivery", None)
    mod._print_barcode_servidor = None
    with contextlib.redirect_stdout(io.StringIO()):
        out = mod._fmt(copy.deepcopy(content), jt, pt)
    assert isinstance(out, str), f"{jt}/{pt}: esperado texto, veio {type(out)}"
    return out.split("\n")

# (job_type, printer_type, order_type): caixa (balcao), retirada e entrega
TIPOS_CLIENTE = [("order", "receipt", "counter"), ("pickup", "pickup", "pickup"), ("delivery", "delivery", "delivery")]
TIPOS_PRODUCAO = [("kitchen", "kitchen"), ("bar", "bar")]

# 1) Funcoes puras
assert A._fmt_telefone("16991234567") == "(16) 99123-4567"
assert A._fmt_telefone("5516991234567") == "(16) 99123-4567", "DDI 55 sai"
assert A._fmt_telefone("1633334444") == "(16) 3333-4444"
assert A._fmt_telefone("+1 555") == "+1 555" and A._fmt_telefone(None) == ""
assert A._endereco_do_cadastro(REG) == ENDERECO, "frase pronta vence"
so_partes = dict(REG, endereco=None)
assert A._endereco_do_cadastro(so_partes) == "Av. São João, 1250, Apto 32 - Centro - Araraquara/SP - CEP 14801-000"
assert A._endereco_do_cadastro({"endereco_partes": {"rua": "Rua B", "numero": "9", "cidade": "Matao"}}) == "Rua B, 9 - Matao"
assert A._endereco_do_cadastro({}) == "" and A._endereco_do_cadastro(None) == ""
bloco = A._bloco_cadastro_cliente(content_banco(customer_registration=REG), 48)
assert bloco[0] == "-" * 48 and bloco[1] == "CADASTRO DO CLIENTE".center(48), bloco[:2]
assert bloco[2:] == [
    "Nome: Maria Fernanda Souza",
    f"CPF: {CPF_FMT}",
    "Tel: (16) 99123-4567",
    "E-mail: maria@email.com",
    "End.: Av. São João, 1250, Apto 32 - Centro -",
    "  Araraquara/SP - CEP 14801-000",
], bloco
assert all(len(l) <= 48 for l in bloco)
cnpj = A._bloco_cadastro_cliente(content_banco(customer_registration=dict(REG, cpf=CNPJ)), 48)
assert f"CNPJ: {CNPJ_FMT}" in cnpj and not any(l.startswith("CPF:") for l in cnpj)
parcial = A._bloco_cadastro_cliente(content_banco(customer_registration={"nome": None, "cpf": CPF, "telefone": None,
                                                                         "email": None, "endereco": None, "endereco_partes": None}), 48)
assert parcial[2:] == [f"CPF: {CPF_FMT}"], "campo vazio nao vira linha"
for sem in (None, {}, {"nome": None, "cpf": None, "telefone": "", "email": " ", "endereco": None, "endereco_partes": None}, "x", []):
    assert A._bloco_cadastro_cliente(content_banco(customer_registration=sem), 48) == [], f"reg={sem!r}"
assert A._bloco_cadastro_cliente(content_banco(), 48) == [] and A._bloco_cadastro_cliente(None) == []
estreito = A._bloco_cadastro_cliente(content_banco(customer_registration=REG), 32)
assert all(len(l) <= 32 for l in estreito), estreito
assert "".join(l.strip() for l in estreito).replace(" ", "").find("Araraquara/SP-CEP14801-000") >= 0, estreito
print("1) funcoes puras OK (telefone, endereco pronto/montado, bloco, CNPJ, vazio, 32 colunas)")

# 2) Caixa, retirada e entrega: o bloco entra NO LUGAR da linha "CPF na nota:" (CPF nunca duas vezes)
#    e o resto do cupom nao muda.
for jt, pt, ot in TIPOS_CLIENTE:
    base = content_banco(customer_cpf=CPF, order_type=ot)
    sem = linhas(A, base, jt, pt)
    com = linhas(A, dict(base, customer_registration=REG), jt, pt)
    assert LINHA_NOTA in sem, f"{jt}: base sem a linha do CPF: {sem}"
    i = sem.index(LINHA_NOTA)
    assert LINHA_NOTA not in com, f"{jt}: CPF duplicado (linha 'CPF na nota' + bloco): {com}"
    assert "CADASTRO DO CLIENTE" in "\n".join(com), f"{jt}: sem o bloco: {com}"
    j = next(k for k, l in enumerate(com) if l.strip() == "CADASTRO DO CLIENTE")
    assert com[:j - 1] == sem[:i], f"{jt}: o que vem antes do bloco mudou"
    fim_bloco = next(k for k in range(j + 1, len(com)) if not (com[k].startswith(("Nome:", "CPF:", "Tel:", "E-mail:", "End.:", "  "))))
    assert com[fim_bloco:] == sem[i + 1:], f"{jt}: o que vem depois do bloco mudou"
    corpo = com[j + 1:fim_bloco]
    assert corpo[:4] == ["Nome: Maria Fernanda Souza", f"CPF: {CPF_FMT}", "Tel: (16) 99123-4567", "E-mail: maria@email.com"], f"{jt}: {corpo}"
    assert corpo[4].startswith("End.: Av. São João, 1250"), f"{jt}: {corpo}"
print("2) caixa, retirada e entrega: bloco no lugar do 'CPF na nota', resto do cupom igual OK")

# 3) Bloco SEM documento (ficha sem CPF) e pedido com customer_cpf: a linha "CPF na nota:" fica, e o
#    bloco vem logo abaixo dela.
for jt, pt, ot in TIPOS_CLIENTE:
    com = linhas(A, content_banco(customer_cpf=CPF, order_type=ot, customer_registration=dict(REG, cpf=None)), jt, pt)
    assert LINHA_NOTA in com and "CADASTRO DO CLIENTE" in "\n".join(com), f"{jt}: {com}"
    k = com.index(LINHA_NOTA)
    assert com[k + 2].strip() == "CADASTRO DO CLIENTE" and not any(l.startswith("CPF:") for l in com), f"{jt}: {com}"
print("3) ficha sem CPF: 'CPF na nota:' continua + bloco abaixo OK")

# 4) "Imprimir dados do cliente" desligado: nada de contato; so o "CPF na nota:" (igual a v5.88)
for jt, pt, ot in TIPOS_CLIENTE:
    base = content_banco(customer_cpf=CPF, order_type=ot, print_customer_info=False)
    o = linhas(A, dict(base, customer_registration=REG), jt, pt)
    assert o == linhas(A, base, jt, pt), f"{jt}: com print_customer_info desligado o bloco nao pode sair"
    assert LINHA_NOTA in o and "maria@email.com" not in "\n".join(o)
print("4) print_customer_info desligado: so 'CPF na nota', sem dados de contato OK")

# 5) Cozinha e bar: nunca
for jt, pt in TIPOS_PRODUCAO:
    o = linhas(A, content_banco(customer_cpf=CPF, type=jt, customer_registration=REG), jt, pt)
    t = "\n".join(o)
    assert "CADASTRO DO CLIENTE" not in t and CPF_FMT not in t and "maria@email.com" not in t and "Sao Joao" not in t, f"{jt}: {o}"
print("5) cozinha e bar: sem o bloco OK")

# 6) Entrega economica e compacta (cabecalho proprio da v5.87): o bloco tambem entra, sem CPF duplicado
for formato in ("economico", "compacto"):
    for jt, pt in (("order", "receipt"), ("delivery", "delivery")):
        base = content_banco(customer_cpf=CPF, order_type="delivery")
        sem = linhas(A, base, jt, pt, formato=formato)
        com = linhas(A, dict(base, customer_registration=REG), jt, pt, formato=formato)
        assert LINHA_NOTA in sem and LINHA_NOTA not in com and "CADASTRO DO CLIENTE" in "\n".join(com), f"{formato}/{jt}: {com}"
        assert f"CPF: {CPF_FMT}" in com, f"{formato}/{jt}: {com}"
print("6) entrega economica/compacta: bloco no cabecalho, CPF uma vez so OK")

# ---- ponta a ponta: proc_job real + bytes ESC/POS interpretados como a termica faria ----
CAIXA = [{"nome": "Caixa", "area": "caixa", "printer_type": "receipt", "tipo": "comum_win32", "nome_impressora": "CAIXA", "colunas": 48}]
CAIXA58 = [{"nome": "Mini 58", "area": "caixa", "printer_type": "receipt", "tipo": "comum_win32", "nome_impressora": "POS58", "colunas": 32}]
CAIXA_ASCII = [dict(CAIXA[0], codepage="ascii")]

def papel(mod, job, impressoras, font_size=0):
    # O cfg volta ao que era no fim: sem isto, as secoes de papel deixam "restaurant_name" e
    # "impressoras" no modulo sob teste e a comparacao com AGENTE_ANTERIOR (secao 11) acusa
    # diferenca que e do proprio teste (a linha do nome da loja), nao do codigo.
    cfg_antes = copy.deepcopy(mod.cfg)
    enviados = []
    def fake(imp, d):
        sufixo = mod._escpos_sufixo() if hasattr(mod, "_escpos_sufixo") else b"\n\n\n\n\n\x1b\x64\x05\x1d\x56\x00"
        p = d if isinstance(d, bytes) else (mod._escpos_cp() + mod._escpos_font_prefix() + mod._substituir_marcadores_escpos(d) + sufixo)
        enviados.append((imp, p)); return {"ok": True}
    mod._imprimir_com_roteamento = fake; mod.ef_get_order = lambda oid: None
    mod.ef_update_job = lambda *a, **k: True; mod._post = lambda *a, **k: ({}, 200)
    mod.cfg["impressoras"] = impressoras; mod.cfg["font_size"] = font_size
    mod.cfg["restaurant_name"] = "ComprouTai"; mod._print_barcode_servidor = None
    mod.cfg.pop("paper_width_cols", None); mod.cfg.pop("codepage", None); mod.cfg.pop("formato_delivery", None)
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            mod.proc_job(copy.deepcopy(job))
    finally:
        mod.cfg.clear(); mod.cfg.update(cfg_antes)
    assert len(enviados) == 1, f"esperado 1 envio, veio {len(enviados)}"
    imp, payload = enviados[0]
    ls, avisos = SIM.interpretar(payload, int(imp.get("colunas") or 48), "normal")
    assert not avisos, avisos
    return [l["texto"] for l in ls if l["tipo"] == "texto"]

def job(content, pt="receipt", jt="order"):
    return {"id": "job-cad-1", "printer_type": pt, "job_type": jt, "copies": 1,
            "created_at": "2026-11-30T17:00:00+00:00", "content": content}

# 7) Job criado no banco (poll), impressora cp850 (padrao): bloco no papel COM acento
t = papel(A, job(content_banco(customer_cpf=CPF, order_type="counter", customer_registration=REG)), CAIXA)
txt = "\n".join(x.strip() for x in t)
assert "CADASTRO DO CLIENTE" in txt and f"CPF: {CPF_FMT}" in txt and "Tel: (16) 99123-4567" in txt, t
assert "End.: Av. São João, 1250" in txt, "acento tem que sair certo em cp850"
assert LINHA_NOTA not in txt
t0 = papel(A, job(content_banco(customer_cpf=CPF, order_type="counter")), CAIXA)
assert LINHA_NOTA in "\n".join(x.strip() for x in t0)
print("\n--- cupom do caixa (balcao) com o bloco, 80 mm ---")
for x in t:
    if x.strip(): print("   |" + x)
print("7) job do banco -> papel 80 mm cp850: bloco com acento, CPF uma vez OK")

# 8) Impressora em modo ASCII: acento vira letra sem acento (nada de caractere solto)
ta = papel(A, job(content_banco(customer_cpf=CPF, order_type="counter", customer_registration=REG)), CAIXA_ASCII)
txa = "\n".join(x.strip() for x in ta)
assert "End.: Av. Sao Joao, 1250" in txa and "�" not in txa and "Av. S?o" not in txa, ta
print("8) impressora ASCII: endereco sem acento e legivel OK")

# 9) 58 mm (32 colunas): nada passa da largura (o interpretar avisa) e o endereco sai inteiro
# (a impressora de 58 mm da fixture e de caixa, "receipt": o job de retirada vai para ela)
t58 = papel(A, job(content_banco(customer_cpf=CPF, order_type="pickup", type="pickup", customer_registration=REG), pt="receipt", jt="pickup"), CAIXA58)
junto = "".join(x.strip() for x in t58).replace(" ", "")
assert "CEP14801-000" in junto and "maria@email.com" in junto, t58
print("\n--- cupom da retirada com o bloco, 58 mm ---")
for x in t58:
    if x.strip(): print("   |" + x)
print("9) 58 mm: bloco quebrado na palavra, nada passa da largura OK")

# 10) Cupom de ENTREGA com o MESMO endereco do cadastro: o bloco sai sem a linha "End.:" (o
#     endereco ja sai no bloco ENTREGA); Nome/CPF/Tel/E-mail ficam. Comparacao normalizada: rua +
#     numero (+ cidade quando as duas tem), sem acento, sem pontuacao, minusculas.
#     Formato real do create_public_order: delivery_address montado com "nº" + campos separados.
ENTREGA_IGUAL = dict(order_type="delivery", type="delivery",
                     delivery_address="Av. São João, nº 1250, Apto 32, Centro, Araraquara, SP, CEP 14801-000",
                     delivery_address_line1="AV SAO JOAO", delivery_number="1250",
                     delivery_complement="Apto 32", delivery_neighborhood="Centro",
                     delivery_city="Araraquara", delivery_state="SP", delivery_postal_code="14801000")
def bloco_de(ls):
    j = next(k for k, l in enumerate(ls) if l.strip() == "CADASTRO DO CLIENTE")
    fim = next(k for k in range(j + 1, len(ls)) if not ls[k].startswith(("Nome:", "CPF:", "CNPJ:", "Tel:", "E-mail:", "End.:", "  ")))
    return ls[j + 1:fim]
CORPO_SEM_END = ["Nome: Maria Fernanda Souza", f"CPF: {CPF_FMT}", "Tel: (16) 99123-4567", "E-mail: maria@email.com"]

for formato in (None, "economico", "compacto"):
    c = content_banco(customer_cpf=CPF, customer_registration=REG, **ENTREGA_IGUAL)
    o = linhas(A, c, "delivery", "delivery", formato=formato)
    assert bloco_de(o) == CORPO_SEM_END, f"entrega {formato}: {bloco_de(o)}"
    assert LINHA_NOTA not in o
    assert sum(1 for l in o if "1250" in l) == 1, f"entrega {formato}: endereco tem que sair UMA vez: {o}"
# so a frase do lado da entrega (sem campos separados) e so a frase do lado do cadastro
so_frase_entrega = content_banco(customer_registration=REG, order_type="delivery", type="delivery",
                                 delivery_address="Avenida? Não: Av. São João, nº 1250 - Centro")
assert A._chave_endereco_entrega(so_frase_entrega)[1] == "1250"
c = content_banco(customer_registration=REG, order_type="delivery", type="delivery",
                  delivery_address="Av. Sao Joao, n. 1250 - Centro - Araraquara/SP")
assert bloco_de(linhas(A, c, "delivery", "delivery")) == CORPO_SEM_END, "frase x partes"
c = content_banco(customer_registration=dict(REG, endereco_partes=None), **ENTREGA_IGUAL)
assert bloco_de(linhas(A, c, "delivery", "delivery")) == CORPO_SEM_END, "frase do cadastro x campos da entrega"

# Endereco DIFERENTE: as duas linhas (bloco com "End.:" + bloco ENTREGA)
for nome, extra in (("numero", dict(delivery_number="1251", delivery_address="Av. São João, nº 1251, Centro")),
                    ("rua", dict(delivery_address_line1="Rua das Flores", delivery_address="Rua das Flores, nº 1250, Centro")),
                    ("cidade", dict(delivery_city="Matao", delivery_address="Av. São João, nº 1250, Centro, Matao"))):
    c = content_banco(customer_cpf=CPF, customer_registration=REG, **dict(ENTREGA_IGUAL, **extra))
    corpo = bloco_de(linhas(A, c, "delivery", "delivery"))
    assert corpo[:4] == CORPO_SEM_END and corpo[4].startswith("End.: Av. São João, 1250"), f"diferente ({nome}): {corpo}"
# Sem rua/numero de um dos lados: na duvida, as duas linhas
c = content_banco(customer_registration=REG, order_type="delivery", type="delivery", delivery_address="Centro")
assert any(l.startswith("End.:") for l in bloco_de(linhas(A, c, "delivery", "delivery"))), "duvida = mantem"

# Caixa, retirada e balcao NAO mudam, mesmo com o endereco igual
for jt, pt in (("order", "receipt"), ("pickup", "pickup")):
    c = content_banco(customer_cpf=CPF, customer_registration=REG, **dict(ENTREGA_IGUAL, type="order"))
    assert any(l.startswith("End.:") for l in bloco_de(linhas(A, c, jt, pt))), f"{jt}: tem que manter o End."
c = content_banco(customer_cpf=CPF, customer_registration=REG, **dict(ENTREGA_IGUAL, order_type="counter", type="order"))
assert any(l.startswith("End.:") for l in bloco_de(linhas(A, c, "order", "receipt"))), "balcao: mantem o End."

# Papel de ponta a ponta: cupom de entrega com o endereco igual
te = papel(A, job(content_banco(customer_cpf=CPF, customer_registration=REG, **ENTREGA_IGUAL), pt="receipt", jt="delivery"), CAIXA)
txe = "\n".join(x.strip() for x in te)
assert "CADASTRO DO CLIENTE" in txe and "End.:" not in txe and f"CPF: {CPF_FMT}" in txe and "E-mail: maria@email.com" in txe, te
print("\n--- cupom de ENTREGA com o endereco do cadastro igual ao da entrega, 80 mm ---")
for x in te:
    if x.strip(): print("   |" + x)
print("10) entrega com endereco igual: bloco sem 'End.:'; diferente/duvida: as duas; caixa/retirada/balcao iguais OK")

# 11) Comparacao com a versao anterior (opcional, AGENTE_ANTERIOR)
if ANT is not None:
    for jt, pt, ot in TIPOS_CLIENTE:
        for extra in ({}, {"customer_cpf": CPF}, {"customer_cpf": CPF, "print_customer_info": False}):
            c = content_banco(order_type=ot, **extra)
            assert linhas(A, c, jt, pt) == linhas(ANT, c, jt, pt), f"{jt} {extra}: sem customer_registration tem que sair IDENTICO"
        antes = linhas(ANT, content_banco(order_type=ot, customer_cpf=CPF, customer_registration=REG), jt, pt)
        assert "CADASTRO DO CLIENTE" not in "\n".join(antes) and LINHA_NOTA in antes, f"{jt}: a anterior ignorava o bloco"
    # entrega com os campos separados do create_public_order, sem customer_registration
    for formato in (None, "economico", "compacto"):
        c = content_banco(customer_cpf=CPF, **ENTREGA_IGUAL)
        assert linhas(A, c, "delivery", "delivery", formato=formato) == linhas(ANT, c, "delivery", "delivery", formato=formato), \
            f"entrega {formato}: sem customer_registration tem que sair IDENTICO"
    ce = content_banco(customer_cpf=CPF, **ENTREGA_IGUAL)
    assert papel(A, job(ce, pt="receipt", jt="delivery"), CAIXA) == papel(ANT, job(ce, pt="receipt", jt="delivery"), CAIXA), \
        "papel da entrega sem customer_registration identico a versao anterior"
    for jt, pt in TIPOS_PRODUCAO:
        c = content_banco(customer_cpf=CPF, type=jt, customer_registration=REG)
        assert linhas(A, c, jt, pt) == linhas(ANT, c, jt, pt), f"{jt}: cozinha/bar identicos a versao anterior"
    for formato in ("economico", "compacto"):
        c = content_banco(customer_cpf=CPF, order_type="delivery")
        assert linhas(A, c, "delivery", "delivery", formato=formato) == linhas(ANT, c, "delivery", "delivery", formato=formato)
    a0 = papel(ANT, job(content_banco(customer_cpf=CPF, order_type="counter")), CAIXA)
    a1 = papel(A, job(content_banco(customer_cpf=CPF, order_type="counter")), CAIXA)
    assert a0 == a1, "papel sem customer_registration identico a versao anterior"
    print("11) comparado com a versao anterior: sem customer_registration identico (cliente, entrega com campos separados, cozinha, bar, economico, compacto, papel) OK")

print("\nCADASTRO DO CLIENTE NO CUPOM: TUDO OK")

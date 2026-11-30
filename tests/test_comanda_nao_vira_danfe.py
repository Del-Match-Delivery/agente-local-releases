# Comanda nunca vira cupom fiscal (v5.88), com o codigo REAL do agente e o papel interpretado.
# Uso: venv_build\Scripts\python.exe tests\test_comanda_nao_vira_danfe.py [caminho\agente_local.py]
#   AGENTE_ANTERIOR=<agente_local.py da v5.87> prova tambem que o teste REPRODUZ o defeito na 5.87
#   e que tudo o que nao e o defeito sai IDENTICO ao da 5.87.
#
# Caso real (Pastelaria da Amada, 30/11/2026): impressora da COZINHA soltando o DANFE completo
# (chave de acesso + QR) no lugar da comanda, em pedido lancado no caixa. Caminho:
#   1. pedido do caixa nasce 'new' -> o gatilho cria a comanda de cozinha SEM itens (roda no
#      INSERT do pedido, antes dos order_items);
#   2. o agent-unified-poll nao injeta os itens (consulta pede order_items.unit_price_cents,
#      que nao existe);
#   3. proc_job ve o content "magro" e busca o pedido no agent-get-order (ef_get_order);
#   4. a NFC-e autoriza segundos depois da venda e a resposta trazia 'fiscal';
#   5. _fmt desenhava DANFE para QUALQUER content com fiscal -> DANFE na impressora da cozinha.
# Mesmo caminho fazia o cupom comum do caixa virar um 2o DANFE.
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

A = load(SRC, "agente_sob_teste")
SIM = load(AQUI / "simular_impressao.py", "sim")
ANT = load(Path(os.environ["AGENTE_ANTERIOR"]), "agente_anterior") if os.environ.get("AGENTE_ANTERIOR") else None

OID = "a3bf7b41-3113-41bc-960d-dfa233074c36"
ITENS = [("Frango Crocante", 2800), ("Amada", 3800)]
MARCA_DANFE = "Documento Auxiliar"

# Bloco fiscal no formato do _shared/danfce-receipt.ts (buildFiscalReceiptBlock), com os dados
# do papel fotografado na loja.
FISCAL = {
    "emitente_nome": "Pastelaria da Amada", "emitente_documento": "00.000.000/0001-18",
    "emitente_ie": "123456789", "emitente_endereco": ["Alameda Paulista, 1067", "Araraquara - SP"],
    "itens": [
        {"codigo": "8f2deac7", "descricao": "Frango Crocante", "quantidade": "1", "unidade": "UN",
         "valor_unitario": "28,00", "valor_total": "28,00"},
        {"codigo": "0a6555af", "descricao": "Amada", "quantidade": "1", "unidade": "UN",
         "valor_unitario": "38,00", "valor_total": "38,00"},
    ],
    "qtde_itens": 2, "valor_total": "66,00", "acrescimos_desconto": "12,90", "valor_a_pagar": "78,90",
    "pagamentos": [{"forma": "Dinheiro", "valor": "78,90"}], "troco": None,
    "chave_acesso": "35261149272004000118650010000700841586283686",
    "chave_formatada": "3526 1149 2720 0400 0118 6500 1000 0070 8415 8628 3686",
    "url_chave": "https://www.nfce.fazenda.sp.gov.br/NFCeConsultaPublica",
    "qr_code_url": "https://www.nfce.fazenda.sp.gov.br/qrcode?p=35261149272004000118650010000700841586283686|2|1|1|abc",
    "consumidor": {"tipo": "nao_identificado"}, "entrega_endereco": None,
    "serie": 1, "numero": 7008, "data_emissao": "30/11/2026 19:47:00", "protocolo": "135260000000001",
    "data_autorizacao": "30/11/2026 19:47:03", "homologacao": False, "contingencia": None,
    "inf_ad_fisco": None, "inf_cpl": None, "valor_aproximado_tributos": None,
}

def content_gatilho(tipo):
    """content gravado por create_print_jobs_on_new_order: itens VAZIOS (pedido sem itens ainda)."""
    return {"type": tipo, "auto_print": True, "order_id": OID, "order_number": "4",
            "order_type": "pickup", "customer_name": "Valter", "customer_phone": None,
            "payment_method": "cash", "notes": None, "items": [], "subtotal_cents": 6600,
            "discount_cents": 0, "delivery_fee_cents": 0, "total_cents": 6600,
            "delivery_address": None, "created_at": "2026-11-30T22:47:00+00:00",
            "source": "pdv", "triggered_by": "trigger_on_new"}

def itens_agente():
    return [{"name": n, "quantity": 1, "unit_price_cents": p, "notes": None, "addons": []}
            for n, p in ITENS]

def pedido_get_order(fiscal):
    """Resposta do agent-get-order: orders.* + order_items + items + fiscal."""
    return {"id": OID, "order_number": 4, "order_type": "pickup", "customer_name": "Valter",
            "customer_phone": None, "payment_method": "cash", "notes": None,
            "subtotal_cents": 6600, "discount_cents": 0, "delivery_fee_cents": 0, "total_cents": 6600,
            "created_at": "2026-11-30T22:47:00+00:00",
            "order_items": [{"name_snapshot": n, "quantity": 1, "price_cents_snapshot": p,
                             "notes": None, "addons_json": None} for n, p in ITENS],
            "items": itens_agente(),
            "fiscal": copy.deepcopy(fiscal) if fiscal else None}

CAIXA = {"nome": "Caixa", "area": "caixa", "printer_type": "receipt", "tipo": "comum_win32",
         "nome_impressora": "CAIXA", "colunas": 48}
COZINHA = {"nome": "Cozinha", "area": "cozinha", "printer_type": "kitchen", "tipo": "comum_win32",
           "nome_impressora": "COZINHA", "colunas": 48}

def job(content, pt, jt):
    return {"id": f"job-{pt}-{jt}", "order_id": OID, "printer_type": pt, "job_type": jt, "copies": 1,
            "created_at": "2026-11-30T22:47:00+00:00", "content": content}

def imprimir(mod, j, get_order=None):
    """proc_job REAL com as impressoras da Amada. Devolve [(impressora, bytes, texto)], buscas."""
    enviados, buscas = [], []
    def fake(imp, d):
        sufixo = mod._escpos_sufixo() if hasattr(mod, "_escpos_sufixo") else b"\n\n\n\n\n\x1b\x64\x05\x1d\x56\x00"
        p = d if isinstance(d, bytes) else (mod._escpos_cp() + mod._escpos_font_prefix()
                                            + mod._substituir_marcadores_escpos(d) + sufixo)
        enviados.append((imp.get("nome_impressora"), p)); return {"ok": True}
    def fake_get(oid):
        buscas.append(oid); return copy.deepcopy(get_order) if get_order else None
    mod._imprimir_com_roteamento = fake; mod.ef_get_order = fake_get
    mod.ef_update_job = lambda *a, **k: True; mod._post = lambda *a, **k: ({}, 200)
    mod.cfg["impressoras"] = [dict(CAIXA), dict(COZINHA)]; mod.cfg["font_size"] = 0
    mod.cfg["restaurant_name"] = "ComprouTai"; mod._print_barcode_servidor = None
    mod.cfg.pop("paper_width_cols", None); mod.cfg.pop("codepage", None)
    mod._jobs_em_proc.discard(j["id"]) if hasattr(mod, "_jobs_em_proc") else None
    with contextlib.redirect_stdout(io.StringIO()):
        mod.proc_job(copy.deepcopy(j))
    saida = []
    for nome, payload in enviados:
        ls, _ = SIM.interpretar(payload, 48, "normal")
        saida.append((nome, payload, "\n".join(l["texto"] for l in ls if l["tipo"] == "texto")))
    return saida, buscas

def e_danfe(texto):
    return MARCA_DANFE in texto

# 1) Reimpressao pelo historico: so a linha de cupom fiscal pede a nota ao servidor
assert A._reimpressao_e_cupom_fiscal({"job_type": "fiscal"}) is True
assert A._reimpressao_e_cupom_fiscal({"job_type": "DANFCE "}) is True
for jt in ("kitchen", "bar", "order", "receipt", "", None):
    assert A._reimpressao_e_cupom_fiscal({"job_type": jt}) is False, jt
assert A._reimpressao_e_cupom_fiscal({}) is False, "linha sem job_type (versao anterior) nao e fiscal"
assert A._reimpressao_e_cupom_fiscal(None) is False
assert A._corpo_busca_reimpressao({"order_id": OID, "job_type": "fiscal"}) == {"order_id": OID, "include_fiscal": True}
assert A._corpo_busca_reimpressao({"order_id": OID, "job_type": "kitchen"}) == {"order_id": OID}
assert A._corpo_busca_reimpressao({"order_id": OID}) == {"order_id": OID}
print("1) reimpressao: include_fiscal so na linha de cupom fiscal OK")

# 2) _fmt direto: comanda de setor com bloco fiscal sai COMANDA (texto), nunca DANFE (bytes)
com_fiscal = dict(content_gatilho("kitchen"), items=itens_agente(), fiscal=copy.deepcopy(FISCAL))
for jt, pt in (("kitchen", "kitchen"), ("bar", "bar")):
    with contextlib.redirect_stdout(io.StringIO()):
        out = A._fmt(copy.deepcopy(dict(com_fiscal, type=jt)), jt, pt)
    assert isinstance(out, str), f"{jt}: comanda virou DANFE (bytes)"
    assert "Frango Crocante" in out and MARCA_DANFE not in out, out
# comanda de pronta entrega: job de caixa (receipt) com layout de setor (type bar)
with contextlib.redirect_stdout(io.StringIO()):
    out = A._fmt(copy.deepcopy(dict(com_fiscal, type="bar")), "pronta_entrega", "receipt")
assert isinstance(out, str) and MARCA_DANFE not in out, "pronta entrega virou DANFE"
# cupom do caixa com o bloco carimbado pelo SERVIDOR continua DANFE (print-job-create)
for jt in ("fiscal", "order"):
    with contextlib.redirect_stdout(io.StringIO()):
        out = A._fmt(copy.deepcopy(dict(com_fiscal, type="order")), jt, "receipt")
    assert isinstance(out, bytes), f"{jt}/receipt com fiscal do servidor deixou de ser DANFE"
    if ANT:
        with contextlib.redirect_stdout(io.StringIO()):
            out_ant = ANT._fmt(copy.deepcopy(dict(com_fiscal, type="order")), jt, "receipt")
        assert out == out_ant, f"{jt}: DANFE do caixa mudou em relacao a 5.87"
print("2) _fmt: comanda de cozinha/bar/pronta entrega nunca DANFE; caixa com fiscal do servidor = DANFE OK")

# 3) O CASO DA LOJA: comanda sem itens + busca do pedido com NFC-e ja autorizada (servidor antigo)
saida, buscas = imprimir(A, job(content_gatilho("kitchen"), "kitchen", "kitchen"), pedido_get_order(FISCAL))
assert buscas == [OID], f"a comanda sem itens tem que buscar o pedido: {buscas}"
assert [s[0] for s in saida] == ["COZINHA"], f"comanda fora da cozinha: {[s[0] for s in saida]}"
assert not e_danfe(saida[0][2]), f"COMANDA VIROU DANFE:\n{saida[0][2]}"
assert "Frango Crocante" in saida[0][2] and "Amada" in saida[0][2], saida[0][2]
if ANT:
    s_ant, _ = imprimir(ANT, job(content_gatilho("kitchen"), "kitchen", "kitchen"), pedido_get_order(FISCAL))
    assert [s[0] for s in s_ant] == ["COZINHA"] and e_danfe(s_ant[0][2]), \
        "o teste nao reproduz o defeito da 5.87 (DANFE na cozinha)"
    # Sem o bloco fiscal na busca, a comanda da 5.88 e byte a byte a da 5.87.
    s_ant_ok, _ = imprimir(ANT, job(content_gatilho("kitchen"), "kitchen", "kitchen"), pedido_get_order(None))
    assert saida[0][1] == s_ant_ok[0][1], "a comanda mudou alem de deixar de ser DANFE"
print("3) comanda sem itens + busca com NFC-e autorizada: sai COMANDA na cozinha"
      + (" (5.87: DANFE na cozinha)" if ANT else "") + " OK")

# 4) Servidor novo (agent-get-order sem include_fiscal -> fiscal null): comanda igual
saida2, _ = imprimir(A, job(content_gatilho("kitchen"), "kitchen", "kitchen"), pedido_get_order(None))
assert [s[0] for s in saida2] == ["COZINHA"] and saida2[0][1] == saida[0][1], \
    "comanda com servidor novo diferente da comanda com servidor antigo"
print("4) servidor novo (sem bloco fiscal na busca): mesma comanda OK")

# 5) Cupom comum do caixa sem itens + busca com NFC-e: continua cupom COMUM (o DANFE e o job fiscal)
saida, _ = imprimir(A, job(content_gatilho("order"), "receipt", "order"), pedido_get_order(FISCAL))
assert [s[0] for s in saida] == ["CAIXA"], [s[0] for s in saida]
assert not e_danfe(saida[0][2]) and "Frango Crocante" in saida[0][2], saida[0][2]
if ANT:
    s_ant, _ = imprimir(ANT, job(content_gatilho("order"), "receipt", "order"), pedido_get_order(FISCAL))
    assert e_danfe(s_ant[0][2]), "o teste nao reproduz o 2o DANFE da 5.87"
    s_ant_ok, _ = imprimir(ANT, job(content_gatilho("order"), "receipt", "order"), pedido_get_order(None))
    assert saida[0][1] == s_ant_ok[0][1], "o cupom comum mudou alem de deixar de ser DANFE"
print("5) cupom comum sem itens + busca com NFC-e: sai cupom comum no caixa OK")

# 6) O job fiscal de verdade (print-job-create mode fiscal) continua DANFE, no CAIXA, sem busca
fiscal_job = dict(content_gatilho("order"), items=itens_agente(), fiscal=copy.deepcopy(FISCAL),
                  triggered_by="nfce_authorized")
saida, buscas = imprimir(A, job(fiscal_job, "receipt", "fiscal"))
assert buscas == [], f"o job fiscal nao busca o pedido: {buscas}"
assert [s[0] for s in saida] == ["CAIXA"] and e_danfe(saida[0][2]), saida
assert "3526 1149 2720 0400 0118" in saida[0][2], "chave de acesso fora do DANFE"
if ANT:
    s_ant, _ = imprimir(ANT, job(fiscal_job, "receipt", "fiscal"))
    assert saida[0][1] == s_ant[0][1], "o DANFE mudou em relacao a 5.87"
print("6) job fiscal: DANFE no caixa, identico a 5.87 OK")

# 7) Comanda que ja chega com itens (sem busca): identica a 5.87
rica = dict(content_gatilho("kitchen"), items=itens_agente())
saida, buscas = imprimir(A, job(rica, "kitchen", "kitchen"))
assert buscas == [] and [s[0] for s in saida] == ["COZINHA"] and not e_danfe(saida[0][2])
if ANT:
    s_ant, _ = imprimir(ANT, job(rica, "kitchen", "kitchen"))
    assert saida[0][1] == s_ant[0][1], "comanda com itens mudou em relacao a 5.87"
print("7) comanda com itens: identica a 5.87 OK")

# 8) Historico guarda o job_type (a reimpressao usa para decidir se pede a nota)
A._stats["historico"].clear()
imprimir(A, job(fiscal_job, "receipt", "fiscal"))
imprimir(A, job(rica, "kitchen", "kitchen"))
tipos = [(h.get("tipo"), h.get("job_type")) for h in A._stats["historico"]]
assert tipos == [("kitchen", "kitchen"), ("receipt", "fiscal")], tipos
assert A._corpo_busca_reimpressao(A._stats["historico"][1]).get("include_fiscal") is True
assert "include_fiscal" not in A._corpo_busca_reimpressao(A._stats["historico"][0])
print("8) historico com job_type; reimpressao da comanda nao pede a nota OK")

print("COMANDA NUNCA VIRA DANFE: TUDO OK")

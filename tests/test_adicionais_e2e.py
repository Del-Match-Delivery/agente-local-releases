# Adicionais da comanda (v5.90) PONTA A PONTA: config gravada no disco -> agente sobe lendo o
# config.json -> proc_job com os 3 formatos de job do servidor -> bytes que iriam para cada
# impressora -> interpretados pelo simulador independente do tests/simular_impressao.py.
# Uso: venv_build\Scripts\python.exe tests\test_adicionais_e2e.py
#
# Prova o que o teste de formatacao (test_adicionais_comanda.py) nao prova:
#   1. o ajuste salvo sobrevive ao reinicio (config.json lido no boot);
#   2. job real (agent-unified-poll legado com addons_json, novo achatado e agent-jobs aninhado)
#      chega na impressora com os adicionais em Media + negrito;
#   3. impressora com fonte propria Grande (caminho bytes) e papel de 58 mm tambem;
#   4. o cupom do CAIXA do mesmo pedido nao muda; nenhum aviso do simulador (largura, acento).
import importlib.util, sys, io, os, contextlib, tempfile, copy, json
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
LAD = tempfile.mkdtemp(prefix="agente_e2e_adicionais_")
os.environ["LOCALAPPDATA"] = LAD
DADOS = Path(LAD) / "AgenteLocalMIA"; DADOS.mkdir(parents=True, exist_ok=True)

IMPRESSORAS = [
    {"nome": "Cozinha 80mm", "area": "cozinha", "printer_type": "kitchen", "tipo": "comum_win32",
     "nome_impressora": "COZ80", "colunas": 48},
    {"nome": "Cozinha 58mm fonte Grande", "area": "cozinha", "printer_type": "kitchen", "tipo": "comum_win32",
     "nome_impressora": "COZ58", "colunas": 32, "font_size": 2},
    {"nome": "Caixa 80mm", "area": "caixa", "printer_type": "receipt", "tipo": "comum_win32",
     "nome_impressora": "CAIXA", "colunas": 48},
]
# 1. o que a aba Impressao grava (Adicionais = Media, negrito ligado; nome do produto Media como a loja da foto)
(DADOS / "config.json").write_text(json.dumps({
    "token": "", "restaurant_id": "", "restaurant_name": "Pastelaria",
    "fonte_nome_produto": 1, "fonte_adicionais": 1, "negrito_adicionais": True,
    "impressoras": IMPRESSORAS}, ensure_ascii=False), encoding="utf-8")

def load(path, name):
    spec = importlib.util.spec_from_file_location(name, str(path))
    m = importlib.util.module_from_spec(spec)
    with contextlib.redirect_stdout(io.StringIO()):
        spec.loader.exec_module(m)
    return m

A = load(RAIZ / "agente_local.py", "agente_e2e")
SIM = load(RAIZ / "tests" / "simular_impressao.py", "simulador_independente")
assert A.cfg.get("fonte_adicionais") == 1 and A.cfg.get("negrito_adicionais") is True, A.cfg
assert A._fonte_adicionais() == 1 and A._negrito_adicionais()
print("OK 1: ajuste lido do config.json no boot (sobrevive ao reinicio)")

def capturar(job):
    enviados = []
    def fake(imp, dados):
        if isinstance(dados, str):   # mesmo caminho do _imprimir_raw
            payload = A._escpos_cp() + A._escpos_font_prefix() + A._substituir_marcadores_escpos(dados) + A._escpos_sufixo()
        else:
            payload = dados
        enviados.append((imp, payload))
        return {"ok": True}
    A._imprimir_com_roteamento = fake
    A.ef_update_job = lambda *a, **k: True
    A.ef_get_order = lambda *a, **k: None
    A._post = lambda *a, **k: ({}, 200)
    with contextlib.redirect_stdout(io.StringIO()):
        A.proc_job(copy.deepcopy(job))
    return enviados

CRIADO = "2026-12-28T13:04:00.000+00:00"
ADDS = ("Carne", "Queijo", "Alho Poró")
JOBS = {
    "A) agent-unified-poll (items/addons_json)": {
        "id": "e2e-a", "printer_type": "kitchen", "job_type": "kitchen", "copies": 1, "created_at": CRIADO,
        "content": {"numero": 1, "order_type": "counter", "created_at": CRIADO,
                    "items": [{"name": "Monte seu pastel 3 recheios", "quantity": 1, "price_cents": 1800,
                               "addons_json": [{"name": n, "price": 0} for n in ADDS]},
                              {"name": "Agua Com Gás", "quantity": 1, "price_cents": 500}]}},
    "B) novo achatado (itens/adicionais)": {
        "id": "e2e-b", "printer_type": "kitchen", "job_type": "kitchen", "copies": 1, "created_at": CRIADO,
        "content": {"numero": 1, "order_type": "counter", "created_at": CRIADO,
                    "itens": [{"nome": "Monte seu pastel 3 recheios", "quantidade": 1, "preco_cents": 1800,
                               "adicionais": [{"nome": n, "preco_cents": 0} for n in ADDS],
                               "observacao": "bem passado"},
                              {"nome": "Agua Com Gás", "quantidade": 1, "preco_cents": 500}]}},
    "C) agent-jobs aninhado (pedido no raiz)": {
        "id": "e2e-c", "printer_type": "kitchen", "job_type": "kitchen", "copies": 1, "created_at": CRIADO,
        "pedido": {"numero": 1, "order_type": "counter", "created_at": CRIADO,
                   "itens": [{"nome": "Monte seu pastel 3 recheios", "quantidade": 1, "preco_cents": 1800,
                              "adicionais": [{"nome": n} for n in ADDS]},
                             {"nome": "Agua Com Gás", "quantidade": 1, "preco_cents": 500}]}},
}

n_ok = 0
for titulo, job in JOBS.items():
    env = capturar(job)
    nomes = sorted(i["nome_impressora"] for i, _ in env)
    assert nomes == ["COZ58", "COZ80"], f"{titulo}: comanda foi para {nomes}"
    for imp, payload in env:
        cols = imp["colunas"]
        linhas, avisos = SIM.interpretar(payload, cols)
        assert not avisos, f"{titulo} {imp['nome']}: {avisos}"
        tx = [l for l in linhas if l.get("tipo") == "texto" and l["texto"].strip()]
        adds = [l for l in tx if l["texto"].strip().startswith("+ ")]
        assert [l["texto"].strip() for l in adds] == [f"+ {n}" for n in ADDS], (titulo, imp["nome"], [l["texto"] for l in tx])
        for l in adds:
            assert (l["largura"], l["altura"], l["negrito"]) == (1, 2, True), \
                f"{titulo} {imp['nome']}: adicional saiu {l['largura']}x{l['altura']} negrito={l['negrito']}: {l['texto']!r}"
        k = tx.index(adds[-1])
        depois = tx[k + 1]
        assert (depois["largura"], depois["altura"], depois["negrito"]) == (1, 1, False), \
            f"{titulo} {imp['nome']}: depois do adicional ficou {depois}"
        for l in tx:
            if l["texto"].strip().startswith((">>", "....", "Hora:")):
                assert (l["altura"], l["negrito"]) == (1, False), f"{titulo} {imp['nome']}: vazou para {l}"
        nome = next(l for l in tx if "Monte" in l["texto"])   # em 58 mm Grande o nome quebra em 2 linhas
        esperado = (2, 2) if imp.get("font_size") == 2 else (1, 2)   # 58 mm com fonte Grande / nome Media
        assert (nome["largura"], nome["altura"]) == esperado, f"{titulo} {imp['nome']}: nome {nome}"
        n_ok += 1
print(f"OK 2/3: {n_ok} comandas (3 formatos de job x 2 impressoras, 80 mm normal e 58 mm Grande) com "
      f"'+ Carne / + Queijo / + Alho Poró' em Media + negrito e o resto no tamanho certo, sem aviso do simulador")

# 4. cupom do CAIXA do mesmo pedido: identico com e sem o ajuste
cx = dict(JOBS["B) novo achatado (itens/adicionais)"], id="e2e-cx", printer_type="receipt", job_type="order")
cx["content"] = dict(cx["content"], subtotal_cents=2300, total_cents=2300, payment_method="cash")
com = [(i["nome_impressora"], p) for i, p in capturar(cx)]
for k in ("fonte_adicionais", "negrito_adicionais"): A.cfg.pop(k)
sem = [(i["nome_impressora"], p) for i, p in capturar(cx)]
assert com == sem and [n for n, _ in com] == ["CAIXA"], "cupom do caixa mudou com o ajuste da comanda"
print("OK 4: cupom do caixa do mesmo pedido sai identico com e sem o ajuste")
print("\nADICIONAIS PONTA A PONTA: TUDO OK")

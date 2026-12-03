# Check da esteira "Exe do manifesto ja publicado" (.github/scripts/checar_manifesto_publicado.py).
# Uso: python tests\test_checar_manifesto.py            # casos simulados (sem rede)
#      python tests\test_checar_manifesto.py --ao-vivo  # + contra o GitHub de verdade (usa `gh auth token`)
import importlib.util, io, json, os, subprocess, sys, tempfile, urllib.error
from contextlib import redirect_stdout
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
SCRIPT = RAIZ / ".github" / "scripts" / "checar_manifesto_publicado.py"
spec = importlib.util.spec_from_file_location("checar_manifesto", str(SCRIPT))
C = importlib.util.module_from_spec(spec)
spec.loader.exec_module(C)

REPO = "Del-Match-Delivery/agente-local-releases"
URL = f"https://github.com/{REPO}/releases/download/v9.99/AgenteLocal.exe"
BOM = {"name": "AgenteLocal.exe", "size": 20_367_627, "state": "uploaded", "digest": "sha256:" + "ab" * 32}


def buscar_com(releases):
    def buscar(caminho, token):
        tag = caminho.rsplit("/", 1)[1]
        if tag not in releases:
            raise urllib.error.HTTPError(caminho, 404, "Not Found", {}, None)
        return releases[tag]
    return buscar


def manifesto(url=URL, latest=URL):
    return {"version": "5.77", "url": url, "latest_version": "9.99", "latest_url": latest}


def publico_simulado(url):
    pass


def conferir_simulado(info, repo, **kwargs):
    kwargs.setdefault("verificar", publico_simulado)
    return C.conferir(info, repo, **kwargs)


# 1) release publicada com o exe: passa
p, ok = conferir_simulado(manifesto(), REPO, buscar=buscar_com({"v9.99": {"assets": [BOM]}}))
assert p == [] and len(ok) == 1, (p, ok)   # url e latest_url iguais: confere uma vez so
print("1) release publicada com o exe: passa OK")

# 2) o caso de 01/12: release nao existe (ou rascunho, que a API tambem nao devolve por tag)
p, ok = conferir_simulado(manifesto(), REPO, buscar=buscar_com({}))
assert len(p) == 1 and "v9.99 nao existe" in p[0] and "ANTES do merge" in p[0], p
print("2) release inexistente/rascunho: reprova com a instrucao de publicar antes OK")

# 3) url e latest_url diferentes: os dois precisam existir
velha = f"https://github.com/{REPO}/releases/download/v9.98/AgenteLocal.exe"
p, ok = conferir_simulado(manifesto(url=velha), REPO, buscar=buscar_com({"v9.99": {"assets": [BOM]}}))
assert len(p) == 1 and "v9.98" in p[0] and len(ok) == 1, (p, ok)
print("3) url e latest_url diferentes: confere os dois OK")

# 4) release sem o asset, asset pequeno, sem sha256
for assets, trecho in (([{"name": "Outro.exe", "size": 9e6, "digest": "sha256:x"}], "nao tem o asset"),
                       ([dict(BOM, size=1000)], "pequeno demais"),
                       ([dict(BOM, digest=None)], "sha256")):
    p, _ = conferir_simulado(manifesto(), REPO, buscar=buscar_com({"v9.99": {"assets": assets}}))
    assert len(p) == 1 and trecho in p[0], (trecho, p)
print("4) sem o asset / pequeno demais / sem sha256: reprova OK")

# 5) endereco fora das releases do repositorio (o espelho recusaria)
for u in ("https://agente.delmatch.com.br/releases/v9.99/AgenteLocal.exe",
          "https://github.com/outro/repo/releases/download/v9.99/AgenteLocal.exe"):
    p, _ = conferir_simulado(manifesto(url=u, latest=u), REPO, buscar=buscar_com({"v9.99": {"assets": [BOM]}}))
    assert len(p) == 1 and "nao e asset de release" in p[0], p
p, _ = conferir_simulado({"version": "5.77"}, REPO, buscar=buscar_com({}))
assert p == ["version.json sem url/latest_url"], p
print("5) endereco de fora / manifesto sem url: reprova OK")

# 6) erro da API que nao e 404 nao vira "aprovado": sobe
def quebra(caminho, token):
    raise urllib.error.HTTPError(caminho, 500, "erro", {}, None)
try:
    conferir_simulado(manifesto(), REPO, buscar=quebra)
    raise AssertionError("deveria propagar o 500")
except urllib.error.HTTPError as e:
    assert e.code == 500
print("6) API fora do ar: o check falha em vez de aprovar OK")


# 7) main() de ponta a ponta: exit 1 na main, exit 0 com aviso na staging (sem rede: buscar trocado)
def rodar_main(base, info, releases):
    d = Path(tempfile.mkdtemp(prefix="esteira_"))
    if info is not None:
        (d / "version.json").write_text("﻿" + json.dumps(info), encoding="utf-8")   # com BOM, como o Bloco de Notas grava
    antes, orig, verificar_orig = os.getcwd(), C.api_github, C.verificar_download
    os.environ.update(BASE=base, REPO=REPO)
    C.api_github = buscar_com(releases)
    C.verificar_download = publico_simulado
    out = io.StringIO()
    try:
        os.chdir(d)
        with redirect_stdout(out):
            rc = C.main()
    finally:
        os.chdir(antes)
        C.api_github = orig
        C.verificar_download = verificar_orig
    return rc, out.getvalue()


rc, out = rodar_main("main", manifesto(), {})
assert rc == 1 and "::error file=version.json::" in out, out
rc, out = rodar_main("staging", manifesto(), {})
assert rc == 0 and "::warning file=version.json::" in out and "so aviso" in out, out
rc, out = rodar_main("main", manifesto(), {"v9.99": {"assets": [BOM]}})
assert rc == 0 and "ok: v9.99/AgenteLocal.exe" in out, out
print("7) main reprova (exit 1), staging so avisa, publicado passa OK")

# Rascunho visível ao token, asset em upload e digest malformado.
for release, trecho in (
    ({"draft": True, "assets": [BOM]}, "rascunho"),
    ({"assets": [dict(BOM, state="new")]}, "enviado"),
    ({"assets": [dict(BOM, digest="sha256:abc")]}, "sha256"),
):
    p, ok = conferir_simulado(manifesto(), REPO, buscar=buscar_com({"v9.99": release}))
    assert len(p) == 1 and trecho in p[0] and not ok, (p, ok)


def download_404(url):
    raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)


p, ok = conferir_simulado(
    manifesto(), REPO, buscar=buscar_com({"v9.99": {"assets": [BOM]}}), verificar=download_404,
)
assert len(p) == 1 and "download público falhou" in p[0] and not ok, (p, ok)
assert rodar_main("main", None, {})[0] == 1
assert rodar_main("staging", None, {})[0] == 0
print("Regressões de rascunho, download público e manifesto ausente: OK")

# 8) ao vivo: o manifesto de hoje passa; o de 01/12 (v5.89 sem release) teria sido barrado
if "--ao-vivo" in sys.argv:
    token = subprocess.run(["gh", "auth", "token"], capture_output=True, text=True).stdout.strip()
    atual = json.loads(subprocess.run(["gh", "api", f"repos/{REPO}/contents/version.json?ref=main", "-H",
                                       "Accept: application/vnd.github.raw"], capture_output=True, text=True).stdout)
    p, ok = C.conferir(atual, REPO, token)
    assert p == [] and ok, (p, ok)
    print(f"8a) ao vivo: manifesto atual da main ({atual['latest_version']}) passa: {ok[0]}")
    falso = dict(atual, latest_url=f"https://github.com/{REPO}/releases/download/v5.99/AgenteLocal.exe",
                 url=f"https://github.com/{REPO}/releases/download/v5.99/AgenteLocal.exe")
    p, _ = C.conferir(falso, REPO, token)
    assert len(p) == 1 and "v5.99 nao existe" in p[0], p
    print("8b) ao vivo: manifesto apontando para release inexistente e barrado OK")

print("\nCHECK DO MANIFESTO PUBLICADO: TUDO OK")

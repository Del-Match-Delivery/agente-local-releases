#!/usr/bin/env python3
"""Confere, ANTES do merge, que cada exe que o version.json aponta ja esta publicado.

Chamado pelo passo "Exe do manifesto ja publicado" da esteira (.github/workflows/esteira.yml),
no merge virtual do PR. So biblioteca padrao.

POR QUE EXISTE: em 30/11 e 01/12/2026 a v5.88 e a v5.89 entraram na main com o version.json
apontando para releases que nunca foram criadas. Por 3 dias o instalador do painel parou no
"Baixar o agente" (404), os agentes 5.78-5.82 gastaram as tentativas de update no 404 e o
espelho (deploy-prod.yml) falhou DEPOIS do merge, deixando as lojas 5.83+ presas na 5.87.
Este check faz antes do merge a mesma conferencia que o deploy/espelhar.py faz depois:
endereco de release deste repositorio, release publicada (rascunho nao conta), asset com o
nome certo, tamanho de agente de verdade e sha256 informado pelo GitHub (o espelho exige).

    BASE=main REPO=dono/repo GH_TOKEN=... python3 .github/scripts/checar_manifesto_publicado.py

BASE=main reprova (exit 1); qualquer outra base so avisa: a release pode ser criada entre a
staging e a main, e e o merge na main que muda a versao das lojas.
"""
import json
import os
import re
import sys
import urllib.error
import urllib.request

# Mesmo piso do build-agente.yml e do deploy/espelhar.py: onefile com tkinter, PIL e pywin32.
TAMANHO_MIN = 8_000_000


def padrao_url(repo):
    # Mesma regra do deploy/espelhar.py (PADRAO_URL): so asset de release deste repositorio.
    return re.compile(
        r"^https://github\.com/" + re.escape(repo) + r"/releases/download/"
        r"(?P<tag>[A-Za-z0-9._-]+)/(?P<nome>[A-Za-z0-9._-]+\.exe)$"
    )


def api_github(caminho, token):
    req = urllib.request.Request(
        f"https://api.github.com/{caminho}",
        headers={"Accept": "application/vnd.github+json", "User-Agent": "esteira-agente-local"},
    )
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


def conferir(info, repo, token=None, buscar=api_github):
    """Devolve (problemas, conferidos). `buscar` e trocado nos testes."""
    problemas, conferidos = [], []
    urls = sorted({info.get(k) for k in ("url", "latest_url") if info.get(k)})
    if not urls:
        return ["version.json sem url/latest_url"], conferidos
    padrao = padrao_url(repo)
    for url in urls:
        m = padrao.match(url)
        if not m:
            problemas.append(f"{url} nao e asset de release de {repo}: o espelho recusa qualquer outro endereco.")
            continue
        tag, nome = m["tag"], m["nome"]
        try:
            rel = buscar(f"repos/{repo}/releases/tags/{tag}", token)
        except urllib.error.HTTPError as e:
            if e.code != 404:
                raise
            problemas.append(
                f"a release {tag} nao existe (ou ainda e rascunho). Publique a release com {nome} "
                f"ANTES do merge e rode este check de novo (Re-run jobs).")
            continue
        asset = next((a for a in rel.get("assets") or [] if a.get("name") == nome), None)
        if asset is None:
            problemas.append(f"a release {tag} existe, mas nao tem o asset {nome}.")
            continue
        tamanho = int(asset.get("size") or 0)
        if tamanho < TAMANHO_MIN:
            problemas.append(f"{tag}/{nome} tem {tamanho} bytes: pequeno demais para ser o agente.")
            continue
        digest = str(asset.get("digest") or "")
        if not digest.startswith("sha256:"):
            problemas.append(f"{tag}/{nome}: o GitHub nao informou o sha256 do asset, e o espelho exige.")
            continue
        conferidos.append(f"{tag}/{nome} ({tamanho} bytes, {digest[:19]}...)")
    return problemas, conferidos


def main():
    base = os.environ.get("BASE", "main")
    repo = os.environ.get("REPO") or "Del-Match-Delivery/agente-local-releases"
    with open("version.json", encoding="utf-8-sig") as f:
        info = json.load(f)
    problemas, conferidos = conferir(info, repo, os.environ.get("GH_TOKEN"), buscar=api_github)
    for c in conferidos:
        print(f"ok: {c}")
    nivel = "error" if base == "main" else "warning"
    for p in problemas:
        print(f"::{nivel} file=version.json::{p}")
    if problemas and nivel == "error":
        return 1
    if problemas:
        print(f"PR para {base}: so aviso. Na main isto reprova o merge.")
    else:
        print("todos os exe do manifesto estao publicados")
    return 0


if __name__ == "__main__":
    sys.exit(main())

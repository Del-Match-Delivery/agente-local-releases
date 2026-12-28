# Testes do Agente Local

Rodar sempre com o Python do build (`venv_build`), a partir da pasta do projeto:

```
venv_build\Scripts\python.exe tests\test_eleicao.py     # eleicao de instancia unica + alvo do update (funcoes puras)
venv_build\Scripts\python.exe tests\test_agendado.py    # destaque AGENDADO, largura do papel, EAN-13, bytes ESC/POS
venv_build\Scripts\python.exe tests\test_sku_no_cupom.py   # SKU no cupom (v5.84), papel interpretado; AGENTE_ANTERIOR=<v5.83> compara
venv_build\Scripts\python.exe tests\test_hora.py        # Data/Hora em horario de Brasilia
venv_build\Scripts\python.exe tests\test_codepage.py    # acentos por impressora, modo ascii, pagina de teste, proc_job com 2 impressoras
venv_build\Scripts\python.exe tests\test_ui_config.py   # tela Configuracoes REAL (abre por instantes): Acentos, Aplicar, Testar acentos, Conectar
venv_build\Scripts\python.exe tests\test_ajustes_cupom.py  # v5.87: negrito so obs, valores de mercado, nome do produto, formato delivery, loja na comanda; AGENTE_ANTERIOR=<v5.86> compara byte a byte
venv_build\Scripts\python.exe tests\test_comanda_nao_vira_danfe.py  # v5.88: comanda nunca vira DANFE (proc_job real, caixa + cozinha); AGENTE_ANTERIOR=<v5.87> reproduz o defeito e compara byte a byte
venv_build\Scripts\python.exe tests\test_adicionais_comanda.py  # v5.90: adicionais da comanda em Media/Grande e negrito; AGENTE_ANTERIOR=<v5.89> compara byte a byte (comanda sem o ajuste e cupom do cliente sempre)
venv_build\Scripts\python.exe tests\test_adicionais_e2e.py  # v5.90: ponta a ponta (config.json no boot -> proc_job com os 3 formatos de job -> bytes de cada impressora no simulador)
venv_build\Scripts\python.exe tests\test_checar_manifesto.py --ao-vivo  # check da esteira: exe do version.json publicado antes do merge na main
venv_build\Scripts\python.exe tests\test_instalador.py      # instalador: codigo CT, pastas, config, certificado (windows/truststore/certifi), codigo pendente, reserva do download
venv_build\Scripts\python.exe tests\test_instalador_e2e.py  # instalador de verdade contra servidor local, cenarios A-L (abre janelas por instantes)
powershell -NoProfile -ExecutionPolicy Bypass -File tests\runtime_test.ps1 -Dist dist_5.80
```

`runtime_test.ps1` executa o exe de verdade em ambiente isolado (LOCALAPPDATA de teste em
`tests\_la_teste`), simula o clique do lojista com o agente ja rodando e restaura a chave Run e o
atalho de Startup originais no fim. Nao toca na instancia de desenvolvimento da maquina. Abre
janelas do agente de teste por ~90 s: avise quem estiver usando a maquina.

Com o Smart App Control do Windows 11 ligado, um exe recem-compilado (sem assinatura) pode ser
bloqueado por alguns minutos ("Uma politica de Controle de Aplicativo bloqueou este arquivo").
Veja o motivo em `Microsoft-Windows-CodeIntegrity/Operational` (eventos 3033/3077).

Receita do build de release (ver build.py: `--runtime-tmpdir` e `--windowed` sao obrigatorios):

```
venv_build\Scripts\python.exe -c "import build,subprocess,sys; sys.exit(subprocess.run(build.BASE+['--onefile','--windowed','--distpath','dist_5.80','--workpath','build_5.80','--specpath','build_5.80',build.MAIN_SCRIPT]).returncode)"
```

Publicacao: `publicar_release.ps1 -Chave AGLR-N` (le `latest_version` do version.json, exige
`release_<versao>\AgenteLocal.exe`, `notes.md`, `AgenteLocal.exe.sha256` do build testado e
`base.sha` = blob do agente_local.py da develop sobre o qual o merge foi feito). Cria a release e
abre PR para a develop; os tech-leads promovem develop -> staging -> main.

A release tem que estar PUBLICADA antes do PR staging -> main: o `validate` da esteira reprova o
merge na main se algum exe do version.json nao existir (v5.88/v5.89, 30/11-03/12/2026: 3 dias de
instalador em 404). Publicou depois de abrir o PR? Rode o check de novo (Re-run jobs).

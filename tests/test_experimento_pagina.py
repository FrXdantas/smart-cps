"""rv. 2.12: página Experimento (resumo da saída do modo em lote) e modo B/C do reparo na tela."""

import csv
import io
import zipfile

import pytest
from fastapi.testclient import TestClient

from smart_jbmc.api.repair import RepairRequest
from smart_jbmc.core.experimento import analisar_zip
from smart_jbmc.core.repair.loop import CEX_MODES

COLS_A = ["conjunto", "arquivo", "gabarito", "cwe_esperada", "status", "bug", "cwe_id", "tempo_s", "estrito"]
COLS_R = ["conjunto", "braco", "arquivo", "bug", "status", "iteracoes", "veredictos", "tokens", "ms_modelo",
          "tempo_s", "patch"]


def _csv(cols, linhas):
    f = io.StringIO()
    w = csv.DictWriter(f, fieldnames=cols)
    w.writeheader()
    for l in linhas:
        w.writerow({c: l.get(c, "") for c in cols})
    return f.getvalue()


def _zip(extra_nivel=True, malicioso=False):
    pre = "saida/" if extra_nivel else ""
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr(pre + "A1_alcancabilidade/A.csv", _csv(COLS_A, [
            {"arquivo": "com_bug/x.c", "gabarito": "com_bug", "status": "BUG", "tempo_s": "2", "estrito": "TP"},
            {"arquivo": "com_bug/y.c", "gabarito": "com_bug", "status": "BUG", "tempo_s": "4", "estrito": "TP"},
            {"arquivo": "sem_bug/z.c", "gabarito": "sem_bug", "status": "ERROR", "tempo_s": "1", "estrito": "INCONCLUSIVO"},
        ]))
        z.writestr(pre + "A1_alcancabilidade/B.csv", _csv(COLS_R, [
            {"arquivo": "com_bug/x.c", "status": "REPAIRED", "tempo_s": "10"},
            {"arquivo": "com_bug/y.c", "status": "LLM_TRUNCATED", "tempo_s": "30"},
        ]))
        z.writestr(pre + "A1_alcancabilidade/C.csv", _csv(COLS_R, [
            {"arquivo": "com_bug/x.c", "status": "REPAIRED", "tempo_s": "20"},
            {"arquivo": "com_bug/y.c", "status": "REPAIRED", "tempo_s": "40"},
        ]))
        z.writestr(pre + "meta.json", '{"revisao": "2.11-cps", "bracos": ["A", "B", "C"], "conjuntos": {"A1_alcancabilidade": {}}}')
        z.writestr(pre + "trabalho/A1_alcancabilidade/A/com_bug/x.c", "int main(){}")
        if malicioso:
            z.writestr("../fora.csv", "a,b\n1,2\n")
    return b.getvalue()


def test_resume_deteccao_reparo_e_estatistica():
    r = analisar_zip(_zip())
    (d,) = r["deteccao"]
    assert (d["programas"], d["acertos"], d["TP"], d["inconclusivos"]) == (3, 2, 2, 1)
    assert d["total_s"] == 7.0
    (p,) = r["reparo"]
    assert (p["pares"], p["reparados_B"], p["reparados_C"], p["so_B"], p["so_C"]) == (2, 1, 2, 0, 1)
    assert p["truncados_B"] == 1 and p["tempo_C"]["media_s"] == 30.0
    rq1 = r["estatistica"]["RQ1"]
    assert (rq1["so_B"], rq1["so_C"], rq1["ambos"]) == (0, 1, 1)
    assert r["origem"][0]["revisao"] == "2.11-cps"


def test_zip_sem_nivel_extra_e_caminho_malicioso_ignorado():
    r = analisar_zip(_zip(extra_nivel=False, malicioso=True))
    assert r["deteccao"][0]["programas"] == 3


def test_modo_do_contraexemplo_na_requisicao():
    assert set(CEX_MODES) == {"estruturado", "stack_trace"}
    assert RepairRequest(run_id="x").cex_mode == "estruturado"
    assert RepairRequest(run_id="x", cex_mode="stack_trace").cex_mode == "stack_trace"


@pytest.fixture
def cliente(monkeypatch):
    from smart_jbmc.api.app import create_app
    from smart_jbmc.auth.deps import current_user
    app = create_app()
    app.dependency_overrides[current_user] = lambda: {"id": 999999, "username": "teste", "is_admin": False}
    return TestClient(app)


def test_rota_analisar(cliente):
    r = cliente.post("/api/experimento/analisar", files={"arquivo": ("saida.zip", _zip(), "application/zip")})
    assert r.status_code == 200, r.text
    assert r.json()["reparo"][0]["pares"] == 2
    r = cliente.post("/api/experimento/analisar", files={"arquivo": ("x.zip", b"nao e zip", "application/zip")})
    assert r.status_code == 400


def test_rota_reparo_recusa_modo_invalido(cliente):
    r = cliente.post("/api/repair", json={"run_id": "nao-existe", "cex_mode": "qualquer"})
    assert r.status_code in (400, 404)

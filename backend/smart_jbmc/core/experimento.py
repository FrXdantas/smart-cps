"""Página Experimento: lê a saída do modo em lote (tools/executar_bracos.py) e resume os grupos.

A saída do executor tem uma pasta por conjunto com A.csv (detecção), B.csv e C.csv (reparo com
o ponto da falha e com o contraexemplo completo) e D.csv (LLM sozinha). A estatística (RQ1, RQ3,
RQ4, Holm) vem de tools/estatistica_experimento.py, o mesmo código da linha de comando.
"""

from __future__ import annotations

import csv
import importlib.util
import io
import json
import statistics
import tempfile
import zipfile
from collections import Counter
from pathlib import Path

LIMITE_ZIP = 60 * 1024 * 1024        # bytes descompactados aceitos
_TOOLS = Path(__file__).resolve().parents[3] / "tools"


def _estatistica():
    spec = importlib.util.spec_from_file_location("estatistica_experimento",
                                                  _TOOLS / "estatistica_experimento.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _ler(p: Path) -> list[dict]:
    if not p.exists():
        return []
    with open(p, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _tempo(linhas):
    t = [float(r.get("tempo_s") or 0) for r in linhas]
    if not t:
        return {"total_s": 0, "media_s": 0, "mediana_s": 0}
    return {"total_s": round(sum(t), 1), "media_s": round(statistics.mean(t), 1),
            "mediana_s": round(statistics.median(t), 1)}


def _finito(x):
    """inf e nan (razão de chances com zero discordantes) não existem em JSON: viram None."""
    if isinstance(x, float) and (x != x or x in (float("inf"), float("-inf"))):
        return None
    if isinstance(x, dict):
        return {k: _finito(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_finito(v) for v in x]
    return x


def analisar_pasta(pasta: Path) -> dict:
    est = _estatistica()
    conjuntos = list(est.DIRECAO)
    deteccao, reparo, llm_sozinha = [], [], []
    for conj in conjuntos:
        a = _ler(pasta / conj / "A.csv")
        if a:
            k = Counter(r["estrito"] for r in a)
            deteccao.append({"conjunto": conj, "programas": len(a), "acertos": k["TP"] + k["TN"],
                             "TP": k["TP"], "TN": k["TN"], "FN": k["FN"], "FP": k["FP"],
                             "inconclusivos": k["INCONCLUSIVO"], **_tempo(a)})
        b = {r["arquivo"]: r for r in _ler(pasta / conj / "B.csv")}
        c = {r["arquivo"]: r for r in _ler(pasta / conj / "C.csv")}
        pares = sorted(b.keys() & c.keys())
        if pares:
            ok = lambda r: r["status"] == "REPAIRED"  # noqa: E731
            corte = lambda r: r["status"] == "LLM_TRUNCATED"  # noqa: E731
            reparo.append({
                "conjunto": conj, "direcao": est.DIRECAO[conj], "pares": len(pares),
                "reparados_B": sum(ok(b[x]) for x in pares), "reparados_C": sum(ok(c[x]) for x in pares),
                "ambos": sum(ok(b[x]) and ok(c[x]) for x in pares),
                "so_B": sum(ok(b[x]) and not ok(c[x]) for x in pares),
                "so_C": sum(ok(c[x]) and not ok(b[x]) for x in pares),
                "nenhum": sum(not ok(b[x]) and not ok(c[x]) for x in pares),
                "truncados_B": sum(corte(b[x]) for x in pares), "truncados_C": sum(corte(c[x]) for x in pares),
                "tempo_B": _tempo([b[x] for x in pares]), "tempo_C": _tempo([c[x] for x in pares]),
            })
        d = _ler(pasta / conj / "D.csv")
        if d:
            k = Counter(r["deteccao"] for r in d)
            llm_sozinha.append({"conjunto": conj, "programas": len(d), "TP": k["TP"], "TN": k["TN"],
                                "FN": k["FN"], "FP": k["FP"], "inconclusivos": k["INCONCLUSIVO"]})
    metas = []
    for m in sorted(pasta.rglob("meta.json")):
        try:
            j = json.loads(m.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            continue
        metas.append({"arquivo": str(m.relative_to(pasta)), "revisao": j.get("revisao"),
                      "inicio": j.get("inicio"), "modelo": j.get("modelo"), "bracos": j.get("bracos"),
                      "conjuntos": sorted((j.get("conjuntos") or {}).keys())})
    return {"deteccao": deteccao, "reparo": reparo, "llm_sozinha": llm_sozinha,
            "estatistica": _finito(est.estatisticas(pasta)),
            "origem": metas}


def _raiz(base: Path, conjuntos) -> Path:
    """Pasta que contém as pastas dos conjuntos (o zip pode ter um nível a mais)."""
    for p in sorted(base.rglob("*"), key=lambda x: len(x.parts)):
        if p.is_dir() and p.name in conjuntos:
            return p.parent
    return base


def analisar_zip(dados: bytes) -> dict:
    """Extrai só .csv e meta.json, sem seguir caminhos absolutos nem '..'."""
    est = _estatistica()
    with zipfile.ZipFile(io.BytesIO(dados)) as z, tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        total = 0
        for info in z.infolist():
            partes = Path(info.filename).parts
            if info.is_dir() or not partes or info.filename.startswith("/") or ".." in partes:
                continue
            if not (info.filename.endswith(".csv") or partes[-1] == "meta.json"):
                continue
            total += info.file_size
            if total > LIMITE_ZIP:
                raise ValueError("zip grande demais (limite de 60 MB descompactados)")
            destino = base.joinpath(*partes)
            destino.parent.mkdir(parents=True, exist_ok=True)
            destino.write_bytes(z.read(info))
        return analisar_pasta(_raiz(base, set(est.DIRECAO)))

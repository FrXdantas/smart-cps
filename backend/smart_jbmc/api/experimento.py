"""Rota da página Experimento, sob /api/experimento."""

import zipfile

from fastapi import APIRouter, File, HTTPException, UploadFile

from ..core.experimento import analisar_zip

router = APIRouter(prefix="/experimento", tags=["experimento"])

LIMITE_UPLOAD = 30 * 1024 * 1024


@router.post("/analisar")
async def analisar(arquivo: UploadFile = File(...)):
    """Recebe o .zip da saída do modo em lote (tools/executar_bracos.py) e devolve detecção,
    reparo por grupo e a estatística (RQ1, RQ3, RQ4, Holm). Nada é gravado no servidor."""
    dados = await arquivo.read(LIMITE_UPLOAD + 1)
    if len(dados) > LIMITE_UPLOAD:
        raise HTTPException(status_code=413, detail="arquivo maior que 30 MB")
    try:
        res = analisar_zip(dados)
    except zipfile.BadZipFile:
        raise HTTPException(status_code=400, detail="o arquivo não é um .zip válido")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    if not (res["deteccao"] or res["reparo"] or res["llm_sozinha"]):
        raise HTTPException(status_code=400, detail="nenhum A.csv, B.csv, C.csv ou D.csv de conjunto no zip")
    return res

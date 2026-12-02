import sqlite3
from typing import Annotated

import httpx
from fastapi import APIRouter, BackgroundTasks, HTTPException, Query
from pydantic import BaseModel, Field

from .crawl_policy import validate_seed
from .jobs import create_job, execute_job, list_jobs
from .solr import solr_get


router = APIRouter(prefix="/api/admin")


class CrawlRequest(BaseModel):
    semilla: str = Field(min_length=10, max_length=2048)
    paginas: int = Field(default=10, ge=1, le=30)
    profundidad: int = Field(default=2, ge=0, le=4)


@router.get("/rastreo")
def jobs():
    return list_jobs()


@router.get("/documentos")
def documents(pagina: Annotated[int, Query(ge=1, le=10000)] = 1):
    try:
        result = solr_get("select", {
            "q": "*:*", "start": (pagina - 1) * 20, "rows": 20,
            "sort": "indexado desc,id asc",
            "fl": "id,titulo,url,dominio,categoria,idioma,tipo,indexado",
        })
        response = result["response"]
        return {"total": response["numFound"], "pagina": pagina, "documentos": response["docs"]}
    except (httpx.HTTPError, KeyError, ValueError) as error:
        raise HTTPException(503, "No se pudieron consultar los documentos indexados.") from error


@router.post("/rastreo", status_code=202)
def crawl(request: CrawlRequest, background: BackgroundTasks):
    try:
        seed = validate_seed(request.semilla)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    try:
        job_id = create_job(seed)
    except sqlite3.IntegrityError as error:
        raise HTTPException(409, "Ya hay un rastreo activo.") from error
    background.add_task(execute_job, job_id, seed, request.paginas, request.profundidad)
    return {"id": job_id, "estado": "en_curso"}

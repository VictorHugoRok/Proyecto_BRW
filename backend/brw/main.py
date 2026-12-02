import os
import re
import unicodedata
from contextlib import asynccontextmanager
from datetime import date
from typing import Annotated
from xml.etree import ElementTree

import httpx
from fastapi import Depends, FastAPI, HTTPException, Query, Response
from fastapi.middleware.cors import CORSMiddleware

from .admin import router as admin_router
from .archivos import router as files_router
from .jobs import initialize
from .query import BooleanQuery, QuerySyntaxError
from .snippets import snippet
from .solr import select, solr_get


@asynccontextmanager
async def lifespan(app: FastAPI):
    initialize()
    yield


app = FastAPI(title="BRW", version="1.0.0", lifespan=lifespan)
app.include_router(admin_router)
app.include_router(files_router)
field_names = ("titulo", "palabras_clave", "descripcion", "contenido")
field_weights = tuple(float(value) for value in os.getenv("BRW_BOOSTS", "5,3,2,1").split(","))
facet_fields = {"dominio": "dominio", "categoria": "categoria", "idioma": "idioma", "tipo": "tipo", "fecha": "indexado_dia"}
if len(field_weights) != len(field_names) or any(not 0 < weight <= 20 for weight in field_weights):
    raise ValueError("BRW_BOOSTS requiere cuatro pesos positivos de hasta 20.")
origins = [origin.strip() for origin in os.getenv("BRW_ALLOWED_ORIGINS", "").split(",") if origin.strip()]
if origins:
    app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["GET", "POST"],
                       allow_headers=["Content-Type"])


@app.get("/api/salud")
def salud():
    try:
        result = solr_get("select", {"q": "*:*", "rows": 0})
        return {"estado": "disponible", "core": "brw", "documentos": result["response"]["numFound"]}
    except (httpx.HTTPError, KeyError, ValueError) as error:
        raise HTTPException(503, "El índice de búsqueda no está disponible.") from error


@app.get("/api/buscar")
def search(
    q: Annotated[str, Query(max_length=300)] = "",
    pagina: Annotated[int, Query(ge=1, le=1000)] = 1,
    dominio: Annotated[str, Query(max_length=253)] = "",
    categoria: Annotated[str, Query(max_length=80)] = "",
    idioma: Annotated[str, Query(max_length=20)] = "",
    tipo: Annotated[str, Query(max_length=20)] = "",
    fecha: date | None = None,
    sinonimos: bool = True,
):
    fields = weighted_fields()
    if sinonimos:
        fields = f"{weighted_fields('_sinonimos')} {fields}"
    try:
        query = BooleanQuery(q, fields, weighted_fields("_frase")).compile()
    except QuerySyntaxError as error:
        raise HTTPException(422, str(error)) from error
    params = {}
    if q.strip():
        params.update({
            "hl": "true", "hl.method": "unified", "hl.fl": "contenido", "hl.snippets": 1,
            "hl.fragsize": 180, "hl.encoder": "html", "hl.tag.pre": "<mark>", "hl.tag.post": "</mark>",
            "hl.requireFieldMatch": "false",
        })
    filters = []
    values = {"dominio": dominio, "categoria": categoria, "idioma": idioma, "tipo": tipo,
              "fecha": fecha.isoformat() if fecha else ""}
    for name, field in facet_fields.items():
        if values[name]:
            param = f"brw_{name}"
            params[param] = unicodedata.normalize("NFC", values[name])
            filters.append(f"{{!term f={field} v=${param}}}")
    facets = {name: {"type": "terms", "field": field, "limit": 20, "mincount": 1}
              for name, field in facet_fields.items()}
    spelling = unicodedata.normalize("NFC", q.strip())
    if re.fullmatch(r"[\w\s-]{3,100}", spelling) and not {"AND", "OR", "NOT"}.intersection(spelling.split()):
        params.update({
            "spellcheck": "true", "spellcheck.dictionary": "brw", "spellcheck.q": spelling,
            "spellcheck.count": 1, "json.nl": "map",
        })
    try:
        response = select({
            "query": query, "offset": (pagina - 1) * 10, "limit": 10, "sort": "score desc,id asc",
            "fields": "id,titulo,contenido,url,dominio,categoria,idioma,tipo,indexado,score",
            "params": params, "facet": facets, "filter": filters,
        })
        result = response["response"]
    except (httpx.HTTPError, ValueError, KeyError) as error:
        raise HTTPException(503, "El índice de búsqueda no está disponible.") from error
    correction = spelling_correction(spelling, response.get("spellcheck", {}).get("suggestions", {}))
    buckets = {
        name: [{"valor": item["val"], "total": item["count"]}
               for item in response["facets"].get(name, {}).get("buckets", [])]
        for name in facet_fields
    }
    documents = [snippet(doc, response.get("highlighting", {})) for doc in result["docs"]]
    return {"total": result["numFound"], "pagina": pagina, "resultados": documents,
            "correccion": correction, "facetas": buckets}


def weighted_fields(suffix=""):
    return " ".join(f"{name}{suffix}^{weight:g}" for name, weight in zip(field_names, field_weights, strict=True))


def spelling_correction(original, suggestions):
    if not suggestions:
        return None
    corrected = original.encode("utf-16-le")
    for item in sorted(suggestions.values(), key=lambda suggestion: suggestion["startOffset"], reverse=True):
        start, end = item["startOffset"] * 2, item["endOffset"] * 2
        corrected = corrected[:start] + item["suggestion"][0].encode("utf-16-le") + corrected[end:]
    text = corrected.decode("utf-16-le")
    return text if text != original else None


def xml_value(value):
    return re.sub(r"[^\u0009\u000a\u000d\u0020-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]", "", str(value))


@app.get("/api/buscar.xml", response_class=Response, responses={200: {"content": {"application/xml": {}}}})
def search_xml(result: Annotated[dict, Depends(search)]):
    root = ElementTree.Element("resultados", total=str(result["total"]), pagina=str(result["pagina"]))
    if result["correccion"]:
        ElementTree.SubElement(root, "correccion").text = xml_value(result["correccion"])
    for document in result["resultados"]:
        element = ElementTree.SubElement(root, "documento", id=xml_value(document["id"]))
        for field in ("titulo", "url", "contenido", "dominio", "categoria", "idioma", "tipo", "indexado", "score"):
            if field in document:
                ElementTree.SubElement(element, field).text = xml_value(document[field])
    return Response(ElementTree.tostring(root, encoding="utf-8", xml_declaration=True), media_type="application/xml")


@app.get("/api/sugerencias")
def suggestions(prefijo: Annotated[str, Query(min_length=2, max_length=100)]):
    prefix = unicodedata.normalize("NFC", prefijo.strip())
    if len(prefix) < 2 or not any(char.isalnum() for char in prefix):
        return {"sugerencias": []}
    try:
        response = solr_get("suggest", {"suggest.q": prefix})
        entries = response["suggest"]["brw"].get(prefix, {}).get("suggestions", [])
        return {"sugerencias": list(dict.fromkeys(entry["term"] for entry in entries))}
    except (httpx.HTTPError, KeyError, ValueError) as error:
        raise HTTPException(503, "Las sugerencias no están disponibles.") from error

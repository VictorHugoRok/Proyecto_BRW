import hashlib
import logging
import os
import tempfile
from datetime import UTC, datetime
from pathlib import PurePosixPath
from typing import Annotated
from zipfile import BadZipFile, ZipFile

import httpx
from defusedxml import ElementTree
from defusedxml.common import DefusedXmlException
from fastapi import APIRouter, HTTPException, Query, Request
from starlette.concurrency import run_in_threadpool

from .solr import index_documents

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/admin")
tika_url = os.getenv("TIKA_URL", "http://127.0.0.1:9998").rstrip("/")
office_types = {
    "docx": ("word/document.xml", "wordprocessingml.document"),
    "xlsx": ("xl/workbook.xml", "spreadsheetml.sheet"),
    "pptx": ("ppt/presentation.xml", "presentationml.presentation"),
}
ooxml_mime = "application/vnd.openxmlformats-officedocument."
max_upload = 500 * 1024 * 1024


def validate_office(data, extension):
    main, family = office_types[extension]
    try:
        data.seek(0, 2)
        size = data.tell()
        data.seek(max(0, size - 65557))
        tail = data.read()
        signature = b"PK\x05\x06"
        offset = tail.rfind(signature)
        while offset >= 0:
            if len(tail) - offset >= 22:
                comment_size = int.from_bytes(tail[offset + 20:offset + 22], "little")
                if offset + 22 + comment_size == len(tail):
                    entry_count = int.from_bytes(tail[offset + 10:offset + 12], "little")
                    if entry_count > 2000:
                        raise ValueError("Paquete Office demasiado grande o con demasiadas entradas.")
                    break
            offset = tail.rfind(signature, 0, offset)
        else:
            raise ValueError("El paquete Office no es válido.")

        with ZipFile(data) as archive:
            files = archive.infolist()
            names = {item.filename for item in files}
            if len(files) > 2000 or len(names) != len(files) or sum(item.file_size for item in files) > 40 * 1024 * 1024:
                raise ValueError("Paquete Office demasiado grande o con rutas repetidas.")
            for item in files:
                path = PurePosixPath(item.filename)
                if (path.is_absolute() or ".." in path.parts or "\\" in item.orig_filename
                        or item.flag_bits & 1 or item.filename.lower().endswith("vbaproject.bin")
                        or "/embeddings/" in item.filename.lower()
                        or (item.external_attr >> 16) & 0o170000 == 0o120000):
                    raise ValueError("El paquete Office contiene entradas no admitidas.")
            manifest = ElementTree.fromstring(archive.read("[Content_Types].xml"))
            type_map = {entry.get("PartName"): entry.get("ContentType", "") for entry in manifest}
            expected = f"{ooxml_mime}{family}.main+xml"
            if main not in names or type_map.get("/" + main) != expected or any(
                "macroenabled" in mime.lower() for mime in type_map.values()
            ):
                raise ValueError("La estructura Office no coincide con la extensión.")
            for entry in names:
                if entry.endswith(".rels"):
                    relationships = ElementTree.fromstring(archive.read(entry))
                    if any(item.get("TargetMode", "").lower() == "external" for item in relationships):
                        raise ValueError("El paquete Office contiene relaciones externas.")
    except (BadZipFile, KeyError, ElementTree.ParseError, DefusedXmlException, RuntimeError, NotImplementedError) as error:
        raise ValueError("El paquete Office no es válido.") from error
    return f"{ooxml_mime}{family}"


def file_chunks(data, chunk_size=64 * 1024):
    data.seek(0)
    while chunk := data.read(chunk_size):
        yield chunk


def extract_file(data, size, name, category, language):
    basename = PurePosixPath(name.replace("\\", "/")).name
    path = PurePosixPath(basename)
    extension = path.suffix.lower().removeprefix(".")
    try:
        data.seek(0)
        if extension == "pdf" and data.read(5) == b"%PDF-":
            mime = "application/pdf"
        elif extension in office_types:
            mime = validate_office(data, extension)
        else:
            raise ValueError("Se admite PDF, DOCX, XLSX y PPTX con su formato correspondiente.")
    except ValueError as error:
        raise HTTPException(415, str(error)) from error

    digest = hashlib.sha256()
    for chunk in file_chunks(data, 1024 * 1024):
        digest.update(chunk)

    try:
        with httpx.Client(timeout=httpx.Timeout(600, connect=4), trust_env=False) as client:
            detected = client.put(
                f"{tika_url}/detect/stream", content=file_chunks(data),
                headers={"Content-Length": str(size)},
            )
            detected.raise_for_status()
            if detected.text.strip().lower() != mime:
                raise HTTPException(415, "Tika detectó un formato distinto al declarado.")
            with client.stream(
                "PUT", f"{tika_url}/tika", content=file_chunks(data),
                headers={"Accept": "text/plain", "Content-Type": mime, "Content-Length": str(size)},
            ) as extracted:
                extracted.raise_for_status()
                # Tika labels its UTF-8 text response as ISO-8859-1.
                extracted.encoding = "utf-8"
                content = ""
                for chunk in extracted.iter_text():
                    content = (content + chunk)[:60000]
                    if len(content) == 60000:
                        break
    except httpx.HTTPStatusError as error:
        logger.warning("Tika rechazó un documento %s con HTTP %d", extension, error.response.status_code)
        raise HTTPException(422, "Tika no pudo extraer el texto del archivo.") from error
    except httpx.RequestError as error:
        logger.exception("Falló la comunicación con Tika")
        raise HTTPException(503, "El servicio de extracción no está disponible.") from error

    text = " ".join(content.split())
    if not text:
        raise HTTPException(422, "El archivo no contiene texto recuperable.")
    document = {
        "id": digest.hexdigest(), "titulo": path.stem, "contenido": text,
        "dominio": "archivo local", "categoria": category.strip().lower() or "archivos",
        "idioma": language.lower(), "tipo": extension,
        "indexado": datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z"),
    }
    try:
        index_documents([document])
    except httpx.HTTPError as error:
        logger.exception("Falló la indexación del documento %s", document["id"])
        raise HTTPException(503, "No se pudo indexar el archivo extraído.") from error
    return {"id": document["id"], "titulo": document["titulo"], "tipo": extension, "caracteres": len(text)}


@router.post("/importar", status_code=201)
async def upload(
    request: Request,
    nombre: Annotated[str, Query(min_length=1, max_length=180, pattern=r"^[^\x00-\x1f\x7f]+$")],
    categoria: Annotated[str, Query(max_length=80)] = "archivos",
    idioma: Annotated[str, Query(pattern=r"^[A-Za-z]{2,3}$")] = "es",
):
    with tempfile.TemporaryFile(mode="w+b") as data:
        size = 0
        async for chunk in request.stream():
            size += len(chunk)
            if size > max_upload:
                raise HTTPException(413, "El archivo supera el límite de 500 MiB.")
            data.write(chunk)
        if not size:
            raise HTTPException(422, "El archivo está vacío.")
        return await run_in_threadpool(extract_file, data, size, nombre, categoria, idioma)

import json
import logging
import os
from contextlib import closing
from pathlib import Path
import sqlite3
import subprocess
import sys
from datetime import UTC, datetime
from uuid import uuid4

import httpx

from .solr import index_documents

logger = logging.getLogger(__name__)
db_path = Path(os.getenv("BRW_DATA_DIR", "data")) / "trabajos.sqlite3"


def timestamp():
    return datetime.now(UTC).isoformat(timespec="seconds")


def connect():
    connection = sqlite3.connect(db_path)
    connection.row_factory = sqlite3.Row
    return connection


def initialize():
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with closing(connect()) as db, db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS trabajos (
                id TEXT PRIMARY KEY, semilla TEXT NOT NULL, estado TEXT NOT NULL,
                inicio TEXT NOT NULL, fin TEXT, documentos INTEGER NOT NULL DEFAULT 0,
                excluidas_robots INTEGER NOT NULL DEFAULT 0, errores TEXT NOT NULL DEFAULT '[]'
            );
            CREATE UNIQUE INDEX IF NOT EXISTS un_rastreo_activo
                ON trabajos(estado) WHERE estado = 'en_curso';
        """)
        db.execute("UPDATE trabajos SET estado = 'interrumpido', fin = ? WHERE estado = 'en_curso'", (timestamp(),))


def create_job(seed):
    job_id = uuid4().hex
    with closing(connect()) as db, db:
        db.execute("INSERT INTO trabajos (id, semilla, estado, inicio) VALUES (?, ?, 'en_curso', ?)",
                   (job_id, seed, timestamp()))
    return job_id


def list_jobs():
    with closing(connect()) as db:
        rows = db.execute("SELECT * FROM trabajos ORDER BY inicio DESC, rowid DESC LIMIT 50")
        return [dict(row) | {"errores": json.loads(row["errores"])} for row in rows]


def execute_job(job_id, seed, max_pages, max_depth):
    errors = []
    documents = 0
    excluded = 0
    status = "error"
    try:
        process = subprocess.run(
            [sys.executable, "-X", "utf8", "-m", "brw.crawler", seed, str(max_pages), str(max_depth)],
            cwd=Path(__file__).resolve().parents[1], text=True, encoding="utf-8",
            capture_output=True, timeout=180,
        )
        if process.stderr.strip():
            logger.warning("Rastreo %s\n%s", job_id, process.stderr.strip())
        if process.returncode != 0:
            raise RuntimeError("El proceso de rastreo terminó con error. Consulte el registro de la API.")
        result = json.loads(process.stdout)
        errors = result["errores"]
        excluded = result["excluidas_robots"]
        if result["motivo"] != "finished":
            errors.append({"url": seed, "error": f"El rastreo finalizó por límite: {result['motivo']}"})
        if result["documentos"]:
            index_documents(result["documentos"])
            documents = len(result["documentos"])
            status = "parcial" if errors else "completado"
        elif not errors:
            errors.append({"url": seed, "error": "El rastreo no encontró páginas HTML con texto."})
    except subprocess.TimeoutExpired:
        errors.append({"url": seed, "error": "El rastreo agotó el tiempo permitido."})
    except (RuntimeError, httpx.HTTPError, OSError, ValueError, KeyError) as error:
        logger.exception("Falló el trabajo %s", job_id)
        message = str(error) if isinstance(error, RuntimeError) else "No se pudo completar la indexación."
        errors.append({"url": seed, "error": message})
    finally:
        with closing(connect()) as db, db:
            db.execute("""
                UPDATE trabajos
                SET estado = ?, fin = ?, documentos = ?, excluidas_robots = ?, errores = ?
                WHERE id = ?
            """, (status, timestamp(), documents, excluded, json.dumps(errors, ensure_ascii=False), job_id))

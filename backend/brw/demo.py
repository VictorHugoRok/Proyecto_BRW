import json
from datetime import UTC, datetime
from pathlib import Path

from .solr import index_documents


def load_demo():
    source = Path(__file__).with_name("corpus_demo.json")
    documents = json.loads(source.read_text(encoding="utf-8"))
    defaults = {
        "dominio": "corpus BRW", "idioma": "es", "tipo": "texto",
        "indexado": datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z"),
    }
    index_documents([defaults | document for document in documents])
    return len(documents)


if __name__ == "__main__":
    print(f"Documentos del corpus propio indexados: {load_demo()}")

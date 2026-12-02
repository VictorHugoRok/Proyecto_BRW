import os
import unicodedata

import httpx

SOLR_URL = os.getenv("SOLR_URL", "http://127.0.0.1:8983/solr/brw").rstrip("/")


def solr_get(path: str, params=None):
    with httpx.Client(timeout=8, trust_env=False) as client:
        response = client.get(f"{SOLR_URL}/{path}", params=params)
        response.raise_for_status()
        return response.json()


def index_documents(documents):
    if not documents:
        return
    normalized = []
    for document in documents:
        fields = {key: unicodedata.normalize("NFC", value) if isinstance(value, str) else value for key, value in document.items()}
        if fields.get("indexado"):
            fields["indexado_dia"] = fields["indexado"][:10]
        normalized.append(fields)
    with httpx.Client(timeout=httpx.Timeout(120, connect=5), trust_env=False) as client:
        response = client.post(f"{SOLR_URL}/update", params={"commit": "true"}, json=normalized)
        response.raise_for_status()


def select(payload):
    with httpx.Client(timeout=httpx.Timeout(22, connect=4), trust_env=False) as client:
        response = client.post(f"{SOLR_URL}/select", json=payload)
        response.raise_for_status()
        return response.json()


def escape_lucene(value: str) -> str:
    return "".join("\\" + char if char in '+-!(){}[]^"~*?:\\/|&' else char for char in value)

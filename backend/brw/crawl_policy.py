import ipaddress
import os
from urllib.parse import urlsplit, urlunsplit


def canonical_url(value: str) -> str:
    if len(value) > 2048 or any(char.isspace() or ord(char) < 32 or char == "\\" for char in value):
        raise ValueError("La URL contiene caracteres no admitidos.")
    url = urlsplit(value)
    if url.scheme not in {"http", "https"} or not url.hostname or "@" in url.netloc:
        raise ValueError("Se requiere una URL HTTP o HTTPS sin credenciales.")
    host = url.hostname.encode("idna").decode("ascii").rstrip(".")
    port = url.port
    default = 443 if url.scheme == "https" else 80
    netloc = f"[{host}]" if ":" in host else host
    if port is not None and port != default:
        netloc = f"{netloc}:{port}"
    return urlunsplit((url.scheme, netloc, url.path or "/", url.query, ""))


def origin(url: str) -> str:
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}"


def validate_seed(value: str) -> str:
    seed = canonical_url(value)
    parts = urlsplit(seed)
    if origin(seed) == os.getenv("BRW_FIXTURE_ORIGIN") and parts.hostname == "127.0.0.1":
        return seed
    if parts.port is not None:
        raise ValueError("La semilla debe usar un puerto HTTP estándar.")
    try:
        ipaddress.ip_address(parts.hostname)
    except ValueError:
        return seed
    raise ValueError("Use un nombre de dominio como semilla.")

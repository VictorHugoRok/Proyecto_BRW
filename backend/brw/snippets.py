from html.parser import HTMLParser


class HighlightedText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.highlighted = False
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag == "mark":
            self.highlighted = True

    def handle_endtag(self, tag):
        if tag == "mark":
            self.highlighted = False

    def handle_data(self, data):
        self.parts.append({"texto": data, "resaltado": self.highlighted})


def snippet(document, highlighting):
    passages = highlighting.get(document["id"], {}).get("contenido", [])
    if passages:
        parsed = HighlightedText()
        parsed.feed(passages[0])
        parsed.close()
        if any(part["resaltado"] for part in parsed.parts):
            return document | {"fragmento": parsed.parts, "fragmento_es_resumen": False}
    content = document.get("contenido", "")
    excerpt = content[:240] + ("…" if len(content) > 240 else "")
    return document | {
        "fragmento": [{"texto": excerpt, "resaltado": False}] if excerpt else [],
        "fragmento_es_resumen": True,
    }

import re
import unicodedata

from .solr import escape_lucene

TOKEN = re.compile(r'\s*("[^"]*"|[()]|[^\s()"]+)')
PRECEDENCE = {"OR": 1, "AND": 2}


class QuerySyntaxError(ValueError):
    pass


class BooleanQuery:
    def __init__(self, text, fields, phrase_fields):
        text = unicodedata.normalize("NFC", text.strip())
        self.tokens = []
        self.position = 0
        self.fields = fields
        self.phrase_fields = phrase_fields
        offset = 0
        while offset < len(text):
            match = TOKEN.match(text, offset)
            if not match:
                raise QuerySyntaxError("Falta cerrar una frase entre comillas.")
            self.tokens.append(match.group(1))
            offset = match.end()
        if len(self.tokens) > 64:
            raise QuerySyntaxError("La consulta admite hasta 64 términos y operadores.")

    def peek(self):
        return self.tokens[self.position] if self.position < len(self.tokens) else None

    def consume(self):
        token = self.peek()
        self.position += 1
        return token

    def compile(self):
        if not self.tokens:
            return "*:*"
        result = self.expression(1, 0)
        if self.peek() is not None:
            raise QuerySyntaxError("Hay un paréntesis de cierre sin apertura.")
        return result

    def expression(self, minimum, depth):
        if depth > 24:
            raise QuerySyntaxError("La consulta tiene demasiados niveles de agrupación.")
        token = self.consume()
        if token == "NOT":
            left = {"bool": {"filter": "*:*", "must_not": self.expression(3, depth + 1)}}
        elif token == "(":
            left = self.expression(1, depth + 1)
            if self.consume() != ")":
                raise QuerySyntaxError("Falta cerrar un paréntesis.")
        elif token is None or token in {"AND", "OR", ")"}:
            raise QuerySyntaxError("Se esperaba un término, una frase o un grupo.")
        else:
            left = self.leaf(token)
        while (token := self.peek()) is not None and token != ")":
            operator = token if token in PRECEDENCE else "AND"
            priority = PRECEDENCE[operator]
            if priority < minimum:
                break
            if token in PRECEDENCE:
                self.consume()
            right = self.expression(priority + 1, depth + 1)
            left = {"bool": {"must" if operator == "AND" else "should": [left, right]}}
        return left

    def leaf(self, token):
        phrase = token.startswith('"')
        if phrase:
            value = token[1:-1].strip()
        else:
            parts = [token]
            while (following := self.peek()) is not None:
                if following in {"AND", "OR", "NOT", "(", ")"} or following.startswith('"'):
                    break
                parts.append(self.consume())
            value = " ".join(parts)
        if not any(char.isalnum() for char in value):
            raise QuerySyntaxError("Introduce al menos una letra o un número en cada término o frase.")
        escaped = escape_lucene(value)
        return {"edismax": {
            "query": f'"{escaped}"' if phrase else escaped,
            "qf": self.phrase_fields if phrase else self.fields,
            "uf": "-*", "q.op": "AND", "sow": "false",
        }}

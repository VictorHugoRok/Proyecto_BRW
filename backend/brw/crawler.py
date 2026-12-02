import hashlib
import ipaddress
import json
import os
import sys
from datetime import UTC, datetime
from urllib.parse import urljoin, urlsplit

import certifi
from protego import Protego
from scrapy import Request, Spider, signals
from scrapy.crawler import CrawlerProcess
from scrapy.http import HtmlResponse
from scrapy.resolver import CachingThreadedResolver
from twisted.internet.error import DNSLookupError

from .crawl_policy import canonical_url, origin, validate_seed

USER_AGENT = "BRW-Academico/1.0 (rastreo limitado)"


class PublicResolver(CachingThreadedResolver):
    def getHostByName(self, name, timeout=()):
        def public_address(result):
            address = ipaddress.ip_address(result)
            if not address.is_global or address.is_multicast or address.is_reserved:
                raise DNSLookupError("El dominio no resuelve a una dirección pública admitida.")
            return result

        return super().getHostByName(name, timeout).addCallback(public_address)


def clean_text(values, limit):
    return " ".join(" ".join(values).split())[:limit]


class BrwSpider(Spider):
    name = "brw"

    def __init__(self, seed, max_pages, max_depth):
        super().__init__()
        self.seed = validate_seed(seed)
        self.max_pages = max_pages
        self.max_depth = max_depth
        self.origin = origin(self.seed)
        self.path_prefix = urlsplit(self.seed).path.rpartition("/")[0] + "/"
        self.seen = set()
        self.content_hashes = set()
        self.errors = []
        self.robots = Protego()
        self.records = []

    async def start(self):
        yield Request(f"{self.origin}/robots.txt", callback=self.read_robots,
                      errback=self.download_error, meta={"handle_httpstatus_all": True})

    def read_robots(self, response):
        if response.status == 200:
            self.robots = Protego.parse(response.body.decode("utf-8-sig", errors="replace"))
            delay = self.robots.crawl_delay(USER_AGENT)
            if delay is not None and delay > self.crawler.settings.getfloat("DOWNLOAD_DELAY"):
                self.errors.append({"url": response.url, "error": "El intervalo exigido por robots.txt supera el del rastreo."})
                return
        elif response.status not in {404, 410}:
            self.errors.append({"url": response.url, "error": f"robots.txt devolvió HTTP {response.status}"})
            return
        request = self.page_request(self.seed, 0)
        if request is not None:
            yield request

    def page_request(self, url, level):
        if url in self.seen or len(self.seen) >= self.max_pages:
            return None
        if not self.robots.can_fetch(url, USER_AGENT):
            self.crawler.stats.inc_value("brw/robots_excluidas")
            if level == 0:
                self.errors.append({"url": url, "error": "Semilla excluida por robots.txt"})
            return None
        self.seen.add(url)
        return Request(url, callback=self.parse_page, errback=self.download_error,
                       cb_kwargs={"level": level}, priority=-level)

    def parse_page(self, response, level):
        if not isinstance(response, HtmlResponse):
            self.errors.append({"url": response.url, "error": "La respuesta no es HTML"})
            return
        content = response.xpath("(//main | //article)[1]") or response.xpath("//body")
        text = clean_text(content.xpath(
            ".//text()[not(ancestor::script or ancestor::style or ancestor::nav or ancestor::noscript)]"
        ).getall(), 60000)
        if text:
            digest = hashlib.sha256(text.encode()).hexdigest()
            if digest not in self.content_hashes:
                self.content_hashes.add(digest)
                yield {
                    "id": hashlib.sha256(response.url.encode()).hexdigest(),
                    "url": response.url,
                    "titulo": clean_text(response.css("title::text").getall(), 300) or response.url,
                    "contenido": text,
                    "descripcion": self.meta_text(response, "description", 600),
                    "palabras_clave": self.meta_text(response, "keywords", 500),
                    "dominio": urlsplit(response.url).hostname,
                    "categoria": self.meta_text(response, "category", 60).lower() or "general",
                    "idioma": clean_text(response.css("html::attr(lang)").getall(), 20).lower().split("-")[0] or "und",
                    "tipo": "html",
                    "indexado": datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z"),
                    "profundidad": level,
                }
        if level < self.max_depth:
            for href in response.css("a::attr(href)").getall():
                try:
                    url = canonical_url(urljoin(response.url, href))
                except ValueError:
                    continue
                if origin(url) == self.origin and urlsplit(url).path.startswith(self.path_prefix):
                    request = self.page_request(url, level + 1)
                    if request is not None:
                        yield request

    @staticmethod
    def meta_text(response, name, limit):
        return clean_text(response.css(f'meta[name="{name}"]::attr(content)').getall(), limit)

    def download_error(self, failure):
        self.errors.append({"url": failure.request.url, "error": str(failure.value)[:300]})

    def record(self, item):
        self.records.append(dict(item))


def run(seed: str, max_pages: int, max_depth: int):
    fixture = origin(validate_seed(seed)) == os.getenv("BRW_FIXTURE_ORIGIN")
    if os.name == "nt":
        os.environ.setdefault("SSL_CERT_FILE", certifi.where())
    settings = {
        "USER_AGENT": USER_AGENT,
        "CONCURRENT_REQUESTS": 1,
        "CONCURRENT_REQUESTS_PER_DOMAIN": 1,
        "DOWNLOAD_DELAY": 0.2 if fixture else 1.25,
        "DOWNLOAD_DELAY_JITTER": 0,
        "DOWNLOAD_TIMEOUT": 8,
        "DOWNLOAD_MAXSIZE": 2 * 1024 * 1024,
        "DOWNLOAD_WARNSIZE": 1024 * 1024,
        "DOWNLOAD_VERIFY_CERTIFICATES": True,
        "DOWNLOADER_MIDDLEWARES": {"scrapy.downloadermiddlewares.httpproxy.HttpProxyMiddleware": None},
        "DOWNLOAD_HANDLERS": {"data": None, "file": None, "ftp": None, "s3": None},
        "COOKIES_ENABLED": False,
        "REMOTE_CONTROL_ENABLED": False,
        "TELNETCONSOLE_ENABLED": False,
        "REDIRECT_ENABLED": False,
        "METAREFRESH_ENABLED": False,
        "RETRY_ENABLED": False,
        "CLOSESPIDER_TIMEOUT": 75,
        "MEMUSAGE_LIMIT_MB": 300,
        "LOG_LEVEL": "WARNING",
    }
    if not fixture:
        settings["TWISTED_DNS_RESOLVER"] = "brw.crawler.PublicResolver"
    process = CrawlerProcess(settings)
    crawler = process.create_crawler(BrwSpider)
    spider_result = {}

    def capture(spider, reason):
        spider_result.update(documentos=spider.records, errores=spider.errors,
                             excluidas_robots=crawler.stats.get_value("brw/robots_excluidas", 0),
                             motivo=reason)

    def record(item, spider):
        spider.record(item)

    crawler.signals.connect(record, signal=signals.item_scraped, weak=False)
    crawler.signals.connect(capture, signal=signals.spider_closed, weak=False)
    process.crawl(crawler, seed=seed, max_pages=max_pages, max_depth=max_depth)
    process.start()
    if not spider_result:
        raise RuntimeError("El rastreador no completó su inicialización.")
    return spider_result


if __name__ == "__main__":
    print(json.dumps(run(sys.argv[1], int(sys.argv[2]), int(sys.argv[3])), ensure_ascii=True))

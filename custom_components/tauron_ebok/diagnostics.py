"""Read-only structure diagnostics for the selected invoice table."""
import re
from html import unescape
from html.parser import HTMLParser
from urllib.parse import parse_qs, urlsplit

from .current import current_payments
from .models import PortalChanged
from .history import HistoryAccount, history_html
from .portal import PORTAL, has_session_marker

LIST = "/api/sitecore/EbokInvoiceList/LoadMoreInvoicesProducts"


class Layout(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags = []
        self.skip = False

    def handle_starttag(self, tag, attrs):
        self.skip = tag in ("script", "style")
        if self.skip:
            return
        names = [k for k, _ in attrs if k.startswith("data-") and re.fullmatch("[a-z-]+", k)]
        css = [c for c in (dict(attrs).get("class") or "").split()
               if re.fullmatch("[a-zA-Z_-]{2,55}", c)]
        self.tags.append(tag + "." + ".".join(css) + ":" + ",".join(names))

    def handle_endtag(self, tag):
        self.skip = False
        if tag in ('div', 'tr', 'td'):
            self.tags.append('/'+tag)

    def handle_data(self, data):
        if self.skip or not data.strip():
            return
        s = data.strip().lower()
        labels = re.findall(r"termin|należność|płatności|faktura|faktury|do zapłaty|zapłać|wystawienia|kwota|brutto|zł|opłacona|rozliczeniowy|sprzedaż|saldo|nadpłata", s)
        if re.search(r"\d{2}[./-]\d{2}[./-]\d{4}|\d{4}-\d{2}-\d{2}", s):
            labels.append("date")
        if re.search(r"\d+[,.]\d{2}\b", s):
            labels.append("decimal")
        if labels:
            self.tags.append("@" + ",".join(labels[:8]))


def shape(html):
    parser = Layout()
    parser.feed(html)
    rows = parser.tags
    indices = set()
    for i, row in enumerate(rows):
        if "charge-id" in row or "invoice" in row or "@" in row and ("decimal" in row or "date" in row):
            indices.update(range(max(i-18, 0), min(i+22, len(rows))))
    return [rows[i] for i in sorted(indices)[:320]]


def bindings(html):
    out = []
    for m in re.finditer(LIST, html):
        fragment = html[max(0, m.start()-950):m.end()+1100]
        names = re.findall(r"\b([a-zA-Z_]{2,40})\s*[:=]", fragment)
        methods = re.findall(r"\b(?:GET|POST|ajax|getJSON|fetch|load|post|get)\b", fragment)
        fields = re.findall(r"\.([a-zA-Z_]{2,40})\b", fragment)
        out.append([names, methods, fields])
    return out[:2]


async def async_get_config_entry_diagnostics(hass, entry):
    runtime = entry.runtime_data
    target = runtime.history.target
    if not target:
        return {"configured": False}
    client = runtime.client

    async def read():
        home = await client._transport.request("GET", PORTAL)
        client._authenticated(home)
        accounts = history_html(home.body).accounts.values()
        if not has_session_marker(home.body) or HistoryAccount(target.system, target.billing) not in accounts:
            return {"active": False}
        page = await client._transport.request(
            "GET", PORTAL + "/Home/Pages/faktury",
            params={"sid": target.system, "pp": target.billing},
        )
        client._authenticated(page)
        data = {"home": shape(home.body), "accounts": len(accounts), "bindings": bindings(page.body)}
        try:
            data["payments"] = [(str(p.amount), p.due.isoformat()) for p in current_payments(home.body, target)]
        except PortalChanged as error:
            data["stage"] = str(error)
        for value in re.findall(r'data-charge-value="([^"]+)"', home.body):
            if re.fullmatch(r"\d{1,5}[.,]\d{2}", value) and len(accounts) == 1:
                data["amount"] = value
        hrefs = re.findall(LIST + r"""[^'"\s<>]*""", unescape(page.body))
        for href in hrefs[:2]:
            query = parse_qs(urlsplit(href).query)
            data["query"] = [k for k in query if re.fullmatch('[a-zA-Z]+', k)]
            if target.billing in [v[0] for v in query.values()] and "POST" not in str(data["bindings"]):
                response = await client._transport.request("GET", PORTAL + href)
                data["layout"] = shape(response.body)
                data["status"] = response.status
                break
        data.setdefault("layout", [])
        return data

    return await client._history_request(read)

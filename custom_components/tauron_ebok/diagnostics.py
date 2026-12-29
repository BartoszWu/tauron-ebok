"""Structural diagnostics for current invoices. No raw HTML, URL or account values."""
import re
from html.parser import HTMLParser

from .history import HistoryAccount
from .portal import PORTAL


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
        if row.startswith("@") or re.search("invoice|payment|document|faktur|balance|billing|amount", row, re.I):
            indices.update(range(max(i-4, 0), min(i+5, len(rows))))
    return [rows[i] for i in sorted(indices)[:480]]


async def async_get_config_entry_diagnostics(hass, entry):
    runtime = entry.runtime_data
    target = runtime.history.target
    if not target:
        return {"configured": False}
    client = runtime.client

    async def read():
        home = await client._transport.request("GET", PORTAL)
        client._authenticated(home)
        if HistoryAccount(target.system, target.billing) not in await client._history_accounts():
            return {"active": False}
        page = await client._transport.request(
            "GET", PORTAL + "/Home/Pages/faktury",
            params={"sid": target.system, "pp": target.billing},
        )
        client._authenticated(page)
        return {"layout": shape(page.body), "home": shape(home.body)}

    return await client._history_request(read)

"""Outstanding payment shown for a single active agreement on the portal home."""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from html.parser import HTMLParser

from .history import HistoryAccount, HistoryTarget, history_html
from .models import PortalChanged, number
from .portal import has_session_marker


@dataclass(frozen=True)
class Payment:
    amount: Decimal
    due: date | None


class PaymentTable(HTMLParser):
    def __init__(self):
        super().__init__()
        self.depth = 0
        self.column = self.date_depth = 0
        self.values = []
        self.dates = []
        self.payments = []
        self.amount_depth = 0
        self.display = []
        self.zero = False

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        classes = (attributes.get("class") or "").split()
        if tag == "div":
            self.depth += 1
            if "amount-column" in classes:
                if self.column:
                    raise PortalChanged("Nested payment column")
                self.column = self.depth
                self.display = []
                self.values, self.dates = [], []
            if self.column and "amount" in classes:
                self.amount_depth = self.depth
            if self.column and "date" in classes:
                self.date_depth = self.depth
        if tag == "input" and self.column and "ebok-checkbox-payment" in classes:
            self.values.append(attributes.get("data-charge-value") or "")

    def handle_data(self, data):
        if self.amount_depth:
            self.display.append(data)
        if self.date_depth:
            self.dates.append(data)

    def handle_endtag(self, tag):
        if tag != "div":
            return
        if self.depth == self.amount_depth:
            self.amount_depth = 0
        if self.depth == self.date_depth:
            self.date_depth = 0
        if self.depth == self.column and self.column:
            self.column = 0
            if self.values:
                self.finish_payment()
            elif re.fullmatch(r"0(?:[,.]00)?zł", "".join("".join(self.display).split())):
                self.zero = True
        self.depth = max(0, self.depth - 1)

    def finish_payment(self):
        dates = re.findall(r"\b\d{2}\.\d{2}\.\d{4}\b", " ".join(self.dates))
        if len(self.values) != 1:
            raise PortalChanged("Ambiguous payment")
        raw = self.values[0].strip().replace(",", ".")
        if not re.fullmatch(r"\d+(?:\.\d{1,2})?", raw):
            raise PortalChanged("Invalid payment amount")
        amount = number(raw)
        if amount == 0:
            self.zero = True
            return
        if len(dates) != 1:
            raise PortalChanged("Missing payment deadline")
        try:
            due = datetime.strptime(dates[0], "%d.%m.%Y").date()
        except ValueError:
            raise PortalChanged("Invalid deadline") from None
        if amount and amount > 0:
            self.payments.append(Payment(amount, due))


def current_payment(html: str, target: HistoryTarget) -> Payment:
    accounts = tuple(history_html(html).accounts.values())
    if not has_session_marker(html) or accounts != (HistoryAccount(target.system, target.billing),):
        raise PortalChanged("Cannot isolate current agreement")
    parser = PaymentTable()
    parser.feed(html)
    parser.close()
    if parser.column or len(parser.payments) > 1:
        raise PortalChanged("Ambiguous payment table")
    if parser.payments:
        return parser.payments[0]
    if parser.zero:
        return Payment(Decimal(0), None)
    raise PortalChanged("Payment amount unavailable")

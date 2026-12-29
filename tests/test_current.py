"""Current payments are independent of archived invoice metadata."""
import importlib
import unittest

from test_client import PORTAL, FakeTransport, Response, TauronClient
from test_history import HOME, TARGET

current = importlib.import_module("tauron_ebok.current")
ROW = ('<div class="amount-column"><input class="ebok-checkbox-payment" '
       'data-charge-value="123,45"><div class="date">Termin: 18.01.2027</div></div>')


class PaymentTest(unittest.IsolatedAsyncioTestCase):
    async def test_current_payment_only_reads_home(self):
        transport = FakeTransport(Response(200, PORTAL, HOME + ROW))
        payment = await TauronClient(transport, "u", "p").fetch_payment(TARGET)
        self.assertEqual(str(payment.amount), "123.45")
        self.assertEqual(payment.due.isoformat(), "2027-01-18")
        self.assertEqual([c[:2] for c in transport.calls], [("GET", PORTAL)])

    def test_require_one_selected_agreement(self):
        other = HOME.replace("synthetic-billing", "other")
        for html in [other, HOME + other, ""]:
            with self.assertRaises(current.PortalChanged):
                current.current_payment(html + ROW, TARGET)

    def test_explicit_zero_only(self):
        zero = '<div class="amount-column"><div class="amount">0,00&nbsp;zł</div></div>'
        payment = current.current_payment(HOME + zero, TARGET)
        self.assertEqual(payment.amount, 0)
        self.assertIsNone(payment.due)
        for html in ["", ROW + ROW, ROW.replace("123,45", "bad"), ROW.replace("18.01", "32.01")]:
            with self.assertRaises(current.PortalChanged):
                current.current_payment(HOME + html, TARGET)

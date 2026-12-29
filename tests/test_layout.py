import importlib
import unittest

from test_client import client_module

shape = importlib.import_module("tauron_ebok.diagnostics").shape


class LayoutTest(unittest.TestCase):
    def test_only_structure_and_types(self):
        rows = shape('<div class="invoice" data-contract="private"><a href="/private">'
                     'Private name 12,34 zł</a><script>private</script></div>')
        self.assertIn("@zł,decimal", rows)
        self.assertNotIn("private", str(rows).lower())
        self.assertNotIn("12", str(rows))


class PaymentTest(unittest.TestCase):
    def test_isolate_agreement(self):
        from test_history import TARGET, HOME
        current = importlib.import_module("tauron_ebok.current")
        row = ('<div class="amount-column"><input class="ebok-checkbox-payment" '
               'data-charge-value="123,45"><div class="date">Termin: 18.01.2027</div></div>')
        payment, = current.current_payments(HOME + row, TARGET)
        self.assertEqual(str(payment.amount), "123.45")
        self.assertEqual(payment.due.isoformat(), "2027-01-18")
        with self.assertRaises(current.PortalChanged):
            current.current_payments(HOME.replace("synthetic-billing", "other") + row, TARGET)

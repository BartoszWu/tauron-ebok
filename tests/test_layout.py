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

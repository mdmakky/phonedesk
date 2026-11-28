import unittest

from realink.engine.phonebook import Entry, name_lookup


class NameLookupTest(unittest.TestCase):
    def test_matches_with_and_without_country_code(self):
        name = name_lookup([Entry("Ma", ("01700-000001",), "", None), Entry("Desk", ("123",), "", None)])
        self.assertEqual(name("+8801700000001"), "Ma")
        self.assertEqual(name("123"), "Desk")
        self.assertEqual(name("9123"), "9123")
        self.assertEqual(name("bKash"), "bKash")

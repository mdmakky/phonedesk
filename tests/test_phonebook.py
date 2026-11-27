import unittest
from datetime import datetime

from realink.engine.phonebook import Entry, parse


def card(*lines):
    return "\r\n".join(("BEGIN:VCARD", "VERSION:3.0", *lines, "END:VCARD")) + "\r\n"


class PhonebookTest(unittest.TestCase):
    def test_contact_with_two_numbers(self):
        text = card("FN:Ayesha\\, R", "TEL;TYPE=CELL:+880 17", "TEL;TYPE=HOME:02-9")
        self.assertEqual(parse(text), [Entry("Ayesha, R", ("+880 17", "02-9"), "", None)])

    def test_history_entry_has_kind_and_time(self):
        [e] = parse(card("FN:", "TEL:123", "X-IRMC-CALL-DATETIME;MISSED:20261128T010203"))
        self.assertEqual((e.name, e.numbers, e.kind), ("", ("123",), "Missed"))
        self.assertEqual(e.when, datetime(2026, 11, 28, 1, 2, 3))

    def test_quoted_printable_name_split_over_lines(self):
        text = card("FN;CHARSET=UTF-8;ENCODING=QUOTED-PRINTABLE:=E0=A6=AE=", "=E0=A6=BE", "TEL:1")
        self.assertEqual(parse(text), [Entry("মা", ("1",), "", None)])

    def test_trailing_equals_elsewhere_does_not_join_lines(self):
        text = card("FN;ENCODING=QUOTED-PRINTABLE:A", "NOTE:abc==", "TEL:1")
        self.assertEqual(parse(text)[0].numbers, ("1",))

    def test_folded_line_and_bad_date(self):
        [e] = parse(card("FN:Long", " Name", "TEL:1", "X-IRMC-CALL-DATETIME;DIALED:junk"))
        self.assertEqual((e.name, e.kind, e.when), ("LongName", "Outgoing", None))

    def test_empty_card_is_skipped(self):
        self.assertEqual(parse(card("FN:", "N:;;;;") + "noise"), [])

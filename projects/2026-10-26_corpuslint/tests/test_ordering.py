"""The order of custody steps: across New Year, across time zones, and around
timestamps that cannot be read."""

from __future__ import annotations

import calendar
import random
import unittest

from corpuslint import lint


def _chain(*stamps):
    """The order and timestamp findings for one document with these steps."""
    steps = [{"actor": "a", "operation": "o", "timestamp": t} for t in stamps]
    r = lint({"name": "n", "documents": [{
        "id": "d",
        "testimony_class": "perception",
        "origin": "sensor://a",
        "chain_of_custody": steps,
    }]})
    return r.rule_ids()


class NewYear(unittest.TestCase):
    def test_forward_across_new_year_is_clean(self):
        self.assertEqual(_chain("2026-12-31T23:00:00Z", "2027-01-01T01:00:00Z"), [])

    def test_backward_across_new_year_fires(self):
        self.assertEqual(_chain("2027-01-02T10:00:00Z", "2026-12-30T10:00:00Z"), ["CORP-005"])

    def test_forward_across_a_short_month_is_clean(self):
        self.assertEqual(_chain("2027-02-28T23:00:00Z", "2027-03-01T01:00:00Z"), [])


class Offsets(unittest.TestCase):
    def test_later_step_west_of_utc_is_clean(self):
        self.assertEqual(_chain("2026-12-01T18:00:00Z", "2026-12-01T11:00:00-08:00"), [])

    def test_earlier_step_east_of_utc_fires(self):
        self.assertEqual(_chain("2026-12-01T10:00:00Z", "2026-12-01T14:30:00+05:30"), ["CORP-005"])

    def test_offset_without_colon(self):
        self.assertEqual(_chain("2026-12-01T10:00:00Z", "2026-12-01T14:30:00+0530"), ["CORP-005"])
        self.assertEqual(_chain("2026-12-01T10:00:00Z", "2026-12-01T15:31:00+0530"), [])

    def test_missing_offset_is_utc(self):
        self.assertEqual(_chain("2026-12-01T10:00:00Z", "2026-12-01T10:00:00"), [])
        self.assertEqual(_chain("2026-12-01T10:00:00Z", "2026-12-01T09:59:59"), ["CORP-005"])


class Precision(unittest.TestCase):
    def test_no_seconds(self):
        self.assertEqual(_chain("2026-10-26T10:00Z", "2026-10-26T09:00Z"), ["CORP-005"])
        self.assertEqual(_chain("2026-10-26T10:00Z", "2026-10-26T10:00:01Z"), [])

    def test_fraction_of_a_second(self):
        self.assertEqual(_chain("2026-10-26T10:00:00.5Z", "2026-10-26T10:00:00.25Z"), ["CORP-005"])
        self.assertEqual(_chain("2026-10-26T10:00:00.25Z", "2026-10-26T10:00:00.5Z"), [])

    def test_lower_case_and_space_separator(self):
        self.assertEqual(_chain("2026-10-26 10:00:00z", "2026-10-26t10:00:01z"), [])


class Unreadable(unittest.TestCase):
    def test_unreadable_step_does_not_hide_a_step_back(self):
        self.assertEqual(
            _chain("2026-10-26T10:00:00Z", "26 Oct 2026", "2026-10-26T09:00:00Z"),
            ["CORP-005", "CORP-014"],
        )

    def test_unreadable_step_in_an_ordered_chain(self):
        self.assertEqual(
            _chain("2026-10-26T10:00:00Z", "26 Oct 2026", "2026-10-26T11:00:00Z"),
            ["CORP-014"],
        )

    def test_impossible_values(self):
        for ts in (
            "2026-02-30T10:00:00Z",
            "2026-10-26T24:00:00Z",
            "2026-10-26T10:00:60Z",
            "2026-10-26T10:00:00+24:00",
            "2026-10-26T10:00:00+05:60",
            "2026-10-26T10:00:00Z\n",
            "2026-10-26",
        ):
            with self.subTest(ts=ts):
                self.assertEqual(_chain(ts), ["CORP-014"])

    def test_missing_timestamp_is_not_also_unreadable(self):
        self.assertEqual(_chain(""), ["CORP-004"])


class AgainstAnIndependentClock(unittest.TestCase):
    def _stamp(self, rng, epoch):
        """The same instant written with a random offset, and the instant
        worked out again from the written fields."""
        offset = rng.randrange(-12 * 60, 14 * 60 + 1)
        days, rest = divmod(epoch + offset * 60, 86400)
        year = 1970
        while days >= 365 + calendar.isleap(year):
            days -= 365 + calendar.isleap(year)
            year += 1
        month = 1
        while days >= calendar.monthrange(year, month)[1]:
            days -= calendar.monthrange(year, month)[1]
            month += 1
        fields = (year, month, days + 1, rest // 3600, rest // 60 % 60, rest % 60)
        text = "%04d-%02d-%02dT%02d:%02d:%02d" % fields
        text += "%s%02d:%02d" % ("-" if offset < 0 else "+", abs(offset) // 60, abs(offset) % 60)
        return text, calendar.timegm(fields) - offset * 60

    def test_random_pairs(self):
        rng = random.Random(20261026)
        start = calendar.timegm((2025, 1, 1, 0, 0, 0))
        end = calendar.timegm((2028, 12, 31, 0, 0, 0))
        for _ in range(2000):
            first = rng.randrange(start, end)
            a, at = self._stamp(rng, first)
            b, bt = self._stamp(rng, first + rng.randint(-3600, 3600))
            self.assertEqual(_chain(a, b), ["CORP-005"] if bt < at else [], (a, b))


if __name__ == "__main__":
    unittest.main()

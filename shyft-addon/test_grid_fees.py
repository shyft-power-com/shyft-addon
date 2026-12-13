import unittest
from unittest import mock

import grid_fees

WINDOWS = {"ht": ["16:30-20:15"], "nt": ["22:45-06:00"]}
ENTRY = {"vnb_id": "3", "name": "Netz A", "plz": "52070", "ort": "Aachen",
         "pb": {"status": "vorlaeufig", "preisblatt_url": "https://example.org/pb.pdf", "m3_quartale_aktiv": "1,4",
                "m3_ht_ct_kwh": 15.0, "m3_st_ct_kwh": 9.7, "m3_nt_ct_kwh": 0.97,
                "zf": {"1": WINDOWS, "4": WINDOWS}}}


class Response:
    status_code = 200

    def raise_for_status(self):
        pass

    def json(self):
        return [ENTRY, {"vnb_id": "84", "name": "Ohne Preisblatt"}]


class GridFeesTest(unittest.TestCase):
    def setUp(self):
        grid_fees._cache.clear()
        patcher = mock.patch.object(grid_fees.requests, "get", return_value=Response())
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_list_only_has_operators_with_data(self):
        self.assertEqual(grid_fees.operators(2026), [{"id": "3", "name": "Netz A", "place": "52070 Aachen"}])

    def test_fees_are_gross_and_windows_split_at_midnight(self):
        result = grid_fees.fees_for("3", 2026)
        self.assertEqual(result["fees"], {"ht": 17.85, "st": 11.54, "nt": 1.15})
        self.assertEqual(result["quarters"], [1, 4])
        self.assertEqual(len(result["windows"]), 7 * 3)
        monday = [w for w in result["windows"] if w["weekday"] == 0]
        self.assertEqual(monday, [
            {"weekday": 0, "from": 16, "fromMinute": 30, "to": 20, "toMinute": 15, "tariff": "ht"},
            {"weekday": 0, "from": 0, "to": 6, "tariff": "nt"},
            {"weekday": 0, "from": 22, "fromMinute": 45, "to": 24, "tariff": "nt"}])
        self.assertTrue(any("vorläufig" in w for w in result["warnings"]))

    def test_unknown_operator(self):
        with self.assertRaises(grid_fees.Failed):
            grid_fees.fees_for("84", 2026)

    def test_outdated_only_for_modul3_with_operator(self):
        config = {"electricityTariffMode": "dynamic_variable", "electricityGridOperatorId": "3",
                  "electricityGridOperatorYear": 2026}
        self.assertFalse(grid_fees.outdated(config, 2026))
        self.assertTrue(grid_fees.outdated(config, 2027))
        self.assertFalse(grid_fees.outdated({**config, "electricityTariffMode": "dynamic"}, 2027))
        self.assertFalse(grid_fees.outdated({**config, "electricityGridOperatorId": ""}, 2027))


if __name__ == "__main__":
    unittest.main()

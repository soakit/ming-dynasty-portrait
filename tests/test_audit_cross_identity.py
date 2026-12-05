from __future__ import annotations

import unittest

from scripts import audit_cross_identity as module


class CrossIdentityTests(unittest.TestCase):
    def test_blood_relations_are_explicitly_allowed(self) -> None:
        self.assertTrue(module.is_blood_related("zhu_di", "zhu_gaochi"))
        self.assertTrue(module.is_blood_related("nurhaci", "hong_taiji"))
        self.assertTrue(module.is_blood_related("yan_song", "yan_shifan"))
        self.assertTrue(module.is_blood_related("li_chengliang", "li_rusong"))
        self.assertTrue(module.is_blood_related("xu_da", "xu_huizu"))
        self.assertFalse(module.is_blood_related("yan_song", "zhang_cong"))


if __name__ == "__main__":
    unittest.main()

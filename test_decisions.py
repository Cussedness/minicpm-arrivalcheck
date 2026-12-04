"""Regression checks for version conflicts and incomplete evidence in a receiving batch."""
import unittest
from receive import decide
from read_note import qty_value


ORDER = {"PO-31": [{"sku": "T-44", "qty": 24, "unit": "卷", "name": "纸胶带"}]}


def reading(file, quantity, dn="DN-101", digest=None):
    return {"file": file, "dn": dn, "po": "PO-31", "sha256": digest or file,
            "read_error": None, "items": [{"row": 1, "sku": "T-44", "unit": "卷", "qty": quantity}]}


class ReceivingDecisions(unittest.TestCase):
    def test_later_conflict_retracts_first_draft(self):
        docs = [reading("a", 24), reading("b", 19)]
        decide(docs, ORDER)
        self.assertEqual([d["state"] for d in docs], ["review", "review"])
        self.assertEqual({i["kind"] for i in docs[1]["issues"]}, {"conflict", "short"})

    def test_copy_does_not_become_second_delivery(self):
        docs = [reading("a", 24), reading("b", 24)]
        decide(docs, ORDER)
        self.assertEqual([d["state"] for d in docs], ["pass", "duplicate"])

    def test_distinct_notes_on_one_order_need_batch_verification(self):
        docs = [reading("a", 24), reading("b", 24, dn="DN-102")]
        decide(docs, ORDER)
        self.assertTrue(all(d["state"] == "review" for d in docs))
        self.assertTrue(all(d["issues"][0]["kind"] == "order_overlap" for d in docs))

    def test_unreadable_quantity_is_not_assumed(self):
        docs = [reading("a", None)]
        decide(docs, ORDER)
        self.assertEqual(docs[0]["issues"][0]["kind"], "unreadable")
        for value in ("24/19", "约24", "###", -24, True):
            self.assertIsNone(qty_value(value))


if __name__ == "__main__":
    unittest.main()

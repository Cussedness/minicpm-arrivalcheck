"""Regression checks for version conflicts and incomplete evidence in a receiving batch."""
import unittest
from receive import decide, validate_rescans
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

    def test_two_photos_need_an_explicit_rescan_link(self):
        docs = [reading("source", None), reading("new", 24)]
        decide(docs, ORDER)
        self.assertEqual([d["state"] for d in docs], ["review", "review"])
        decide(docs, ORDER, [("source", "new")])
        self.assertEqual([d["state"] for d in docs], ["superseded", "pass"])
        self.assertIsNone(docs[0]["items"][0]["qty"])
        self.assertEqual(docs[0]["replaced_by"], "new")
        self.assertEqual(docs[1]["rescanned_from"], "source")
        decide(docs, ORDER)
        self.assertNotIn("replaced_by", docs[0])
        self.assertNotIn("rescanned_from", docs[1])

    def test_clear_short_quantity_is_still_held(self):
        docs = [reading("source", None), reading("new", 19)]
        decide(docs, ORDER, [("source", "new")])
        self.assertEqual([d["state"] for d in docs], ["superseded", "review"])
        self.assertEqual([i["kind"] for i in docs[1]["issues"]], ["short"])

    def test_bad_rescan_holds_other_copies_with_either_note_number(self):
        docs = [reading("source", None), reading("copy", 24, "DN-102"), reading("new", 24, "DN-102")]
        decide(docs, ORDER, [("source", "new")])
        self.assertTrue(all(d["state"] == "review" for d in docs))
        self.assertTrue(all("rescan_mismatch" in {i["kind"] for i in d["issues"]} for d in docs))

    def test_rescan_can_only_fill_missing_quantities(self):
        for alteration in ("unit", "sku", "duplicate", "lost_row", "known_qty", "unreadable", "wrong_po", "same_image"):
            with self.subTest(alteration=alteration):
                source, new = reading("source", None), reading("new", 24)
                for doc in (source, new):
                    doc["items"].append({"row": 2, "sku": "P-120", "unit": "包", "qty": 12})
                if alteration == "unit":
                    new["items"][0]["unit"] = "箱"
                elif alteration == "sku":
                    new["items"][0]["sku"] = "P-999"
                elif alteration == "duplicate":
                    new["items"].append(dict(new["items"][0]))
                elif alteration == "lost_row":
                    new["items"].pop()
                elif alteration == "known_qty":
                    new["items"][1]["qty"] = 13
                elif alteration == "unreadable":
                    new["items"][0]["qty"] = None
                elif alteration == "wrong_po":
                    new["po"] = "PO-32"
                elif alteration == "same_image":
                    new["sha256"] = source["sha256"]
                decide([source, new], ORDER, [("source", "new")])
                self.assertEqual((source["state"], new["state"]), ("review", "review"))
                self.assertTrue(all("rescan_mismatch" in {i["kind"] for i in d["issues"]} for d in (source, new)))

    def test_rescan_preserves_other_conflicts_and_split_deliveries(self):
        for third, expected in ((reading("third", 19), "conflict"),
                                (reading("third", 24, "DN-102"), "order_overlap"),
                                (reading("third", 19, digest="new"), "conflict")):
            with self.subTest(expected=expected, third=third):
                docs = [reading("source", None), reading("new", 24), third]
                decide(docs, ORDER, [("source", "new")])
                self.assertEqual([d["state"] for d in docs], ["superseded", "review", "review"])
                self.assertTrue(all(expected in {i["kind"] for i in d["issues"]} for d in docs[1:]))

    def test_rescan_pairs_must_be_distinct_files_in_the_batch(self):
        for pairs in ([("x", "missing")], [("x", "x")], [("x", "y"), ("y", "z")],
                      [("x", "z"), ("y", "z")]):
            with self.subTest(pairs=pairs), self.assertRaises(ValueError):
                validate_rescans(["x", "y", "z"], pairs)


if __name__ == "__main__":
    unittest.main()

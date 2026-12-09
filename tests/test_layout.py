import json, os, sys, unittest
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src"))
import layout as L

RULES = L.load_rules()
PLAN = json.load(open(os.path.join(HERE, "..", "proekty", "primer", "kvartira.json"), encoding="utf-8"))


def rect(i): return (i["x"], i["y"], i["x"] + i["w"], i["y"] + i["d"])


class T(unittest.TestCase):
    def setUp(self):
        self.res = L.run(PLAN, RULES)

    def test_example_all_placed(self):
        self.assertEqual(self.res["warnings"], [])
        self.assertEqual(sum(len(r["items"]) for r in self.res["rooms"]), 14)

    def test_no_overlap_and_inside(self):
        for r in self.res["rooms"]:
            room = {"x": r["x"], "y": r["y"], "w": r["w"], "d": r["d"]}
            rs = [rect(i) for i in r["items"]]
            for a in rs:
                self.assertTrue(L.inside(a, room))
            for k, a in enumerate(rs):
                for b in rs[k + 1:]:
                    self.assertFalse(L.rect_hit(a, b))

    def test_door_zone_free(self):
        for pr, r in zip(PLAN["rooms"], self.res["rooms"]):
            for d in pr["doors"]:
                z = L.door_zone(pr, d, RULES["dver_zona"])
                for i in r["items"]:
                    self.assertFalse(L.rect_hit(rect(i), z), (r["id"], i["name"]))

    def test_tall_item_not_covering_window(self):
        for pr, r in zip(PLAN["rooms"], self.res["rooms"]):
            for w in pr["windows"]:
                a, b = L.opening_span(pr, w)
                for i in r["items"]:
                    if i["h"] > RULES["oknо_visota"][0] and i["wall"] == w["wall"]:
                        ra, rb = (i["x"], i["x"] + i["w"]) if w["wall"] in "NS" else (i["y"], i["y"] + i["d"])
                        self.assertFalse(ra < b and a < rb)

    def test_tiny_room_refuses(self):
        plan = {"rooms": [{"id": "x", "type": "bedroom", "x": 0, "y": 0, "w": 1.4, "d": 1.4,
                           "doors": [{"wall": "S", "pos": 0.5, "width": 0.8}], "windows": []}]}
        res = L.run(plan, RULES)
        self.assertEqual(len(res["rooms"][0]["items"]), 0)
        self.assertEqual(len(res["warnings"]), 3)


if __name__ == "__main__":
    unittest.main()

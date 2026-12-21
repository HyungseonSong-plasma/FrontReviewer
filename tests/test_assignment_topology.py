import unittest
from frontreviewer import audit, compare_topology, compare_spatial_relationships

class AssignmentTopologyTests(unittest.TestCase):
    def test_topology_extra_and_wrong_order(self):
        r=compare_topology({"root":["list","detail"],"detail":["input","preview"]},
                           {"root":["detail","list"],"detail":["input","preview","other"]})
        self.assertEqual(len(r["findings"]),2)
    def test_authorized_topology(self):
        r=compare_topology({"root":["list","detail"]},{"root":["detail","list"]},{"root":["detail","list"]})
        self.assertFalse(r["findings"])
    def test_geometry_unknown_and_mismatch(self):
        r=compare_spatial_relationships([("a","left_of","b"),("a","above","b"),("a","contains","c")],
                                        {"a":[0,0,20,20],"b":[25,0,25,20]})
        self.assertEqual([c["status"] for c in r["checks"]],["pass","mismatch","unobserved"])
    def test_transfer_derivation(self):
        facts=[("list",k,v) for k,v in [("operation","assign_between_groups"),("interaction","direct_manipulation"),("collection","contextual_records"),("selection","entity"),("editable","yes")]]
        req={x["property"]:x["expected"] for x in audit(facts,[])["requirements"]}
        self.assertEqual(req["transfer_validation"],"live_context_source_destination")
        self.assertEqual(req["transfer_settings"],"preserve_record_state")
    def test_protection_and_scope(self):
        facts=[("item",k,v) for k,v in [("record_mutability","mixed"),("authority","upstream"),("source","upstream_decided"),("editor","downstream_record"),("selection","entity"),("editable","yes")]]
        req={x["property"]:x["expected"] for x in audit(facts,[])["requirements"]}
        self.assertEqual(req["write_identity"],"entity_and_origin")
        self.assertEqual(req["lock_affordance"],"visible_disabled")

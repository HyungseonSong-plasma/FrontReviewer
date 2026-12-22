import unittest
from frontreviewer import infer

def req(facts):
    known,_=infer(facts)
    return {(s,p,v) for s,p,v in known if p.startswith("requires:")}

class PermissionProvenanceTests(unittest.TestCase):
    def test_mixed_origin_is_separate_from_permissions(self):
        facts=[(s,p,v) for s in ("equipment","documents") for p,v in
               [("operation","edit_record"),("record_origin","mixed"),
                ("authorization","explicit_operation_permissions"),("permission_model","independent_operations"),
                ("permission","edit_allowed")]]
        r=req(facts)
        for s in ("equipment","documents"):
            self.assertIn((s,"requires:permission_basis","operation_permission_not_origin"),r)
            self.assertIn((s,"requires:operation_availability","independent_edit_and_delete"),r)
            self.assertIn((s,"requires:edit_availability","enabled_when_permitted"),r)
            self.assertNotIn((s,"requires:lock_affordance","visible_disabled"),r)
    def test_provenance_alone_neither_locks_nor_grants(self):
        self.assertEqual(req([("r","record_origin","mixed"),("r","operation","edit_record")]),set())
    def test_explicit_unknown_permission_does_not_grant_edit(self):
        r=req([("r","operation","edit_record"),("r","authorization","explicit_operation_permissions"),("r","permission","unknown")])
        self.assertEqual(r,{("r","requires:permission_uncertainty","explain_and_gate")})
    def test_authoritative_protection_still_applies(self):
        r=req([("r","record_mutability","mixed"),("r","authority","upstream")])
        self.assertIn(("r","requires:lock_affordance","visible_disabled"),r)
        self.assertIn(("r","requires:write_policy","reject_authoritative_mutation"),r)

    def test_origin_feedback_derived_from_permission_separation(self):
        facts=[(s,p,v) for s in ("document","asset") for p,v in
               [("operation","edit_record"),("record_origin","mixed"),
                ("authorization","explicit_operation_permissions"),("feedback","origin_and_permission")]]
        r=req(facts)
        for s in ("document","asset"):
            self.assertIn((s,"requires:origin_feedback","consistent_with_selected_record"),r)
            self.assertIn((s,"requires:permission_feedback","accurate_independent_restrictions"),r)
    def test_no_feedback_claim_no_feedback_requirement(self):
        r=req([("r","operation","edit_record"),("r","record_origin","mixed"),
               ("r","authorization","explicit_operation_permissions")])
        self.assertNotIn(("r","requires:origin_feedback","consistent_with_selected_record"),r)

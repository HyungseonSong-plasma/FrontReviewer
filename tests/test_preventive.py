import copy
import unittest
from frontreviewer.preventive import (make_intent_task, validate_mapping, compile_plan,
    build_generation_prompt, MAP_SCHEMA)

BRIEF=("Edit a selected record. Save explicitly. Discard pending edits. "
       "Switch to another record. Use a selectable table row with nested independent actions. "
       "Filter the record list. Add a record and select it. Other settings are read-only.")

def fact(task,p,v,quote,basis="INTERPRETED"):
    start=task["brief"].index(quote)
    return {"predicate":p,"value":v,"basis":basis,"anchors":[{"start":start,"end":start+len(quote),"quote":quote}]}

def mapping(task,scopes,unresolved=None):
    return {"schema":MAP_SCHEMA,"task_sha256":task["task_sha256"],"status":"MAPPED",
            "scopes":[{"id":sid,"label":sid,"facts":fs} for sid,fs in scopes],
            "unresolved":unresolved or [],"abstain_reason":None}

def props(plan,scope):
    return {c["property"]:c["expected"] for c in plan["constraints"] if c["scope"]==scope}

class PreventiveTests(unittest.TestCase):
    def setUp(self):
        self.t=make_intent_task(BRIEF)
        f=lambda p,v,q:fact(self.t,p,v,q)
        self.fs=[f("editable","yes","Edit a selected record"),f("selection","entity","Edit a selected record"),
                 f("commit","explicit","Save explicitly"),f("dismiss","available","Discard pending edits"),
                 f("navigation","switch_entity","Switch to another record")]
        self.m=mapping(self.t,[("editor",self.fs)])

    def test_multi_step_derivation(self):
        plan=compile_plan(self.t,self.m)
        self.assertEqual(props(plan,"editor")["commit_target"],"original_entity")
        self.assertEqual(props(plan,"editor")["draft_navigation"],"preserve_or_confirm")
        c=next(c for c in plan["constraints"] if c["property"]=="commit_target")
        self.assertEqual(c["rule"],"R.commit_target")
        self.assertEqual(len(c["premise_evidence"]),4)
        self.assertEqual(c["status"],"CONDITIONAL_ON_SOURCE_INTERPRETATION")
        self.assertGreaterEqual(plan["summary"]["constraints"],8)

    def test_separate_scopes_no_join(self):
        m=mapping(self.t,[("editor",self.fs[:2]),("dialog",self.fs[2:])])
        p=compile_plan(self.t,m)
        self.assertNotIn("commit_target",props(p,"editor"))
        self.assertNotIn("commit_target",props(p,"dialog"))
        self.assertNotIn("draft",props(p,"editor"))
        self.assertNotIn("draft",props(p,"dialog"))

    def test_source_tamper(self):
        t=copy.deepcopy(self.t);t["brief"]+="!"
        with self.assertRaises(ValueError):compile_plan(t,self.m)

    def test_response_wrong_task(self):
        m=copy.deepcopy(self.m);m["task_sha256"]="0"*64
        with self.assertRaises(ValueError):compile_plan(self.t,m)

    def test_anchor_wrong_offset(self):
        m=copy.deepcopy(self.m);m["scopes"][0]["facts"][0]["anchors"][0]["start"]+=1
        with self.assertRaises(ValueError):compile_plan(self.t,m)

    def test_duplicate_facts_rejected(self):
        m=copy.deepcopy(self.m);m["scopes"][0]["facts"].append(m["scopes"][0]["facts"][0])
        with self.assertRaises(ValueError):compile_plan(self.t,m)

    def test_no_derived_fact_injection(self):
        for p,v in [("principle","transaction_boundary"),("requires:draft","isolated"),("arbitrary","value")]:
            m=mapping(self.t,[("x",[fact(self.t,p,v,"Edit a selected record")])])
            with self.assertRaises(ValueError):compile_plan(self.t,m)

    def test_missing_permission_not_invented(self):
        p=compile_plan(self.t,self.m)
        self.assertNotIn("edit_availability",props(p,"editor"))
        self.assertNotIn("permission_uncertainty",props(p,"editor"))

    def test_scope_conflict(self):
        m=mapping(self.t,[("x",self.fs+[fact(self.t,"selection","multiple","Edit a selected record")])])
        p=compile_plan(self.t,m)
        self.assertFalse(p["constraints"])
        self.assertEqual(p["conflicts"][0]["kind"],"CONTRADICTORY_SCOPE_FACTS")

    def test_derived_conflict_not_executable(self):
        fs=[fact(self.t,"selection","entity","Edit a selected record"),
            fact(self.t,"collection","related_records","Filter the record list"),
            fact(self.t,"source","upstream_decided","Edit a selected record"),
            fact(self.t,"collection","derived_records","Filter the record list")]
        p=compile_plan(self.t,mapping(self.t,[("x",fs)]))
        self.assertNotIn("collection_scope",props(p,"x"))
        self.assertTrue(any(c["kind"]=="DERIVED_REQUIREMENT_CONFLICT" for c in p["conflicts"]))

    def test_frontier_not_constraint(self):
        p=compile_plan(self.t,mapping(self.t,[("x",self.fs[:3])]))
        self.assertNotIn("draft",props(p,"x"))
        self.assertTrue(any(x["predicate"]=="dismiss" and x["value"]=="available" for x in p["missing_premises"]))

    def test_permissions_independent(self):
        fs=[fact(self.t,"operation","edit_record","Edit a selected record"),
            fact(self.t,"record_origin","mixed","Other settings are read-only"),
            fact(self.t,"authorization","explicit_operation_permissions","Other settings are read-only"),
            fact(self.t,"permission_model","independent_operations","Other settings are read-only")]
        p=compile_plan(self.t,mapping(self.t,[("x",fs)]))
        self.assertEqual(props(p,"x")["operation_availability"],"independent_edit_and_delete")
        self.assertNotIn("edit_availability",props(p,"x"))

    def test_abstain(self):
        m={"schema":MAP_SCHEMA,"task_sha256":self.t["task_sha256"],"status":"ABSTAIN","scopes":[],"unresolved":[],"abstain_reason":"insufficient context"}
        p=compile_plan(self.t,m)
        self.assertEqual(p["constraints"],[])
        self.assertEqual(p["mapping_status"],"ABSTAIN")

    def test_prompt_preserves_original(self):
        p=compile_plan(self.t,self.m)
        b=build_generation_prompt(self.t,self.m,p)
        self.assertIn(BRIEF,b["prompt"])
        self.assertIn("R.commit_target",b["prompt"])
        self.assertEqual(b["plan_sha256"],p["plan_sha256"])
        self.assertEqual(build_generation_prompt(self.t,self.m),b)
        p["constraints"].clear()
        with self.assertRaises(ValueError):build_generation_prompt(self.t,self.m,p)

    def test_unicode_anchoring(self):
        task=make_intent_task("레코드를 선택해 편집한다. 저장은 명시적으로 실행한다.")
        m=mapping(task,[("x",[fact(task,"selection","entity","레코드를 선택해 편집한다."),fact(task,"editable","yes","레코드를 선택해 편집한다.")])])
        self.assertEqual(props(compile_plan(task,m),"x")["state_scope"],"entity")

    def test_vocabulary_never_contains_derived(self):
        self.assertNotIn("principle",self.t["vocabulary"])
        self.assertFalse(any(k.startswith("requires:") for k in self.t["vocabulary"]))

    def test_no_unverified_rules_activated(self):
        from frontreviewer.reasoning import RULES
        active={r.id for r in RULES}
        self.assertTrue(all(c["rule"] in active for c in compile_plan(self.t,self.m)["constraints"]))

    def test_host_adapter_single_call(self):
        from frontreviewer.preventive import prepare_generation
        calls=[]
        def adapter(task):
            calls.append(task["task_sha256"])
            return self.m
        result=prepare_generation(BRIEF,adapter)
        self.assertEqual(len(calls),1)
        self.assertEqual(result["plan"]["plan_sha256"],result["generation"]["plan_sha256"])
        self.assertIn("SOURCE-QUALIFIED SPECIFICATION COMPLETION",result["generation"]["prompt"])
        self.assertEqual(result["generation"]["specification_sha256"],result["specification_completion"]["plan_sha256"])

    def test_unique_quote_resolves_offsets(self):
        m=copy.deepcopy(self.m);a=m["scopes"][0]["facts"][0]["anchors"][0]
        m["scopes"][0]["facts"][0]["anchors"]=[{"quote":a["quote"]}]
        self.assertEqual(compile_plan(self.t,m),compile_plan(self.t,self.m))

    def test_ambiguous_quote_requires_offsets(self):
        t=make_intent_task("Edit record. Edit record.")
        m=mapping(t,[("x",[{"predicate":"editable","value":"yes","basis":"INTERPRETED","anchors":[{"quote":"Edit record."}]}])])
        with self.assertRaises(ValueError):compile_plan(t,m)

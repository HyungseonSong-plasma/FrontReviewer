import unittest
from copy import deepcopy
from hashlib import sha256
from itertools import product
from unittest.mock import patch
import json

from frontreviewer import applicability as a
from frontreviewer.functional_closure import MATRIX, _closure
from frontreviewer.specification_completion import (
    complete_specification, attach_applicability_evidence, generation_handoff, build_specification_prompt
)
from frontreviewer.html_review import review_html

def digest(x):return sha256(x.encode()).hexdigest()

def evidence(plan):
    task=a.make_applicability_task(plan["brief"],plan["functional_closure"],plan["counterexample_discovery"])
    return task,{**{k:task[k] for k in ("source_sha256","closure_sha256","counterexample_sha256")},"sources":[],"assertions":[]}

def question(task,subject,*,context=None,kind="GUARD"):
    matched=[q for q in task["questions"] if q["kind"]==kind and q["subject"]==subject and (context is None or q["context_id"]==context)]
    assert len(matched)==1,(subject,matched)
    return matched[0]

def assertion(packet,q,value,quote,*,kind="PRODUCT_CONTRACT"):
    sid="doc:"+str(len(packet["sources"]))
    packet["sources"].append({"id":sid,"kind":kind,"text":quote,"sha256":digest(quote)})
    packet["assertions"].append({"question_id":q["id"],"source_id":sid,"value":value,
                                 "span":{"start":0,"end":len(quote),"quote":quote},"reason":"Fixture: explicitly declared scoped policy."})

def decide(plan,packet=None):
    return a.decide_applicability(plan["brief"],plan["functional_closure"],plan["counterexample_discovery"],packet)

def find(report,name,*,context=None):
    found=[r for r in report["decisions"] if (r["model"] or r["capability"])==name and (context is None or r["context_id"]==context)]
    assert len(found)==1,(name,found)
    return found[0]

class GuardPathTests(unittest.TestCase):
    def test_fixed_point_antichain_removes_redundant_paths(self):
        matrix=(("rule1",("facet:x",),"a",("g1",)),("rule2",("facet:x",),"a",("g2",)),
                ("rule3",("cap:a",),"b",("g3",)),("rule4",("cap:b",),"a",("g4",)),
                ("rule5",("cap:b",),"c",()),("rule6",("facet:x",),"c",("g1",)))
        with patch.object(a,"MATRIX",matrix):
            a._paths.cache_clear()
            try:
                found=a._paths(("facet:x",))
                self.assertEqual(set(found["a"]),{frozenset(("g1",)),frozenset(("g2",))})
                self.assertEqual(set(found["c"]),{frozenset(("g1",)),frozenset(("g2","g3"))})
            finally:a._paths.cache_clear()

    def test_all_truth_states_two_alternative_paths(self):
        ctx=("frame","demo")
        paths=(frozenset(["g1"]),frozenset(["g2"]))
        for x,y in product(("TRUE","FALSE","UNKNOWN","CONFLICT"),repeat=2):
            answers={a._question_id(ctx,"GUARD",g):{"status":v} for g,v in (("g1",x),("g2",y))}
            actual=a._evaluate_paths(paths,ctx,answers)
            expected=("SUPPORTED" if "TRUE" in (x,y) else "CONDITIONAL" if "UNKNOWN" in (x,y) else "CONFLICT" if "CONFLICT" in (x,y) else "REFUTED")
            self.assertEqual(actual["status"],expected,(x,y))

    def test_all_truth_states_one_conjunction(self):
        ctx=("frame","demo");paths=(frozenset(["a","b"]),)
        for x,y in product(("TRUE","FALSE","UNKNOWN","CONFLICT"),repeat=2):
            answers={a._question_id(ctx,"GUARD",g):{"status":v} for g,v in (("a",x),("b",y))}
            expected="REFUTED" if "FALSE" in (x,y) else "CONFLICT" if "CONFLICT" in (x,y) else "CONDITIONAL" if "UNKNOWN" in (x,y) else "SUPPORTED"
            self.assertEqual(a._evaluate_paths(paths,ctx,answers)["status"],expected)

    def test_empty_path_always_supported(self):
        self.assertEqual(a._evaluate_paths((frozenset(),),("frame","demo"),{})["status"],"SUPPORTED")

    def test_matches_principia_closure_for_many_guard_subsets(self):
        tokens=("facet:batch_workset_hypothesis","facet:resource_assignment","facet:execution")
        paths=a._paths(tokens)
        selected=("workset_fans_out","shared_finite_resource","operator_allocation","allocation_accounting","scheduling_choice","parallel_support")
        for flags in product((False,True),repeat=len(selected)):
            active=frozenset(g for g,flag in zip(selected,flags) if flag)
            predicted={cap for cap,ps in paths.items() if any(p<=active for p in ps)}
            self.assertEqual(predicted,set(_closure(tokens,tuple(sorted(active)))))

    def test_path_budget_fail_closed(self):
        with patch.object(a,"MAX_PATHS",1):
            with self.assertRaises(ValueError):a._minimal((frozenset(["a"]),frozenset(["b"])))

class DecisionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.plan=complete_specification("Sweep run interface")

    def test_sparse_all_conditional_not_refuted(self):
        r=decide(self.plan)
        self.assertTrue(r["decisions"])
        self.assertTrue(all(x["decision"]=="CONDITIONAL_OPTION" for x in r["decisions"]))
        self.assertTrue(all(q["kind"]=="GUARD" for q in r["research_queue"]))

    def test_false_fanout_prunes_every_derivation_without_claiming_global_absence(self):
        t,p=evidence(self.plan);assertion(p,question(t,"workset_fans_out"),"FALSE","This mode executes exactly one work item.")
        r=decide(self.plan,p)
        self.assertTrue(all(x["decision"]=="NOT_APPLICABLE_TO_DERIVATION" for x in r["decisions"]))
        self.assertEqual(r["research_queue"],[])
        self.assertTrue(all(not x["actual_operation_authorized"] for x in r["decisions"]))

    def test_fixed_arrangement_keeps_identity_and_removes_operator_modes(self):
        t,p=evidence(self.plan)
        assertion(p,question(t,"workset_fans_out"),"TRUE","A run executes multiple indexed work items.")
        assertion(p,question(t,"scheduling_choice"),"FALSE","The scheduling policy is fixed and not operator-selectable.")
        r=decide(self.plan,p)
        self.assertEqual(find(r,"execution_mode_choice")["decision"],"NOT_APPLICABLE_TO_DERIVATION")
        self.assertEqual(find(r,"concurrency_configuration")["decision"],"NOT_APPLICABLE_TO_DERIVATION")
        self.assertEqual(find(r,"execution_arrangement")["decision"],"REQUIRED_DISTINCTION")
        self.assertEqual(find(r,"workset_membership_reconciliation")["decision"],"EXISTING_REQUIREMENT_STRESS")

    def test_false_parallel_does_not_remove_serial_choice(self):
        t,p=evidence(self.plan)
        for g,v,quote in (("workset_fans_out","TRUE","Multiple work items execute."),
                          ("scheduling_choice","TRUE","Operator can select scheduling order."),
                          ("parallel_support","FALSE","Concurrent execution is unsupported.")):
            assertion(p,question(t,g),v,quote)
        r=decide(self.plan,p)
        self.assertEqual(find(r,"execution_mode_choice")["decision"],"REQUIRED_DISTINCTION")
        self.assertEqual(find(r,"concurrency_configuration")["decision"],"NOT_APPLICABLE_TO_DERIVATION")

    def test_negative_accounting_scope_keeps_unrelated_workset(self):
        t,p=evidence(self.plan)
        assertion(p,question(t,"workset_fans_out"),"TRUE","Run executes multiple work items.")
        assertion(p,question(t,"shared_finite_resource"),"FALSE","Each item runs on an independent dedicated machine.")
        r=decide(self.plan,p)
        self.assertEqual(find(r,"allocation_editor")["decision"],"NOT_APPLICABLE_TO_DERIVATION")
        self.assertEqual(find(r,"overlap_capacity")["decision"],"NOT_APPLICABLE_TO_DERIVATION")
        self.assertEqual(find(r,"execution_arrangement")["decision"],"REQUIRED_DISTINCTION")

    def test_reference_cannot_activate_or_refute(self):
        t,p=evidence(self.plan);q=question(t,"workset_fans_out")
        assertion(p,q,"TRUE","Batch APIs can run multiple items.",kind="REFERENCE_ONLY")
        assertion(p,q,"FALSE","Some APIs run only one item.",kind="REFERENCE_ONLY")
        r=decide(self.plan,p)
        self.assertEqual(r["counts"]["reference_only_assertions"],2)
        self.assertEqual(find(r,"workset_membership")["decision"],"CONDITIONAL_OPTION")

    def test_direct_negative_conflicts_with_positive_not_overridden(self):
        t,p=evidence(self.plan);q=question(t,"workset_fans_out")
        assertion(p,q,"TRUE","There are several work items.")
        assertion(p,q,"FALSE","Only one work item is supported.")
        r=decide(self.plan,p)
        self.assertEqual(find(r,"workset_membership")["decision"],"CONFLICTING_EVIDENCE")
        self.assertEqual(r["research_queue"][0]["status"],"CONFLICT")

    def test_nonconflicting_reference_does_not_override_contract(self):
        t,p=evidence(self.plan);q=question(t,"workset_fans_out")
        assertion(p,q,"FALSE","This product executes one work item.")
        assertion(p,q,"TRUE","A different system supports multiple.",kind="REFERENCE_ONLY")
        self.assertEqual(find(decide(self.plan,p),"workset_membership")["decision"],"NOT_APPLICABLE_TO_DERIVATION")

    def overlap_packet(self):
        t,p=evidence(self.plan)
        for guard,quote in (("workset_fans_out","Workset executes multiple items."),
                             ("shared_finite_resource","Items consume a finite shared quota."),
                             ("allocation_accounting","An independent capacity rule is defined."),
                             ("overlap_accounting","Concurrent occupancy is accounted by overlapping demand.")):
            assertion(p,question(t,guard),"TRUE",quote)
        return t,p

    def test_all_guards_true_contract_still_needed(self):
        _,p=self.overlap_packet()
        c=find(decide(self.plan,p),"overlap_capacity")
        self.assertEqual(c["applicability"]["status"],"SUPPORTED")
        self.assertEqual(c["decision"],"DOMAIN_CONTRACT_REQUIRED")
        self.assertTrue(c["unresolved_contract_questions"])

    def test_complete_declared_contract_promotes_design_only(self):
        t,p=self.overlap_packet()
        cap=find(decide(self.plan),"allocation_contract")
        assertion(p,question(t,cap["id"],kind="CONTRACT"),"DECLARED","Capacity is the approved quota in cores; each concurrent job consumes its assigned cores and peak overlap must not exceed quota.")
        r=decide(self.plan,p);c=find(r,"overlap_capacity")
        self.assertEqual(c["decision"],"REQUIRED_DISTINCTION")
        self.assertFalse(c["actual_operation_authorized"])
        self.assertFalse(c["repair_eligible"])
        self.assertEqual(find(r,"capacity_accounting_policy")["decision"],"DOMAIN_CONTRACT_REQUIRED") # case policy remains separately mapped

    def test_partial_contract_does_not_promote(self):
        t,p=self.overlap_packet()
        rid=find(decide(self.plan),"allocation_contract")["id"]
        assertion(p,question(t,rid,kind="CONTRACT"),"PARTIAL","There is a quota.")
        self.assertEqual(find(decide(self.plan,p),"overlap_capacity")["decision"],"DOMAIN_CONTRACT_REQUIRED")

    def test_two_conflicting_declared_contracts_defer(self):
        t,p=self.overlap_packet()
        rid=find(decide(self.plan),"allocation_contract")["id"];q=question(t,rid,kind="CONTRACT")
        assertion(p,q,"DECLARED","All requested demand is reserved.")
        assertion(p,q,"DECLARED","Only overlapping demand is counted.")
        self.assertEqual(find(decide(self.plan,p),"overlap_capacity")["decision"],"DOMAIN_CONTRACT_CONFLICT")

    def test_identical_declared_contract_quote_not_conflict(self):
        t,p=self.overlap_packet();rid=find(decide(self.plan),"allocation_contract")["id"];q=question(t,rid,kind="CONTRACT")
        for _ in range(2):assertion(p,q,"DECLARED","Concurrent utilization determines eligibility.")
        self.assertEqual(find(decide(self.plan,p),"overlap_capacity")["decision"],"REQUIRED_DISTINCTION")

    def test_declared_policy_never_selects_synthetic_oracle(self):
        t,p=self.overlap_packet();r=decide(self.plan)
        for name in ("allocation_contract","capacity_accounting_policy"):
            assertion(p,question(t,find(r,name)["id"],kind="CONTRACT"),"DECLARED","Concurrency is evaluated by authoritative service-defined admission rules.")
        c=find(decide(self.plan,p),"capacity_accounting_policy")
        self.assertEqual(c["decision"],"DECLARED_CONTRACT_FOR_DESIGN")
        self.assertNotIn("resolved_domain_policy",c)
        self.assertFalse(c["actual_operation_authorized"])

    def test_scope_separation(self):
        plan=complete_specification("Approve requests. Approve orders.")
        t,p=evidence(plan)
        contexts=[q["context_id"] for q in t["questions"] if q["subject"]=="concurrent_draft_change"]
        self.assertEqual(len(contexts),2)
        assertion(p,question(t,"concurrent_draft_change",context=contexts[0]),"FALSE","Requests cannot change independently.")
        r=decide(plan,p)
        self.assertEqual(find(r,"concurrent_draft",context=contexts[0])["decision"],"NOT_APPLICABLE_TO_DERIVATION")
        self.assertEqual(find(r,"concurrent_draft",context=contexts[1])["decision"],"CONDITIONAL_OPTION")

    def test_dates_only_excludes_fine_event_order(self):
        plan=complete_specification("Track when target matches price")
        t,p=evidence(plan)
        assertion(p,question(t,"fine_event_order"),"FALSE","The result requires a calendar date only, not identity or time of day.")
        self.assertEqual(find(decide(plan,p),"event_order_precision")["decision"],"NOT_APPLICABLE_TO_DERIVATION")

    def test_explicit_condition_retained_after_applicable(self):
        plan=complete_specification("When the user selects a supplier, view its orders")
        t,p=evidence(plan)
        for g,q in (("data_dependency","Order query depends on selected supplier."),("identity_dependency","Results are partitioned by supplier identity."),("overlapping_latest_responses","Queries can overlap; current view follows latest request.")):
            assertion(p,question(t,g),"TRUE",q)
        row=find(decide(plan,p),"late_response")
        self.assertEqual(row["decision"],"REQUIRED_DISTINCTION")
        self.assertTrue(row["activation"])
        self.assertTrue(all(x["kind"]=="TASK_CONDITION" for x in row["activation"]))

    def test_unresolved_activation_not_unconditional(self):
        from test_functional_closure import host_frame
        brief="View readings"
        mapping={"source_sha256":digest(brief),"frames":[host_frame(brief,"a","s","view",brief,"View",{"subject":"readings"},"CONDITIONAL")],"links":[]}
        plan=complete_specification(brief,task_semantic_mapping=mapping)
        self.assertEqual(find(decide(plan),"representation_source")["decision"],"TASK_ACTIVATION_UNRESOLVED")

    def test_no_model_not_a_pass(self):
        p=complete_specification("Make a frontend")
        r=decide(p)
        self.assertEqual(r["release_gate"],"INCOMPLETE_SPECIFICATION_AND_VERIFICATION")

class EvidenceAndIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.plan=complete_specification("Sweep run interface")

    def sample(self):
        t,p=evidence(self.plan);assertion(p,question(t,"workset_fans_out"),"FALSE","Only one work item runs.")
        return t,p

    def test_reject_foreign_packet(self):
        _,p=self.sample();p["source_sha256"]="bad"
        with self.assertRaises(ValueError):decide(self.plan,p)

    def test_reject_source_hash_change(self):
        _,p=self.sample();p["sources"][0]["text"]+="!"
        with self.assertRaises(ValueError):decide(self.plan,p)

    def test_reject_quote_mismatch(self):
        _,p=self.sample();p["assertions"][0]["span"]["quote"]="wrong"
        with self.assertRaises(ValueError):decide(self.plan,p)

    def test_reject_unregistered_scope_question(self):
        _,p=self.sample();p["assertions"][0]["question_id"]="ad:fake"
        with self.assertRaises(ValueError):decide(self.plan,p)

    def test_reject_duplicate_source(self):
        _,p=self.sample();p["sources"].append(deepcopy(p["sources"][0]))
        with self.assertRaises(ValueError):decide(self.plan,p)

    def test_reject_replacing_brief(self):
        _,p=self.sample();p["sources"][0]["id"]="brief"
        with self.assertRaises(ValueError):decide(self.plan,p)

    def test_reject_wrong_question_value(self):
        _,p=self.sample();p["assertions"][0]["value"]="DECLARED"
        with self.assertRaises(ValueError):decide(self.plan,p)

    def test_reject_resealed_decision_report(self):
        r=decide(self.plan);r["decisions"][0]["decision"]="REQUIRED_DISTINCTION";r["applicability_sha256"]=a._digest({k:v for k,v in r.items() if k!="applicability_sha256"})
        with self.assertRaises(ValueError):a.check_applicability(self.plan["brief"],self.plan["functional_closure"],self.plan["counterexample_discovery"],r)

    def test_attach_changes_routing_preserves_original_audit(self):
        _,p=self.sample();new=attach_applicability_evidence(self.plan,p);h=generation_handoff(new)
        self.assertEqual(h["counterexample_discovery"],self.plan["counterexample_discovery"])
        self.assertEqual(h["functional_closure"],self.plan["functional_closure"])
        self.assertTrue(all(r["decision"]=="NOT_APPLICABLE_TO_DERIVATION" for r in h["applicability_decisions"]))
        self.assertFalse(h["functional_gap_repairs"])
        prompt=build_specification_prompt(new)["prompt"]
        self.assertIn("NOT_APPLICABLE_TO_DERIVATION",prompt)
        self.assertNotIn(self.plan["counterexample_discovery"]["cases"][0]["proposal"],prompt)

    def test_direct_packet_and_attach_equal(self):
        _,p=self.sample()
        direct=complete_specification(self.plan["brief"],applicability_evidence=p)
        attached=attach_applicability_evidence(self.plan,p)
        self.assertEqual(direct["applicability"],attached["applicability"])

    def test_html_adapter_does_not_create_runtime_repairs(self):
        _,p=self.sample()
        r=review_html("<h1>Prototype</h1>",original_brief=self.plan["brief"],dependency_parser="off",applicability_evidence=p)
        h=generation_handoff(r["specification_completion"])
        self.assertEqual(h["applicability"]["evidence_packet"],p)
        self.assertFalse(h["functional_gap_repairs"])
        self.assertFalse(r["functional_invariants"]["repair_candidates"])

    def test_html_adapter_requires_brief(self):
        _,p=self.sample()
        with self.assertRaises(ValueError):review_html("<h1>Prototype</h1>",dependency_parser="off",applicability_evidence=p)

if __name__=="__main__":unittest.main()

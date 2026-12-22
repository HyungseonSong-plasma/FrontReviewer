import unittest
from copy import deepcopy
from hashlib import sha256

from frontreviewer.task_semantics import (
    extract_task_semantics,make_task_semantic_task,check_task_semantics,
    SIGNATURES,
)
from frontreviewer.specification_completion import complete_specification,generation_handoff,build_specification_prompt
from frontreviewer.html_review import review_html

def anchor(source,quote):
    a=source.index(quote)
    return {"start":a,"end":a+len(quote),"quote":quote}

def frame(source,operator,predicate,roles,*,id="f",scope="s",span=None,polarity="AFFIRMED",modality="REQUESTED"):
    return {"id":id,"scope":scope,"operator":operator,"span":anchor(source,span or source),
            "predicate":anchor(source,predicate),"roles":{k:anchor(source,v) for k,v in roles.items()},
            "polarity":polarity,"modality":modality}

def packet(source,frames,links=()):
    return {"source_sha256":sha256(source.encode()).hexdigest(),"frames":frames,"links":list(links)}

def facets(report):
    return {v["facet"] for f in report["frames"] for v in f["facets"]}

class TaskSemanticsTests(unittest.TestCase):
    def one(self,brief,op,roles):
        r=extract_task_semantics(brief)
        self.assertEqual(len(r["frames"]),1,brief)
        self.assertEqual(r["frames"][0]["operator"],op)
        self.assertEqual({k:v["quote"] for k,v in r["frames"][0]["roles"].items()},roles)
        self.assertEqual(r["status"],"STRUCTURED_HYPOTHESES")
        check_task_semantics(brief,r)
        return r

    def test_comparison_is_positional_not_domain_lookup(self):
        for a,b in (("measured pressure","requested limit"),("occultation index","calibration baseline"),
                    ("delivery count","dispatch count")):
            r=self.one(f"Create a frontend to compare {a} with {b}","compare",{"left":a,"right":b})
            self.assertEqual(facets(r),{"binary_comparison"})

    def test_reversing_operands_changes_relation(self):
        a=self.one("Compare ruby with quartz","compare",{"left":"ruby","right":"quartz"})
        b=self.one("Compare quartz with ruby","compare",{"left":"quartz","right":"ruby"})
        self.assertNotEqual(a["semantics_sha256"],b["semantics_sha256"])

    def test_each_explicit_not_assumed_parallel(self):
        r=self.one("Build a frontend to run each generated specimen","execute",{"subject":"each generated specimen"})
        self.assertEqual(facets(r),{"execution","per_item_execution"})
        q=r["frames"][0]["quantifiers"]["subject"]
        self.assertEqual(q["kind"],"PER_ITEM")
        self.assertEqual(q["evidence"]["quote"],"each ")

    def test_plural_does_not_establish_quantifier(self):
        r=self.one("Run generated specimens","execute",{"subject":"generated specimens"})
        self.assertEqual(facets(r),{"execution"})

    def test_multiple_does_not_imply_either_mode(self):
        r=self.one("Execute several tasks","execute",{"subject":"several tasks"})
        self.assertEqual(facets(r),{"execution","multiple_execution"})

    def test_all_is_not_per_item(self):
        r=self.one("Execute all jobs","execute",{"subject":"all jobs"})
        self.assertEqual(facets(r),{"execution"})
        self.assertEqual(r["frames"][0]["quantifiers"]["subject"]["kind"],"ALL")

    def test_reservation_separate_from_allocation(self):
        r=self.one("Reserve a workshop for a team","reserve",{"resource":"a workshop","recipient":"a team"})
        self.assertEqual(facets(r),{"reservation"})

    def test_allocation_roles(self):
        self.one("Assign two ports to a node","allocate",{"resource":"two ports","recipient":"a node"})

    def test_transform_source_output_distinction(self):
        self.one("Transform raw readings into summaries","transform",{"source":"raw readings","result":"summaries"})

    def test_filter_roles(self):
        self.one("Filter observations by tag","filter",{"collection":"observations","criterion":"tag"})

    def test_transfer_direction(self):
        self.one("Move specimens from intake to storage","transfer",
                 {"subject":"specimens","source":"intake","destination":"storage"})

    def test_temporal_occurrence_no_first_or_comparator_assumption(self):
        r=self.one("Track when output reaches the threshold","track_occurrence",
                   {"left":"output","right":"the threshold","event_predicate":"reaches"})
        self.assertEqual(facets(r),{"temporal_predicate"})

    def test_korean_relation_preserves_word_with_conjunction_syllable(self):
        self.one("과거 출력과 현재 기준을 비교하는 화면 만들어줘","compare",
                 {"left":"과거 출력","right":"현재 기준"})

    def test_korean_condition_and_occurrence(self):
        b="장비 ID를 입력하면 과거 출력과 기준값 사이의 매칭이 언제 이루어졌는지 추적하는 화면 만들어줘"
        r=extract_task_semantics(b)
        self.assertEqual([f["operator"] for f in r["frames"]],["input","track_occurrence"])
        self.assertEqual(r["frames"][1]["roles"]["left"]["quote"],"과거 출력")
        self.assertEqual(r["frames"][1]["roles"]["right"]["quote"],"기준값")
        self.assertEqual(r["frames"][1]["roles"]["event_predicate"]["quote"],"매칭")
        self.assertEqual(r["links"][0]["kind"],"condition_then")
        self.assertEqual(r["links"][0]["facets"][0]["facet"],"conditional_workflow")
        self.assertTrue(all(f["modality"]=="CONDITIONAL" for f in r["frames"]))

    def test_actor_anchored_explicitly(self):
        r=extract_task_semantics("When the user selects a customer, display invoices")
        self.assertEqual(r["frames"][0]["roles"]["actor"]["quote"],"the user")
        self.assertEqual(r["frames"][0]["roles"]["subject"]["quote"],"a customer")
        self.assertNotIn("actor",r["frames"][1]["roles"])
        self.assertEqual(r["links"][0]["target"],r["frames"][1]["id"])

    def test_conditional_partial_abstains(self):
        r=extract_task_semantics("When the user selects a customer, something happens")
        self.assertEqual(r["frames"],[])
        self.assertEqual(r["counts"]["unparsed_units"],1)

    def test_korean_management_no_crud(self):
        r=self.one("재고 관리 프론트 만들어줘","manage",{"subject":"재고"})
        self.assertEqual(facets(r),{"managed_subject"})

    def test_independent_clauses_do_not_merge(self):
        r=extract_task_semantics("Manage specimens. View specimens.")
        self.assertEqual(len(r["frames"]),2)
        self.assertNotEqual(r["frames"][0]["scope"],r["frames"][1]["scope"])
        self.assertEqual(r["links"],[])

    def test_direct_prohibition_not_positive(self):
        r=extract_task_semantics("Do not delete records")
        self.assertEqual(r["frames"][0]["status"],"PROHIBITION")
        self.assertFalse(facets(r))

    def test_compound_or_negated_ambiguity(self):
        for b in ("Manage or delete records","Manage records without editing them",
                  "Do not delete records unless authorized","기록을 삭제하지 말고 관리",
                  "Compare A with B and select C"):
            with self.subTest(b=b):
                self.assertFalse(facets(extract_task_semantics(b)))

    def test_unknown_product_no_guess(self):
        r=extract_task_semantics("Make a front-end for Zorble")
        self.assertEqual(r["status"],"NEEDS_TASK_CONTEXT")
        self.assertEqual(r["frames"],[])
        self.assertEqual(r["counts"]["unparsed_units"],1)

    def test_example_and_questions_not_requests(self):
        for b in ('"Delete records" is only an example','For example: run jobs. Manage data.',
                  'Could we delete records?'):
            self.assertFalse(extract_task_semantics(b)["frames"])

    def test_partial_unit_coverage(self):
        r=extract_task_semantics("Manage specimens. Something unspecified.")
        self.assertEqual(r["counts"]["parsed_units"],1)
        self.assertEqual(r["counts"]["unparsed_units"],1)

    def test_proof_is_rule_derived_and_immutable(self):
        a=extract_task_semantics("Compare X with Y")
        p=a["frames"][0]["facets"][0]["proof"]
        self.assertEqual(p["rule"],"TS.operator.compare")
        p["rule"]="tampered"
        b=extract_task_semantics("Compare X with Y")
        self.assertEqual(b["frames"][0]["facets"][0]["proof"]["rule"],"TS.operator.compare")
        with self.assertRaises(ValueError):check_task_semantics("Compare X with Y",a)

    def test_host_interpretation_of_unsupported_verb(self):
        b="Reconcile the snapshots with the ledger"
        m=packet(b,[frame(b,"compare","Reconcile",{"left":"the snapshots","right":"the ledger"})])
        r=extract_task_semantics(b,mapping=m)
        self.assertEqual(r["basis"],"HOST_INTERPRETATION")
        self.assertEqual(facets(r),{"binary_comparison"})

    def test_host_partial_role_abstains(self):
        b="Reconcile the snapshots"
        r=extract_task_semantics(b,mapping=packet(b,[frame(b,"compare","Reconcile",{"left":"the snapshots"})]))
        self.assertEqual(r["frames"][0]["missing_roles"],["right"])
        self.assertFalse(facets(r))

    def test_host_uncertainty_suppresses_facets(self):
        b="Compare X with Y"
        m=packet(b,[frame(b,"compare","Compare",{"left":"X","right":"Y"},modality="UNRESOLVED")])
        self.assertFalse(facets(extract_task_semantics(b,mapping=m)))

    def test_host_empty_mapping_is_abstention(self):
        b="Compare X with Y"
        self.assertEqual(extract_task_semantics(b,mapping=packet(b,[]))["frames"],[])

    def test_foreign_mapping_and_fabricated_anchor(self):
        b="Compare X with Y"
        m=packet(b,[frame(b,"compare","Compare",{"left":"X","right":"Y"})])
        with self.assertRaises(ValueError):extract_task_semantics(b+" ",mapping=m)
        m["frames"][0]["roles"]["left"]["quote"]="invented"
        with self.assertRaises(ValueError):extract_task_semantics(b,mapping=m)

    def test_overlapping_operand_predicate_rejected(self):
        b="Compare X with Y"
        m=packet(b,[frame(b,"compare","Compare",{"left":"Compare","right":"Y"})])
        with self.assertRaises(ValueError):extract_task_semantics(b,mapping=m)

    def test_duplicate_contradictory_frame_rejected(self):
        b="Compare X with Y"
        f=frame(b,"compare","Compare",{"left":"X","right":"Y"})
        m=packet(b,[f,{**f,"id":"f2","polarity":"PROHIBITED"}])
        with self.assertRaises(ValueError):extract_task_semantics(b,mapping=m)

    def test_cross_scope_link_rejected(self):
        b="Select X then view Y"
        a=frame(b,"select","Select",{"subject":"X"},span="Select X",id="a",scope="s1")
        c=frame(b,"view","view",{"subject":"Y"},span="view Y",id="b",scope="s2")
        l={"id":"l","source":"a","target":"b","kind":"explicit_sequence","span":anchor(b,b)}
        with self.assertRaises(ValueError):extract_task_semantics(b,mapping=packet(b,[a,c],[l]))

    def test_host_explicit_sequence_does_not_mean_data_dependency(self):
        b="Select X then view Y"
        a=frame(b,"select","Select",{"subject":"X"},span="Select X",id="a")
        c=frame(b,"view","view",{"subject":"Y"},span="view Y",id="b")
        l={"id":"l","source":"a","target":"b","kind":"explicit_sequence","span":anchor(b,b)}
        r=extract_task_semantics(b,mapping=packet(b,[a,c],[l]))
        self.assertEqual(r["links"][0]["kind"],"explicit_sequence")
        self.assertEqual(r["links"][0]["status"],"RELATION_HYPOTHESIS")

    def test_no_role_outside_frame(self):
        b="Select X then view Y"
        a=frame(b,"select","Select",{"subject":"Y"},span="Select X")
        with self.assertRaises(ValueError):extract_task_semantics(b,mapping=packet(b,[a]))

    def test_budget_explicitly_marks_omission(self):
        r=extract_task_semantics("; ".join(["View X"]*260))
        self.assertEqual(r["omitted_units"],4)
        self.assertEqual(r["counts"]["parsed_units"],256)

    def test_task_schema(self):
        t=make_task_semantic_task("Compare X with Y")
        self.assertEqual(t["operator_signatures"]["compare"],["left","right"])
        self.assertEqual(len(t["operator_signatures"]),len(SIGNATURES))

    def test_pre_generation_handoff_preserves_frames(self):
        b="Create a frontend to compare planned load with observed load"
        p=complete_specification(b)
        h=generation_handoff(p)
        self.assertEqual(h["original_brief"],b)
        self.assertEqual(h["task_semantics"],p["task_semantics"])
        self.assertEqual(h["business_goal_status"],"STRUCTURED_HYPOTHESES")
        self.assertIn("left=planned load",build_specification_prompt(p)["prompt"])
        self.assertTrue(p["unknown_goal"]) # old archetype classification, not task intent
        self.assertIn("TASK_FRAMES_AVAILABLE",[q["status"] for q in p["research_queue"]])

    def test_html_uses_original_brief_not_its_own_labels(self):
        without=review_html("<h1>Compare X with Y</h1>",dependency_parser="off")
        self.assertNotIn("task_semantics",without["specification_completion"])
        with_brief=review_html("<h1>Prototype</h1>",original_brief="Track workload",dependency_parser="off")
        self.assertEqual(facets(with_brief["specification_completion"]["task_semantics"]),{"observation"})

    def test_original_brief_and_html_consequence_lanes_are_distinct(self):
        r=review_html("<h1>Prototype</h1>",original_brief="Sweep 실행 화면 만들어줘",dependency_parser="off")
        p=r["specification_completion"]
        self.assertTrue(p["brief_consequence_reasoning"]["requirements"])
        self.assertEqual(p["consequence_reasoning"]["source_sha256"],r["input_sha256"])
        self.assertNotEqual(p["brief_consequence_reasoning"]["source_sha256"],r["input_sha256"])
        self.assertTrue(generation_handoff(p)["brief_consequence_requirements"])

    def test_reference_mention_does_not_create_identity_binding(self):
        r=extract_task_semantics("When the user selects a device, view its readings")
        self.assertEqual(r["frames"][1]["reference_status"]["subject"],"REFERENCE_UNRESOLVED")
        self.assertEqual(r["links"][0]["kind"],"condition_then")
        self.assertNotIn("identity",facets(r))

    def test_direct_prohibition_does_not_seed_legacy_positive_archetype(self):
        p=complete_specification("Do not run batch processing")
        self.assertEqual(p["task_semantics"]["frames"][0]["status"],"PROHIBITION")
        self.assertFalse(any(x["kind"]=="batch_workset" for x in p["scopes"]))

    def test_mapping_requires_original_brief(self):
        with self.assertRaises(ValueError):complete_specification(inventory={},task_semantic_mapping={})

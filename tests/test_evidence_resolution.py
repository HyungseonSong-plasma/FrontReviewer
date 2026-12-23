import json
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from frontreviewer import evidence_resolution as e
from frontreviewer.specification_completion import complete_specification,generation_handoff,attach_applicability_evidence,build_specification_prompt

def ctx(plan,i=0):
    c=plan["functional_closure"]["contexts"][i]
    return {"kind":c["kind"],"id":c["id"]}

def find(plan,name,context=None):
    rows=[r for r in plan["applicability"]["decisions"] if (r["model"] or r["capability"])==name and (context is None or r["context_id"]==context)]
    assert len(rows)==1,(name,rows)
    return rows[0]["decision"]

def declared(path,context,kind="PRODUCT_CONTRACT"):
    return {"path":path,"kind":kind,"contexts":[context]}

def bind(path,context,subject,selector,*,kind="GUARD",format="JSON_POINTER",complete=None):
    return {"path":path,"context":context,"kind":kind,"subject":subject,"selector":selector,"format":format,"contract_completeness":complete}

class CorpusTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)
    def write(self,p,txt):
        f=self.root/p;f.parent.mkdir(parents=True,exist_ok=True);f.write_text(txt,encoding="utf8");return f

    def test_discovered_files_are_not_contracts(self):
        self.write("code.py","RUN=True")
        self.write("guide.md","Some guidance")
        c=e.read_project_corpus(self.root)
        self.assertEqual({s["kind"] for s in c["sources"]},{"PROJECT_CONTEXT"})
        self.assertEqual(len(c["sources"]),2)

    def test_excludes_hidden_vendor_secrets_binary_symlinks(self):
        self.write("README.md","public text")
        for name in (".env","node_modules/lib.js",".git/config","secrets.json","private_key.txt","credentials.yaml","token.json","image.png"):
            self.write(name,"must not read")
        (self.root/"alias.md").symlink_to(self.root/"README.md")
        c=e.read_project_corpus(self.root)
        self.assertEqual([s["path"] for s in c["sources"]],["README.md"])

    def test_explicit_path_traversal_refused(self):
        with self.assertRaises(ValueError):e.read_project_corpus(self.root,[declared("../x.md",{"kind":"frame","id":"x"})])

    def test_absolute_path_refused(self):
        with self.assertRaises(ValueError):e.read_project_corpus(self.root,[declared("/tmp/x.md",{"kind":"frame","id":"x"})])

    def test_explicit_symlink_refused(self):
        self.write("real.md","text");(self.root/"link.md").symlink_to(self.root/"real.md")
        with self.assertRaises(ValueError):e.read_project_corpus(self.root,[declared("link.md",{"kind":"frame","id":"x"})])

    def test_authority_needs_scope(self):
        self.write("guide.md","text")
        with self.assertRaises(ValueError):e.read_project_corpus(self.root,[{"path":"guide.md","kind":"PRODUCT_CONTRACT","contexts":[]}])

    def test_explicit_only_reads_no_other_files(self):
        self.write("a.md","text");self.write("b.md","other")
        c=e.read_project_corpus(self.root,[declared("a.md",{"kind":"frame","id":"x"})],discover=False)
        self.assertEqual([s["path"] for s in c["sources"]],["a.md"])

    def test_budget_truncation_visible(self):
        for i in range(4):self.write(f"{i}.md","text")
        with patch.object(e,"MAX_FILES",2):
            c=e.read_project_corpus(self.root)
        self.assertTrue(c["scan"]["truncated"])
        self.assertEqual(len(c["sources"]),2)

    def test_crlf_and_unicode_preserved(self):
        (self.root/"doc.txt").write_bytes("가\r\n나\r\n".encode())
        c=e.read_project_corpus(self.root)
        self.assertEqual(c["sources"][0]["text"],"가\r\n나\r\n")
        self.assertEqual(c["sources"][0]["sha256"],e._sha("가\r\n나\r\n"))

class StaticTests(unittest.TestCase):
    def test_json_anchor_includes_key_and_value(self):
        text='{"a": {"β": true}, "b": [false, "x"]}'
        d=e._json_nodes(text)
        v,x,y=d[("a","β")]
        self.assertIs(v,True);self.assertEqual(text[x:y],'"β": true')
        self.assertIs(d[("b","0")][0],False)

    def test_json_pointer_unescape(self):
        self.assertEqual(e._json_pointer("/a~1b/~0c"),("a/b","~c"))
        with self.assertRaises(ValueError):e._json_pointer("/a~2b")

    def test_json_reject_duplicate_nested_keys(self):
        with self.assertRaises(ValueError):e._json_nodes('{"a":{"k":true,"k":false}}')

    def test_json_rejects_nonstandard_and_trailing(self):
        for txt in ('{"a": NaN}','{"a": true} extra','{"a":true,}'):
            with self.subTest(txt=txt),self.assertRaises(ValueError):e._json_nodes(txt)

    def test_python_unicode_anchor(self):
        txt='"""설명"""\n지원 = False\nPOLICY = "literal"\n'
        d=e._python_constants(txt);v,x,y=d["지원"]
        self.assertIs(v,False);self.assertEqual(txt[x:y],"지원 = False")

    def test_python_never_executes(self):
        for txt in ('X=True\nX=False','X = dangerous()','import os\nX=True','X=True\nif True: X=False'):
            with self.subTest(txt=txt),self.assertRaises(ValueError):e._python_constants(txt)

class ResolutionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.plan=complete_specification("Sweep run interface")
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.addCleanup(self.tmp.cleanup)
    def write(self,p,txt):
        f=self.root/p;f.parent.mkdir(parents=True,exist_ok=True);f.write_text(txt,encoding="utf8");return f
    def corpus(self,paths=(),plan=None,kind="PRODUCT_CONTRACT"):
        p=plan or self.plan
        return e.read_project_corpus(self.root,[declared(x,ctx(p),kind) for x in paths])
    def config(self,obj,name="config.json"):
        self.write(name,json.dumps(obj,ensure_ascii=False))
        return name

    def test_auto_namespaced_guard_extracts_without_per_question_mapping(self):
        name=self.config({"frontreviewer":{"guards":{"workset_fans_out":True,"scheduling_choice":False}}})
        p=e.resolve_evidence(self.plan,self.corpus([name]))
        self.assertEqual(find(p,"workset_membership"),"REQUIRED_DISTINCTION")
        self.assertEqual(find(p,"execution_mode_choice"),"NOT_APPLICABLE_TO_DERIVATION")
        self.assertEqual(p["evidence_resolution"]["counts"]["static_assertions_added"],2)
        self.assertEqual(generation_handoff(p)["evidence_resolution"]["stop"],"NO_NEW_EVIDENCE")

    def test_unclassified_same_file_never_promotes(self):
        self.config({"frontreviewer":{"guards":{"workset_fans_out":True}}})
        p=e.resolve_evidence(self.plan,self.corpus())
        self.assertEqual(find(p,"workset_membership"),"CONDITIONAL_OPTION")

    def test_reference_only_same_file_never_promotes(self):
        name=self.config({"frontreviewer":{"guards":{"workset_fans_out":False}}})
        p=e.resolve_evidence(self.plan,self.corpus([name],kind="REFERENCE_ONLY"))
        self.assertEqual(find(p,"workset_membership"),"CONDITIONAL_OPTION")

    def test_json_existing_schema_literal_binding(self):
        name=self.config({"scheduler":{"multi_case":True,"user_mode":False}})
        c=self.corpus([name])
        p=e.resolve_evidence(self.plan,c,bindings=[bind(name,ctx(self.plan),"workset_fans_out","/scheduler/multi_case"),bind(name,ctx(self.plan),"scheduling_choice","/scheduler/user_mode")])
        self.assertEqual(find(p,"workset_membership"),"REQUIRED_DISTINCTION")
        self.assertEqual(find(p,"execution_mode_choice"),"NOT_APPLICABLE_TO_DERIVATION")

    def test_python_literal_bindings(self):
        name="settings.py";self.write(name,"MULTI_CASE = True\nUSER_MODE = False\n")
        p=e.resolve_evidence(self.plan,self.corpus([name]),bindings=[
            bind(name,ctx(self.plan),"workset_fans_out","MULTI_CASE",format="PYTHON_LITERAL"),
            bind(name,ctx(self.plan),"scheduling_choice","USER_MODE",format="PYTHON_LITERAL")])
        self.assertEqual(find(p,"execution_mode_choice"),"NOT_APPLICABLE_TO_DERIVATION")
        self.assertEqual(p["evidence_resolution"]["counts"]["static_assertions_added"],2)

    def test_missing_nonboolean_or_dynamic_stays_unknown(self):
        for mode,txt,selector,fmt in (("missing",'{}',"/missing","JSON_POINTER"),("string",'{"flag":"false"}',"/flag","JSON_POINTER"),("dynamic","FLAG = check()","FLAG","PYTHON_LITERAL")):
            with self.subTest(mode=mode):
                name=mode+(".py" if fmt=="PYTHON_LITERAL" else ".json");self.write(name,txt)
                p=e.resolve_evidence(self.plan,self.corpus([name]),bindings=[bind(name,ctx(self.plan),"workset_fans_out",selector,format=fmt)])
                self.assertEqual(find(p,"workset_membership"),"CONDITIONAL_OPTION")
                self.assertEqual(p["evidence_resolution"]["static_receipts"][0]["status"],"UNRESOLVED_LITERAL")

    def test_duplicate_keys_do_not_infer(self):
        self.write("x.json",'{"flag":true,"flag":false}')
        p=e.resolve_evidence(self.plan,self.corpus(["x.json"]),bindings=[bind("x.json",ctx(self.plan),"workset_fans_out","/flag")])
        self.assertEqual(find(p,"workset_membership"),"CONDITIONAL_OPTION")

    def test_conflicting_literals_preserved_independent_of_ranking(self):
        a=self.config({"frontreviewer":{"guards":{"workset_fans_out":True}}},"a.json")
        b=self.config({"frontreviewer":{"guards":{"workset_fans_out":False}}},"b.json")
        p=e.resolve_evidence(self.plan,self.corpus([a,b]))
        self.assertEqual(find(p,"workset_membership"),"CONFLICTING_EVIDENCE")

    def test_scope_separation_literal(self):
        plan=complete_specification("Approve requests. Approve orders.")
        name=self.config({"frontreviewer":{"guards":{"concurrent_draft_change":False}}})
        c=self.corpus([name],plan)
        p=e.resolve_evidence(plan,c)
        self.assertEqual(find(p,"concurrent_draft",ctx(plan,0)["id"]),"NOT_APPLICABLE_TO_DERIVATION")
        self.assertEqual(find(p,"concurrent_draft",ctx(plan,1)["id"]),"CONDITIONAL_OPTION")

    def test_foreign_scope_rejected(self):
        name=self.config({"flag":True})
        c=e.read_project_corpus(self.root,[declared(name,{"kind":"frame","id":"not-a-context"})])
        with self.assertRaises(ValueError):e.resolve_evidence(self.plan,c)

    def test_literal_binding_not_authorized_by_discovery(self):
        name=self.config({"flag":True})
        with self.assertRaises(ValueError):e.resolve_evidence(self.plan,self.corpus(),bindings=[bind(name,ctx(self.plan),"workset_fans_out","/flag")])

    def test_contract_completeness_explicit_and_policy_separate(self):
        name=self.config({"frontreviewer":{"guards":{"workset_fans_out":True,"shared_finite_resource":True,"allocation_accounting":True,"overlap_accounting":True},
           "contracts":{"allocation_contract":{"text":"CPU core quota is checked against peak occupied cores.","completeness":"DECLARED"}}}})
        p=e.resolve_evidence(self.plan,self.corpus([name]))
        self.assertEqual(find(p,"overlap_capacity"),"REQUIRED_DISTINCTION")
        self.assertEqual(find(p,"capacity_accounting_policy"),"DOMAIN_CONTRACT_REQUIRED")
        self.assertTrue(all(not x["actual_operation_authorized"] for x in p["applicability"]["decisions"]))

    def test_partial_contract_does_not_settle(self):
        name=self.config({"frontreviewer":{"guards":{"workset_fans_out":True,"shared_finite_resource":True,"allocation_accounting":True,"overlap_accounting":True},
           "contracts":{"allocation_contract":{"text":"CPU cores are used.","completeness":"PARTIAL"}}}})
        p=e.resolve_evidence(self.plan,self.corpus([name]))
        self.assertEqual(find(p,"overlap_capacity"),"DOMAIN_CONTRACT_REQUIRED")

    def test_retrieval_without_interpreter_no_claim(self):
        self.write("guide.md","Each workset executes multiple distinct work items.")
        p=e.resolve_evidence(self.plan,self.corpus(["guide.md"]))
        self.assertEqual(find(p,"workset_membership"),"CONDITIONAL_OPTION")
        hits=[h for r in p["evidence_resolution"]["rounds"] for g in r["retrieval"] for h in g["hits"]]
        self.assertTrue(any(h["path"]=="guide.md" for h in hits))

    def test_host_interpretation_unlocks_new_contract_round(self):
        self.write("guide.md","Workset executes multiple distinct work items.\nThe runner's scheduler contract supports fixed serial ordering.")
        seen=[]
        def interpret(batch):
            out=[]
            for group in batch["questions"]:
                q=group["question"];seen.append(q["kind"])
                for hit in group["hits"]:
                    if hit["path"]!="guide.md":continue
                    if q["subject"]=="workset_fans_out":
                        quote="Workset executes multiple distinct work items.";value="TRUE"
                    elif q["kind"]=="CONTRACT" and "Runner ordering" in q["question"]:
                        quote="The runner's scheduler contract supports fixed serial ordering.";value="DECLARED"
                    else:continue
                    if quote in hit["span"]["quote"]:
                        x=hit["span"]["start"]+hit["span"]["quote"].index(quote)
                        out.append({"hit_id":hit["id"],"start":x,"end":x+len(quote),"value":value,"reason":"Fixture interpreter anchored literal declaration."})
            return out
        p=e.resolve_evidence(self.plan,self.corpus(["guide.md"]),interpreter=interpret)
        self.assertEqual(find(p,"workset_membership"),"REQUIRED_DISTINCTION")
        self.assertEqual(find(p,"scheduler_contract"),"DECLARED_CONTRACT_FOR_DESIGN")
        self.assertGreaterEqual(len(p["evidence_resolution"]["rounds"]),2)

    def test_interpreter_cannot_authorize_unclassified_hit(self):
        self.write("guide.md","The workset executes multiple distinct work items.")
        def interpret(batch):
            hit=next(h for g in batch["questions"] for h in g["hits"] if h["path"]=="guide.md")
            return [{"hit_id":hit["id"],"start":hit["span"]["start"],"end":hit["span"]["end"],"value":"TRUE","reason":"untrusted"}]
        with self.assertRaises(ValueError):e.resolve_evidence(self.plan,self.corpus(),interpreter=interpret)

    def test_interpreter_cannot_inject_foreign_hit(self):
        with self.assertRaises(ValueError):e.resolve_evidence(self.plan,self.corpus(),interpreter=lambda _:[{"hit_id":"fake","start":0,"end":3,"value":"TRUE","reason":"fake"}])

    def test_interpreter_anchor_must_stay_within_hit(self):
        self.write("guide.md","The workset executes multiple distinct work items.")
        def interpret(batch):
            hit=next(h for g in batch["questions"] for h in g["hits"] if h["path"]=="guide.md")
            return [{"hit_id":hit["id"],"start":hit["span"]["start"],"end":hit["span"]["end"]+1,"value":"TRUE","reason":"outside"}]
        with self.assertRaises(ValueError):e.resolve_evidence(self.plan,self.corpus(["guide.md"]),interpreter=interpret)

    def test_reference_provider_receives_only_generic_topics(self):
        plan=complete_specification("Sweep run for PRIVATE_ACME_DEVICE_123")
        self.write("secret-note.md","private content") # excluded by path filter
        captured=[]
        def provider(query):
            captured.append(query)
            return [{"url":"https://kubernetes.io/docs/concepts/workloads/controllers/job/","title":"Jobs","excerpt":"Parallel work is configurable in this example.","retrieval":"OPENED_PAGE_EXCERPT","retrieved_on":"2026-12-23","provider_ref":"fixture"}]
        p=e.resolve_evidence(plan,self.corpus(plan=plan),public_provider=provider)
        self.assertTrue(captured);self.assertTrue(all("private" not in q.lower() and "acme" not in q.lower() and "device" not in q.lower() for q in captured))
        self.assertEqual(p["applicability"]["evidence_packet"]["assertions"],[])
        self.assertTrue(all(r["source_kind"]=="REFERENCE_ONLY" for g in p["evidence_resolution"]["reference_results"] for r in g["references"]))

    def test_provider_failure_nonblocking(self):
        def provider(_):raise RuntimeError("not available")
        p=e.resolve_evidence(self.plan,self.corpus(),public_provider=provider)
        self.assertTrue(all(r["status"]=="PROVIDER_FAILED" for r in p["evidence_resolution"]["reference_results"]))

    def test_snippet_is_not_qualified(self):
        def provider(_):
            return [{"url":"https://kubernetes.io/docs/concepts/workloads/controllers/job/","title":"Jobs","excerpt":"Search snippet.","retrieval":"SEARCH_SNIPPET","retrieved_on":"2026-12-23","provider_ref":"fixture"}]
        p=e.resolve_evidence(self.plan,self.corpus(),public_provider=provider)
        self.assertTrue(all(not r["design_reference_qualified"] for g in p["evidence_resolution"]["reference_results"] for r in g["references"]))

    def test_source_revision_change_requires_reconciliation(self):
        name=self.config({"frontreviewer":{"guards":{"workset_fans_out":True}}})
        p=e.resolve_evidence(self.plan,self.corpus([name]))
        self.config({"frontreviewer":{"guards":{"workset_fans_out":False}}})
        with self.assertRaises(ValueError):e.resolve_evidence(p,self.corpus([name]))
        clean=attach_applicability_evidence(p,None)
        p2=e.resolve_evidence(clean,self.corpus([name]))
        self.assertEqual(find(p2,"workset_membership"),"NOT_APPLICABLE_TO_DERIVATION")

    def test_source_removed_requires_reconciliation(self):
        name=self.config({"frontreviewer":{"guards":{"workset_fans_out":True}}})
        p=e.resolve_evidence(self.plan,self.corpus([name]));(self.root/name).unlink()
        with self.assertRaises(ValueError):e.resolve_evidence(p,self.corpus())

    def test_repeat_same_snapshot_no_duplicate_claims(self):
        name=self.config({"frontreviewer":{"guards":{"workset_fans_out":True}}})
        p=e.resolve_evidence(self.plan,self.corpus([name]))
        p2=e.resolve_evidence(p,self.corpus([name]))
        self.assertEqual(p["applicability"]["evidence_packet"],p2["applicability"]["evidence_packet"])
        self.assertEqual(p2["evidence_resolution"]["counts"]["static_assertions_added"],0)

    def test_changed_corpus_seal_rejected(self):
        name=self.config({"flag":True});c=self.corpus([name]);c["sources"][0]["text"]="changed"
        with self.assertRaises(ValueError):e.resolve_evidence(self.plan,c)

    def test_stale_report_rejected(self):
        p=e.resolve_evidence(self.plan,self.corpus())
        p["evidence_resolution"]["final_applicability_sha256"]="stale"
        p["evidence_resolution"]=e._seal({k:v for k,v in p["evidence_resolution"].items() if k!="resolution_sha256"},"resolution_sha256")
        p=e._seal({k:v for k,v in p.items() if k!="plan_sha256"},"plan_sha256")
        with self.assertRaises(ValueError):generation_handoff(p)

    def test_no_original_brief_rejected(self):
        from frontreviewer.html_extractor import extract_html
        p=complete_specification(inventory=extract_html("<h1>Example</h1>"))
        with self.assertRaises(ValueError):e.resolve_evidence(p,self.corpus())

    def test_budget_never_drops_conflicting_assertions(self):
        self.config({"frontreviewer":{"guards":{"workset_fans_out":True}}},"a.json")
        self.config({"frontreviewer":{"guards":{"workset_fans_out":False}}},"b.json")
        with patch.object(e,"MAX_SOURCES",1):
            with self.assertRaises(ValueError):e.resolve_evidence(self.plan,self.corpus(["a.json","b.json"]))

    def test_html_adapter_uses_same_scoped_evidence_without_repair(self):
        from frontreviewer.html_review import review_html
        name=self.config({"frontreviewer":{"guards":{"workset_fans_out":False}}})
        result=review_html("<h1>Prototype</h1>",original_brief=self.plan["brief"],dependency_parser="off",evidence_corpus=self.corpus([name]))
        self.assertEqual(find(result["specification_completion"],"workset_membership"),"NOT_APPLICABLE_TO_DERIVATION")
        self.assertFalse(result["functional_invariants"]["repair_candidates"])
        self.assertFalse(generation_handoff(result["specification_completion"])["functional_gap_repairs"])

    def test_interpretation_cross_scope_source_excluded(self):
        plan=complete_specification("Approve requests. Approve orders.")
        self.write("requests.md","Can the authoritative state change independently? It can change during the draft.")
        c=self.corpus(["requests.md"],plan)
        p=e.resolve_evidence(plan,c)
        groups=[g for r in p["evidence_resolution"]["rounds"] for g in r["retrieval"]]
        self.assertTrue(any(h["path"]=="requests.md" for g in groups for h in g["hits"]))
        self.assertFalse(any(h["path"]=="requests.md" for g in groups if g["question"]["context_id"]==ctx(plan,1)["id"] for h in g["hits"]))

    def test_prompt_and_runtime_separate(self):
        p=e.resolve_evidence(self.plan,self.corpus())
        self.assertIn("EVIDENCE RESOLUTION",build_specification_prompt(p)["prompt"])
        self.assertEqual(generation_handoff(p)["functional_gap_repairs"],[])

if __name__=="__main__":unittest.main()

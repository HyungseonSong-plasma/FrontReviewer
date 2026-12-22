import unittest
from copy import deepcopy
from frontreviewer.public_feedback import screen_reports, test_report_candidate as check_candidate

def collection():
    def rec(repo,n=1,flags=()):
        return dict(id=f"{repo}#{n}",url=f"https://github.com/{repo}/issues/{n}",content_sha256="a"*64,
                    screening_flags=list(flags),status="REPORTED_NOT_REPRODUCED")
    return dict(schema="trends.ui-feedback/0.1",confirmed_public_repositories=["a/b","c/d"],
                receipts=[rec("a/b"),rec("c/d"),rec("a/b",2,["possibly_invalid"])])

def mapping(source="a/b#1", **kwargs):
    return dict(source_id=source,content_sha256="a"*64,conditions=[["operation","exit_dirty"]],
                observed=["exit_guard","missing"],expected=["exit_guard","preserve_or_confirm"],
                summary="Reported silent loss",rationale="Do not lose uncommitted changes without consent.",**kwargs)

class FeedbackTests(unittest.TestCase):
    def test_groups_exact_candidates(self):
        r=screen_reports(collection(),[mapping(),mapping("c/d#1")])
        self.assertEqual(len(r["candidates"]),1)
        self.assertEqual(len(r["candidates"][0]["sources"]),2)
        self.assertEqual(r["activation"],"NOT_EXECUTED")
    def test_no_drop_conditions(self):
        other=mapping("c/d#1");other["conditions"].append(["context","shared"])
        self.assertEqual(len(screen_reports(collection(),[mapping(),other])["candidates"]),2)
    def test_covered(self):
        m=mapping();m.update(conditions=[["interaction","select_record"],["surface","table_row"]],
                             observed=["selection_target","text_only"],expected=["selection_target","full_noninteractive_row"])
        r=screen_reports(collection(),[m])
        self.assertEqual(r["entries"][0]["status"],"COVERED_BY_EXISTING_RULE")
        self.assertFalse(r["candidates"])
    def test_conflict(self):
        m=mapping();m.update(conditions=[["interaction","select_record"],["surface","table_row"]],
                             observed=["selection_target","text_only"],expected=["selection_target","label_only"])
        self.assertEqual(screen_reports(collection(),[m])["entries"][0]["status"],"CONFLICT_REVIEW")
    def test_invalid_flag_excluded(self):
        self.assertEqual(screen_reports(collection(),[mapping("a/b#2")])["entries"][0]["status"],"EXCLUDED_FROM_CANDIDATE_GENERATION")
    def test_wrong_digest(self):
        m=mapping();m["content_sha256"]="b"*64
        with self.assertRaises(ValueError):screen_reports(collection(),[m])
    def test_unconfirmed_repo(self):
        c=collection();c["confirmed_public_repositories"]=[]
        with self.assertRaises(ValueError):screen_reports(c,[mapping()])
    def test_no_circular_premise(self):
        m=mapping();m["conditions"].append(["exit_guard","preserve_or_confirm"])
        with self.assertRaises(ValueError):screen_reports(collection(),[m])
    def test_duplicate_source(self):
        with self.assertRaises(ValueError):screen_reports(collection(),[mapping(),mapping()])
    def test_fixture_scope(self):
        c=screen_reports(collection(),[mapping()])["candidates"][0]
        facts=[["s","operation","exit_dirty"]]; req=[["s","requires:exit_guard","preserve_or_confirm"]]
        cases=[
            dict(id="p",kind="positive",facts=facts+[["s","review_domain","interface"]],expected=req),
            dict(id="n",kind="negative",facts=facts,forbidden=req),
            dict(id="r",kind="regression",facts=[["s","interaction","select_record"],["s","surface","table_row"]],expected=[["s","requires:selection_target","full_noninteractive_row"]])
        ]
        receipt=check_candidate(c,cases)
        self.assertEqual(receipt["status"],"TECHNICALLY_CHECKED")
        self.assertEqual(receipt["semantic_validity"],"NOT_EVALUATED")
        cases[1]["facts"]=[["s","review_domain","interface"]]
        self.assertEqual(check_candidate(c,cases)["status"],"REJECTED")

if __name__ == "__main__":unittest.main()

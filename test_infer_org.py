import unittest
from infer_org import infer_company_mode, parse_title_and_seniority

class InferenceTests(unittest.TestCase):
    def test_unknown_title_is_not_assumed_ic(self):
        fn, seniority, *_ = parse_title_and_seniority("Workflow Ninja", "")
        self.assertEqual(seniority, 0)

    def test_department_title_conflict_becomes_ambiguous_unknown(self):
        fn, seniority, _, ambiguous, _ = parse_title_and_seniority("Software Engineer", "Sales")
        self.assertEqual(fn, "Unknown")
        self.assertTrue(ambiguous)

    def test_location_does_not_change_candidate_score(self):
        from infer_org import _enrich, score_candidate
        employee = {"employee_id":"e1", "raw_title":"Software Engineer", "department":"Engineering", "location":"Chennai"}
        manager_a = {"employee_id":"m1", "raw_title":"Engineering Manager", "department":"Engineering", "location":"Chennai"}
        manager_b = {**manager_a, "employee_id":"m2", "location":"London"}
        e = _enrich([employee])[0]
        a = _enrich([manager_a])[0]
        b = _enrich([manager_b])[0]
        self.assertEqual(score_candidate(e, a)[0], score_candidate(e, b)[0])

    def test_unknown_employee_abstains(self):
        rows = [
            {"employee_id":"ceo", "raw_title":"Chief Executive Officer", "department":"Executive"},
            {"employee_id":"x", "raw_title":"Workflow Ninja", "department":""},
        ]
        result = {r["employee_id"]: r for r in infer_company_mode(rows, "strict")}
        self.assertEqual(result["x"]["status"], "abstained")
        self.assertEqual(result["x"]["reason"], "unknown_seniority_title")

    def test_common_swe_abbreviation_is_recognized_as_ic(self):
        fn, seniority, *_ = parse_title_and_seniority("SWE", "Engineering")
        self.assertEqual(fn, "Engineering")
        self.assertEqual(seniority, 1)

    def test_exact_sales_tracks_distinguish_peer_managers(self):
        from infer_org import _enrich, score_candidate
        employee = _enrich([{
            "employee_id": "e1", "raw_title": "Account Executive (Mid-Market)",
            "department": "Sales & RevOps",
        }])[0]
        enterprise_manager = _enrich([{
            "employee_id": "m1", "raw_title": "Sales Manager - Enterprise",
            "department": "Sales & RevOps",
        }])[0]
        mid_market_manager = _enrich([{
            "employee_id": "m2", "raw_title": "Sales Manager - Mid-Market",
            "department": "Sales & RevOps",
        }])[0]
        enterprise_score, _ = score_candidate(employee, enterprise_manager)
        mid_market_score, _ = score_candidate(employee, mid_market_manager)
        self.assertGreater(mid_market_score, enterprise_score)
        self.assertGreater(mid_market_score - enterprise_score, 0.075)

    def test_chief_data_officer_is_executive_manager_candidate(self):
        fn, seniority, *_ = parse_title_and_seniority("Chief Data Officer", "Data & AI")
        self.assertEqual(fn, "Data & AI")
        self.assertEqual(seniority, 4)

if __name__ == "__main__":
    unittest.main()

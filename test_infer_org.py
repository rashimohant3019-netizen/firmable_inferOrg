import unittest

from infer_org import extract_tracks, infer_company_mode, parse_title_and_seniority


class SpecializationInferenceTests(unittest.TestCase):
    def test_sales_segments_are_distinct(self):
        enterprise = extract_tracks("Sales Manager - Enterprise", "Sales & RevOps")
        mid_market = extract_tracks("Sales Manager - Mid-Market", "Sales & RevOps")
        self.assertIn("sales_enterprise", enterprise)
        self.assertIn("sales_mid_market", mid_market)
        self.assertFalse(enterprise & mid_market)

    def test_product_subteams_are_distinct(self):
        core = extract_tracks("Product Manager - Core Product", "Product")
        growth = extract_tracks("Product Manager - Growth & Onboarding", "Product")
        self.assertIn("core_product", core)
        self.assertIn("growth_onboarding", growth)
        self.assertFalse(core & growth)

    def test_function_context_prevents_cross_function_track_collision(self):
        engineering = extract_tracks("Engineering Manager - Product", "Engineering")
        product = extract_tracks("Product Manager - Core Product", "Product")
        self.assertIn("engineering_product", engineering)
        self.assertNotIn("engineering_product", product)

    def test_mid_market_employee_selects_mid_market_manager(self):
        rows = [
            {"employee_id": "ceo", "raw_title": "Chief Executive Officer", "department": "Executive"},
            {"employee_id": "vp", "raw_title": "VP of Sales", "department": "Sales & RevOps"},
            {"employee_id": "enterprise_mgr", "raw_title": "Sales Manager - Enterprise", "department": "Sales & RevOps", "location": "Chennai"},
            {"employee_id": "mid_market_mgr", "raw_title": "Sales Manager - Mid-Market", "department": "Sales & RevOps", "location": "Singapore"},
            {"employee_id": "ae", "raw_title": "Account Executive (Mid-Market)", "department": "Sales & RevOps", "location": "Chennai"},
        ]
        result = {item["employee_id"]: item for item in infer_company_mode(rows, "strict")}
        self.assertEqual(result["ae"]["pred_manager_id"], "mid_market_mgr")
        self.assertEqual(result["ae"]["status"], "predicted")

    def test_core_product_employee_selects_core_product_manager(self):
        rows = [
            {"employee_id": "ceo", "raw_title": "Chief Executive Officer", "department": "Executive"},
            {"employee_id": "vp", "raw_title": "VP of Product", "department": "Product"},
            {"employee_id": "core_mgr", "raw_title": "Product Manager - Core Product", "department": "Product"},
            {"employee_id": "growth_mgr", "raw_title": "Product Manager - Growth & Onboarding", "department": "Product"},
            {"employee_id": "analyst", "raw_title": "Product Analyst (Core Product)", "department": "Product"},
        ]
        result = {item["employee_id"]: item for item in infer_company_mode(rows, "strict")}
        self.assertEqual(result["analyst"]["pred_manager_id"], "core_mgr")

    def test_ambiguous_unspecialized_peers_still_abstain(self):
        rows = [
            {"employee_id": "ceo", "raw_title": "Chief Executive Officer", "department": "Executive"},
            {"employee_id": "vp", "raw_title": "VP of Engineering", "department": "Engineering"},
            {"employee_id": "m1", "raw_title": "Engineering Manager", "department": "Engineering"},
            {"employee_id": "m2", "raw_title": "Engineering Manager", "department": "Engineering"},
            {"employee_id": "ic", "raw_title": "Software Engineer", "department": "Engineering"},
        ]
        result = {item["employee_id"]: item for item in infer_company_mode(rows, "strict")}
        self.assertEqual(result["ic"]["status"], "abstained")
        self.assertTrue(result["ic"]["reason"].startswith("peer_manager_tie"))

    def test_title_parser_keeps_seniority_and_function(self):
        function, seniority, *_ = parse_title_and_seniority("Sales Mgr - Mid-Market", "Sales & RevOps")
        self.assertEqual(function, "Sales & RevOps")
        self.assertEqual(seniority, 2)


if __name__ == "__main__":
    unittest.main()

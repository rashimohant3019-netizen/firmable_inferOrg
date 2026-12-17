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

    def test_specific_title_overrides_stale_department(self):
        function, *_ = parse_title_and_seniority("Sec Eng", "Engineering")
        self.assertEqual(function, "Security")

    def test_growth_marketer_title_is_recognized_without_department(self):
        function, *_ = parse_title_and_seniority("Senior Growth Marketer", "")
        self.assertEqual(function, "Marketing")

    def test_data_engineer_abbreviation_is_recognized(self):
        function, *_ = parse_title_and_seniority("Sr. DE", "")
        self.assertEqual(function, "Data & AI")

    def test_misclassified_department_does_not_hide_security_manager(self):
        rows = [
            {"employee_id": "ceo", "raw_title": "Chief Executive Officer", "department": "Executive"},
            {"employee_id": "vp", "raw_title": "Head of Security", "department": "Security"},
            {"employee_id": "sec_mgr", "raw_title": "SecOps Manager", "department": "Security"},
            {"employee_id": "sec_eng", "raw_title": "Sec Eng", "department": "Engineering"},
        ]
        result = {item["employee_id"]: item for item in infer_company_mode(rows, "strict")}
        self.assertEqual(result["sec_eng"]["pred_manager_id"], "sec_mgr")

    def test_security_role_prefix_does_not_create_false_secops_iam_track(self):
        cloud = extract_tracks("SecOps Manager - Cloud Security", "Security")
        iam = extract_tracks("SecOps Manager - SecOps & IAM", "Security")
        self.assertIn("cloud_security", cloud)
        self.assertNotIn("secops_iam", cloud)
        self.assertIn("secops_iam", iam)

    def test_wrong_parent_counts_as_both_false_positive_and_false_negative(self):
        from infer_org import evaluate_mode
        rows = [
            {"employee_id": "ceo", "company_id": "c", "raw_title": "Chief Executive Officer", "department": "Executive"},
            {"employee_id": "vp", "company_id": "c", "raw_title": "VP of Engineering", "department": "Engineering"},
            {"employee_id": "platform_mgr", "company_id": "c", "raw_title": "Engineering Manager - Platform", "department": "Engineering"},
            {"employee_id": "product_mgr", "company_id": "c", "raw_title": "Engineering Manager - Product", "department": "Engineering"},
            {"employee_id": "ic", "company_id": "c", "raw_title": "Software Engineer (Platform)", "department": "Engineering"},
        ]
        truth = {
            "ceo": {"employee_id": "ceo", "company_id": "c", "true_manager_id": "", "true_function": "Executive", "is_ambiguous": "false"},
            "vp": {"employee_id": "vp", "company_id": "c", "true_manager_id": "ceo", "true_function": "Engineering", "is_ambiguous": "false"},
            "platform_mgr": {"employee_id": "platform_mgr", "company_id": "c", "true_manager_id": "vp", "true_function": "Engineering", "is_ambiguous": "false"},
            "product_mgr": {"employee_id": "product_mgr", "company_id": "c", "true_manager_id": "vp", "true_function": "Engineering", "is_ambiguous": "false"},
            # Deliberately set the other manager as truth to exercise the metric.
            "ic": {"employee_id": "ic", "company_id": "c", "true_manager_id": "product_mgr", "true_function": "Engineering", "is_ambiguous": "false"},
        }
        summary, _ = evaluate_mode("strict", {"c": rows}, truth, {"c": {"archetype": "growth"}})
        self.assertEqual(summary["fp"], 1)
        self.assertEqual(summary["fn"], 1)  # the deliberately missed true IC parent


class EvaluationProtocolTests(unittest.TestCase):
    def test_company_splits_are_disjoint_and_complete(self):
        from evaluate import company_splits
        ids = [f"c{i:03d}" for i in range(500)]
        splits = company_splits(ids)
        self.assertEqual(len(splits["train"]), 300)
        self.assertEqual(len(splits["validation"]), 100)
        self.assertEqual(len(splits["test"]), 100)
        self.assertFalse(set(splits["train"]) & set(splits["validation"]))
        self.assertFalse(set(splits["train"]) & set(splits["test"]))
        self.assertFalse(set(splits["validation"]) & set(splits["test"]))
        self.assertEqual(set().union(*map(set, splits.values())), set(ids))

    def test_exact_parent_metric_penalizes_wrong_parent(self):
        from evaluate import score_partition
        rows = [{"employee_id": "ceo", "company_id": "c", "raw_title": "Chief Executive Officer", "department": "Executive"},
                {"employee_id": "vp", "company_id": "c", "raw_title": "VP of Engineering", "department": "Engineering"},
                {"employee_id": "mgr", "company_id": "c", "raw_title": "Engineering Manager", "department": "Engineering"},
                {"employee_id": "ic", "company_id": "c", "raw_title": "Software Engineer", "department": "Engineering"}]
        truth = {"ceo": {"true_manager_id": "", "true_function": "Executive", "true_seniority": "5", "is_ambiguous": "false"},
                 "vp": {"true_manager_id": "ceo", "true_function": "Engineering", "true_seniority": "4", "is_ambiguous": "false"},
                 "mgr": {"true_manager_id": "vp", "true_function": "Engineering", "true_seniority": "2", "is_ambiguous": "false"},
                 "ic": {"true_manager_id": "mgr", "true_function": "Engineering", "true_seniority": "1", "is_ambiguous": "false"}}
        result = score_partition(["c"], {"c": rows}, {"c": truth}, {"c": {"archetype": "growth"}}, "strict")
        self.assertEqual(result["micro"]["tp"], 3)
        self.assertEqual(result["exact_parent_accuracy_assigned"], result["micro"]["precision"])
        self.assertEqual(result["graph_integrity"]["cycles"], 0)


if __name__ == "__main__":
    unittest.main()

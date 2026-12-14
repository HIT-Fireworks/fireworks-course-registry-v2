"""Synthetic drift boundary fixtures; no private captures or external truth labels."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from classification_course import classify_course
from classification_plan import classify_plan
from classification_drift import InvalidReport, build_report, validate_report


BASELINE_COMMIT = "b" * 40


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def load_bundle():
    files = {"rules": "plan-classification-rules.v1.json", "taxonomy": "classification-taxonomy.v1.json", "overrides": "classification-overrides.v1.json"}
    return {key: json.loads((ROOT / "config" / name).read_text()) for key, name in files.items()}


def fixture(program="本", *, plan_id="synthetic-plan", section="execution-main"):
    plan = {"plan_id": plan_id, "program_type": program, "major_name": "计算机科学与技术", "major_full_name": "计算机科学与技术【" + program + "】", "source_kind": "execution", "entry_cohort": "2026", "source_capture": {"complete": True, "checks": {"authenticated": True, "expected_headers": True, "pagination_consistent": True}}}
    root_rows = int(section in {"curriculum-main", "curriculum-requirements", "execution-main"})
    plan["source_capture"].update(rows=root_rows, pages=[root_rows] if root_rows else [])
    if not root_rows:
        plan["source_capture"]["checks"]["confirmed_empty"] = True
    row = {"record_id": "synthetic-record", "source_plan": plan_id, "source_kind": "execution", "source_section": section, "course_code": "SYNTHETIC-CODE", "course_name": "计算方法", "course_nature": "必修", "credit": 2, "total_hours": 32, "assessment_method": "考试", "is_exam_course": "是"}
    descriptor = {"course_code": row["course_code"], "record_ids": [row["record_id"]], "repo_id": "repo-a", "physical_repository_id": "physical-a"}
    return ({plan_id: plan}, {row["record_id"]: row}, {row["course_code"]: descriptor})


def classify(raw, bundle):
    plans, records, descriptors = deepcopy(raw)
    for plan_id, plan in plans.items():
        plan["plan_traits"] = classify_plan(plan, [row for row in records.values() if row["source_plan"] == plan_id], bundle["rules"])
    for code, descriptor in descriptors.items():
        descriptor["course_attributes"] = classify_course(descriptor, [row for row in records.values() if row.get("course_code") == code], plans, bundle["taxonomy"], bundle["overrides"])
    return plans, records, descriptors


class ClassificationDriftTests(unittest.TestCase):
    def setUp(self):
        self.bundle = load_bundle()

    def metadata(self, candidate, baseline=None, *, bundle=None, old_bundle=None):
        bundle = bundle or self.bundle
        raw = [{key: {field: value for field, value in item.items() if field not in {"plan_traits", "course_attributes"}} for key, item in collection.items()} for collection in candidate]
        input_info = {"baseline_commit": BASELINE_COMMIT if baseline is not None else None, "candidate_input_sha256": digest(raw), "capture_batch_id": "synthetic-offline", "query_scopes": [{"scope_id": "synthetic-execution", "interface": "stored-execution-main", "complete": True}], "capture_complete": True}
        classified_baseline = baseline is not None and all("plan_traits" in plan for plan in baseline[0].values())
        old_bundle = (old_bundle or bundle) if classified_baseline else None
        ruleset = {**bundle, "before_version": old_bundle["rules"]["version"] if old_bundle else None, "after_version": bundle["rules"]["version"], "before_digest": digest(old_bundle) if old_bundle else None, "after_digest": digest(bundle), "generator_version": "synthetic-generator-v1", "taxonomy_version": bundle["taxonomy"]["version"]}
        if old_bundle:
            ruleset.update({"baseline_" + key: value for key, value in old_bundle.items()})
        return input_info, ruleset

    def report(self, candidate, baseline=None, *, bundle=None, old_bundle=None, approvals=(), input_changes=None, rule_changes=None):
        input_info, ruleset = self.metadata(candidate, baseline, bundle=bundle, old_bundle=old_bundle)
        input_info.update(input_changes or {})
        ruleset.update(rule_changes or {})
        return build_report(*candidate, *(baseline if baseline is not None else (None, None, None)), input_info=input_info, ruleset=ruleset, approvals=approvals)

    def approve(self, report):
        return [{"id": "controlled-synthetic-decision", "status": "approved", "baseline_commit": report["input"]["baseline_commit"], "candidate_input_sha256": report["input"]["candidate_input_sha256"], "ruleset_digest": report["ruleset"]["after_digest"], "finding_ids": [finding["id"] for finding in report["findings"] if finding["requires_approval"]], "decision_ref": "maintainer:synthetic-explicit-decision", "proposal_id": "synthetic-proposal"}]

    def validate(self, report, candidate, baseline=None, *, approvals=(), bundle=None):
        _, ruleset = self.metadata(candidate, baseline, bundle=bundle)
        return validate_report(report, plans=candidate[0], records=candidate[1], descriptors=candidate[2], baseline_plans=baseline[0] if baseline else None, baseline_records=baseline[1] if baseline else None, baseline_descriptors=baseline[2] if baseline else None, ruleset=ruleset, approvals=approvals)

    def test_N15_unknown_program_and_source_section_never_default_to_ordinary(self):
        for field, value, event in (("program", "新型培养", "unknown_program_type"), ("section", "unreviewed-section", "unknown_source_section")):
            with self.subTest(field=field):
                raw = fixture(**{field: value})
                candidate = classify(raw, self.bundle)
                report = self.report(candidate)
                self.assertIn(event, {item["type"] for item in report["findings"]})
                self.assertNotEqual(report["gate"]["status"], "pass")
                self.assertEqual(candidate[2]["SYNTHETIC-CODE"]["course_attributes"]["display_badges"], [])
                if field == "program":
                    self.assertEqual(candidate[0]["synthetic-plan"]["plan_traits"]["program_kind"]["status"], "unknown")
                else:
                    self.assertEqual(report["gate"]["status"], "blocked")

    def test_N28_rules_and_new_course_invalidate_without_material_head_changes(self):
        raw = fixture()
        old = classify(raw, self.bundle)
        new_bundle = deepcopy(self.bundle)
        new_bundle["rules"]["version"] = "1.0.1"
        candidate = classify(raw, new_bundle)
        report = self.report(candidate, old, bundle=new_bundle, old_bundle=self.bundle)
        self.assertEqual(report["gate"]["status"], "pass")
        self.assertTrue(report["summary"]["source_refresh_required"])
        self.assertNotEqual(report["ruleset"]["before_digest"], report["ruleset"]["after_digest"])
        self.assertTrue(any(item["recommended_action"] == "regenerate" for item in report["findings"]))
        self.assertTrue(all(not rows for rows in report["impact"]["four_way"]["C_minus_D"].values()))
        expanded = deepcopy(raw)
        second = dict(expanded[1]["synthetic-record"], record_id="second-record", course_code="NEW-CODE")
        expanded[1][second["record_id"]] = second
        expanded[2]["NEW-CODE"] = dict(expanded[2]["SYNTHETIC-CODE"], course_code="NEW-CODE", record_ids=[second["record_id"]])
        expanded[0]["synthetic-plan"]["source_capture"].update(rows=2, pages=[2])
        new_report = self.report(classify(expanded, self.bundle), old)
        self.assertTrue(new_report["summary"]["source_refresh_required"])
        self.assertEqual(new_report["summary"]["course_code_count"], 2)
        self.assertEqual(new_report["summary"]["course_changes"]["added"], 1)
        self.assertNotEqual(new_report["input"]["candidate_input_sha256"], report["input"]["candidate_input_sha256"])

    def test_catalog_registration_has_no_route_but_transitions_to_or_from_a_repo_do(self):
        raw = fixture()
        bound = classify(raw, self.bundle)
        descriptor = raw[2]['SYNTHETIC-CODE']
        del descriptor['repo_id'], descriptor['physical_repository_id']
        descriptor['resource_status'] = 'pending_resources'
        pending = classify(raw, self.bundle)
        empty = ({}, {}, {})
        report = self.report(pending, empty)
        self.assertEqual(report['impact']['repository_moves'], [])
        self.assertEqual(report['gate']['status'], 'pass')
        for before, after in [(bound, pending), (pending, bound), (empty, bound)]:
            report = self.report(after, before)
            self.assertEqual(report['gate']['status'], 'blocked')
            move, = report['impact']['repository_moves']
            self.assertEqual(move['course_code'], 'SYNTHETIC-CODE')
            self.assertIsNone(move['tree_evidence'])
        descriptor['repo_id'] = 'repo-a'
        with self.assertRaises(InvalidReport):
            self.report(classify(raw, self.bundle), empty)

    def test_N29_moves_remain_previews_until_exact_approval_and_tree_evidence(self):
        candidate = classify(fixture(), self.bundle)
        untouched = deepcopy(candidate)
        proposal = {"course_code": "SYNTHETIC-CODE", "before": {"repo_id": "repo-a", "physical_repository_id": "physical-a"}, "after": {"repo_id": "repo-b", "physical_repository_id": "physical-b"}}
        report = self.report(candidate, candidate, rule_changes={"repository_moves": [proposal]})
        self.assertEqual(report["gate"]["status"], "blocked")
        self.assertIsNone(report["impact"]["repository_moves"][0]["file_count"])
        self.assertTrue(report["impact"]["unavailable_evidence"])
        self.assertEqual(candidate, untouched)
        proposal["files"] = [{"source_path": "notes.pdf", "target_path": "notes.pdf", "blob": "d" * 40, "applicability": "SYNTHETIC-CODE only", "shared_constraints": "sole approved destination"}]
        proposal["tree_evidence"] = {"complete": True, "source": "controlled-stored-tree", "head": "c" * 40}
        report = self.report(candidate, candidate, rule_changes={"repository_moves": [proposal]})
        self.assertEqual(report["gate"]["status"], "review_required")
        approved = self.report(candidate, candidate, rule_changes={"repository_moves": [proposal]}, approvals=self.approve(report))
        self.assertEqual(approved["gate"]["status"], "pass")
        self.assertEqual(approved["impact"]["repository_moves"][0]["file_count"], 1)
        self.assertEqual(candidate, untouched)
        proposal.pop("tree_evidence")
        blocked = self.report(candidate, candidate, rule_changes={"repository_moves": [proposal]})
        self.assertEqual(blocked["gate"]["status"], "blocked")
        with self.assertRaisesRegex(InvalidReport, "unknown finding"):
            self.report(candidate, candidate, rule_changes={"repository_moves": [proposal]}, approvals=self.approve(report))

    def test_first_migration_is_independent_and_does_not_duplicate_attributes(self):
        raw = fixture("辅修")
        candidate = classify(raw, self.bundle)
        report = self.report(candidate, raw)
        self.assertEqual(report["gate"]["status"], "pass")
        self.assertEqual(report["impact"]["visible_badge_changes"], [])
        self.assertEqual(report["impact"]["plan_trait_changes"], [])
        self.assertEqual(report["summary"]["initialized_plan_traits"], 1)
        self.assertEqual(report["impact"]["four_way"]["baseline_mode"], "legacy_compatibility")
        first = self.report(candidate)
        self.assertIsNone(first["input"]["baseline_commit"])
        self.assertEqual(first["impact"]["four_way"]["baseline_mode"], "compatibility_projection_without_snapshot")
        self.assertEqual(first["summary"]["plan_changes"]["added"], 1)
        self.assertEqual(first["gate"]["status"], "pass")

    def test_legacy_badge_meaning_change_needs_candidate_bound_approval(self):
        raw = fixture("辅修")
        changed = deepcopy(self.bundle)
        changed["taxonomy"]["badges"][0]["hint"] = "新的展示含义，不能由迁移隐式批准。"
        candidate = classify(raw, changed)
        report = self.report(candidate, raw, bundle=changed)
        self.assertEqual(report["gate"]["status"], "review_required")
        self.assertTrue(report["impact"]["visible_badge_changes"])
        approvals = self.approve(report)
        approved = self.report(candidate, raw, bundle=changed, approvals=approvals)
        self.assertEqual(approved["gate"]["status"], "pass")
        approvals[0]["candidate_input_sha256"] = "0" * 64
        stale = self.report(candidate, raw, bundle=changed, approvals=approvals)
        self.assertEqual(stale["gate"]["status"], "review_required")
        self.assertEqual(stale["gate"]["approval_refs"], [])

    def test_four_way_separates_data_recalculation_from_rule_change(self):
        old_raw = fixture("辅修")
        old = classify(old_raw, self.bundle)
        new_raw = deepcopy(old_raw)
        normal = fixture(plan_id="ordinary-plan")[0]["ordinary-plan"]
        new_raw[0]["ordinary-plan"] = normal
        new_raw[1]["ordinary-record"] = dict(new_raw[1]["synthetic-record"], record_id="ordinary-record", source_plan="ordinary-plan")
        new_raw[2]["SYNTHETIC-CODE"]["record_ids"].append("ordinary-record")
        new_bundle = deepcopy(self.bundle)
        new_bundle["taxonomy"]["badges"][1]["hint"] = "主辅共享的新提示。"
        candidate = classify(new_raw, new_bundle)
        report = self.report(candidate, old, bundle=new_bundle, old_bundle=self.bundle)
        four = report["impact"]["four_way"]
        self.assertTrue(four["D_minus_B"]["visible_badge_changes"])
        self.assertTrue(four["C_minus_D"]["visible_badge_changes"])
        self.assertFalse(four["E_minus_B"]["visible_badge_changes"])
        self.assertEqual(report["gate"]["status"], "review_required")
        same_rules = self.report(classify(new_raw, self.bundle), old)
        self.assertEqual(same_rules["gate"]["status"], "pass")
        self.assertTrue(same_rules["impact"]["visible_badge_changes"])
        self.assertFalse(same_rules["impact"]["repository_moves"])

    def test_scope_incompleteness_cannot_be_approved_away(self):
        candidate = classify(fixture(), self.bundle)
        scopes = [{"complete": True, "interfaces": [{"name": "main", "complete": True}, {"name": "used-module", "complete": False}]}]
        report = self.report(candidate, input_changes={"query_scopes": scopes})
        self.assertEqual(report["gate"]["status"], "blocked")
        self.assertIn("capture_incomplete", {item["type"] for item in report["findings"]})
        scopes[0]["interfaces"][1]["required"] = False
        optional = self.report(candidate, input_changes={"query_scopes": scopes})
        self.assertEqual(optional["gate"]["status"], "pass")

    def test_unresolved_generated_evidence_blocks_instead_of_becoming_truth(self):
        candidate = classify(fixture(), self.bundle)
        candidate[0]["synthetic-plan"]["plan_traits"]["program_kind"]["evidence_refs"] = ["/plans/synthetic-plan/nonexistent"]
        report = self.report(candidate)
        self.assertEqual(report["gate"]["status"], "blocked")
        self.assertTrue(any(item["type"] == "evidence_conflict" and item["severity"] == "blocker" for item in report["findings"]))

    def test_deleted_source_field_cannot_borrow_baseline_evidence(self):
        baseline = classify(fixture(), self.bundle)
        candidate = deepcopy(baseline)
        del candidate[0]["synthetic-plan"]["program_type"]
        pointer = "/plans/synthetic-plan/program_type"
        candidate[0]["synthetic-plan"]["plan_traits"]["program_kind"]["evidence_refs"] = [pointer]
        report = self.report(candidate, baseline)
        self.assertEqual(report["gate"]["status"], "blocked")
        self.assertTrue(any(item["type"] == "evidence_conflict" and item["after"] == {"unresolved_reference": pointer} for item in report["findings"]))

    def test_generated_classifications_cannot_cite_themselves(self):
        for collection, pointer in (("plan", "/plans/synthetic-plan/plan_traits/program_kind/value"), ("course", "/descriptors/SYNTHETIC-CODE/course_attributes/display_badges/0")):
            with self.subTest(collection=collection):
                candidate = classify(fixture("辅修"), self.bundle)
                if collection == "plan":
                    target = candidate[0]["synthetic-plan"]["plan_traits"]["program_kind"]
                else:
                    target = candidate[2]["SYNTHETIC-CODE"]["course_attributes"]["display_badges"][0]
                target["evidence_refs"] = [pointer]
                report = self.report(candidate)
                self.assertEqual(report["gate"]["status"], "blocked")
                self.assertTrue(any(item["type"] == "evidence_conflict" and item["after"] == {"unresolved_reference": pointer} for item in report["findings"]))

    def test_retired_rule_cannot_support_current_classification(self):
        baseline = classify(fixture(), self.bundle)
        old_bundle = deepcopy(self.bundle)
        retired = dict(old_bundle["rules"]["rules"][0], rule_id="retired-evidence-rule")
        old_bundle["rules"]["rules"].append(retired)
        candidate = deepcopy(baseline)
        target = candidate[0]["synthetic-plan"]["plan_traits"]["program_kind"]
        target["rule_id"] = "retired-evidence-rule"
        target["evidence_refs"] = ["/rules/retired-evidence-rule"]
        report = self.report(candidate, baseline, old_bundle=old_bundle)
        self.assertEqual(report["gate"]["status"], "blocked")
        self.assertTrue(any(item["type"] == "evidence_conflict" and item["after"] == {"unresolved_rule": "retired-evidence-rule"} for item in report["findings"]))

    def test_strict_schema_rejects_unknown_events_types_and_forged_gate(self):
        candidate = classify(fixture(), self.bundle)
        report = self.report(candidate)
        for mutate in (lambda value: value.update(schema_version=True), lambda value: value["findings"][0].update(type="unrecognized-event"), lambda value: value["findings"][0].update(evidence_refs=["/plans/missing/program_type"]), lambda value: value["gate"].update(status="blocked")):
            with self.subTest(mutate=mutate):
                malformed = deepcopy(report)
                mutate(malformed)
                with self.assertRaises(InvalidReport):
                    self.validate(malformed, candidate)

    def test_descriptor_denominator_excludes_unarranged_and_uncoded(self):
        raw = fixture()
        raw[1]["uncoded"] = {"record_id": "uncoded", "source_plan": "synthetic-plan", "source_section": "execution-main", "course_name": "无码要求"}
        raw[2]["NO-ARRANGEMENT"] = {"course_code": "NO-ARRANGEMENT", "record_ids": [], "repo_id": "repo-a", "physical_repository_id": "physical-a"}
        raw[0]["synthetic-plan"]["source_capture"].update(rows=2, pages=[2])
        candidate = classify(raw, self.bundle)
        report = self.report(candidate)
        self.assertEqual(report["summary"]["record_count"], 2)
        self.assertEqual(report["summary"]["course_code_count"], 1)
        self.assertEqual(report["summary"]["descriptor_count"], 2)
        self.assertEqual(report["summary"]["zero_arrangement_count"], 1)
        self.assertEqual(report["gate"]["status"], "pass")

    def test_escaped_ids_and_input_order_keep_findings_stable(self):
        raw = fixture("新型培养", plan_id="synthetic/~plan")
        candidate = classify(raw, self.bundle)
        report = self.report(candidate)
        permuted = tuple(dict(reversed(list(collection.items()))) for collection in candidate)
        repeated = self.report(permuted)
        self.assertEqual(report, repeated)
        self.assertTrue(any("/plans/synthetic~1~0plan/program_type" in item["evidence_refs"] for item in report["findings"]))

    def test_missing_prior_policy_never_claims_four_way_success(self):
        candidate = classify(fixture(), self.bundle)
        changed = deepcopy(self.bundle)
        changed["rules"]["version"] = "2.0.0"
        info, rules = self.metadata(candidate, candidate, bundle=changed, old_bundle=self.bundle)
        del rules["baseline_rules"]
        report = build_report(*candidate, *candidate, input_info=info, ruleset=rules, approvals=[])
        self.assertEqual(report["gate"]["status"], "blocked")
        self.assertEqual(report["impact"]["four_way"]["status"], "unavailable")
        self.assertIsNone(report["impact"]["four_way"]["C_minus_D"])

    def test_deletion_outside_complete_scope_is_not_a_valid_increment(self):
        raw = fixture()
        raw[0]["other-plan"] = fixture(plan_id="other-plan")[0]["other-plan"]
        raw[1]["removed-row"] = dict(raw[1]["synthetic-record"], record_id="removed-row", source_plan="other-plan")
        raw[2]["SYNTHETIC-CODE"]["record_ids"].append("removed-row")
        baseline = classify(raw, self.bundle)
        del raw[1]["removed-row"]
        raw[2]["SYNTHETIC-CODE"]["record_ids"].remove("removed-row")
        raw[0]["other-plan"]["source_capture"].update(rows=0, pages=[])
        raw[0]["other-plan"]["source_capture"]["checks"]["confirmed_empty"] = True
        candidate = classify(raw, self.bundle)
        report = self.report(candidate, baseline, input_changes={"query_scopes": [{"complete": True, "interface": "stored-main", "plan_ids": ["synthetic-plan"]}]})
        self.assertEqual(report["gate"]["status"], "blocked")
        self.assertTrue(any(item["type"] == "capture_incomplete" and item["entity_ids"] == ["removed-row"] for item in report["findings"]))

    def test_source_only_change_still_invalidates_consumers(self):
        raw = fixture()
        baseline = classify(raw, self.bundle)
        raw[1]["synthetic-record"]["course_english_name"] = "Numerical Methods"
        report = self.report(classify(raw, self.bundle), baseline)
        self.assertEqual(report["gate"]["status"], "pass")
        self.assertTrue(report["summary"]["source_refresh_required"])
        self.assertEqual(report["summary"]["record_changes"]["modified"], 1)

    def test_unchanged_input_and_policy_cannot_hide_tampered_output(self):
        baseline = classify(fixture(), self.bundle)
        candidate = deepcopy(baseline)
        attributes = candidate[2]["SYNTHETIC-CODE"]["course_attributes"]
        attributes["required_all"] = not attributes["required_all"]
        report = self.report(candidate, baseline)
        self.assertEqual(report["gate"]["status"], "blocked")
        self.assertTrue(any(item["type"] == "evidence_conflict" for item in report["findings"]))



if __name__ == "__main__":
    unittest.main()

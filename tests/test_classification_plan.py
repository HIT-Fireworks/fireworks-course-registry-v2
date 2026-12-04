"""Layer 1 protection cases. All constructed plans/records are synthetic.

The N12 notes fragment alone is transcribed from the immutable Registry source
identified in that test; it does not purport to be a new official capture.
"""
from __future__ import annotations

import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from classification_plan import LEGACY_COOPERATIVE_MAJOR_NAMES, classify_plan


def capture(rows, **updates):
    value = {"complete": True, "rows": rows, "pages": [rows],
             "endpoint": "/zxjh/queryZxkc", "scope": {"pageNj": "2026"},
             "checks": {"authenticated": True, "expected_headers": True,
                        "pagination_consistent": True, "confirmed_empty": rows == 0}}
    value.update(updates)
    return value


def plan(name="机械工程", count=0, **updates):
    kind = updates.get("program_type", "本")
    value = {"synthetic": True, "plan_id": "synthetic:plan", "source_kind": "execution",
             "entry_cohort": "2026", "major_name": name, "major_full_name": name + "【" + (kind or "本") + "】",
             "program_type": kind, "school_name": "合成机械学院", "department_code": "synthetic",
             "source_capture": capture(count)}
    value.update(updates)
    return value


def record(number, name="合成课程", nature="必修", **updates):
    value = {"synthetic": True, "record_id": "synthetic:r" + str(number),
             "source_plan": "synthetic:plan", "source_section": "execution-main",
             "course_code": "SYNTHETIC-" + str(number), "course_name": name}
    if nature is not None:
        value["course_nature"] = nature
    value.update(updates)
    return value


def sequence(**updates):
    return [record(i, name, **updates) for i, name in enumerate(("初级汉语", "中级汉语", "高级汉语", "中国概况"))]


def dimensions(result, name):
    return [result[name]] + [context[name] for context in result["contexts"] if name in context]


class PlanClassificationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rules = json.loads((ROOT / "config/plan-classification-rules.v1.json").read_text())

    def classify(self, p, rows=(), rules=None):
        return classify_plan(p, rows, self.rules if rules is None else rules)

    def approved_structure(self):
        rules = copy.deepcopy(self.rules)
        rule = next(r for r in rules["rules"] if r["rule_id"] == "plan.population.international-structure.v1")
        rule["approval"] = {"status": "approved", "reference": "synthetic:approval-for-test-only"}
        return rules

    def assert_unknown(self, trait):
        self.assertIsNone(trait["value"])
        self.assertEqual(trait["status"], "unknown")
        self.assertTrue(trait["evidence_refs"], "Unknown dimensions must still cite their scope and policy")

    def assert_resolvable_evidence(self, result, p, rows, rules=None):
        source = {"plans": {p["plan_id"]: p}, "records": {r["record_id"]: r for r in rows},
                  "rules": {r["rule_id"]: r for r in (rules or self.rules)["rules"]}}
        def visit(value):
            if isinstance(value, dict):
                for key, child in value.items():
                    if key.endswith("_refs"):
                        for ref in child:
                            target = source
                            for token in ref.lstrip("/").split("/"):
                                token = token.replace("~1", "/").replace("~0", "~")
                                target = target[int(token)] if isinstance(target, list) else target[token]
                    else:
                        visit(child)
            elif isinstance(value, list):
                for child in value:
                    visit(child)
        visit(result)

    def test_N01_international_trade_is_not_international_identity(self):
        p = plan("国际经济与贸易", major_code="SYNTHETIC-E")
        result = self.classify(p)
        self.assertEqual(result["program_kind"]["value"], "undergraduate")
        self.assert_unknown(result["cooperation"])
        self.assert_unknown(result["student_population"])
        self.assert_resolvable_evidence(result, p, [])

    def test_N02_chinese_major_and_hoa_are_not_official_student_identity(self):
        rows = sequence()
        p = plan("汉语言文学", len(rows), hoa={"student_population": "international"})
        for rules in (self.rules, self.approved_structure()):
            result = self.classify(p, rows, rules)
            for trait in dimensions(result, "student_population"):
                self.assert_unknown(trait)
            candidate = next(f for f in result["findings"] if f["kind"] == "international_population_candidate")
            self.assertIn("non_language_major", candidate["missing_evidence"])
            self.assertFalse(candidate["inference_eligible"])
            self.assertNotIn("/hoa", json.dumps(result))

    def test_P02_same_scope_official_population_overcomes_chinese_major_exclusion(self):
        for field in ({"student_category": "国际生"}, {"source_fields": {"培养对象": "来华留学生"}}):
            with self.subTest(field=field):
                p = plan("汉语言文学", **field)
                result = self.classify(p)
                trait = result["student_population"]
                self.assertEqual((trait["value"], trait["status"]), ("international", "confirmed"))
                self.assertEqual(trait["evidence_class"], "official_field")
                self.assertEqual(trait["scope"]["plan_id"], p["plan_id"])
                self.assert_unknown(result["teaching_languages"])
                self.assert_resolvable_evidence(result, p, [])
        p = plan("汉语言文学", 2)
        rows = [record(1, student_category="国际生"), record(2)]
        result = self.classify(p, rows)
        self.assert_unknown(result["student_population"])
        scoped = [c for c in result["contexts"] if "student_population" in c]
        self.assertEqual([(c["scope"].get("record_id"), c["student_population"]["value"]) for c in scoped], [(rows[0]["record_id"], "international")])

    def test_N03_foreign_names_languages_and_joint_training_are_not_cooperation(self):
        for name in ("俄语", "英语", "海外课程", "国际寒期学校", "交流计划", "飞行器动力工程（莫航联培班）", "尖班（英才）-英国计划", "新专业（中外合作）"):
            with self.subTest(name=name):
                p = plan(name, 1)
                rows = [record(1, "数学（全英）", course_english_name="Mathematics", course_code="SYNTHETIC-ECFYW")]
                result = self.classify(p, rows)
                self.assert_unknown(result["cooperation"])
                self.assert_unknown(result["student_population"])
                self.assert_unknown(result["teaching_languages"])
                self.assertNotEqual(result["degree_path"]["value"], "integrated_bachelor_master")

    def test_N11_degree_paths_and_program_categories_are_independent(self):
        for raw, value in (("本", "undergraduate"), ("辅修", "minor"), ("第二学士学位", "second_bachelor"), ("专", "associate"), ("学院体系", "college_system")):
            with self.subTest(kind=raw):
                p = plan(program_type=raw)
                result = self.classify(p)
                self.assertEqual(result["program_kind"]["value"], value)
                self.assert_unknown(result["degree_path"])
                self.assert_unknown(result["student_population"])
        for path, expected in (("单学位", "single_degree"), ("双学士", "dual_degree"), ("本研贯通", "integrated_bachelor_master"), ("专升本", "associate_to_bachelor")):
            with self.subTest(path=path):
                result = self.classify(plan(degree_path=path))
                self.assertEqual(result["degree_path"]["value"], expected)
                self.assertEqual(result["program_kind"]["value"], "undergraduate")
        result = self.classify(plan("数学（双学士）"))
        self.assertEqual(result["degree_path"]["value"], "dual_degree")
        self.assertEqual(result["degree_path"]["evidence_class"], "official_name")
        suffix_only = plan("数学", program_type=None, major_full_name="数学【第二学士学位】")
        self.assertEqual(self.classify(suffix_only)["program_kind"]["value"], "second_bachelor")
        self.assert_unknown(self.classify(plan("未来技术（强基计划）"))["degree_path"])

    def test_N12_notes_rows_preserve_regular_and_dual_degree_scopes(self):
        # Immutable source: c05c4688d6ff12776e7df4d4f0d7dfb40685166e,
        # curriculum/plans/hit%3Aexecution%3A2012%3A07%3A07101.json,
        # /academic_structure/notes/tables/0. Values are not student records.
        table = [["年级", "院系", "专业", "计划类型", "专业人数", "校区", "状态"],
                 ["2012", "经济与管理学院", "信息管理与信息系统", "常规", "", "", "提交"],
                 ["2012", "经济与管理学院", "信息管理与信息系统", "双学位", "31", "一校区", "录入"]]
        for columns in (list(range(7)), [5, 3, 0, 6, 2, 1, 4]):
            reordered = [[row[i] for i in columns] for row in table]
            p = plan("信息管理与信息系统", 1, entry_cohort="2012", academic_structure={"notes": {"tables": [reordered], "fields": {}}})
            rows = [record(1)]
            before = copy.deepcopy(p)
            result = self.classify(p, rows)
            self.assert_unknown(result["degree_path"])
            note_contexts = [c for c in result["contexts"] if "note_row" in c["scope"]]
            self.assertEqual([c["scope"]["note_row"] for c in note_contexts], [1, 2])
            self.assertNotIn("degree_path", note_contexts[0])
            self.assertEqual(note_contexts[1]["degree_path"]["value"], "dual_degree")
            self.assertFalse(note_contexts[1]["applies_to_records"])
            self.assertEqual(note_contexts[1]["scope"]["entry_cohort"], "2012")
            self.assertNotIn("campus", result)
            self.assertEqual(p, before)
            self.assert_resolvable_evidence(result, p, rows)

    def test_N16_full_structure_is_only_candidate_or_approved_scoped_inference(self):
        rows = sequence()
        p = plan(count=len(rows), hoa={"student_population": "international"})
        candidate = self.classify(p, rows)
        self.assert_unknown(candidate["student_population"])
        finding = next(f for f in candidate["findings"] if f["kind"] == "international_population_candidate")
        self.assertEqual(finding["missing_evidence"], ["approved_inference_policy"])
        rules = self.approved_structure()
        result = self.classify(p, rows, rules)
        # The sequence belongs to main-table arrangements, not arbitrary note rows/modules.
        self.assert_unknown(result["student_population"])
        inferred = next(c["student_population"] for c in result["contexts"] if "student_population" in c)
        self.assertEqual((inferred["value"], inferred["status"]), ("international", "inferred"))
        self.assertEqual(inferred["scope"]["source_section"], "execution-main")
        self.assertTrue(all(f["status"] != "confirmed" for f in dimensions(result, "student_population")))
        self.assert_unknown(result["teaching_languages"])
        self.assert_resolvable_evidence(result, p, rows, rules)

    def test_N17_partial_unknown_or_incomplete_structures_do_not_establish_identity(self):
        variants = [([record(1, "初级汉语", "选修")], {}),
                    ([record(1, "中国概况")], {}),
                    (sequence(nature=None), {}),
                    (sequence(), {"source_capture": capture(4, complete=False)}),
                    (sequence(), {"source_capture": capture(4, pages=[2])}),
                    (sequence(), {"source_capture": {"complete": True}})]
        for rows, fields in variants:
            with self.subTest(rows=[r.get("course_nature") for r in rows], fields=fields):
                p = plan(count=len(rows), **fields)
                result = self.classify(p, rows, self.approved_structure())
                self.assertTrue(all(f["value"] is None for f in dimensions(result, "student_population")))
                finding = next(f for f in result["findings"] if f["kind"] == "international_population_candidate")
                self.assertFalse(finding["inference_eligible"])
                self.assertTrue(finding["missing_evidence"])
        # Main-table completeness cannot certify an uncollected module.
        rows = sequence(source_section="execution-module", relation={"module_id": "M", "direction_key": "D"})
        p = plan(count=0)
        result = self.classify(p, rows, self.approved_structure())
        self.assertEqual(result["completeness"]["value"], "complete")
        context = result["contexts"][0]
        self.assertEqual(context["completeness"]["value"], "unknown")
        self.assertNotIn("student_population", context)

    def test_N24_location_raw_values_never_create_campus_attributes_or_tasks(self):
        p = plan("机械工程（深圳培养）", 1, campus="hit", academic_structure={"notes": {"tables": [[
            ["年级", "专业", "计划类型", "校区"], ["2026", "机械工程", "常规", "二校区"]]]}})
        rows = [record(1, offering_college="合成物理学院")]
        original = copy.deepcopy(p)
        result = self.classify(p, rows)
        self.assertEqual(p, original)
        self.assertNotIn("campus", result)
        org = result["organization_context"]["value"]
        self.assertEqual(org["school_name"], "合成机械学院")
        self.assertEqual(org["offering_colleges"], ["合成物理学院"])
        self.assertNotIn("campus", org)
        self.assertNotIn("acquisition_tasks", result)
        self.assertFalse(any(f["kind"] == "incomplete_source" for f in result.get("findings", [])))
        other = self.classify(plan("物理学（威海拔尖班）"))
        self.assertNotIn("campus", other)
        self.assert_unknown(other["degree_path"])

    def test_N25_conflicts_follow_evidence_precedence_not_rule_or_record_order(self):
        p = plan("化学(中外合作)", cooperation="other_joint")
        result = self.classify(p)
        self.assertEqual((result["cooperation"]["value"], result["cooperation"]["status"]), ("other_joint", "confirmed"))
        self.assertTrue(result["cooperation"]["conflicts"])
        self.assertTrue(any(f["kind"] == "weaker_evidence_conflict" for f in result["findings"]))
        p = plan(student_population="international", student_category="国内学生")
        result = self.classify(p)
        self.assertEqual(result["student_population"]["status"], "conflicted")
        self.assertIsNone(result["student_population"]["value"])
        reversed_rules = copy.deepcopy(self.rules)
        reversed_rules["rules"].reverse()
        self.assertEqual(result, self.classify(p, rules=reversed_rules))
        self.assert_resolvable_evidence(result, p, [])
        rows = sequence()
        result = self.classify(plan(count=4, student_population="domestic"), rows, self.approved_structure())
        context = next(c for c in result["contexts"] if "student_population" in c)
        self.assertEqual((context["student_population"]["value"], context["student_population"]["status"]), ("domestic", "confirmed"))
        self.assertTrue(context["student_population"]["conflicts"])
        # Different explicit record scopes do not constitute a global conflict.
        rows = [record(1, student_category="国际生"), record(2, student_category="国内学生")]
        result = self.classify(plan(count=2), rows)
        scoped = [c["student_population"] for c in result["contexts"] if "student_population" in c]
        self.assertEqual({f["value"] for f in scoped}, {"international", "domestic"})
        self.assertTrue(all(f["status"] == "confirmed" for f in scoped))
        self.assert_unknown(result["student_population"])

    def test_N27_frozen_exact_names_paired_parentheses_and_record_order(self):
        expected = ("大数据管理与应用(中外合作)", "电气工程及其自动化(中外合作)", "工业设计(合作办学)", "化学(中外合作)", "环境生态工程(鲍曼合作办学)", "建筑学(合作办学)", "生物技术(中外合作)", "数学与应用数学(中外合作)", "数字媒体艺术(合作办学)", "应用物理学(中外合作)", "智慧建筑与建造(中外合作)")
        self.assertEqual(LEGACY_COOPERATIVE_MAJOR_NAMES, expected)
        for name in expected:
            for variant in (name, name.replace("(", "（").replace(")", "）")):
                for kind in ("本", "辅修", "第二学士学位", "新类型"):
                    with self.subTest(name=variant, kind=kind):
                        p = plan(variant, 2, program_type=kind)
                        rows = [record(1), record(2, source_section="synthetic-new-section")]
                        result = self.classify(p, rows)
                        self.assertEqual((result["cooperation"]["value"], result["cooperation"]["status"]), ("sino_foreign", "confirmed"))
                        self.assertEqual(result, self.classify(p, rows[::-1]))
        for name in (" 化学(中外合作)", "化学(中外合作) ", "化学(中外合作）", "化学（中外合作)", "化学(中外合作)新班", "新专业(中外合作)"):
            self.assert_unknown(self.classify(plan(name))["cooperation"])

    def test_N30_hoa_never_arbitrates_first_party_population(self):
        for official, hoa in (("国内学生", "international"), ("国际生", "domestic")):
            p = plan("汉语言文学", student_category=official, hoa={"student_population": hoa})
            result = self.classify(p)
            expected = "domestic" if official == "国内学生" else "international"
            self.assertEqual(result["student_population"]["value"], expected)
            self.assertNotIn("conflicts", result["student_population"])
            self.assertNotIn("/hoa", json.dumps(result))
        result = self.classify(plan("汉语言文学", hoa={"student_population": "international"}))
        self.assert_unknown(result["student_population"])

    def test_N31_unverified_capabilities_do_not_generate_probes_or_claims(self):
        p = plan(unverified_modules=["/kccx/*", "/xsxk/*"], directory_login_success=True,
                 source_fields={"教学语言": "英语"})
        result = self.classify(p)
        self.assert_unknown(result["teaching_languages"])
        self.assertEqual(result["capabilities"]["teaching_languages"], "unverified")
        self.assertEqual(result["capabilities"]["official_course_lifecycle"], "unverified_optional")
        serialized = json.dumps(result)
        self.assertNotIn("/kccx/", serialized)
        self.assertNotIn("/xsxk/", serialized)
        self.assertNotIn("acquisition_tasks", result)
        self.assertFalse(any(f["kind"] == "incomplete_source" for f in result.get("findings", [])))

    def test_module_header_requirements_keep_units_unknowns_and_independent_capture(self):
        rows = [record(1, source_section="execution-module", relation={"module_id": "M", "direction_key": "D"})]
        node = {"module_id": "M", "direction_key": "D", "courses": [{"course_code": rows[0]["course_code"]}],
                "source_capture": capture(1), "metadata": {"fields": {}, "tables": [[
                    ["要求门数：", "要求门数： (实际门数：20)", "要求学分：", "要求学分：0.0 (实际学分：35.5)"],
                    ["是否同时满足门数学分要求：", "否", "是否必修：", "是"]]]}}
        p = plan(academic_structure={"module_details": [node]})
        result = self.classify(p, rows)
        context = result["contexts"][0]
        self.assertEqual(context["completeness"]["value"], "complete")
        self.assertIsNone(context["requirements"]["required_courses"]["value"])
        self.assertEqual(context["requirements"]["required_credits"]["value"], 0)
        self.assertIs(context["requirements"]["simultaneous_course_credit_requirements"]["value"], False)
        self.assertIs(context["requirements"]["required"]["value"], True)
        self.assert_resolvable_evidence(result, p, rows)
        node["source_capture"]["complete"] = False
        result = self.classify(p, rows)
        self.assertEqual(result["completeness"]["value"], "complete")
        self.assertEqual(result["contexts"][0]["completeness"]["value"], "incomplete")

    def test_duplicate_semantic_headers_and_misaligned_notes_are_reported(self):
        p = plan(academic_structure={"notes": {"tables": [[
            ["年级", "学生类别", "培养对象"], ["2026", "国际生", "国内学生"], ["2026", "国际生"]]]}})
        result = self.classify(p)
        self.assert_unknown(result["student_population"])
        kinds = {finding["kind"] for finding in result["findings"]}
        self.assertTrue({"duplicate_semantic_header", "official_evidence_conflict", "unscoped_note_row"}.issubset(kinds))
        row = next(c for c in result["contexts"] if c["scope"].get("note_row") == 1)
        self.assertEqual(row["student_population"]["status"], "conflicted")
        self.assert_resolvable_evidence(result, p, [])

    def test_tracks_are_additive_but_do_not_establish_degree_path(self):
        p = plan("机械工程（英才）（实验班）")
        result = self.classify(p)
        self.assertEqual(result["special_tracks"]["value"], ["elite", "experimental"])
        self.assertEqual(result["special_tracks"]["status"], "confirmed")
        self.assertNotIn("conflicts", result["special_tracks"])
        self.assert_unknown(result["degree_path"])

    def test_optional_missing_dimensions_and_escaped_evidence_are_resolvable(self):
        p = plan("汉语言文学", 1, plan_id="synthetic:p/~", source_fields={"培养对象": "国际生"})
        rows = [record("/~", source_plan=p["plan_id"])]
        original = copy.deepcopy((p, rows, self.rules))
        result = self.classify(p, rows)
        self.assertIn("/plans/synthetic:p~1~0/source_fields/培养对象", result["student_population"]["evidence_refs"])
        self.assert_resolvable_evidence(result, p, rows)
        self.assert_unknown(result["teaching_languages"])
        self.assert_unknown(result["degree_path"])
        self.assertEqual((p, rows, self.rules), original)
        self.assertFalse(any("courses" in context or "records" in context for context in result["contexts"]))

    def test_identity_linkage_and_declarative_rule_safety(self):
        with self.assertRaises(ValueError):
            self.classify(plan(count=1), [record(1, source_plan="synthetic:other")])
        with self.assertRaises(ValueError):
            self.classify(plan(count=2), [record(1), record(1)])
        for condition in ({"field": "major_code", "op": "eq", "value": "E"},
                          {"field": "source_fields.专业代码", "op": "eq", "value": "E"},
                          {"field": "major_name", "op": "eval", "value": "__import__('os')"}):
            rules = copy.deepcopy(self.rules)
            rules["rules"][0]["when"] = condition
            with self.assertRaises(ValueError):
                self.classify(plan(), rules=rules)
        rules = self.approved_structure()
        next(r for r in rules["rules"] if r.get("kind") == "structure")["emit"]["status"] = "confirmed"
        with self.assertRaises(ValueError):
            self.classify(plan(count=4), sequence(), rules)

    def test_unpaged_requirement_rows_are_part_of_complete_capture(self):
        # Mirrors the reported 71 paged + 6 unpaged row accounting without
        # importing an entire production plan or constructing official courses.
        p = plan("化学(中外合作)", 3, source_capture=capture(3, pages=[2], unpaged_rows=1))
        rows = [record(1), record(2), record(3, source_section="curriculum-requirements", course_code=None)]
        result = self.classify(p, rows)
        self.assertEqual(result["completeness"]["value"], "complete")
        self.assertEqual(result["cooperation"]["value"], "sino_foreign")
        self.assertFalse(any(f["kind"] == "incomplete_source" for f in result.get("findings", [])))
        p["source_capture"]["unpaged_rows"] = 2
        result = self.classify(p, rows)
        self.assertEqual(result["completeness"]["value"], "incomplete")

    def test_source_capture_counts_are_not_narrowed_to_direction_subgroups(self):
        rows = [record(1, source_section="execution-double-degree-minor", major_direction="A"),
                record(2, source_section="execution-double-degree-minor", major_direction="B"),
                record(3, source_section="execution-module", major_direction="A", relation={"module_id": "M", "direction_key": "D"}),
                record(4, source_section="execution-module", major_direction="B", relation={"module_id": "M", "direction_key": "D"})]
        p = plan(academic_structure={
            "double_degree_minor_requirements": {"source_capture": capture(2)},
            "module_details": [{"module_id": "M", "direction_key": "D", "source_capture": capture(2), "courses": [{"course_code": r["course_code"]} for r in rows[2:]]}]})
        result = self.classify(p, rows)
        self.assertTrue(all(c["completeness"]["value"] == "complete" for c in result["contexts"]))
        self.assertFalse(any(f["kind"] == "incomplete_source" for f in result.get("findings", [])))
        self.assert_resolvable_evidence(result, p, rows)

    def test_different_directions_do_not_combine_into_population_evidence(self):
        rows = sequence()
        for i, row in enumerate(rows):
            row["major_direction"] = "A" if i < 2 else "B"
        p = plan(count=4)
        result = self.classify(p, rows, self.approved_structure())
        self.assertTrue(all(c["completeness"]["value"] == "complete" for c in result["contexts"]))
        self.assertTrue(all(d["value"] is None for d in dimensions(result, "student_population")))
        self.assertTrue(all(not f["inference_eligible"] for f in result["findings"] if f["kind"] == "international_population_candidate"))

    def test_unrequested_empty_module_does_not_block_main_capture(self):
        p = plan(academic_structure={"module_details": [{"module_id": "M", "direction_key": "D", "source_capture": {"complete": False}}]})
        result = self.classify(p)
        self.assertEqual(result["completeness"]["value"], "complete")
        self.assertFalse(any(f["kind"] == "incomplete_source" for f in result.get("findings", [])))

    def test_missing_row_accounting_cannot_approve_population_structure(self):
        mismatched_pages = capture(4, pages=[1])
        del mismatched_pages["rows"]
        missing_rows = capture(4)
        del missing_rows["rows"]
        missing_pages = capture(4)
        del missing_pages["pages"]
        missing_both = capture(4)
        del missing_both["rows"]
        del missing_both["pages"]
        rows = sequence()
        rules = self.approved_structure()
        for source, expected in ((mismatched_pages, "incomplete"), (missing_rows, "unknown"),
                                 (missing_pages, "unknown"), (missing_both, "unknown")):
            with self.subTest(source=source):
                p = plan(count=4, source_capture=source)
                result = self.classify(p, rows, rules)
                self.assertEqual(result["completeness"]["value"], expected)
                self.assertTrue(all(d["value"] is None for d in dimensions(result, "student_population")))
                candidate = next(f for f in result["findings"] if f["kind"] == "international_population_candidate")
                self.assertFalse(candidate["inference_eligible"])
                self.assertIn("complete_scope_capture", candidate["missing_evidence"])
                self.assertEqual(any(f["kind"] == "incomplete_source" for f in result["findings"]), expected == "incomplete")


if __name__ == "__main__":
    unittest.main()

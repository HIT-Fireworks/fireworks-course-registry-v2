"""Course boundary fixtures: P13/N14 are fixed Registry snippets; all others synthetic."""

import copy
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from classification_course import classify_course, legacy_badge_ids, LEGACY_BADGES


REAL_FIXTURE_PROVENANCE = {
    "fixture_kind": "real-minimal-snippets",
    "repository": "HIT-Fireworks/fireworks-course-registry-v2",
    "commit": "c05c4688d6ff12776e7df4d4f0d7dfb40685166e",
    "selection": "P13: same plan and semester, two distinct source sections; N14: same name, different full codes and routes",
    "record_fields": "The retained keys are exact source fields; other fields are omitted, not synthesized.",
    "plan_traits_stage": "Derived from complete fixed indexes/by-plan.json inputs; only relevant dimensions and section scopes retained.",
    "plan_rule_version": '1.0.0',
    "plan_rules_sha256": 'b6ebd9104ed4c71042d1f22556d2febdd7f9ddeea3349e6c690b546e052cb70d',
    "full_plan_record_counts": {'hit:execution:2015:32:32111': 118, 'hit:execution:2012:25:25451': 94, 'hit:2022%E7%89%88:25:25079': 77},
    "record_path": "curriculum/records/{record_id}.json",
    "plan_path": "curriculum/plans/{percent-encoded plan_id}.json",
    "descriptor_path": "curriculum/descriptors/{course_code}.json",
}

# Classified-plan boundary input, not new source facts or a label oracle.
REAL_PLAN_TRAITS = {'hit:execution:2015:32:32111': {'completeness': {'value': 'complete',
                                                  'status': 'confirmed',
                                                  'rule_id': 'plan.completeness.v1',
                                                  'evidence_refs': ['/plans/hit:execution:2015:32:32111/source_capture',
                                                                    '/rules/plan.completeness.v1'],
                                                  'scope': {'plan_id': 'hit:execution:2015:32:32111',
                                                            'source_kind': 'execution',
                                                            'entry_cohort': '2015'}},
                                 'program_kind': {'value': 'undergraduate',
                                                  'status': 'confirmed',
                                                  'rule_id': 'plan.program-kind.undergraduate.v1',
                                                  'evidence_refs': ['/plans/hit:execution:2015:32:32111/major_full_name',
                                                                    '/plans/hit:execution:2015:32:32111/program_type',
                                                                    '/rules/plan.program-kind.undergraduate.v1',
                                                                    '/rules/plan.program-name.undergraduate.v1'],
                                                  'scope': {'plan_id': 'hit:execution:2015:32:32111',
                                                            'source_kind': 'execution',
                                                            'entry_cohort': '2015'},
                                                  'evidence_class': 'official_field'},
                                 'contexts': [{'scope': {'plan_id': 'hit:execution:2015:32:32111',
                                                         'source_kind': 'execution',
                                                         'entry_cohort': '2015',
                                                         'source_section': 'execution-double-degree-minor'},
                                               'completeness': {'value': 'complete',
                                                                'status': 'confirmed',
                                                                'rule_id': 'plan.completeness.v1',
                                                                'evidence_refs': ['/plans/hit:execution:2015:32:32111/academic_structure/double_degree_minor_requirements/source_capture',
                                                                                  '/rules/plan.completeness.v1'],
                                                                'scope': {'plan_id': 'hit:execution:2015:32:32111',
                                                                          'source_kind': 'execution',
                                                                          'entry_cohort': '2015',
                                                                          'source_section': 'execution-double-degree-minor'}}},
                                              {'scope': {'plan_id': 'hit:execution:2015:32:32111',
                                                         'source_kind': 'execution',
                                                         'entry_cohort': '2015',
                                                         'source_section': 'execution-main'},
                                               'completeness': {'value': 'complete',
                                                                'status': 'confirmed',
                                                                'rule_id': 'plan.completeness.v1',
                                                                'evidence_refs': ['/plans/hit:execution:2015:32:32111/source_capture',
                                                                                  '/rules/plan.completeness.v1'],
                                                                'scope': {'plan_id': 'hit:execution:2015:32:32111',
                                                                          'source_kind': 'execution',
                                                                          'entry_cohort': '2015',
                                                                          'source_section': 'execution-main'}}}]},
 'hit:execution:2012:25:25451': {'completeness': {'value': 'complete',
                                                  'status': 'confirmed',
                                                  'rule_id': 'plan.completeness.v1',
                                                  'evidence_refs': ['/plans/hit:execution:2012:25:25451/source_capture',
                                                                    '/rules/plan.completeness.v1'],
                                                  'scope': {'plan_id': 'hit:execution:2012:25:25451',
                                                            'source_kind': 'execution',
                                                            'entry_cohort': '2012'}},
                                 'program_kind': {'value': 'undergraduate',
                                                  'status': 'confirmed',
                                                  'rule_id': 'plan.program-kind.undergraduate.v1',
                                                  'evidence_refs': ['/plans/hit:execution:2012:25:25451/major_full_name',
                                                                    '/plans/hit:execution:2012:25:25451/program_type',
                                                                    '/rules/plan.program-kind.undergraduate.v1',
                                                                    '/rules/plan.program-name.undergraduate.v1'],
                                                  'scope': {'plan_id': 'hit:execution:2012:25:25451',
                                                            'source_kind': 'execution',
                                                            'entry_cohort': '2012'},
                                                  'evidence_class': 'official_field'},
                                 'contexts': [{'scope': {'plan_id': 'hit:execution:2012:25:25451',
                                                         'source_kind': 'execution',
                                                         'entry_cohort': '2012',
                                                         'source_section': 'execution-main'},
                                               'completeness': {'value': 'complete',
                                                                'status': 'confirmed',
                                                                'rule_id': 'plan.completeness.v1',
                                                                'evidence_refs': ['/plans/hit:execution:2012:25:25451/source_capture',
                                                                                  '/rules/plan.completeness.v1'],
                                                                'scope': {'plan_id': 'hit:execution:2012:25:25451',
                                                                          'source_kind': 'execution',
                                                                          'entry_cohort': '2012',
                                                                          'source_section': 'execution-main'}}}]},
 'hit:2022%E7%89%88:25:25079': {'completeness': {'value': 'complete',
                                                 'status': 'confirmed',
                                                 'rule_id': 'plan.completeness.v1',
                                                 'evidence_refs': ['/plans/hit:2022%E7%89%88:25:25079/source_capture',
                                                                   '/rules/plan.completeness.v1'],
                                                 'scope': {'plan_id': 'hit:2022%E7%89%88:25:25079',
                                                           'source_kind': 'curriculum',
                                                           'plan_version': '2022版'}},
                                'program_kind': {'value': 'undergraduate',
                                                 'status': 'confirmed',
                                                 'rule_id': 'plan.program-kind.undergraduate.v1',
                                                 'evidence_refs': ['/plans/hit:2022%E7%89%88:25:25079/major_full_name',
                                                                   '/plans/hit:2022%E7%89%88:25:25079/program_type',
                                                                   '/rules/plan.program-kind.undergraduate.v1',
                                                                   '/rules/plan.program-name.undergraduate.v1'],
                                                 'scope': {'plan_id': 'hit:2022%E7%89%88:25:25079',
                                                           'source_kind': 'curriculum',
                                                           'plan_version': '2022版'},
                                                 'evidence_class': 'official_field'},
                                'cooperation': {'value': 'sino_foreign',
                                                'status': 'confirmed',
                                                'rule_id': 'plan.cooperation.site-A.v1',
                                                'evidence_refs': ['/plans/hit:2022%E7%89%88:25:25079/major_name',
                                                                  '/rules/plan.cooperation.site-A.v1'],
                                                'scope': {'plan_id': 'hit:2022%E7%89%88:25:25079',
                                                          'source_kind': 'curriculum',
                                                          'plan_version': '2022版'},
                                                'evidence_class': 'official_name'},
                                'contexts': [{'scope': {'plan_id': 'hit:2022%E7%89%88:25:25079',
                                                        'source_kind': 'curriculum',
                                                        'plan_version': '2022版',
                                                        'source_section': 'curriculum-main'},
                                              'completeness': {'value': 'complete',
                                                               'status': 'confirmed',
                                                               'rule_id': 'plan.completeness.v1',
                                                               'evidence_refs': ['/plans/hit:2022%E7%89%88:25:25079/source_capture',
                                                                                 '/rules/plan.completeness.v1'],
                                                               'scope': {'plan_id': 'hit:2022%E7%89%88:25:25079',
                                                                         'source_kind': 'curriculum',
                                                                         'plan_version': '2022版',
                                                                         'source_section': 'curriculum-main'}}}]}}


REAL_PLANS = [{'plan_id': 'hit:execution:2015:32:32111',
  'program_type': '本',
  'major_name': '应用物理学',
  'major_full_name': '应用物理学【本】',
  'source_kind': 'execution',
  'entry_cohort': '2015',
  'source_capture': {'checks': {'authenticated': True,
                                'confirmed_empty': False,
                                'expected_headers': True,
                                'pagination_consistent': True},
                     'complete': True,
                     'endpoint': '/zxjh/queryZxkc',
                     'pages': [20, 20, 20, 20, 1],
                     'rows': 81,
                     'scope': {'pageKcmc': '',
                               'pageKkxn': '',
                               'pageKkxn1': '',
                               'pageKkxq': '',
                               'pageKkxq1': '',
                               'pageNj': '2015',
                               'pageYxdm': '32',
                               'pageZydm': '32111'},
                     'unpaged_rows': 0},
  'academic_structure': {'double_degree_minor_requirements': {'source_capture': {'checks': {'authenticated': True,
                                                                                            'confirmed_empty': False,
                                                                                            'expected_headers': True,
                                                                                            'pagination_consistent': True},
                                                                                 'complete': True,
                                                                                 'endpoint': '/zxjh/queryZxkcSxw',
                                                                                 'pages': [12],
                                                                                 'rows': 12,
                                                                                 'scope': {'pageKcmc': '',
                                                                                           'pageKkxn': '',
                                                                                           'pageKkxn1': '',
                                                                                           'pageKkxq': '',
                                                                                           'pageKkxq1': '',
                                                                                           'pageNj': '2015',
                                                                                           'pageYxdm': '32',
                                                                                           'pageZydm': '32111'},
                                                                                 'unpaged_rows': 0}}}},
 {'plan_id': 'hit:execution:2012:25:25451',
  'program_type': '本',
  'major_name': '材料化学',
  'major_full_name': '材料化学【本】',
  'source_kind': 'execution',
  'entry_cohort': '2012',
  'source_capture': {'checks': {'authenticated': True,
                                'confirmed_empty': False,
                                'expected_headers': True,
                                'pagination_consistent': True},
                     'complete': True,
                     'endpoint': '/zxjh/queryZxkc',
                     'pages': [20, 20, 20, 17],
                     'rows': 77,
                     'scope': {'pageKcmc': '',
                               'pageKkxn': '',
                               'pageKkxn1': '',
                               'pageKkxq': '',
                               'pageKkxq1': '',
                               'pageNj': '2012',
                               'pageYxdm': '25',
                               'pageZydm': '25451'},
                     'unpaged_rows': 0}},
 {'plan_id': 'hit:2022%E7%89%88:25:25079',
  'program_type': '本',
  'major_name': '化学（中外合作）',
  'major_full_name': '化学（中外合作）【本】',
  'source_kind': 'curriculum',
  'plan_version': '2022版',
  'source_capture': {'checks': {'authenticated': True,
                                'confirmed_empty': False,
                                'expected_headers': True,
                                'pagination_consistent': True},
                     'complete': True,
                     'endpoint': '/pyfa/queryPykc',
                     'pages': [20, 20, 20, 11],
                     'rows': 77,
                     'scope': {'pageBbh': '2022版',
                               'pageKcmc': '',
                               'pageKkxn': '',
                               'pageKkxq': '',
                               'pageYxdm': '25',
                               'pageZydm': '25079'},
                     'unpaged_rows': 6}}]

P13_RECORDS = [{'source_plan': 'hit:execution:2015:32:32111',
  'source_kind': 'execution',
  'course_code': '13SD11200800',
  'course_name': '光学（双语）',
  'course_nature': '必修',
  'recommended_year_semester': '第二学年秋季',
  'academic_year': '2',
  'semester': '秋季',
  'entry_cohort': '2015',
  'credit': 4,
  'total_hours': 64,
  'assessment_method': '考试',
  'is_exam_course': '是',
  'repo_id': 'COURSES-AT-3BE74E9CE903',
  'record_id': 'REC-0C0BA01118737661C510',
  'source_section': 'execution-main',
  'source_ordinal': 25},
 {'source_plan': 'hit:execution:2015:32:32111',
  'source_kind': 'execution',
  'course_code': '13SD11200800',
  'course_name': '光学（双语）',
  'course_nature': '必修',
  'recommended_year_semester': '第二学年秋季',
  'academic_year': '2',
  'semester': '秋季',
  'entry_cohort': '2015',
  'credit': 4,
  'total_hours': 64,
  'assessment_method': '考试',
  'is_exam_course': '是',
  'repo_id': 'COURSES-AT-3BE74E9CE903',
  'record_id': 'REC-0A99C5BADCE913310655',
  'source_section': 'execution-double-degree-minor',
  'source_ordinal': 106}]

N14_RECORDS = [{'record_id': 'REC-568D1457488AA952D8E3',
  'source_plan': 'hit:execution:2012:25:25451',
  'source_kind': 'execution',
  'source_section': 'execution-main',
  'source_ordinal': 7,
  'course_code': '08N1451011',
  'course_name': '无机化学',
  'course_nature': '必修',
  'recommended_year_semester': '第一学年秋季',
  'academic_year': '1',
  'semester': '秋季',
  'entry_cohort': '2012',
  'credit': 3.5,
  'total_hours': 60,
  'assessment_method': '考试',
  'is_exam_course': '是',
  'repo_id': '22CC15003'},
 {'record_id': 'REC-9F5B0DE7C0505A2F',
  'source_plan': 'hit:2022%E7%89%88:25:25079',
  'source_kind': 'curriculum',
  'source_section': 'curriculum-main',
  'source_ordinal': 2,
  'course_code': '22CC22010C',
  'course_name': '无机化学',
  'course_nature': '必修',
  'recommended_year_semester': '第一学年秋季',
  'academic_year': '1',
  'semester': '秋季',
  'plan_version': '2022版',
  'credit': 4,
  'total_hours': 144,
  'assessment_method': '考试',
  'repo_id': 'COURSES-G172-85B47C60DD'}]

REAL_DESCRIPTORS = [{'course_code': '13SD11200800',
  'course_name': '光学(双语)',
  'descriptor_id': 'course-code:13SD11200800',
  'repo_id': 'COURSES-AT-3BE74E9CE903'},
 {'course_code': '08N1451011',
  'course_name': '无机化学',
  'descriptor_id': 'course-code:08N1451011',
  'repo_id': '22CC15003'},
 {'course_code': '22CC22010C',
  'course_name': '无机化学',
  'descriptor_id': 'course-code:22CC22010C',
  'repo_id': 'COURSES-G172-85B47C60DD'}]


def pointer(kind, identity, field=None):
    path = "/" + kind + "/" + identity.replace("~", "~0").replace("/", "~1")
    return path + ("/" + field if field else "")


def synthetic_plan(identity, kind="undergraduate", cooperation=None, population=None, complete=True):
    program_types = {"undergraduate": "本", "associate": "专", "minor": "辅修"}
    plan = {
        "synthetic": True, "plan_id": identity, "program_type": program_types.get(kind),
        "cooperation": cooperation, "student_population": population,
        "source_capture": {"complete": complete},
    }
    def dimension(value, field):
        return {"value": value, "status": "confirmed" if value is not None else "unknown",
                "rule_id": "synthetic-input", "scope": {"plan_id": identity},
                "evidence_refs": [pointer("plans", identity, field)] if value is not None else []}
    plan["plan_traits"] = {
        "program_kind": dimension(kind, "program_type"),
        "cooperation": dimension(cooperation, "cooperation"),
        "student_population": dimension(population, "student_population"),
        "completeness": dimension("complete" if complete else "incomplete", "source_capture"),
        "contexts": [],
    }
    return plan


def synthetic_record(identity, plan, code="SYNTHETIC", **fields):
    return {"synthetic": True, "record_id": identity, "source_plan": plan["plan_id"],
            "course_code": code, "source_section": "execution-main", "course_nature": "必修", **fields}


class CourseClassificationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.taxonomy = json.loads((ROOT / "config/classification-taxonomy.v1.json").read_text())
        cls.overrides = json.loads((ROOT / "config/classification-overrides.v1.json").read_text())
        cls.plan_rules = json.loads((ROOT / "config/plan-classification-rules.v1.json").read_text())

    def classify(self, records, plans, code="SYNTHETIC", descriptor=None, overrides=None):
        descriptor = descriptor or {"synthetic": True, "course_code": code, "course_name": "合成测试课程"}
        return classify_course(descriptor, records, {p["plan_id"]: p for p in plans}, self.taxonomy,
                               self.overrides if overrides is None else overrides)

    def badge_ids(self, attributes):
        return [badge["id"] for badge in attributes["display_badges"]]

    def real_plans(self, plans):
        result = copy.deepcopy(plans)
        for plan in result:
            plan["plan_traits"] = copy.deepcopy(REAL_PLAN_TRAITS[plan["plan_id"]])
        return result

    def assert_source_refs(self, attributes, records, plans, descriptor):
        rules = {rule.get("rule_id", rule.get("id")): rule for rule in self.taxonomy["rules"] + self.overrides["display_exceptions"] + self.plan_rules["rules"]}
        root = {"records": {r["record_id"]: r for r in records},
                "plans": {p["plan_id"]: p for p in plans}, "descriptors": {descriptor["course_code"]: descriptor},
                "rules": rules}
        def walk(value):
            if isinstance(value, dict):
                for field, child in value.items():
                    if field in ("evidence_refs", "record_refs"):
                        for ref in child:
                            target = root
                            for segment in ref[1:].split("/"):
                                segment = segment.replace("~1", "/").replace("~0", "~")
                                target = target[int(segment)] if isinstance(target, list) else target[segment]
                    else:
                        walk(child)
            elif isinstance(value, list):
                for child in value:
                    walk(child)
        walk(attributes)

    def test_N04_ordinary_cooperative_shared_public_course_is_not_exclusive(self):
        ordinary = synthetic_plan("ordinary")
        cooperative = synthetic_plan("cooperative", cooperation="sino_foreign")
        records = [synthetic_record("r1", ordinary), synthetic_record("r2", cooperative)]
        result = self.classify(records, [ordinary, cooperative])
        self.assertNotIn("sino-foreign", self.badge_ids(result))
        coverage = result["track_coverage"]["cooperation"]
        self.assertEqual((coverage["matched_count"], coverage["unknown_count"]), (1, 1))
        self.assertFalse(coverage["exclusive"])
        self.assertEqual(coverage["record_ids"]["matched"], ["r2"])
        self.assertEqual(result["record_count"], 2)

    def test_N05_domestic_international_shared_course_is_not_exclusive(self):
        ordinary = synthetic_plan("ordinary", population="domestic")
        international = synthetic_plan("international", population="international")
        result = self.classify([synthetic_record("r1", ordinary), synthetic_record("r2", international)],
                               [ordinary, international])
        coverage = result["track_coverage"]["international"]
        self.assertEqual((coverage["matched_count"], coverage["nonmatched_count"]), (1, 1))
        self.assertFalse(coverage["exclusive"])
        self.assertEqual(coverage["status"], "confirmed")
        exclusive = self.classify([synthetic_record("r2", international)], [international])
        self.assertTrue(exclusive["track_coverage"]["international"]["exclusive"])
        self.assertNotIn("国际生", [b["label"] for b in exclusive["display_badges"]])
        international["plan_traits"]["student_population"]["status"] = "inferred"
        inferred = self.classify([synthetic_record("r2", international)], [international])
        self.assertTrue(inferred["track_coverage"]["international"]["exclusive"])
        self.assertEqual(inferred["track_coverage"]["international"]["status"], "inferred")
        self.assertEqual(inferred["display_badges"], [])

    def test_P06_two_cooperative_programs_and_nonstandard_program_type_remain_eligible(self):
        first = synthetic_plan("a", cooperation="sino_foreign")
        second = synthetic_plan("b", kind="minor", cooperation="sino_foreign")
        records = [synthetic_record("r1", first), synthetic_record("r2", second)]
        result = self.classify(records, [first, second])
        self.assertEqual(self.badge_ids(result), ["major-minor-shared", "sino-foreign"])
        self.assertEqual([badge["order"] for badge in result["display_badges"]], [10, 20])
        self.assertEqual(result["track_coverage"]["cooperation"]["plan_ids"], ["a", "b"])
        self.assertTrue(result["track_coverage"]["cooperation"]["exclusive"])
        self.assertEqual(result, self.classify(list(reversed(records)), [second, first]))
        legacy_hints = {b["id"]: b["hint"] for b in LEGACY_BADGES}
        for badge in result["display_badges"]:
            self.assertEqual(badge["hint"], legacy_hints[badge["id"]])

    def test_N07_unknown_incomplete_conflicted_and_scoped_identity_prevent_exclusivity(self):
        for axis, kwargs in (("cooperation", {"cooperation": "sino_foreign"}),
                             ("international", {"population": "international"})):
            with self.subTest(axis=axis):
                known = synthetic_plan("known/with~escape", **kwargs)
                unknown = synthetic_plan("unknown")
                records = [synthetic_record("r/1~", known), synthetic_record("r2", unknown)]
                result = self.classify(records, [known, unknown])
                coverage = result["track_coverage"][axis]
                self.assertFalse(coverage["exclusive"])
                self.assertEqual(coverage["unknown_count"], 1)
                self.assertEqual(coverage["record_ids"]["unknown"], ["r2"])
                self.assert_source_refs(result, records, [known, unknown], {"course_code": "SYNTHETIC"})
                known["plan_traits"]["completeness"]["value"] = "incomplete"
                result = self.classify(records[:1], [known])
                self.assertFalse(result["track_coverage"][axis]["exclusive"])
                self.assertEqual(result["track_coverage"][axis]["incomplete_count"], 1)
        plan = synthetic_plan("scoped", cooperation="sino_foreign")
        record = synthetic_record("r", plan, source_section="execution-module", relation={"module_id": "m", "direction_key": "d"})
        unknown_completeness = {"value": "unknown", "status": "unknown", "evidence_refs": []}
        plan["plan_traits"]["contexts"] = [{"scope": {"plan_id": "scoped", "source_section": "execution-module", "module_id": "m", "direction_key": "d"}, "completeness": unknown_completeness}]
        result = self.classify([record], [plan])
        self.assertFalse(result["track_coverage"]["cooperation"]["exclusive"])
        self.assertFalse(result["required_all"])
        plan["plan_traits"]["contexts"] = [{"scope": {"plan_id": "scoped", "note_table": 0, "note_row": 1}, "cooperation": {"value": None, "status": "conflicted", "evidence_refs": []}}]
        main_record = synthetic_record("main", plan)
        self.assertTrue(self.classify([main_record], [plan])["track_coverage"]["cooperation"]["exclusive"])
        plan["plan_traits"]["cooperation"]["status"] = "conflicted"
        coverage = self.classify([main_record], [plan])["track_coverage"]["cooperation"]
        self.assertEqual(coverage["conflicted_count"], 1)
        self.assertFalse(coverage["exclusive"])
        plan["plan_traits"]["cooperation"]["status"] = "confirmed"
        plan["scoped_cooperation"] = "other_joint"
        plan["plan_traits"]["contexts"] = [{"scope": {"source_section": "execution-main", "record_id": "main"}, "cooperation": {"value": "other_joint", "status": "confirmed", "evidence_refs": ["/plans/scoped/scoped_cooperation"]}}]
        coverage = self.classify([main_record, synthetic_record("other", plan)], [plan])["track_coverage"]["cooperation"]
        self.assertEqual((coverage["matched_count"], coverage["nonmatched_count"]), (1, 1))
        self.assertEqual(coverage["record_ids"]["nonmatched"], ["main"])
        self.assertFalse(coverage["exclusive"])

    def test_N08_empty_arrangements_and_invalid_plan_references_never_become_ordinary(self):
        result = self.classify([], [])
        self.assertEqual(result["usage_profile"]["value"], "unknown")
        self.assertFalse(result["required_all"])
        self.assertEqual(result["display_badges"], [])
        self.assertTrue(all(not item["exclusive"] for item in result["track_coverage"].values()))
        plan = synthetic_plan("p", cooperation="sino_foreign")
        self.assertFalse(self.classify([], [plan])["track_coverage"]["cooperation"]["exclusive"])
        record = synthetic_record("r", plan)
        for plans in ([], [{"plan_id": "p", "plan_traits": {}}]):
            if plans:
                self.assertEqual(self.classify([record], plans)["usage_profile"]["value"], "unknown")
            else:
                with self.assertRaisesRegex(ValueError, "source_plan"):
                    self.classify([record], plans)
        with self.assertRaisesRegex(ValueError, "record_id"):
            self.classify([record, dict(record)], [plan])
        missing_identity = dict(record)
        missing_identity.pop("source_plan")
        with self.assertRaisesRegex(ValueError, "source_plan"):
            classify_course({"synthetic": True, "course_code": "SYNTHETIC"}, [missing_identity], {None: {}}, self.taxonomy, self.overrides)

    def test_P09_minor_usage_precedence_and_unknown_remainders(self):
        minor = synthetic_plan("minor", kind="minor")
        minor["joint_capture"] = {"complete": True}
        joint_completeness = {"value": "complete", "status": "confirmed", "evidence_refs": ["/plans/minor/joint_capture"]}
        minor["plan_traits"]["contexts"] = [{"scope": {"source_section": "execution-double-degree-minor"}, "completeness": joint_completeness}]
        ordinary = synthetic_plan("ordinary")
        unknown = synthetic_plan("unknown", kind=None)
        rows = [synthetic_record("minor", minor, source_section="execution-double-degree-minor"),
                synthetic_record("ordinary", ordinary), synthetic_record("unknown", unknown)]
        for subset, expected in ((rows[:1], "minor-only"), (rows[:2], "major-minor-shared"),
                                 ([rows[0], rows[2]], "includes-minor"), (rows, "major-minor-shared")):
            with self.subTest(expected=expected, rows=len(subset)):
                result = self.classify(subset, [minor, ordinary, unknown])
                self.assertEqual(result["usage_profile"]["value"], expected)
                self.assertEqual(self.badge_ids(result), [expected])
        minor["plan_traits"]["completeness"]["value"] = "incomplete"
        joint_completeness["value"] = "incomplete"
        self.assertEqual(self.badge_ids(self.classify(rows[:1], [minor])), ["includes-minor"])

    def test_N10_joint_section_is_not_evidence_of_minor_identity(self):
        ordinary = synthetic_plan("ordinary")
        joint = synthetic_record("joint", ordinary, source_section="execution-double-degree-minor")
        main = synthetic_record("main", ordinary)
        result = self.classify([joint], [ordinary])
        self.assertEqual(self.badge_ids(result), ["joint-section"])
        self.assertEqual(result["usage_profile"]["record_ids"]["minor"], [])
        result = self.classify([main, joint], [ordinary])
        self.assertEqual(self.badge_ids(result), ["joint-shared"])
        self.assertEqual(result["track_coverage"]["minor"]["matched_count"], 0)

    def test_P13_real_same_plan_same_semester_records_keep_shared_required_projection(self):
        records = copy.deepcopy(P13_RECORDS)
        plans = self.real_plans(REAL_PLANS[:1])
        descriptor = copy.deepcopy(REAL_DESCRIPTORS[0])
        original = copy.deepcopy((descriptor, records, plans))
        result = self.classify(records, plans, descriptor=descriptor)
        self.assertEqual(self.badge_ids(result), ["joint-shared", "required"])
        self.assertEqual([b["label"] for b in result["display_badges"]], ["共用", "必修"])
        self.assertIsNone(result["display_badges"][1]["hint"])
        self.assertEqual(result["record_count"], 2)
        self.assertEqual({row["scope"]["source_section"] for row in result["requirement_contexts"]},
                         {"execution-main", "execution-double-degree-minor"})
        self.assertTrue(result["required_all"])
        self.assertEqual(result["record_refs"], sorted(pointer("records", r["record_id"]) for r in records))
        self.assertEqual(legacy_badge_ids(descriptor, records, {p["plan_id"]: p for p in plans}), self.badge_ids(result))
        self.assertEqual((descriptor, records, plans), original)
        self.assert_source_refs(result, records, plans, descriptor)

    def test_N14_real_same_name_different_codes_keep_independent_attributes_and_routes(self):
        records = copy.deepcopy(N14_RECORDS)
        plans = self.real_plans(REAL_PLANS[1:])
        ordinary_descriptor, cooperative_descriptor = copy.deepcopy(REAL_DESCRIPTORS[1:])
        original = copy.deepcopy((records, plans, ordinary_descriptor, cooperative_descriptor))
        ordinary = self.classify(records, plans, descriptor=ordinary_descriptor)
        cooperative = self.classify(records, plans, descriptor=cooperative_descriptor)
        self.assert_source_refs(ordinary, records, plans, ordinary_descriptor)
        self.assert_source_refs(cooperative, records, plans, cooperative_descriptor)
        self.assertEqual(ordinary_descriptor["course_name"], cooperative_descriptor["course_name"])
        self.assertEqual(self.badge_ids(ordinary), [])
        self.assertEqual(self.badge_ids(cooperative), ["sino-foreign"])
        self.assertEqual(ordinary["credit_variants"][0]["value"], 3.5)
        self.assertEqual(cooperative["credit_variants"][0]["value"], 4)
        self.assertEqual(ordinary["hours_variants"][0]["value"], 60)
        self.assertEqual(cooperative["hours_variants"][0]["value"], 144)
        self.assertNotEqual(ordinary_descriptor["repo_id"], cooperative_descriptor["repo_id"])
        self.assertEqual((records, plans, ordinary_descriptor, cooperative_descriptor), original)
        self.assertEqual(ordinary["record_refs"], [pointer("records", records[0]["record_id"])])
        self.assertEqual(cooperative["record_refs"], [pointer("records", records[1]["record_id"])])

    def test_N18_names_codes_and_english_descriptions_do_not_supply_actual_language(self):
        plan = synthetic_plan("language")
        plan["major_name"] = "英语"
        for suffix in "ECFYW":
            with self.subTest(suffix=suffix):
                code = "SYNTHETIC-" + suffix
                record = synthetic_record("r", plan, code, course_name="全英教学（双语）", course_english_name="English course", english_description="International programme")
                result = self.classify([record], [plan], code)
                self.assertEqual(result["display_badges"], [])
                self.assertFalse(result["track_coverage"]["international"]["exclusive"])
                self.assertTrue(all(item["value"] is None and item["status"] == "unknown"
                                    for rows in result["language_contexts"].values() for item in rows))
        record = synthetic_record("r", plan, syllabus_language="中文", teaching_language="英语")
        result = self.classify([record], [plan])
        self.assertEqual(result["language_contexts"]["syllabus_declarations"][0]["value"], "中文")
        self.assertEqual(result["language_contexts"]["arrangement_declarations"][0]["value"], "英语")
        self.assertIsNone(result["language_contexts"]["actual_teaching"][0]["value"])
        record["actual_teaching_language"] = "俄语"
        self.assertIsNone(self.classify([record], [plan])["language_contexts"]["actual_teaching"][0]["value"])
        plan["teaching_languages"] = ["中文"]
        plan["plan_traits"]["teaching_languages"] = {"value": ["中文"], "status": "confirmed", "evidence_refs": ["/plans/language/teaching_languages"], "scope": {"plan_id": "language"}}
        self.assertEqual(self.classify([record], [plan])["language_contexts"]["plan_declarations"][0]["value"], ["中文"])
        record.update(actual_teaching_language="俄语", teaching_class_id="synthetic-class", academic_term="2026秋")
        self.assertEqual(self.classify([record], [plan])["language_contexts"]["actual_teaching"][0]["value"], "俄语")

    def test_N19_required_any_is_not_required_all_or_a_general_badge(self):
        plan = synthetic_plan("p")
        records = [synthetic_record("required", plan)]
        for nature in ("选修", "限选", "任选", None):
            with self.subTest(nature=nature):
                candidate = records + [synthetic_record("other", plan, course_nature=nature)]
                result = self.classify(candidate, [plan])
                self.assertTrue(result["required_any"])
                self.assertFalse(result["required_all"])
                self.assertEqual(result["unknown_count"], int(nature is None))
                self.assertNotIn("required", self.badge_ids(result))
        result = self.classify(records, [plan])
        self.assertTrue(result["required_all"])
        self.assertNotIn("required", self.badge_ids(result))
        historical_code = "13SD11200800"
        empty = self.classify([], [plan], historical_code)
        self.assertNotIn("required", self.badge_ids(empty))
        changed = [synthetic_record("changed", plan, historical_code, course_nature="选修")]
        self.assertNotIn("required", self.badge_ids(self.classify(changed, [plan], historical_code)))

    def test_N20_no_exam_does_not_mean_assessment_and_missing_is_not_zero(self):
        plan = synthetic_plan("p")
        record = synthetic_record("r", plan, credit=0, is_exam_course="否")
        result = self.classify([record], [plan])
        self.assertEqual(result["credit_variants"][0]["value"], 0)
        self.assertEqual(result["credit_variants"][0]["status"], "confirmed")
        self.assertIsNone(result["hours_variants"][0]["value"])
        self.assertEqual(result["hours_variants"][0]["status"], "unknown")
        self.assertIsNone(result["assessment_variants"][0]["value"])
        self.assertEqual(result["assessment_variants"][0]["is_exam_course"], "否")
        self.assertNotIn("考查", json.dumps(result, ensure_ascii=False))

    def test_N21_variants_keep_year_direction_module_and_each_record_without_source_copies(self):
        plan = synthetic_plan("p")
        records = [synthetic_record("r1", plan, credit=1, total_hours="14周", entry_cohort="2022", major_direction="甲"),
                   synthetic_record("r2", plan, credit=2, total_hours=28, entry_cohort="2023", major_direction="乙"),
                   synthetic_record("r3", plan, credit=2, total_hours=28, entry_cohort="2023", major_direction="乙", source_section="execution-module", relation={"module_id": "m", "direction_key": "d"}),
                   synthetic_record("r4", plan, credit=2, total_hours=28, entry_cohort="2023", major_direction="乙", source_section="execution-module", relation={"module_id": "m", "direction_key": "d"})]
        result = self.classify(records, [plan])
        self.assertEqual({row["value"] for row in result["credit_variants"]}, {1, 2})
        self.assertEqual({row["value"] for row in result["hours_variants"]}, {"14周", 28})
        self.assertEqual(result["record_count"], 4)
        module = next(row for row in result["requirement_contexts"] if row["scope"].get("module_id") == "m")
        self.assertEqual(module["record_ids"], ["r3", "r4"])
        self.assertEqual(module["scope"]["direction_key"], "d")
        self.assertEqual({row["scope"]["entry_cohort"] for row in result["requirement_contexts"]}, {"2022", "2023"})
        self.assertEqual(result, self.classify(records[::-1], [plan]))
        # Large unrelated source structures and another code must not expand this output.
        plan["academic_structure"] = {"raw": "synthetic-source-body" * 10000}
        records[0]["source_fields"] = {"raw": "synthetic-record-body" * 10000}
        unrelated = synthetic_record("unrelated", plan, "SYNTHETIC-OTHER", source_fields={"raw": "body" * 10000})
        self.assertEqual(result, self.classify(records + [unrelated], [plan]))
        self.assert_source_refs(result, records, [plan], {"course_code": "SYNTHETIC"})

    def test_N22_history_mapping_and_note_status_do_not_mean_discontinued(self):
        plan = synthetic_plan("p")
        plan["academic_structure"] = {"notes": {"text": ["录入", "提交"]}}
        record = synthetic_record("r", plan, status="mapped-historical", plan_version="2012版", entry_cohort="2012")
        descriptor = {"synthetic": True, "course_code": "SYNTHETIC", "status": "historical"}
        result = self.classify([record], [plan], descriptor=descriptor)
        observations = result["lifecycle_observations"]
        self.assertEqual(observations["plan_versions"], ["2012版"])
        self.assertEqual(observations["entry_cohorts"], ["2012"])
        self.assertEqual(observations["removal_status"], "unknown")
        self.assertIsNone(observations["official_status"][0]["value"])
        self.assertEqual(record["status"], "mapped-historical")
        self.assertEqual(self.classify([], [plan])["lifecycle_observations"]["removal_status"], "unknown")

    def test_N23_groups_modules_series_and_routes_do_not_prove_official_relationships(self):
        plan = synthetic_plan("p", cooperation="sino_foreign")
        record = synthetic_record("r", plan, repo_id="synthetic-repo", course_group_id="synthetic-group", relation={"module_id": "synthetic-module", "relation": "equivalence"})
        result = self.classify([record], [plan])
        self.assertEqual(result["lifecycle_observations"]["formal_relations"], {"status": "unknown", "values": []})
        self.assertEqual(self.badge_ids(result), ["sino-foreign"])
        record["official_course_relations"] = None
        self.assertEqual(self.classify([record], [plan]), result)
        # A future explicit school relationship remains scoped and reference-backed.
        record["official_course_relations"] = [{"type": "replacement", "target_course_code": "SYNTHETIC-TARGET", "effective_scope": {"entry_cohort": "2026"}}]
        relation = self.classify([record], [plan])["lifecycle_observations"]["formal_relations"]["values"][0]
        self.assertEqual(relation["type"], "replacement")
        self.assertEqual(relation["target_course_code"], "SYNTHETIC-TARGET")
        self.assertEqual(relation["evidence_refs"], ["/records/r/official_course_relations/0"])
        record["official_course_relations"][0].pop("effective_scope")
        with self.assertRaisesRegex(ValueError, "effective scope"):
            self.classify([record], [plan])

    def test_N26_reserved_identity_badges_cannot_be_forced_by_configuration(self):
        plan = synthetic_plan("p")
        record = synthetic_record("r", plan)
        for label in ("中外合作", "仅辅修", "主辅共用", "含辅修", "共用", "合设栏目", "国际生", "必修"):
            with self.subTest(label=label):
                bad = copy.deepcopy(self.overrides)
                bad["byCourseCode"] = {"SYNTHETIC": [label]}
                with self.assertRaisesRegex(ValueError, "override"):
                    self.classify([record], [plan], overrides=bad)
        for badge_id in ("sino-foreign", "minor-only", "joint-shared", "required"):
            with self.subTest(badge_id=badge_id):
                bad = copy.deepcopy(self.overrides)
                bad["display_exceptions"][0].update(course_code="SYNTHETIC", badge_id=badge_id)
                with self.assertRaisesRegex(ValueError, "exception"):
                    self.classify([record], [plan], overrides=bad)
        bad = copy.deepcopy(self.overrides)
        bad["display_exceptions"][0]["approval"]["status"] = "pending"
        with self.assertRaisesRegex(ValueError, "approval"):
            self.classify([record], [plan], overrides=bad)
        bad = copy.deepcopy(self.overrides)
        bad["display_exceptions"][0]["conditions"]["required_all"] = False
        with self.assertRaisesRegex(ValueError, "exception"):
            self.classify([record], [plan], overrides=bad)
        taxonomy = copy.deepcopy(self.taxonomy)
        taxonomy["badges"][-1]["label"] = "仅辅修"
        with self.assertRaisesRegex(ValueError, "reserved"):
            classify_course({"synthetic": True, "course_code": "SYNTHETIC"}, [record], {"p": plan}, taxonomy, self.overrides)


if __name__ == "__main__":
    unittest.main()

"""Record-scoped course attributes; no I/O, routing, or source-data mutation."""

import json
import re


# These constants are a historical oracle for drift, not the runtime policy.
LEGACY_SITE_COMMIT = "e1e89637863c766073b2553207f4dbdcafa9287e"
LEGACY_COOPERATIVE_NAMES = frozenset(
    variant
    for name in (
        "大数据管理与应用(中外合作)", "电气工程及其自动化(中外合作)",
        "工业设计(合作办学)", "化学(中外合作)", "环境生态工程(鲍曼合作办学)",
        "建筑学(合作办学)", "生物技术(中外合作)", "数学与应用数学(中外合作)",
        "数字媒体艺术(合作办学)", "应用物理学(中外合作)", "智慧建筑与建造(中外合作)",
    )
    for variant in (name, name.replace("(", "（").replace(")", "）"))
)
LEGACY_BADGES = (
    {"id": "minor-only", "label": "仅辅修", "hint": "这个课程代码的已收录安排全部来自辅修方案。", "order": 10},
    {"id": "major-minor-shared", "label": "主辅共用", "hint": "已确认普通培养安排和明确的辅修方案都使用这个课程代码。", "order": 10},
    {"id": "includes-minor", "label": "含辅修", "hint": "已确认有辅修方案安排，但证据不足以认定为仅辅修或主辅共用。", "order": 10},
    {"id": "joint-shared", "label": "共用", "hint": "普通培养安排和“双学位与辅修要求”合设栏目都使用这个课程代码；栏目未区分具体用途。", "order": 10},
    {"id": "joint-section", "label": "合设栏目", "hint": "该代码见于“双学位与辅修要求”合设栏目，尚无独立证据确认具体修读身份或与普通安排共用。", "order": 10},
    {"id": "sino-foreign", "label": "中外合作", "hint": "这个课程代码的全部已收录培养安排均属于已核实的中外合作办学项目；与普通专业共用的课程不标注。", "order": 20},
    # The legacy UI has no title for this editorial exception.
    {"id": "required", "label": "必修", "hint": None, "order": 30},
)
_LEGACY_ORDINARY_SECTIONS = frozenset((
    "curriculum-main", "curriculum-requirements", "execution-main", "execution-module",
))
_USAGE_IDS = frozenset(badge["id"] for badge in LEGACY_BADGES[:5])
_REQUIRED_RULE = "course.display.required.13SD11200800.v1"
_UNKNOWN = {"value": None, "status": "unknown", "evidence_refs": []}
_SCOPE_FIELDS = (
    "source_kind", "source_section", "major_direction", "entry_cohort", "plan_version",
    "academic_year", "semester", "recommended_year_semester", "teaching_class_id", "academic_term",
)


def _key(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _pointer(kind, identity, field=None):
    escaped = str(identity).replace("~", "~0").replace("/", "~1")
    return "/" + kind + "/" + escaped + ("/" + field if field else "")


def _record_ref(record, field=None):
    return _pointer("records", record["record_id"], field if field in record else None)


def _present(value):
    return value is not None and value != "" and value != []


def _records(descriptor, records, plans_by_id):
    code = descriptor.get("course_code")
    if not isinstance(code, str) or not code:
        raise ValueError("course descriptor requires a nonempty complete course_code")
    selected = []
    seen = set()
    for record in records:
        if record.get("course_code") != code:
            continue
        record_id = record.get("record_id")
        if not isinstance(record_id, str) or not record_id or record_id in seen:
            raise ValueError("missing or duplicate record_id for course " + code)
        plan_id = record.get("source_plan")
        plan = plans_by_id.get(plan_id)
        if not isinstance(plan_id, str) or not plan_id or not isinstance(plan, dict) or plan.get("plan_id") != plan_id:
            raise ValueError("missing or invalid source_plan for record " + record_id)
        seen.add(record_id)
        selected.append(record)
    # Identities, never visible rows, define records and deterministic ordering.
    selected.sort(key=lambda record: record["record_id"])
    return selected


def _usage_id(minor, ordinary, joint, total, complete=True):
    if minor:
        if minor == total and complete:
            return "minor-only"
        return "major-minor-shared" if ordinary else "includes-minor"
    if joint:
        return "joint-shared" if ordinary else "joint-section"
    return None


def legacy_badge_ids(descriptor, records, plans_by_id, taxonomy=None, cooperative_names=None):
    """Frozen website projection for comparing a pre-classification baseline.

    Neither candidate taxonomy nor generated traits/attributes are evidence here.
    An explicit names argument permits an independently supplied historical policy.
    """
    selected = _records(descriptor, records, plans_by_id)
    names = LEGACY_COOPERATIVE_NAMES if cooperative_names is None else cooperative_names
    minor = ordinary = joint = 0
    cooperative = bool(selected)
    for record in selected:
        plan = plans_by_id[record["source_plan"]]
        program = plan.get("program_type")
        section = record.get("source_section")
        cooperative = cooperative and plan.get("major_name") in names
        if program == "辅修":
            minor += 1
        elif section == "execution-double-degree-minor":
            joint += 1
        elif program in ("本", "专") and section in _LEGACY_ORDINARY_SECTIONS:
            ordinary += 1
    result = []
    usage = _usage_id(minor, ordinary, joint, len(selected))
    if usage:
        result.append(usage)
    if cooperative:
        result.append("sino-foreign")
    if descriptor["course_code"] == "13SD11200800":
        result.append("required")
    return result


def _scope_matches(scope, record, plan):
    if not isinstance(scope, dict) or "note_table" in scope or "note_row" in scope:
        return False
    for field, expected in scope.items():
        if field == "plan_id":
            actual = record["source_plan"]
        elif field in ("module_id", "direction_key"):
            actual = record.get("relation", {}).get(field)
        elif field == "record_id" or field in _SCOPE_FIELDS:
            actual = record.get(field, plan.get(field))
        else:
            # Unrecognized selectors must not accidentally broaden a scope.
            return False
        if actual != expected:
            return False
    return True


def _dimension(plan, record, name, contexts):
    traits = plan.get("plan_traits", {})
    candidates = []
    for context in contexts:
        if name in context:
            dimension = context[name]
            if _scope_matches(dimension.get("scope", context["scope"]), record, plan):
                specificity = len(set(context["scope"]) - {"plan_id", "source_kind", "entry_cohort", "plan_version"})
                candidates.append((specificity, dimension))
    if candidates:
        best = max(specificity for specificity, _ in candidates)
        values = [dimension for specificity, dimension in candidates if specificity == best]
        if len({_key((value.get("value"), value.get("status"))) for value in values}) > 1:
            return {"value": None, "status": "conflicted", "evidence_refs": sorted({ref for value in values for ref in value.get("evidence_refs", [])})}
        return values[0]
    if name == "completeness" and record.get("source_section") not in ("curriculum-main", "curriculum-requirements", "execution-main"):
        # A main-table capture cannot certify a module, joint table, or new source.
        return _UNKNOWN
    dimension = traits.get(name, _UNKNOWN)
    return dimension if _scope_matches(dimension.get("scope", {}), record, plan) else _UNKNOWN


def _state(dimension):
    if dimension.get("status") == "conflicted" or dimension.get("conflicts"):
        return "conflicted"
    if dimension.get("status") not in ("confirmed", "inferred") or not _present(dimension.get("value")) or not dimension.get("evidence_refs"):
        return "unknown"
    return dimension["status"]


def _context(record, plan):
    context = {"plan_id": record["source_plan"]}
    for field in _SCOPE_FIELDS:
        value = record.get(field, plan.get(field) if field in ("entry_cohort", "plan_version") else None)
        if _present(value):
            context[field] = value
    relation = record.get("relation", {})
    for field in ("module_id", "direction_key"):
        if _present(relation.get(field)):
            context[field] = relation[field]
    return context


def _variant(groups, value, status, record, fields, **extra):
    key = _key((value, status, extra))
    if key not in groups:
        groups[key] = {"value": value, "status": status, **extra, "record_ids": [], "evidence_refs": set()}
    group = groups[key]
    group["record_ids"].append(record["record_id"])
    group["evidence_refs"].update(_record_ref(record, field) for field in fields)
    return group


def _finish(groups):
    result = []
    for key in sorted(groups):
        group = groups[key]
        group["evidence_refs"] = sorted(group["evidence_refs"])
        result.append(group)
    return result


_BADGE_LABELS = {badge["id"]: badge["label"] for badge in LEGACY_BADGES}


def _policy(taxonomy, overrides):
    if not isinstance(taxonomy, dict) or not isinstance(overrides, dict):
        raise ValueError("course taxonomy and overrides must be objects")
    if taxonomy.get("schema_version") != 1 or overrides.get("schema_version") != 1:
        raise ValueError("unsupported course classification policy schema")
    badges = {}
    supported = _USAGE_IDS | {"sino-foreign", "required"}
    for badge in taxonomy["badges"]:
        badge_id = badge["id"]
        if badge_id not in supported or badge_id in badges:
            raise ValueError("unapproved or duplicate badge projection: " + badge_id)
        if badge["label"] != _BADGE_LABELS[badge_id]:
            raise ValueError("reserved badge labels cannot be reassigned to another projection")
        if not re.fullmatch(r"[\u3400-\u4dbf\u4e00-\u9fff]{2,4}", badge["label"]):
            raise ValueError("badge labels must contain two to four Chinese characters")
        if badge.get("hint") is not None and not isinstance(badge["hint"], str):
            raise ValueError("badge hint must be text or null")
        badges[badge_id] = badge
    if set(badges) != supported:
        raise ValueError("incomplete approved badge taxonomy")
    if set(overrides) - {"schema_version", "version", "provenance", "display_exceptions"}:
        raise ValueError("unsupported course override; automatic attributes cannot be forced")
    exceptions = overrides.get("display_exceptions", [])
    if not isinstance(exceptions, list):
        raise ValueError("display_exceptions must be a list")
    seen = set()
    for exception in exceptions:
        if not isinstance(exception, dict):
            raise ValueError("display exception must be an object")
        identity = (exception.get("course_code"), exception.get("badge_id"))
        if identity != ("13SD11200800", "required") or identity in seen or exception.get("rule_id") != _REQUIRED_RULE:
            raise ValueError("unapproved display exception; automatic attributes cannot be forced")
        if set(exception) - {"rule_id", "version", "dimension", "scope", "course_code", "badge_id", "allowed_evidence_levels", "conditions", "exclusions", "output", "evidence_fields", "evidence_refs", "positive_cases", "negative_cases", "approval", "supersedes", "source_evidence"}:
            raise ValueError("unsupported display exception fields")
        if exception.get("scope") != {"course_code": "13SD11200800"} or exception.get("output") != {"badge_id": "required"} or exception.get("conditions") != {"course_code_equals": "13SD11200800", "required_all": True}:
            raise ValueError("display exception cannot override its approved scope or requirement")
        if exception.get("approval", {}).get("status") != "approved" or not exception["approval"].get("reference") or not exception.get("evidence_refs"):
            raise ValueError("display exception requires its approval and source evidence")
        seen.add(identity)
    return badges, exceptions


def classify_course(descriptor, records, plans_by_id, taxonomy, overrides):
    """Aggregate all source records for one exact code, referencing rather than copying them.

    Scope size is linear in this descriptor's records and the fixed taxonomy axes;
    unrelated records, plan structures, raw response bodies and routes are not copied.
    Invalid record/plan identities raise ValueError so callers must block publication.
    """
    badges, exceptions = _policy(taxonomy, overrides)
    selected = _records(descriptor, records, plans_by_id)
    usage_policy = taxonomy["usage"]
    usage_records = {name: [] for name in ("minor", "ordinary", "joint", "unknown")}
    usage_refs = set()
    usage_complete = True
    coverage = {}
    for spec in taxonomy["tracks"]:
        coverage[spec["id"]] = {
            "denominator": "records", "total": len(selected),
            "matched_count": 0, "nonmatched_count": 0, "unknown_count": 0,
            "conflicted_count": 0, "incomplete_count": 0, "inferred_count": 0,
            "record_ids": {state: [] for state in ("matched", "nonmatched", "unknown", "conflicted")},
            "plan_ids": set(), "evidence_refs": set(),
        }
    requirements, credits, hours, assessments = {}, {}, {}, {}
    languages = {source["id"]: {} for source in taxonomy["language_sources"]}
    lifecycle = {}
    formal_relations = {}
    required_count = unknown_count = incomplete_count = 0
    versions, cohorts, plan_ids = set(), set(), set()
    for record in selected:
        plan = plans_by_id[record["source_plan"]]
        plan_ids.add(record["source_plan"])
        context = _context(record, plan)
        contexts = [context for context in plan.get("plan_traits", {}).get("contexts", []) if _scope_matches(context.get("scope"), record, plan)]
        dimensions = {}
        complete_dimension = _dimension(plan, record, "completeness", contexts)
        complete = _state(complete_dimension) == "confirmed" and complete_dimension.get("value") == "complete"
        if not complete:
            incomplete_count += 1
            usage_complete = False
        kind = _dimension(plan, record, "program_kind", contexts)
        dimensions["program_kind"] = kind
        kind_state = _state(kind)
        if kind_state in ("confirmed", "inferred") and kind["value"] == "minor":
            usage = "minor"
        elif record.get("source_section") == usage_policy["joint_section"]:
            usage = "joint"
        elif kind_state in ("confirmed", "inferred") and kind["value"] in usage_policy["ordinary_program_kinds"] and plan.get("program_type") in usage_policy["ordinary_program_types"] and record.get("source_section") in usage_policy["ordinary_sections"]:
            usage = "ordinary"
        else:
            usage = "unknown"
        usage_records[usage].append(record["record_id"])
        usage_refs.add(_record_ref(record, "source_section"))
        usage_refs.update(kind.get("evidence_refs", []))
        usage_refs.update(complete_dimension.get("evidence_refs", []))
        for spec in taxonomy["tracks"]:
            name = spec["dimension"]
            if name not in dimensions:
                dimensions[name] = _dimension(plan, record, name, contexts)
            dimension = dimensions[name]
            state = _state(dimension)
            if state in ("confirmed", "inferred"):
                value = dimension["value"]
                matched = spec["value"] in value if isinstance(value, list) else value == spec["value"]
                state = "matched" if matched else "nonmatched"
            item = coverage[spec["id"]]
            item[state + "_count"] += 1
            item["record_ids"][state].append(record["record_id"])
            item["plan_ids"].add(record["source_plan"])
            item["evidence_refs"].update(dimension.get("evidence_refs", []))
            item["evidence_refs"].update(complete_dimension.get("evidence_refs", []))
            if not complete:
                item["incomplete_count"] += 1
            if dimension.get("status") == "inferred":
                item["inferred_count"] += 1
        nature = record.get("course_nature")
        requirement = taxonomy["requirements"].get(nature)
        required_count += requirement == "required"
        unknown_count += requirement is None
        _variant(requirements, requirement, "confirmed" if requirement else "unknown", record, ["course_nature"], raw_value=nature, scope=context)
        for field, groups in (("credit", credits), ("total_hours", hours)):
            value = record.get(field)
            _variant(groups, value if _present(value) else None, "confirmed" if _present(value) else "unknown", record, [field])
        assessment = record.get("assessment_method")
        _variant(assessments, assessment if _present(assessment) else None, "confirmed" if _present(assessment) else "unknown", record, ["assessment_method", "is_exam_course"], is_exam_course=record.get("is_exam_course"))
        for source in taxonomy["language_sources"]:
            if "dimension" in source:
                dimension = _dimension(plan, record, source["dimension"], contexts)
                state = _state(dimension)
                value = dimension.get("value") if state in ("confirmed", "inferred") else None
                group = _variant(languages[source["id"]], value, state, record, ["source_plan"])
                group["evidence_refs"].update(dimension.get("evidence_refs", []))
            else:
                value = record.get(source["field"])
                scoped = all(_present(record.get(field)) for field in source.get("required_scope_fields", []))
                known = _present(value) and scoped
                _variant(languages[source["id"]], value if known else None, "confirmed" if known else "unknown", record, [source["field"]], **({"raw_value": value} if _present(value) and not scoped else {}))
        status = record.get("official_lifecycle_status")
        _variant(lifecycle, status if _present(status) else None, "confirmed" if _present(status) else "unknown", record, ["official_lifecycle_status"])
        # Only a separately named official relationship field has these semantics.
        relations = record.get("official_course_relations")
        for index, relation in enumerate(() if relations is None else relations):
            if relation.get("type") not in ("prerequisite", "replacement", "equivalence", "renaming") or not relation.get("target_course_code") or not relation.get("effective_scope"):
                raise ValueError("official course relationship requires type, target and effective scope")
            key = _key((relation["type"], relation["target_course_code"], relation["effective_scope"]))
            if key not in formal_relations:
                formal_relations[key] = {"type": relation["type"], "target_course_code": relation["target_course_code"], "status": "confirmed", "record_ids": [], "evidence_refs": set()}
            item = formal_relations[key]
            item["record_ids"].append(record["record_id"])
            item["evidence_refs"].add(_pointer("records", record["record_id"], "official_course_relations/" + str(index)))
        if _present(context.get("plan_version")):
            versions.add(context["plan_version"])
        if _present(context.get("entry_cohort")):
            cohorts.add(context["entry_cohort"])
    for item in coverage.values():
        item["exclusive"] = bool(selected) and item["matched_count"] == len(selected) and not item["incomplete_count"]
        if item["conflicted_count"]:
            item["status"] = "conflicted"
        elif not selected or item["unknown_count"] or item["incomplete_count"]:
            item["status"] = "unknown"
        else:
            item["status"] = "inferred" if item["inferred_count"] else "confirmed"
        item["plan_ids"] = sorted(item["plan_ids"])
        item["evidence_refs"] = sorted(item["evidence_refs"])
    usage_id = _usage_id(len(usage_records["minor"]), len(usage_records["ordinary"]), len(usage_records["joint"]), len(selected), usage_complete)
    required_all = bool(selected) and required_count == len(selected) and not incomplete_count
    projected = []
    if usage_id:
        projected.append((usage_id, sorted(usage_refs | {_pointer("rules", "course.usage.v1")})))
    if coverage["cooperation"]["exclusive"]:
        projected.append(("sino-foreign", coverage["cooperation"]["evidence_refs"] + [_pointer("rules", "course.track-exclusivity.v1")]))
    for exception in exceptions:
        if exception["course_code"] == descriptor["course_code"] and required_all:
            refs = {_pointer("rules", exception["rule_id"])}
            refs.update(exception["evidence_refs"])
            refs.update(_record_ref(record, "course_nature") for record in selected)
            projected.append((exception["badge_id"], sorted(refs)))
    display_badges = [
        {"id": badge_id, "label": badges[badge_id]["label"], "hint": badges[badge_id]["hint"], "order": badges[badge_id]["order"], "evidence_refs": sorted(set(refs))}
        for badge_id, refs in projected
    ]
    display_badges.sort(key=lambda badge: (badge["order"], badge["id"]))
    return {
        "schema_version": 1,
        "record_count": len(selected),
        "record_refs": [_record_ref(record) for record in selected],
        "plan_ids": sorted(plan_ids),
        "incomplete_count": incomplete_count,
        "usage_profile": {"value": usage_id or ("ordinary" if usage_records["ordinary"] and not usage_records["unknown"] else "unknown"), "record_ids": usage_records, "evidence_refs": sorted(usage_refs), "rule_id": "course.usage.v1"},
        "track_coverage": coverage,
        "requirement_contexts": _finish(requirements),
        "required_any": required_count > 0,
        "required_all": required_all,
        "unknown_count": unknown_count,
        "credit_variants": _finish(credits),
        "hours_variants": _finish(hours),
        "assessment_variants": _finish(assessments),
        "language_contexts": {source_id: _finish(groups) for source_id, groups in languages.items()},
        "lifecycle_observations": {
            "plan_versions": sorted(versions), "entry_cohorts": sorted(cohorts),
            "official_status": _finish(lifecycle),
            "formal_relations": {"status": "confirmed" if formal_relations else "unknown", "values": _finish(formal_relations)},
            "removal_status": "unknown",
        },
        "display_badges": display_badges,
    }

"""Offline, evidence-scoped classification of HIT curriculum plans.

The input objects remain the source of truth. Results contain JSON Pointer
references, not copies of records, HTML tables, or module course lists.
"""
from __future__ import annotations

import hashlib
import json
import re
from collections import defaultdict
from collections.abc import Mapping


LEGACY_COOPERATIVE_MAJOR_NAMES = (
    "大数据管理与应用(中外合作)", "电气工程及其自动化(中外合作)",
    "工业设计(合作办学)", "化学(中外合作)", "环境生态工程(鲍曼合作办学)",
    "建筑学(合作办学)", "生物技术(中外合作)", "数学与应用数学(中外合作)",
    "数字媒体艺术(合作办学)", "应用物理学(中外合作)", "智慧建筑与建造(中外合作)",
)


_DIMENSIONS = (
    "program_kind", "degree_path", "cooperation", "student_population",
    "special_tracks", "teaching_languages",
)
_RANK = {"official_field": 0, "content_structure": 1, "official_name": 2}
_MISSING = object()
_SCOPE_FIELDS = ("source_kind", "entry_cohort", "plan_version")
_IDENTITY_FIELDS = {
    "program_type", "major_name", "major_full_name", "degree_path", "plan_type",
    "cooperation", "cooperation_type", "student_population", "student_category",
    "student_type", "special_tracks",
}
_IDENTITY_SOURCE_FIELDS = {"培养路径", "学位类型", "学生类别", "培养对象", "合作办学类型", "班型"}
_RECORD_SCOPE_FIELDS = ("source_section", "major_direction")
_REQUIRED_CHECKS = ("authenticated", "expected_headers", "pagination_consistent")


def _escape(value):
    return str(value).replace("~", "~0").replace("/", "~1")


def _pointer(base, field):
    return base + "/" + "/".join(_escape(p) for p in field.split("."))


def _get(obj, field):
    for part in field.split("."):
        if not isinstance(obj, Mapping) or part not in obj:
            return _MISSING
        obj = obj[part]
    return obj


def _present(value):
    return value is not _MISSING and value is not None and value != ""


def _canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _paired_name(value):
    """Normalize complete paired parentheses only, not whitespace or fuzzy names."""
    if not isinstance(value, str):
        return value
    if ("（" in value or "）" in value) and "(" not in value and ")" not in value:
        depth = 0
        for char in value:
            if char == "（":
                depth += 1
            elif char == "）":
                depth -= 1
                if depth < 0:
                    return value
        if depth == 0:
            return value.replace("（", "(").replace("）", ")")
    return value


def _name_components(value):
    if not isinstance(value, str):
        return ()
    value = _paired_name(value)
    # Components must be complete official name annotations, never substrings.
    return (value.split("(", 1)[0].split("【", 1)[0], *re.findall(r"\(([^()]*)\)", value))


def _fact(value, status, rule_id, refs, scope, **extra):
    return {"value": value, "status": status, "rule_id": rule_id,
            "evidence_refs": sorted(set(refs) | {"/rules/" + _escape(rule_id)}),
            "scope": dict(scope), **extra}


def _unknown(scope, base, reason="no_supported_evidence"):
    return _fact(None, "unknown", "plan.unknown.v1", [base + "/plan_id"], scope,
                 reason=reason)


def _finding(kind, scope, refs, reason, dimension=None, severity="warning", **extra):
    result = {"kind": kind, "scope": dict(scope), "evidence_refs": sorted(set(refs)),
              "reason": reason, "severity": severity, **extra}
    if dimension is not None:
        result["dimension"] = dimension
    return result


def _check_condition(condition):
    if not isinstance(condition, dict):
        raise ValueError("A classification condition must be an object")
    for logical in ("all", "any"):
        if logical in condition:
            if set(condition) != {logical} or not isinstance(condition[logical], list) or not condition[logical]:
                raise ValueError("Logical conditions require a nonempty list")
            for child in condition[logical]:
                _check_condition(child)
            return
    if "not" in condition:
        if set(condition) != {"not"}:
            raise ValueError("Invalid not condition")
        _check_condition(condition["not"])
        return
    if "record_count" in condition:
        spec = condition["record_count"]
        if set(condition) != {"record_count"} or not isinstance(spec, dict):
            raise ValueError("Invalid record count condition")
        if set(spec) - {"where", "min", "max"} or "where" not in spec:
            raise ValueError("Unsupported record count condition")
        for bound in ("min", "max"):
            if bound in spec and (type(spec[bound]) is not int or spec[bound] < 0):
                raise ValueError("Record count bounds must be nonnegative integers")
        _check_condition(spec["where"])
        return
    field = condition.get("field", "")
    allowed = _IDENTITY_FIELDS | {"course_name", "course_nature", "source_kind", "source_section",
                                  "major_direction", "entry_cohort", "plan_version"}
    source_fields = {"source_fields." + key for key in (
        "培养路径", "学位类型", "学生类别", "培养对象", "合作办学类型", "班型", "是否必修",
    )}
    if field not in allowed | source_fields | {"relation.module_id", "relation.direction_key"}:
        raise ValueError("Unsupported evidence field: " + str(field))
    if condition.get("op") not in {"eq", "in", "exists", "paired_name_in", "name_component_in", "type_suffix_in", "semantic_group", "scope_eq"}:
        raise ValueError("Unsupported classification operator")
    if set(condition) - {"field", "op", "value", "values", "group", "scope_field"}:
        raise ValueError("Unsupported classification condition key")


def _matches(condition, obj, base, scope, records, groups, field_refs=None):
    if "all" in condition or "any" in condition:
        key = "all" if "all" in condition else "any"
        children = [_matches(c, obj, base, scope, records, groups, field_refs) for c in condition[key]]
        matched = all(m for m, _ in children) if key == "all" else any(m for m, _ in children)
        return matched, {ref for match, refs in children for ref in refs if match or key == "all"}
    if "not" in condition:
        matched, refs = _matches(condition["not"], obj, base, scope, records, groups, field_refs)
        return not matched, refs
    if "record_count" in condition:
        spec = condition["record_count"]
        count, refs = 0, set()
        for record in records:
            rb = "/records/" + _escape(record["record_id"])
            matched, found = _matches(spec["where"], record, rb, scope, (), groups)
            if matched:
                count += 1
                refs.update(found)
        return count >= spec.get("min", 0) and ("max" not in spec or count <= spec["max"]), refs
    field, op = condition["field"], condition["op"]
    value = _get(obj, field)
    refs = {field_refs[field] if field_refs and field in field_refs else _pointer(base, field)} if value is not _MISSING else set()
    if op == "exists":
        return _present(value), refs
    if not _present(value):
        return False, refs
    if op == "eq":
        return value == condition["value"], refs
    if op == "in":
        return value in condition["values"], refs
    if op == "paired_name_in":
        return _paired_name(value) in condition["values"], refs
    if op == "name_component_in":
        return any(v in condition["values"] for v in _name_components(value)), refs
    if op == "type_suffix_in":
        match = re.search(r"【([^【】]+)】$", value) if isinstance(value, str) else None
        return bool(match and match.group(1) in condition["values"]), refs
    if op == "semantic_group":
        return _paired_name(value) in groups[condition["group"]], refs
    return value == scope.get(condition["scope_field"], _MISSING), refs


def _rule_candidates(obj, base, scope, rules, kind, records=(), field_refs=None):
    result = []
    for rule in rules["rules"]:
        if rule.get("kind", "identity") != "identity" or kind not in rule["applies_to"]:
            continue
        if any(scope.get(key) not in values for key, values in rule["scope"].items()):
            continue
        matched, refs = _matches(rule["when"], obj, base, scope, records, rules["semantic_groups"], field_refs)
        if not matched or any(_matches(c, obj, base, scope, records, rules["semantic_groups"], field_refs)[0] for c in rule["exclusions"]):
            continue
        if rule["approval"]["status"] != "approved":
            continue
        for field in rule["evidence_fields"]:
            if _get(obj, field) is not _MISSING:
                refs.add(field_refs[field] if field_refs and field in field_refs else _pointer(base, field))
        emit = rule["emit"]
        result.append((emit["dimension"], _fact(emit["value"], emit["status"], rule["rule_id"], refs, scope,
                                               evidence_class=rule["evidence_class"])))
    return result


def _resolve(candidates, dimension, scope, base, findings):
    values = [fact for dim, fact in candidates if dim == dimension]
    if not values:
        return _unknown(scope, base, "capability_unverified" if dimension == "teaching_languages" else "no_supported_evidence")
    values.sort(key=lambda fact: (_RANK[fact["evidence_class"]], fact["rule_id"], _canonical(fact["value"])))
    best_rank = _RANK[values[0]["evidence_class"]]
    strongest = [v for v in values if _RANK[v["evidence_class"]] == best_rank]
    variants = {_canonical(v["value"]) for v in strongest}
    refs = [ref for v in values for ref in v["evidence_refs"]]
    # Separate positive track declarations are additive, not contradictory.
    if dimension == "special_tracks":
        value = sorted({item for fact in values for item in fact["value"]})
        status = "inferred" if any(v["status"] == "inferred" for v in values) else "confirmed"
        return _fact(value, status, strongest[0]["rule_id"], refs, scope,
                     evidence_class=strongest[0]["evidence_class"])
    value = strongest[0]["value"]
    conflicted = len(variants) > 1
    result = _fact(None if conflicted else value, "conflicted" if conflicted else strongest[0]["status"],
                   strongest[0]["rule_id"], refs, scope, evidence_class=strongest[0]["evidence_class"])
    disagree = [v for v in values if _canonical(v["value"]) not in variants]
    if conflicted or disagree:
        result["conflicts"] = [{k: v[k] for k in ("value", "status", "rule_id", "evidence_class", "evidence_refs")} for v in values]
        findings.append(_finding("official_evidence_conflict" if conflicted else "weaker_evidence_conflict", scope, refs,
                                 "Equal-rank evidence disagrees" if conflicted else "Stronger evidence retained; weaker evidence disagrees",
                                 dimension, "blocking"))
    return result


def _capture(capture, ref, scope, findings, observed=None):
    if not isinstance(capture, dict):
        return _fact("unknown", "unknown", "plan.completeness.v1", [], scope,
                     reason="capture_not_recorded")
    refs = [ref]
    checks = capture.get("checks", {})
    checks = checks if isinstance(checks, dict) else {}
    incomplete = capture.get("complete") is False or any(checks.get(k) is False for k in _REQUIRED_CHECKS)
    ready = capture.get("complete") is True and all(checks.get(k) is True for k in _REQUIRED_CHECKS)
    rows, pages = capture.get("rows"), capture.get("pages")
    if rows is None or pages is None:
        ready = False
    unpaged = capture.get("unpaged_rows", 0)
    if type(unpaged) is not int or unpaged < 0:
        incomplete = True
    if rows is not None:
        if type(rows) is not int or rows < 0:
            incomplete = True
        else:
            if observed is not None and rows != observed:
                incomplete = True
            if rows == 0 and checks.get("confirmed_empty") is not True:
                ready = False
    if pages is not None:
        if not isinstance(pages, list) or any(type(n) is not int or n < 0 for n in pages):
            incomplete = True
        elif type(unpaged) is int:
            total = sum(pages) + unpaged
            if (rows is not None and total != rows) or (observed is not None and total != observed):
                incomplete = True
            if total == 0 and checks.get("confirmed_empty") is not True:
                ready = False
    value = "incomplete" if incomplete else "complete" if ready else "unknown"
    if incomplete:
        findings.append(_finding("incomplete_source", scope, refs, "Used capture failed authentication, headers, pagination, or row accounting", severity="blocking"))
    return _fact(value, "unknown" if value == "unknown" else "confirmed", "plan.completeness.v1", refs, scope)


def _record_scope(record, plan_scope):
    scope = dict(plan_scope)
    for key in _RECORD_SCOPE_FIELDS:
        if _present(record.get(key)):
            scope[key] = record[key]
    relation = record.get("relation")
    if isinstance(relation, dict):
        for key in ("module_id", "direction_key"):
            if _present(relation.get(key)):
                scope[key] = relation[key]
    return scope


def _context(scope, refs=(), **extra):
    digest = hashlib.sha256(_canonical(scope).encode()).hexdigest()[:20]
    return {"context_id": "context-" + digest, "scope": dict(scope),
            "evidence_refs": sorted(set(refs)), **extra}


def _header(value):
    return "".join(value.split()).rstrip(":：") if isinstance(value, str) else ""


def _numeric_requirement(raw, label):
    if type(raw) in (int, float):
        return raw if raw >= 0 else None
    if not isinstance(raw, str):
        return None
    text = raw.strip()
    number = re.fullmatch(r"\d+(?:\.\d+)?", text)
    if number is None:
        number = re.fullmatch(re.escape(label) + r"\s*[:：]\s*(\d+(?:\.\d+)?)(?:\s*[（(]实际[^()（）]*[）)])?", text)
        if number is None:
            return None
        text = number.group(1)
    return float(text) if "." in text else int(text)


def _requirements(metadata, base, scope, rules, findings):
    aliases = rules["requirement_headers"]
    collected = defaultdict(list)
    fields = metadata.get("fields", {})
    if isinstance(fields, dict):
        for key, raw in fields.items():
            if _header(key) in aliases:
                collected[aliases[_header(key)]].append((raw, _header(key), _pointer(base, "fields") + "/" + _escape(key)))
    for ti, table in enumerate(metadata.get("tables", [])):
        for ri, row in enumerate(table):
            if not isinstance(row, list):
                continue
            # Module metadata is a table of label/value pairs, not positional columns.
            for ci in range(0, len(row) - 1, 2):
                label = _header(row[ci])
                if label in aliases:
                    ref = f"{base}/tables/{ti}/{ri}/{ci + 1}"
                    collected[aliases[label]].append((row[ci + 1], label, ref))
                elif isinstance(row[ci], str) and row[ci].endswith((":", "：")) and label not in rules["known_headers"]:
                    findings.append(_finding("unknown_header", scope, [f"{base}/tables/{ti}/{ri}/{ci}"], "Unrecognized module metadata header"))
    result = {}
    for name, entries in sorted(collected.items()):
        candidates = []
        for raw, label, ref in entries:
            if name in {"required_credits", "required_courses", "required_modules"}:
                value = _numeric_requirement(raw, label)
            else:
                value = {"是": True, "否": False}.get(raw) if isinstance(raw, str) else None
            if value is not None:
                candidates.append((name, _fact(value, "confirmed", "plan.requirements.v1", [ref], scope, evidence_class="official_field")))
        if candidates:
            result[name] = _resolve(candidates, name, scope, base, findings)
        else:
            result[name] = _fact(None, "unknown", "plan.requirements.v1", [ref for _, _, ref in entries], scope, reason="uninterpreted_or_empty_requirement")
        if len(entries) > 1:
            # A fields entry can be a second parser projection of one table cell.
            distinct = {_canonical(raw) for raw, _, _ in entries}
            table_cells = [ref for _, _, ref in entries if "/tables/" in ref]
            if len(distinct) > 1 or len(table_cells) > 1:
                findings.append(_finding("duplicate_semantic_header", scope, [ref for _, _, ref in entries], "Ambiguous repeated requirement fields", severity="blocking"))
    return result


def _note_contexts(notes, base, plan_scope, plan_base, rules, findings):
    contexts = []
    aliases = rules["note_headers"]
    note_capture = _capture(notes.get("source_capture"), base + "/source_capture", plan_scope, findings)
    fields = notes.get("fields", {})
    if isinstance(fields, dict) and fields:
        field_scope = {**plan_scope, "note_table": "fields"}
        candidates, refs = [], []
        for header, value in fields.items():
            field = aliases.get(_header(header))
            if field in _IDENTITY_FIELDS:
                ref = base + "/fields/" + _escape(header)
                refs.append(ref)
                candidates.extend(_rule_candidates({field: value}, base, field_scope, rules, "note_row", field_refs={field: ref}))
        if candidates:
            context = _context(field_scope, refs, applies_to_records=False,
                               completeness={**note_capture, "scope": field_scope})
            for dimension in sorted({d for d, _ in candidates}):
                context[dimension] = _resolve(candidates, dimension, field_scope, plan_base, findings)
            contexts.append(context)
    for ti, table in enumerate(notes.get("tables", [])):
        if not table or not isinstance(table[0], list):
            continue
        headers = [_header(h) for h in table[0]]
        columns = defaultdict(list)
        for ci, name in enumerate(headers):
            if name in aliases:
                columns[aliases[name]].append(ci)
            elif name and name not in rules["known_headers"]:
                findings.append(_finding("unknown_header", {**plan_scope, "note_table": ti}, [f"{base}/tables/{ti}/0/{ci}"], "Unrecognized notes table header"))
        for semantic, indices in columns.items():
            if len(indices) > 1:
                findings.append(_finding("duplicate_semantic_header", {**plan_scope, "note_table": ti},
                                         [f"{base}/tables/{ti}/0/{i}" for i in indices], "Multiple columns have the same meaning", semantic, "blocking"))
        for ri, row in enumerate(table[1:], 1):
            if not isinstance(row, list) or not any(_present(v) for v in row):
                continue
            scope = {**plan_scope, "note_table": ti, "note_row": ri}
            row_ref = f"{base}/tables/{ti}/{ri}"
            if len(row) != len(headers):
                findings.append(_finding("unscoped_note_row", scope, [row_ref], "Notes row does not align with its headers", severity="blocking"))
                contexts.append(_context(scope, [row_ref], applies_to_records=False))
                continue
            for key in ("entry_cohort", "major_direction", "academic_year"):
                indices = columns.get(key, [])
                if len(indices) == 1 and _present(row[indices[0]]):
                    scope[key] = row[indices[0]]
            candidates = []
            for field, indices in columns.items():
                if field not in _IDENTITY_FIELDS:
                    continue
                for ci in indices:
                    obj = {field: row[ci]}
                    candidates.extend(_rule_candidates(obj, row_ref, scope, rules, "note_row", field_refs={field: row_ref + "/" + str(ci)}))
            context = _context(scope, [row_ref], applies_to_records=False,
                               completeness={**note_capture, "scope": scope})
            for dimension in sorted({d for d, _ in candidates}):
                context[dimension] = _resolve(candidates, dimension, scope, plan_base, findings)
            if candidates and not any(key in columns for key in ("entry_cohort", "major_name", "major_direction")):
                findings.append(_finding("unscoped_note_row", scope, [row_ref], "Identity is limited to this note row; no arrangement linkage is available", severity="blocking"))
            contexts.append(context)
    return contexts


def _structure_candidates(plan, base, scope, records, completeness, rules, findings):
    candidates = []
    for rule in rules["rules"]:
        if rule.get("kind") != "structure":
            continue
        if any(scope.get(key) not in values for key, values in rule["scope"].items()):
            continue
        matched, refs = _matches(rule["when"], plan, base, scope, records, rules["semantic_groups"])
        excluded = any(_matches(c, plan, base, scope, records, rules["semantic_groups"])[0] for c in rule["exclusions"])
        groups_seen = set()
        required_groups = set()
        for record in records:
            name = _paired_name(record.get("course_name"))
            for group in rule["semantic_groups"]:
                if name in rules["semantic_groups"][group]:
                    groups_seen.add(group)
                    refs.add("/records/" + _escape(record["record_id"]) + "/course_name")
                    if record.get("course_nature") == "必修":
                        required_groups.add(group)
        if not groups_seen:
            continue
        refs.update(completeness["evidence_refs"])
        refs.add("/rules/" + _escape(rule["rule_id"]))
        approved = rule["approval"]["status"] == "approved"
        complete = completeness["value"] == "complete"
        missing = sorted(set(rule["semantic_groups"]) - required_groups)
        if not complete:
            missing.append("complete_scope_capture")
        if excluded:
            missing.append("non_language_major")
        if not approved:
            missing.append("approved_inference_policy")
        findings.append(_finding("international_population_candidate", scope, refs,
                                 "Independent curriculum structure is a candidate, not official student identity",
                                 "student_population", missing_evidence=missing,
                                 inference_eligible=matched and complete and not excluded and approved))
        if matched and complete and not excluded and approved:
            emit = rule["emit"]
            candidates.append((emit["dimension"], _fact(emit["value"], "inferred", rule["rule_id"], refs, scope, evidence_class="content_structure")))
    return candidates


def _validate_rules(rules):
    if not isinstance(rules, dict) or rules.get("schema_version") != 1:
        raise ValueError("Unsupported plan classification rules schema")
    ids = set()
    for rule in rules["rules"]:
        rule_id = rule["rule_id"]
        if rule_id in ids:
            raise ValueError("Duplicate classification rule ID: " + rule_id)
        ids.add(rule_id)
        for key in ("version", "dimension", "scope", "allowed_evidence", "exclusions", "evidence_fields", "positive_cases", "negative_cases", "approval", "supersedes"):
            if key not in rule:
                raise ValueError("Incomplete rule registration: " + rule_id + "/" + key)
        if rule.get("kind") == "policy":
            continue
        _check_condition(rule["when"])
        for condition in rule["exclusions"]:
            _check_condition(condition)
        if rule["evidence_class"] not in _RANK or rule["evidence_class"] not in rule["allowed_evidence"]:
            raise ValueError("Unsupported evidence class: " + rule_id)
        emit = rule["emit"]
        if emit["dimension"] not in _DIMENSIONS or emit["dimension"] != rule["dimension"]:
            raise ValueError("Unsupported classification dimension: " + rule_id)
        if emit["status"] not in {"confirmed", "inferred"} or (rule["evidence_class"] == "content_structure" and emit["status"] != "inferred"):
            raise ValueError("Content structures cannot establish confirmed identity")
        if rule["approval"].get("status") == "approved" and not rule["approval"].get("reference"):
            raise ValueError("Approved rules require an approval reference")


def classify_plan(plan, records, rules):
    """Classify one complete plan object and its ungrouped source records.

    rules is the decoded versioned rules object. Record identity/plan linkage
    errors are integrity failures, not unknown identities. No input is mutated.
    """
    _validate_rules(rules)
    plan_id = plan["plan_id"]
    base = "/plans/" + _escape(plan_id)
    scope = {"plan_id": plan_id, **{k: plan[k] for k in _SCOPE_FIELDS if _present(plan.get(k))}}
    records = tuple(records)
    identities = set()
    grouped = defaultdict(list)
    scopes = {}
    section_counts = defaultdict(int)
    module_counts = defaultdict(int)
    for record in records:
        record_id = record["record_id"]
        if record_id in identities:
            raise ValueError("Duplicate source record identity: " + record_id)
        identities.add(record_id)
        if record.get("source_plan", record.get("plan_id")) != plan_id:
            raise ValueError("Record references a different or missing plan: " + record_id)
        rs = _record_scope(record, scope)
        key = _canonical(rs)
        grouped[key].append(record)
        scopes[key] = rs
        section_counts[rs.get("source_section")] += 1
        if rs.get("source_section") == "execution-module":
            module_counts[(rs.get("module_id"), rs.get("direction_key"))] += 1
    findings = []
    root_count = sum(section_counts[section] for section in ("curriculum-main", "curriculum-requirements", "execution-main"))
    completeness = _capture(plan.get("source_capture"), base + "/source_capture", scope, findings, root_count)
    candidates = _rule_candidates(plan, base, scope, rules, "plan")
    result = {"schema_version": 1, "completeness": completeness}
    if _present(plan.get("program_type")) and plan["program_type"] not in rules["known_program_types"]:
        findings.append(_finding("unknown_program_type", scope, [base + "/program_type"], "Unrecognized official program type", "program_kind"))
    structure = plan.get("academic_structure") or {}
    contexts = []
    for key in sorted(grouped):
        rows, rs = grouped[key], scopes[key]
        section = rs.get("source_section")
        first = min(rows, key=lambda row: row["record_id"])
        rb = "/records/" + _escape(first["record_id"])
        refs = [rb + "/" + field for field in _RECORD_SCOPE_FIELDS if field in first]
        if "relation" in first:
            refs.append(rb + "/relation")
        context = _context(rs, refs, record_count=len(rows))
        if section in {"curriculum-main", "curriculum-requirements", "execution-main"}:
            context["completeness"] = {**completeness, "scope": dict(rs)}
        elif section == "execution-double-degree-minor":
            node = structure.get("double_degree_minor_requirements", {})
            context["completeness"] = _capture(node.get("source_capture"), base + "/academic_structure/double_degree_minor_requirements/source_capture", rs, findings, section_counts[section])
        elif section == "execution-module":
            matches = [(i, node) for i, node in enumerate(structure.get("module_details", []))
                       if node.get("module_id") == rs.get("module_id") and node.get("direction_key") == rs.get("direction_key")]
            if "module_id" not in rs or "direction_key" not in rs:
                matches = []
            captures = []
            requirements = {}
            for i, node in matches:
                nb = base + f"/academic_structure/module_details/{i}"
                captures.append(_capture(node.get("source_capture"), nb + "/source_capture", rs, findings,
                                         len(node["courses"]) if isinstance(node.get("courses"), list) else None))
                extracted = _requirements(node.get("metadata", {}), nb + "/metadata", rs, rules, findings)
                for name, fact in extracted.items():
                    if name in requirements:
                        previous = requirements[name]
                        evidence = [(name, f) for f in (previous, fact) if f["value"] is not None]
                        if evidence:
                            requirements[name] = _resolve(evidence, name, rs, base, findings)
                    else:
                        requirements[name] = fact
            if captures:
                values = {cap["value"] for cap in captures}
                if all(isinstance(node.get("courses"), list) for _, node in matches) and sum(len(node["courses"]) for _, node in matches) != module_counts[(rs.get("module_id"), rs.get("direction_key"))]:
                    values.add("incomplete")
                    findings.append(_finding("incomplete_source", rs, [ref for c in captures for ref in c["evidence_refs"]], "Module records do not match captured module rows", severity="blocking"))
                value = "incomplete" if "incomplete" in values else "unknown" if "unknown" in values else "complete"
                context["completeness"] = _fact(value, "unknown" if value == "unknown" else "confirmed", "plan.completeness.v1", [ref for c in captures for ref in c["evidence_refs"]], rs)
            else:
                context["completeness"] = _capture(None, "", rs, findings)
            if requirements:
                context["requirements"] = requirements
        else:
            context["completeness"] = _capture(None, "", rs, findings)
            findings.append(_finding("unknown_source_section", rs, refs or [rb + "/record_id"], "Unrecognized arrangement source section"))
        structural = _structure_candidates(plan, base, rs, rows, context["completeness"], rules, findings)
        for dimension in sorted({d for d, _ in structural}):
            context[dimension] = _resolve(candidates + structural, dimension, rs, base, findings)
        contexts.append(context)
        for record in rows:
            explicit = {k: record[k] for k in _IDENTITY_FIELDS if k in record and record[k] != plan.get(k)}
            if isinstance(record.get("source_fields"), dict) and _IDENTITY_SOURCE_FIELDS.intersection(record["source_fields"]):
                explicit["source_fields"] = record["source_fields"]
            if not explicit:
                continue
            record_scope = {**rs, "record_id": record["record_id"]}
            record_base = "/records/" + _escape(record["record_id"])
            specific = _rule_candidates(explicit, record_base, record_scope, rules, "record")
            if specific:
                record_context = _context(record_scope, completeness={**context["completeness"], "scope": record_scope})
                for dimension in sorted({d for d, _ in specific}):
                    record_context[dimension] = _resolve(candidates + structural + specific, dimension, record_scope, base, findings)
                contexts.append(record_context)
    used_modules = {(s.get("module_id"), s.get("direction_key")) for s in scopes.values() if s.get("source_section") == "execution-module"}
    for index, node in enumerate(structure.get("module_details", [])):
        if (node.get("module_id"), node.get("direction_key")) in used_modules:
            continue
        module_scope = {**scope, "source_section": "execution-module",
                        **{k: node[k] for k in ("module_id", "direction_key") if _present(node.get(k))}}
        node_base = base + f"/academic_structure/module_details/{index}"
        module_context = _context(module_scope, [node_base + "/" + k for k in ("module_id", "direction_key") if k in node], record_count=0,
                                  completeness=_capture(node.get("source_capture"), node_base + "/source_capture", module_scope, [], 0))
        requirements = _requirements(node.get("metadata", {}), node_base + "/metadata", module_scope, rules, findings)
        if requirements:
            module_context["requirements"] = requirements
        contexts.append(module_context)
    # A source-row statement never becomes a plan-wide identity by repetition.
    notes = structure.get("notes", {})
    if isinstance(notes, dict):
        contexts.extend(_note_contexts(notes, base + "/academic_structure/notes", scope, base, rules, findings))
    for dimension in _DIMENSIONS:
        result[dimension] = _resolve(candidates, dimension, scope, base, findings)
    organization = {key: plan[key] for key in ("source_system", "source_kind", "school_name", "department_code", "major_name", "major_code") if _present(plan.get(key))}
    organization_refs = [base + "/" + k for k in organization]
    offering_units = {}
    for record in records:
        if _present(record.get("offering_college")):
            ref = "/records/" + _escape(record["record_id"]) + "/offering_college"
            unit = record["offering_college"]
            offering_units[unit] = min(offering_units.get(unit, ref), ref)
    if offering_units:
        organization["offering_colleges"] = sorted(offering_units)
        organization_refs.extend(offering_units.values())
    result["organization_context"] = _fact(organization or None, "confirmed" if organization else "unknown", "plan.organization.v1",
                                           organization_refs or [base + "/plan_id"], scope)
    result["provenance_refs"] = [base + "/" + key for key in ("source_capture", "source_plan_file", "source_commit", "source_batch", "metadata_repo_id") if key in plan]
    result["contexts"] = sorted(contexts, key=lambda c: _canonical(c["scope"]))
    if structure:
        result["structure_refs"] = [base + "/academic_structure/" + key for key in ("module_tree", "direction_requirements") if key in structure]
    result["capabilities"] = {"teaching_languages": "unverified", "official_course_lifecycle": "unverified_optional"}
    if findings:
        result["findings"] = sorted(findings, key=_canonical)
    return result

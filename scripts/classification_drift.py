"""Offline, source-backed classification drift and publication gates.

Inputs are stable-ID mappings; records are source rows, never display groups.
Approvals are supplied by the caller from controlled maintenance records, not
extracted from source text. A passing classification gate does not authorize
publishing or moving files. This module performs no filesystem/network writes.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Mapping
import hashlib
import json
import math
import re


EVENT_TYPES = frozenset({
    "unknown_plan_suffix", "unknown_program_type", "unknown_source_section",
    "language_structure_changed", "cross_track_sharing", "evidence_conflict",
    "capture_incomplete", "course_variant_changed",
    "classification_coverage_regressed", "repository_move_preview",
    "consumer_contract_changed",
})
SEVERITIES = frozenset({"info", "warning", "review", "blocker"})
ACTIONS = frozenset({"no_rule_change", "regenerate", "auto_rule_change", "propose", "recrawl", "block"})
STATUSES = frozenset({"open", "resolved", "awaiting_approval", "accepted", "superseded"})
GATE_STATUSES = frozenset({"pass", "review_required", "blocked"})
INPUT_KEYS = {"baseline_commit", "candidate_input_sha256", "capture_batch_id", "query_scopes", "capture_complete"}
RULESET_KEYS = {"before_version", "after_version", "before_digest", "after_digest", "generator_version", "taxonomy_version"}
FINDING_KEYS = {"id", "type", "severity", "entity_type", "entity_ids", "scope", "before", "after", "evidence_refs", "rule_ids", "recommended_action", "requires_approval", "status", "proposal_id"}
CHANGE_KEYS = {"entity_id", "path", "before", "after"}
IMPACT_KEYS = {"plan_trait_changes", "course_attribute_changes", "visible_badge_changes", "repository_moves", "unavailable_evidence", "four_way"}
COMPARISONS = ("D_minus_B", "C_minus_D", "E_minus_B")
CHANGE_KINDS = ("plan_trait_changes", "course_attribute_changes", "visible_badge_changes", "repository_moves")
ROUTE_FIELDS = ("repo_id", "physical_repository_id", "route_key", "page_route_key", "topology_generation", "routing_generation")
PROVENANCE_KEYS = frozenset({"evidence_refs", "rule_id", "rule_ids", "findings", "record_ids", "plan_ids", "supporting_record_ids", "supporting_plan_ids"})
SHA256 = re.compile(r"[a-f0-9]{64}\Z")
COMMIT = re.compile(r"[a-f0-9]{40}(?:[a-f0-9]{24})?\Z")
_MISSING = object()


class InvalidReport(ValueError):
    """An invalid input or report must not be published."""


def _require(condition, message):
    if not condition:
        raise InvalidReport(message)


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _strings(value):
    return isinstance(value, list) and all(_text(item) for item in value) and len(value) == len(set(value))


def _json(value):
    if value is None or type(value) in (str, bool, int):
        return True
    if type(value) is float:
        return math.isfinite(value)
    if isinstance(value, list):
        return all(_json(item) for item in value)
    return isinstance(value, dict) and all(isinstance(key, str) and _json(item) for key, item in value.items())


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def _escape(value):
    return str(value).replace("~", "~0").replace("/", "~1")


def _ref(collection, entity_id, field=None):
    base = "/" + collection + "/" + _escape(entity_id)
    return base if field is None else base + "/" + _escape(field)


def _parts(pointer):
    _require(_text(pointer) and pointer.startswith("/"), "evidence reference must be an absolute JSON pointer")
    parts = pointer[1:].split("/")
    _require(all(not re.search(r"~(?![01])", part) for part in parts), "invalid JSON pointer escape")
    return [part.replace("~1", "/").replace("~0", "~") for part in parts]


def _lookup(value, parts):
    for part in parts:
        if isinstance(value, Mapping) and part in value:
            value = value[part]
        elif isinstance(value, list) and re.fullmatch(r"0|[1-9][0-9]*", part) and int(part) < len(value):
            value = value[int(part)]
        else:
            raise InvalidReport("unresolvable evidence reference")
    return value


def _rule_index(ruleset, *, include_baseline=False):
    result = {}

    def visit(value):
        if isinstance(value, Mapping):
            rule_id = value.get("rule_id")
            if _text(rule_id):
                result[rule_id] = value
            for child in value.values():
                visit(child)
        elif isinstance(value, list):
            for child in value:
                visit(child)

    keys = ("rules", "taxonomy", "overrides")
    if include_baseline:
        keys = ("baseline_rules", "baseline_taxonomy", "baseline_overrides") + keys
    for key in keys:
        visit(ruleset.get(key, {}))
    return result


def _resolve(pointer, current, baseline, rule_index, *, historical=False):
    parts = _parts(pointer)
    _require(len(parts) >= 2 and parts[0] in {"plans", "records", "descriptors", "rules"}, "unsupported evidence namespace")
    if parts[0] == "rules":
        return _lookup(rule_index, parts[1:])
    generated = {"plans": "plan_traits", "descriptors": "course_attributes"}.get(parts[0])
    _require(len(parts) < 3 or parts[2] != generated, "generated classifications cannot serve as source evidence")
    # Only report before-values may consult a historical snapshot. Candidate
    # conclusions must remain supported by this batch's facts and active rules.
    for snapshot in (current, baseline) if historical else (current,):
        try:
            value = _lookup(snapshot[parts[0]], parts[1:])
        except InvalidReport:
            continue
        if len(parts) == 2 and generated in value:
            return {key: item for key, item in value.items() if key != generated}
        return value
    raise InvalidReport("unresolvable evidence reference: " + pointer)


def _entities(value, collection):
    _require(isinstance(value, Mapping), collection + " must be an id-to-entity mapping")
    identity = {"plans": "plan_id", "records": "record_id", "descriptors": "course_code"}[collection]
    for entity_id, entity in value.items():
        _require(_text(entity_id) and isinstance(entity, Mapping), "invalid " + collection + " entity")
        _require(entity.get(identity) == entity_id, collection + " mapping key and entity identity differ")
    return value


def _snapshot(plans, records, descriptors):
    return {"plans": _entities(plans, "plans"), "records": _entities(records, "records"), "descriptors": _entities(descriptors, "descriptors")}


def _scope(scope, current, baseline):
    _require(isinstance(scope, dict) and _json(scope), "scope must be a JSON object")
    for field, collection in (("plan_ids", "plans"), ("record_ids", "records"), ("course_codes", "descriptors")):
        if field in scope:
            _require(_strings(scope[field]), "invalid scope " + field)
            _require(all(item in current[collection] or item in baseline[collection] for item in scope[field]), "scope references an unknown " + field)
    for field, collection in (("plan_id", "plans"), ("record_id", "records"), ("course_code", "descriptors")):
        if field in scope:
            _require(_text(scope[field]) and (scope[field] in current[collection] or scope[field] in baseline[collection]), "scope references an unknown " + field)


def _covers_record(scope, row, plan):
    if not scope["complete"] or any(item.get("required", True) and not item["complete"] for item in scope.get("interfaces", [])):
        return False
    for selector, field in (("plan_ids", "source_plan"), ("record_ids", "record_id"), ("course_codes", "course_code")):
        if selector in scope and row.get(field) not in scope[selector]:
            return False
    for field in ("source_kind", "source_section", "entry_cohort", "plan_version", "department_code", "major_code"):
        if field in scope:
            value = row.get(field, plan.get(field))
            matches = value in scope[field] if isinstance(scope[field], list) else value == scope[field]
            if not matches:
                return False
    return True


def _metadata(input_info, ruleset, current, baseline):
    _require(isinstance(input_info, Mapping) and INPUT_KEYS <= input_info.keys(), "missing report input metadata")
    _require(isinstance(ruleset, Mapping) and RULESET_KEYS <= ruleset.keys(), "missing report ruleset metadata")
    _require(input_info["baseline_commit"] is None or isinstance(input_info["baseline_commit"], str) and COMMIT.fullmatch(input_info["baseline_commit"]), "baseline_commit must be a fixed full commit or null")
    _require(isinstance(input_info["candidate_input_sha256"], str) and SHA256.fullmatch(input_info["candidate_input_sha256"]), "invalid candidate fact digest")
    _require(_text(input_info["capture_batch_id"]) and type(input_info["capture_complete"]) is bool, "invalid capture metadata")
    _require(isinstance(input_info["query_scopes"], list) and input_info["query_scopes"], "capture requires explicit query scopes")
    for scope in input_info["query_scopes"]:
        _scope(scope, current, baseline)
        _require(type(scope.get("complete")) is bool, "query scope requires completeness")
        interfaces = scope.get("interfaces")
        if interfaces is None:
            _require(_text(scope.get("interface")), "query scope needs interface-level completeness")
        else:
            _require(isinstance(interfaces, list) and interfaces, "interfaces must be a nonempty array")
            names = []
            for interface in interfaces:
                _require(isinstance(interface, dict) and _text(interface.get("name")) and type(interface.get("complete")) is bool, "invalid interface completeness")
                _require("required" not in interface or type(interface["required"]) is bool, "invalid interface required flag")
                names.append(interface["name"])
            _require(len(names) == len(set(names)), "duplicate interface completeness")
    for field in ("after_version", "generator_version", "taxonomy_version"):
        _require(_text(ruleset[field]), "invalid ruleset " + field)
    _require(ruleset["before_version"] is None or _text(ruleset["before_version"]), "invalid prior ruleset version")
    _require(isinstance(ruleset["after_digest"], str) and SHA256.fullmatch(ruleset["after_digest"]), "invalid ruleset digest")
    _require(ruleset["before_digest"] is None or isinstance(ruleset["before_digest"], str) and SHA256.fullmatch(ruleset["before_digest"]), "invalid prior ruleset digest")
    _require((ruleset["before_digest"] is None) == (ruleset["before_version"] is None), "prior ruleset version/digest must both be present or null")


def _groups(records):
    by_plan, by_course = defaultdict(list), defaultdict(list)
    for row in records.values():
        by_plan[row.get("source_plan")].append(row)
        if row.get("course_code"):
            by_course[row["course_code"]].append(row)
    return by_plan, by_course


def _semantic(value):
    if isinstance(value, Mapping):
        return {key: _semantic(child) for key, child in value.items() if key not in PROVENANCE_KEYS}
    if isinstance(value, list):
        return [_semantic(child) for child in value]
    return value


def _badges(attributes):
    return [{key: badge[key] for key in ("id", "label", "hint", "order")} for badge in attributes.get("display_badges", [])]


def _legacy_badges(snapshot, groups):
    from classification_course import LEGACY_BADGES, legacy_badge_ids
    definitions = LEGACY_BADGES if isinstance(LEGACY_BADGES, Mapping) else {badge["id"]: badge for badge in LEGACY_BADGES}
    result = {}
    for code, descriptor in snapshot["descriptors"].items():
        ids = legacy_badge_ids(descriptor, groups.get(code, []), snapshot["plans"])
        result[code] = [{key: definitions[badge_id][key] for key in ("id", "label", "hint", "order")} for badge_id in ids]
    return result


def _view(snapshot, groups, *, legacy=False):
    plans, courses, badges = {}, {}, {}
    legacy_badges = None
    for plan_id, plan in snapshot["plans"].items():
        if "plan_traits" in plan and not legacy:
            plans[plan_id] = plan["plan_traits"]
    for code, descriptor in snapshot["descriptors"].items():
        attrs = descriptor.get("course_attributes")
        if isinstance(attrs, dict) and not legacy:
            courses[code] = {key: value for key, value in attrs.items() if key != "display_badges"}
            badges[code] = _badges(attrs)
        else:
            if legacy_badges is None:
                legacy_badges = _legacy_badges(snapshot, groups)
            badges[code] = legacy_badges[code]
    routes = {}
    for code, item in snapshot["descriptors"].items():
        if item.get("resource_status") == "pending_resources":
            _require(not any(k in item for k in (*ROUTE_FIELDS, "repo_type", "attachment_repo_id")),
                     "catalog-only course must not have a resource route")
            continue
        routes[code] = {field: item.get(field) for field in ROUTE_FIELDS}
    return {"plan_trait_changes": plans, "course_attribute_changes": courses, "visible_badge_changes": badges, "repository_moves": routes}


def _reclassify(snapshot, by_plan, by_course, bundle):
    from classification_plan import classify_plan
    from classification_course import classify_course
    plans = {}
    for plan_id, plan in snapshot["plans"].items():
        plans[plan_id] = dict(plan, plan_traits=classify_plan(plan, by_plan.get(plan_id, []), bundle["rules"]))
    descriptors = {}
    for code, descriptor in snapshot["descriptors"].items():
        attrs = classify_course(descriptor, by_course.get(code, []), plans, bundle["taxonomy"], bundle["overrides"])
        descriptors[code] = dict(descriptor, course_attributes=attrs)
    return _view({"plans": plans, "records": snapshot["records"], "descriptors": descriptors}, by_course)


def _leaf_changes(before, after, entity_id, path=""):
    if before == after:
        return
    if isinstance(before, Mapping) and isinstance(after, Mapping):
        for key in sorted((before.keys() | after.keys()) - PROVENANCE_KEYS):
            yield from _leaf_changes(before.get(key, _MISSING), after.get(key, _MISSING), entity_id, path + "/" + _escape(key))
    elif isinstance(before, list) and isinstance(after, list):
        for index in range(max(len(before), len(after))):
            yield from _leaf_changes(before[index] if index < len(before) else _MISSING, after[index] if index < len(after) else _MISSING, entity_id, path + "/" + str(index))
    else:
        yield {"entity_id": entity_id, "path": path or "/", "before": {"$absent": True} if before is _MISSING else _semantic(before), "after": {"$absent": True} if after is _MISSING else _semantic(after)}


def _changes(before, after, *, initialization=False):
    result = {}
    for kind in CHANGE_KINDS:
        rows = []
        for entity_id in sorted(before[kind].keys() | after[kind].keys()):
            if initialization and kind in {"plan_trait_changes", "course_attribute_changes"} and entity_id not in before[kind]:
                continue  # Report bootstrap counts, not a second copy of all generated attributes.
            rows.extend(_leaf_changes(before[kind].get(entity_id, _MISSING), after[kind].get(entity_id, _MISSING), entity_id))
        result[kind] = rows
    return result


def _fact_changes(before, after, ignored):
    added, removed = after.keys() - before.keys(), before.keys() - after.keys()
    modified = 0
    for entity_id in before.keys() & after.keys():
        old, new = before[entity_id], after[entity_id]
        if any(old.get(key, _MISSING) != new.get(key, _MISSING) for key in old.keys() | new.keys() if key not in ignored):
            modified += 1
    return {"added": len(added), "modified": modified, "removed": len(removed)}


def _trait_counts(plans):
    counts = Counter()

    def visit(value):
        if isinstance(value, Mapping):
            if value.get("status") in {"confirmed", "inferred", "unknown", "conflicted"}:
                counts["total"] += 1
                counts[value["status"]] += 1
            for key, child in value.items():
                if key != "findings":
                    visit(child)
        elif isinstance(value, list):
            for child in value:
                visit(child)

    for plan in plans.values():
        visit(plan.get("plan_traits", {}))
    return counts


def _approvals(approvals, findings, input_info, ruleset):
    _require(isinstance(approvals, (list, tuple)), "approvals must be controlled approval records")
    by_id, approved = {}, {}
    findings_by_id = {finding["id"]: finding for finding in findings}
    required = {"id", "status", "baseline_commit", "candidate_input_sha256", "ruleset_digest", "finding_ids", "decision_ref"}
    for approval in approvals:
        _require(isinstance(approval, Mapping) and required <= approval.keys(), "invalid approval record")
        _require(_text(approval["id"]) and approval["id"] not in by_id, "invalid or duplicate approval ID")
        _require(approval["status"] in {"approved", "pending", "rejected", "superseded"}, "invalid approval status")
        _require(_text(approval["decision_ref"]) and _strings(approval["finding_ids"]) and approval["finding_ids"], "approval requires controlled decision and exact findings")
        _require("*" not in approval["finding_ids"], "wildcard approval is forbidden")
        _require(approval["baseline_commit"] is None or isinstance(approval["baseline_commit"], str) and COMMIT.fullmatch(approval["baseline_commit"]), "invalid approval baseline")
        _require(isinstance(approval["candidate_input_sha256"], str) and SHA256.fullmatch(approval["candidate_input_sha256"]), "invalid approval input digest")
        _require(isinstance(approval["ruleset_digest"], str) and SHA256.fullmatch(approval["ruleset_digest"]), "invalid approval ruleset digest")
        _require(approval.get("proposal_id") is None or _text(approval["proposal_id"]), "invalid approval proposal reference")
        by_id[approval["id"]] = approval
        matches = (approval["baseline_commit"] == input_info["baseline_commit"] and approval["candidate_input_sha256"] == input_info["candidate_input_sha256"] and approval["ruleset_digest"] == ruleset["after_digest"])
        if approval["status"] != "approved" or not matches:
            continue
        _require(all(finding_id in findings_by_id for finding_id in approval["finding_ids"]), "matching approval references an unknown finding")
        for finding_id in approval["finding_ids"]:
            approved.setdefault(finding_id, []).append(approval["id"])
    return by_id, approved


def _gate(findings, approvals, input_info, ruleset):
    by_id, accepted = _approvals(approvals, findings, input_info, ruleset)
    blockers, pending, used = [], [], set()
    for finding in findings:
        if finding["severity"] == "blocker":
            blockers.append(finding["id"])
        elif finding["requires_approval"]:
            if finding["id"] in accepted:
                finding["status"] = "accepted"
                used.update(accepted[finding["id"]])
                proposal_ids = sorted({by_id[item]["proposal_id"] for item in accepted[finding["id"]] if by_id[item].get("proposal_id")})
                finding["proposal_id"] = proposal_ids[0] if proposal_ids else None
            else:
                finding["status"] = "awaiting_approval"
                pending.append(finding["id"])
    return {"status": "blocked" if blockers else "review_required" if pending else "pass", "reasons": sorted(blockers + pending), "approval_refs": sorted(used)}


def build_report(plans, records, descriptors, baseline_plans, baseline_records,
                 baseline_descriptors, *, input_info, ruleset, approvals):
    """Return the v1 report; invalid input contracts raise InvalidReport.

    All six collections are ID mappings. Baseline collections may all be None.
    ``ruleset`` contains the six report metadata fields and ``rules``,
    ``taxonomy``, ``overrides``; changed classified baselines also require
    ``baseline_rules``, ``baseline_taxonomy``, ``baseline_overrides``.
    ``expected_deltas`` entries are exact {comparison, kind, entity_id, path,
    before, after}; they explain differences, but do not grant approval.
    ``repository_moves`` entries describe proposed moves with course_code,
    before/after route objects and optional files/tree_evidence. No action runs.
    """
    current = _snapshot(plans, records, descriptors)
    absent = baseline_plans is None and baseline_records is None and baseline_descriptors is None
    _require(absent or all(item is not None for item in (baseline_plans, baseline_records, baseline_descriptors)), "baseline collections must be supplied together")
    baseline = _snapshot({}, {}, {}) if absent else _snapshot(baseline_plans, baseline_records, baseline_descriptors)
    _metadata(input_info, ruleset, current, baseline)
    _require(not absent or input_info["baseline_commit"] is None, "missing baseline data for baseline_commit")
    _require(absent or input_info["baseline_commit"] is not None, "baseline snapshot requires its fixed commit")
    _require(all(isinstance(ruleset.get(key), Mapping) for key in ("rules", "taxonomy", "overrides")), "ruleset requires rules, taxonomy and overrides")
    _require(not absent or ruleset["before_digest"] is None, "classified comparison requires a baseline snapshot")
    findings, unavailable = [], []
    finding_ids = set()
    fact_changes = {"plans": _fact_changes(baseline["plans"], plans, {"plan_traits", "metadata_path"}),
                    "records": _fact_changes(baseline["records"], records, {"metadata_path"}),
                    "descriptors": _fact_changes(baseline["descriptors"], descriptors, {"course_attributes", "metadata_path"})}
    same_facts = not absent and not any(value for change in fact_changes.values() for value in change.values())
    rule_index = _rule_index(ruleset)
    by_plan, by_course = _groups(records)
    old_by_plan, old_by_course = _groups(baseline["records"])

    def add(kind, entity_type="snapshot", entity_ids=(), *, scope=None, before=None, after=None,
            refs=(), rule_ids=(), severity="warning", action="no_rule_change", approval=False):
        _require(kind in EVENT_TYPES, "unknown event type: " + str(kind))
        finding = {"type": kind, "severity": severity, "entity_type": entity_type,
                   "entity_ids": sorted(set(entity_ids)), "scope": scope or {},
                   "before": before, "after": after, "evidence_refs": sorted(set(refs)),
                   "rule_ids": sorted(set(rule_ids)), "recommended_action": action,
                   "requires_approval": approval, "status": "awaiting_approval" if approval else "open",
                   "proposal_id": None}
        identity = {key: finding[key] for key in ("type", "entity_type", "entity_ids", "scope", "before", "after", "evidence_refs", "rule_ids")}
        identity["ruleset_digest"] = ruleset["after_digest"]
        finding["id"] = "drift-" + _digest(identity)[:24]
        if finding["id"] not in finding_ids:
            finding_ids.add(finding["id"])
            findings.append(finding)
        return finding

    if not input_info["capture_complete"]:
        add("capture_incomplete", after={"capture_complete": False}, severity="blocker", action="recrawl")
    for scope in input_info["query_scopes"]:
        missing = [item["name"] for item in scope.get("interfaces", []) if item.get("required", True) and not item["complete"]]
        if not scope["complete"] or missing:
            add("capture_incomplete", scope=scope, after={"incomplete_interfaces": missing}, severity="blocker", action="recrawl")
    for record_id in baseline["records"].keys() - records.keys():
        row = baseline["records"][record_id]
        plan = baseline["plans"].get(row.get("source_plan"), {})
        if not any(_covers_record(scope, row, plan) for scope in input_info["query_scopes"]):
            add("capture_incomplete", "record", [record_id], before={"present": True}, after={"present": False, "reason": "removed outside a complete queried scope"}, refs=[_ref("records", record_id)], severity="blocker", action="recrawl")

    known_types = set(ruleset["rules"].get("known_program_types", []))
    known_sections = set(ruleset["rules"].get("known_source_sections", []))
    _require(known_types and known_sections, "rules must enumerate known program types and source sections")
    suffixes = known_types | set(ruleset["rules"].get("known_plan_suffixes", []))
    for plan_id, plan in plans.items():
        if plan.get("program_type") and plan["program_type"] not in known_types:
            add("unknown_program_type", "plan", [plan_id], after=plan["program_type"], refs=[_ref("plans", plan_id, "program_type")], severity="review", action="propose", approval=True)
        name = plan.get("major_full_name", "")
        match = re.search(r"(?:【([^【】]+)】|\[([^\[\]]+)\])$", name) if isinstance(name, str) else None
        if match and (match.group(1) or match.group(2)) not in suffixes:
            add("unknown_plan_suffix", "plan", [plan_id], after=match.group(1) or match.group(2), refs=[_ref("plans", plan_id, "major_full_name")], severity="review", action="propose", approval=True)
        if not isinstance(plan.get("plan_traits"), dict):
            add("consumer_contract_changed", "plan", [plan_id], after="missing plan_traits", refs=[_ref("plans", plan_id)], severity="blocker", action="block")
        capture = plan.get("source_capture", {})
        if isinstance(capture, dict) and capture.get("complete") is False:
            add("capture_incomplete", "plan", [plan_id], after=False, refs=[_ref("plans", plan_id, "source_capture")], severity="blocker", action="recrawl")
        for item in plan.get("plan_traits", {}).get("findings", []):
            kind = item.get("kind")
            mapped = {"official_evidence_conflict": "evidence_conflict", "weaker_evidence_conflict": "evidence_conflict", "duplicate_semantic_header": "evidence_conflict", "unscoped_note_row": "evidence_conflict", "unknown_header": "unknown_source_section", "incomplete_source": "capture_incomplete", "international_population_candidate": "language_structure_changed", "unknown_program_type": "unknown_program_type", "unknown_source_section": "unknown_source_section"}.get(kind)
            if mapped is None:
                add("consumer_contract_changed", "plan", [plan_id], after={"unknown_plan_finding": kind}, refs=[_ref("plans", plan_id)], severity="blocker", action="block")
                continue
            blocking = mapped in {"evidence_conflict", "capture_incomplete", "unknown_source_section"}
            needs_review = mapped == "unknown_program_type"
            add(mapped, "plan", [plan_id], scope=item.get("scope", {"plan_id": plan_id}), after={"kind": kind, "reason": item.get("reason")}, refs=item.get("evidence_refs", []), severity="blocker" if blocking else "review" if needs_review else "warning", action="block" if blocking else "propose" if needs_review else "no_rule_change", approval=needs_review)
    for record_id, row in records.items():
        if row.get("source_plan") not in plans:
            add("classification_coverage_regressed", "record", [record_id], after={"missing_plan": row.get("source_plan")}, refs=[_ref("records", record_id)], severity="blocker", action="block")
        section = row.get("source_section")
        if section not in known_sections:
            add("unknown_source_section", "record", [record_id], after=section, refs=[_ref("records", record_id)], severity="blocker", action="block")
        if row.get("course_code") and row["course_code"] not in descriptors:
            add("classification_coverage_regressed", "record", [record_id], after={"missing_descriptor": row["course_code"]}, refs=[_ref("records", record_id, "course_code")], severity="blocker", action="block")
    for code, descriptor in descriptors.items():
        attrs = descriptor.get("course_attributes")
        if not isinstance(attrs, dict):
            add("consumer_contract_changed", "course", [code], after="missing course_attributes", refs=[_ref("descriptors", code)], severity="blocker", action="block")
            continue
        if "record_ids" in descriptor and (not _strings(descriptor["record_ids"]) or set(descriptor["record_ids"]) != {row["record_id"] for row in by_course.get(code, [])}):
            add("classification_coverage_regressed", "course", [code], after="descriptor record membership differs from source rows", refs=[_ref("descriptors", code, "record_ids")], severity="blocker", action="block")
        if not by_course.get(code):
            add("classification_coverage_regressed", "course", [code], after={"record_count": 0}, refs=[_ref("descriptors", code)], action="no_rule_change")
            if attrs.get("display_badges"):
                add("evidence_conflict", "course", [code], after="badges without source arrangements", refs=[_ref("descriptors", code, "course_code")], severity="blocker", action="block")

    # Validate source-backed references in generated objects, not copies of facts.
    def inspect(value, entity_type, entity_id, collection):
        if isinstance(value, Mapping):
            if "evidence_refs" in value:
                refs = value["evidence_refs"]
                _require(_strings(refs), "evidence_refs must be unique string references")
                for pointer in refs:
                    try:
                        _resolve(pointer, current, baseline, rule_index)
                    except InvalidReport:
                        add("evidence_conflict", entity_type, [entity_id], after={"unresolved_reference": pointer}, refs=[_ref(collection, entity_id)], severity="blocker", action="block")
            if value.get("rule_id") is not None and value["rule_id"] not in rule_index:
                add("evidence_conflict", entity_type, [entity_id], after={"unresolved_rule": value["rule_id"]}, refs=[_ref(collection, entity_id)], severity="blocker", action="block")
            if value.get("status") == "conflicted":
                add("evidence_conflict", entity_type, [entity_id], scope=value.get("scope", {}), after={"value": value.get("value"), "status": "conflicted"}, refs=[_ref(collection, entity_id)], severity="blocker", action="block")
            if "scope" in value:
                _scope(value["scope"], current, baseline)
            for child in value.values():
                inspect(child, entity_type, entity_id, collection)
        elif isinstance(value, list):
            for child in value:
                inspect(child, entity_type, entity_id, collection)

    for entity_id, plan in plans.items():
        inspect(plan.get("plan_traits", {}), "plan", entity_id, "plans")
    for entity_id, descriptor in descriptors.items():
        inspect(descriptor.get("course_attributes", {}), "course", entity_id, "descriptors")

    C = _view(current, by_course)
    migration = ruleset["before_digest"] is None
    B = _view(current if absent else baseline, by_course if absent else old_by_course, legacy=migration)
    complete_comparisons = True
    if migration:
        D = B if absent or same_facts else _view(current, by_course, legacy=True)
        E = C if absent or same_facts else _reclassify(baseline, old_by_plan, old_by_course, ruleset)
    elif ruleset["before_digest"] == ruleset["after_digest"]:
        D, E = C, B
        if same_facts and any(_changes(B, C).values()):
            add("evidence_conflict", after="unchanged facts and policy produced different semantic output", severity="blocker", action="block")
    else:
        missing = ["baseline_" + key for key in ("rules", "taxonomy", "overrides") if not isinstance(ruleset.get("baseline_" + key), Mapping)]
        if missing:
            complete_comparisons = False
            unavailable.append({"kind": "four_way", "entity_ids": [], "reason": "missing prior policy bundle", "missing": missing})
            add("consumer_contract_changed", after={"missing_prior_policy": missing}, severity="blocker", action="block")
            D, E = C, B
        else:
            D = B if same_facts else _reclassify(current, by_plan, by_course, {key: ruleset["baseline_" + key] for key in ("rules", "taxonomy", "overrides")})
            E = C if same_facts else _reclassify(baseline, old_by_plan, old_by_course, ruleset)
    impact = _changes(B, C, initialization=migration)
    four_way = {"status": "complete" if complete_comparisons else "unavailable", "baseline_mode": "compatibility_projection_without_snapshot" if absent else "legacy_compatibility" if migration else "classified", "D_minus_B": _changes(B, D, initialization=migration), "C_minus_D": _changes(D, C, initialization=migration), "E_minus_B": _changes(B, E, initialization=migration)}
    if not complete_comparisons:
        four_way["C_minus_D"] = None
        four_way["E_minus_B"] = None

    expected = ruleset.get("expected_deltas", [])
    _require(isinstance(expected, list), "expected_deltas must be an explicit array")
    expected_keys = set()
    for row in expected:
        _require(isinstance(row, dict) and set(row) == CHANGE_KEYS | {"comparison", "kind"}, "invalid expected delta")
        _require(row["comparison"] in COMPARISONS and row["kind"] in CHANGE_KINDS, "invalid expected delta comparison")
        _require(_text(row["entity_id"]) and "*" not in row["entity_id"] and _text(row["path"]) and "*" not in row["path"], "expected deltas must not use wildcard scope")
        expected_keys.add(_digest(row))
    seen_expected = set()
    for comparison in COMPARISONS:
        if four_way[comparison] is None:
            continue
        for kind, rows in four_way[comparison].items():
            by_entity = defaultdict(list)
            for row in rows:
                expectation_key = _digest(dict(row, comparison=comparison, kind=kind))
                if expectation_key in expected_keys:
                    seen_expected.add(expectation_key)
                if comparison == "D_minus_B":
                    continue
                # Expectations explain a change, not permission for a new visible policy.
                if expectation_key not in expected_keys or kind in {"visible_badge_changes", "repository_moves"} or kind == "plan_trait_changes" and any(axis in row["path"] for axis in ("student_population", "degree_path", "cooperation", "special_tracks")):
                    by_entity[row["entity_id"]].append(row)
            for entity_id, changes in by_entity.items():
                if kind == "repository_moves":
                    continue  # The file/tree-aware gate below handles all ownership changes.
                collection, entity_type = ("plans", "plan") if kind == "plan_trait_changes" else ("descriptors", "course")
                add("consumer_contract_changed", entity_type, [entity_id], scope={"comparison": comparison, "change_kind": kind}, before=[{"path": row["path"], "value": row["before"]} for row in changes], after=[{"path": row["path"], "value": row["after"]} for row in changes], refs=[_ref(collection, entity_id)], severity="review", action="propose", approval=True)
    unused = expected_keys - seen_expected
    if unused:
        add("consumer_contract_changed", after={"unmatched_expected_delta_count": len(unused)}, severity="blocker", action="block")

    if migration:
        from classification_course import LEGACY_COOPERATIVE_NAMES
        for plan_id, plan in plans.items():
            traits = plan.get("plan_traits", {})
            for axis in ("student_population", "cooperation"):
                trait = traits.get(axis, {})
                if trait.get("status") not in {"confirmed", "inferred"} or trait.get("value") in (None, "unknown"):
                    continue
                if axis == "cooperation" and plan.get("major_name") in LEGACY_COOPERATIVE_NAMES:
                    continue
                add("consumer_contract_changed", "plan", [plan_id], scope={"dimension": axis, "migration_policy": "new_identity"}, after={"value": trait["value"], "status": trait["status"]}, refs=trait.get("evidence_refs", []), rule_ids=[trait["rule_id"]] if trait.get("rule_id") in rule_index else [], severity="review", action="propose", approval=True)

    # New source patterns are signals, not identity facts.
    semantic_names = {name for names in ruleset["rules"].get("semantic_groups", {}).values() for name in names if isinstance(name, str)}
    for plan_id, rows in by_plan.items():
        if plan_id not in plans:
            continue
        def language_rows(items):
            return sorted([row["record_id"], row.get("course_name"), row.get("course_nature")] for row in items if row.get("course_name") in semantic_names or re.search(r"汉语|中国概况|英语|俄语|法语|德语|日语", row.get("course_name") or ""))
        before, after = language_rows(old_by_plan.get(plan_id, [])), language_rows(rows)
        if before != after and (before or after):
            ids = [row[0] for row in after] or [row[0] for row in before]
            add("language_structure_changed", "plan", [plan_id], before=before, after=after, refs=[_ref("records", rid, "course_name") for rid in ids], action="no_rule_change")
    for code in sorted(descriptors.keys() | baseline["descriptors"].keys()):
        old_attrs = baseline["descriptors"].get(code, {}).get("course_attributes", {})
        new_attrs = descriptors.get(code, {}).get("course_attributes", {})
        old_coverage, new_coverage = old_attrs.get("track_coverage"), new_attrs.get("track_coverage")
        if old_coverage is not None and _semantic(old_coverage) != _semantic(new_coverage):
            add("cross_track_sharing", "course", [code], before=_semantic(old_coverage), after=_semantic(new_coverage), refs=[_ref("descriptors", code)], severity="info", action="regenerate")
        fields = ("credit_variants", "hours_variants", "assessment_variants", "language_contexts", "requirement_contexts")
        for field in fields:
            if field in old_attrs and _semantic(old_attrs[field]) != _semantic(new_attrs.get(field)):
                add("course_variant_changed", "course", [code], scope={"field": field}, before=_semantic(old_attrs[field]), after=_semantic(new_attrs.get(field)), refs=[_ref("descriptors", code)], severity="info", action="regenerate")
    old_counts, new_counts = _trait_counts(baseline["plans"]), _trait_counts(plans)
    if not migration and old_counts["total"] and new_counts["unknown"] * old_counts["total"] > old_counts["unknown"] * new_counts["total"]:
        add("classification_coverage_regressed", before={"unknown": old_counts["unknown"], "facts": old_counts["total"]}, after={"unknown": new_counts["unknown"], "facts": new_counts["total"]}, action="no_rule_change")
    for row in impact["plan_trait_changes"]:
        if row["path"].endswith("/status") and row["before"] in ("confirmed", "inferred") and row["after"] in ("unknown", "conflicted"):
            add("classification_coverage_regressed", "plan", [row["entity_id"]], scope={"field": row["path"]}, before=row["before"], after=row["after"], refs=[_ref("plans", row["entity_id"])], action="regenerate")

    proposed = ruleset.get("repository_moves", [])
    _require(isinstance(proposed, list), "repository_moves must be an array")
    moves_by_code = {}
    for proposal in proposed:
        _require(isinstance(proposal, Mapping) and _text(proposal.get("course_code")), "move requires course_code")
        code = proposal["course_code"]
        _require(code in descriptors or code in baseline["descriptors"], "move references an unknown course")
        _require(code not in moves_by_code, "duplicate repository move preview")
        _require(isinstance(proposal.get("before"), dict) and isinstance(proposal.get("after"), dict) and proposal["before"] != proposal["after"], "move needs different before/after routes")
        moves_by_code[code] = dict(proposal)
    for row in impact["repository_moves"]:
        code = row["entity_id"]
        if code not in moves_by_code:
            moves_by_code[code] = {"course_code": code, "before": B["repository_moves"].get(code), "after": C["repository_moves"].get(code)}
    previews = []
    for code, move in sorted(moves_by_code.items()):
        files = move.get("files")
        tree = move.get("tree_evidence")
        known = isinstance(files, list) and isinstance(tree, dict) and tree.get("complete") is True and _text(tree.get("source")) and isinstance(tree.get("head"), str) and COMMIT.fullmatch(tree["head"])
        if known:
            paths = set()
            for item in files:
                _require(isinstance(item, dict) and all(_text(item.get(field)) for field in ("source_path", "target_path", "blob", "applicability", "shared_constraints")), "file preview needs paths, blob, applicability and sharing constraints")
                _require(COMMIT.fullmatch(item["blob"]) and item["target_path"] not in paths, "invalid blob or duplicate target in file preview")
                _require(all(not path.startswith("/") and not any(part in {"", ".", ".."} for part in path.split("/")) for path in (item["source_path"], item["target_path"])), "unsafe move preview path")
                paths.add(item["target_path"])
        preview = {"course_code": code, "before": move["before"], "after": move["after"], "files": files if known else None, "file_count": len(files) if known else None, "tree_evidence": tree if known else None}
        previews.append(preview)
        if not known:
            unavailable.append({"kind": "repository_files", "entity_ids": [code], "reason": "complete immutable file-tree evidence unavailable"})
        add("repository_move_preview", "course", [code], before=preview["before"], after={"route": preview["after"], "files": preview["files"], "tree_evidence": preview["tree_evidence"]}, refs=[_ref("descriptors", code)], severity="review" if known else "blocker", action="propose" if known else "block", approval=True)
    impact["repository_moves"] = previews
    impact["unavailable_evidence"] = unavailable
    impact["four_way"] = four_way

    rules_changed = ruleset["before_digest"] != ruleset["after_digest"] or ruleset["before_version"] != ruleset["after_version"]
    descriptor_changes = fact_changes["descriptors"]
    source_changed = any(value for change in fact_changes.values() for value in change.values())
    if rules_changed or source_changed:
        add("consumer_contract_changed", before={"ruleset_digest": ruleset["before_digest"], "ruleset_version": ruleset["before_version"]}, after={"ruleset_digest": ruleset["after_digest"], "ruleset_version": ruleset["after_version"], "course_descriptor_changes": descriptor_changes, "source_refresh_required": True}, severity="info", action="regenerate")
    for change in ruleset.get("consumer_contract_changes", []):
        _require(isinstance(change, dict) and {"before", "after", "scope"} <= change.keys(), "invalid consumer contract change")
        add("consumer_contract_changed", scope=change["scope"], before=change["before"], after=change["after"], severity="review", action="propose", approval=True)

    findings.sort(key=lambda item: item["id"])
    summary = {"plan_count": len(plans), "record_count": len(records), "course_code_count": len(by_course), "descriptor_count": len(descriptors),
               "plan_changes": fact_changes["plans"],
               "record_changes": fact_changes["records"], "course_changes": descriptor_changes,
               "unknown_count": new_counts["unknown"], "conflict_count": new_counts["conflicted"], "zero_arrangement_count": sum(code not in by_course for code in descriptors),
               "classification_fact_count": new_counts["total"],
               "initialized_plan_traits": sum("plan_traits" not in baseline["plans"].get(key, {}) for key in plans),
               "initialized_course_attributes": sum("course_attributes" not in baseline["descriptors"].get(key, {}) for key in descriptors),
               "event_counts": dict(sorted(Counter(item["type"] for item in findings).items())), "severity_counts": dict(sorted(Counter(item["severity"] for item in findings).items())),
               "source_refresh_required": rules_changed or source_changed or bool(impact["course_attribute_changes"] or impact["visible_badge_changes"])}
    report = {"schema_version": 1, "run_id": input_info.get("run_id") or "classification-" + _digest({"input": input_info["candidate_input_sha256"], "rules": ruleset["after_digest"], "baseline": input_info["baseline_commit"]})[:24],
              "input": {key: input_info[key] for key in sorted(INPUT_KEYS)}, "ruleset": {key: ruleset[key] for key in sorted(RULESET_KEYS)},
              "summary": summary, "findings": findings, "impact": impact, "gate": _gate(findings, approvals, input_info, ruleset)}
    validate_report(report, plans=plans, records=records, descriptors=descriptors, baseline_plans=baseline["plans"], baseline_records=baseline["records"], baseline_descriptors=baseline["descriptors"], ruleset=ruleset, approvals=approvals)
    return report


def validate_report(report, *, plans, records, descriptors, baseline_plans=None,
                    baseline_records=None, baseline_descriptors=None, ruleset=None,
                    approvals=()):
    """Strictly validate v1 types, enums, references, counts and gate decisions."""
    _require(isinstance(report, dict) and set(report) == {"schema_version", "run_id", "input", "ruleset", "summary", "findings", "impact", "gate"}, "invalid report root schema")
    _require(type(report["schema_version"]) is int and report["schema_version"] == 1 and _text(report["run_id"]), "unsupported report version or run ID")
    _require(_json(report), "report contains non-JSON or non-finite values")
    current = _snapshot(plans, records, descriptors)
    baseline = _snapshot(baseline_plans or {}, baseline_records or {}, baseline_descriptors or {})
    _require(set(report["input"]) == INPUT_KEYS and set(report["ruleset"]) == RULESET_KEYS, "invalid input/ruleset schema")
    _metadata(report["input"], report["ruleset"], current, baseline)
    if ruleset is not None:
        _require(all(report["ruleset"][key] == ruleset[key] for key in RULESET_KEYS), "report ruleset metadata does not match computation")
    rule_index = _rule_index(ruleset or {})
    historical_rules = _rule_index(ruleset or {}, include_baseline=True)
    summary = report["summary"]
    scalar_counts = {"plan_count", "record_count", "course_code_count", "descriptor_count", "unknown_count", "conflict_count", "classification_fact_count", "zero_arrangement_count", "initialized_plan_traits", "initialized_course_attributes"}
    _require(isinstance(summary, dict) and set(summary) == scalar_counts | {"plan_changes", "record_changes", "course_changes", "event_counts", "severity_counts", "source_refresh_required"}, "invalid summary schema")
    _require(all(type(summary[key]) is int and summary[key] >= 0 for key in scalar_counts), "summary counts must be nonnegative integers")
    _require(summary["plan_count"] == len(plans) and summary["record_count"] == len(records) and summary["descriptor_count"] == len(descriptors) and summary["course_code_count"] == len({row["course_code"] for row in records.values() if row.get("course_code")}), "summary denominators do not match source rows")
    _require(type(summary["source_refresh_required"]) is bool, "invalid refresh flag")
    trait_counts = _trait_counts(plans)
    _require(summary["unknown_count"] == trait_counts["unknown"] and summary["conflict_count"] == trait_counts["conflicted"] and summary["classification_fact_count"] == trait_counts["total"], "classification counts do not match traits")
    for key in ("event_counts", "severity_counts"):
        _require(isinstance(summary[key], dict) and all(type(value) is int and value >= 0 for value in summary[key].values()), "invalid event/severity count types")
    for key in ("plan_changes", "record_changes", "course_changes"):
        _require(isinstance(summary[key], dict) and set(summary[key]) == {"added", "modified", "removed"} and all(type(value) is int and value >= 0 for value in summary[key].values()), "invalid change counts")
    findings = report["findings"]
    _require(isinstance(findings, list), "findings must be an array")
    ids = set()
    for finding in findings:
        _require(isinstance(finding, dict) and set(finding) == FINDING_KEYS, "invalid finding schema")
        _require(_text(finding["id"]) and finding["id"] not in ids, "duplicate or empty finding ID")
        ids.add(finding["id"])
        _require(finding["type"] in EVENT_TYPES and finding["severity"] in SEVERITIES and finding["recommended_action"] in ACTIONS and finding["status"] in STATUSES, "unknown finding enum")
        _require(type(finding["requires_approval"]) is bool and (finding["proposal_id"] is None or _text(finding["proposal_id"])), "invalid finding approval fields")
        _require(finding["entity_type"] in {"snapshot", "plan", "record", "course"} and _strings(finding["entity_ids"]), "invalid finding entity scope")
        collection = {"plan": "plans", "record": "records", "course": "descriptors"}.get(finding["entity_type"])
        if collection:
            _require(finding["entity_ids"] and all(item in current[collection] or item in baseline[collection] for item in finding["entity_ids"]), "finding references an unknown entity")
        else:
            _require(not finding["entity_ids"], "snapshot finding cannot name entity IDs")
        _scope(finding["scope"], current, baseline)
        _require(_strings(finding["evidence_refs"]) and _strings(finding["rule_ids"]), "invalid evidence/rule reference arrays")
        historical = finding["before"] is not None
        evidence_rules = historical_rules if historical else rule_index
        for pointer in finding["evidence_refs"]:
            _resolve(pointer, current, baseline, evidence_rules, historical=historical)
        _require(all(rule_id in evidence_rules for rule_id in finding["rule_ids"]), "finding references an unknown rule")
        _require(finding["severity"] != "review" or finding["requires_approval"], "review finding must require approval")
        _require(finding["status"] != "accepted" or finding["requires_approval"], "accepted findings require controlled approval")
        _require(finding["severity"] != "blocker" or finding["status"] in {"open", "awaiting_approval"}, "blocking evidence cannot be approved away")
    _require(summary["event_counts"] == dict(Counter(item["type"] for item in findings)) and summary["severity_counts"] == dict(Counter(item["severity"] for item in findings)), "event/severity counts do not match findings")
    impact = report["impact"]
    _require(isinstance(impact, dict) and set(impact) == IMPACT_KEYS, "invalid impact schema")

    def changes(rows, kind):
        _require(isinstance(rows, list), "impact changes must be arrays")
        collection = "plans" if kind == "plan_trait_changes" else "descriptors"
        for row in rows:
            _require(isinstance(row, dict) and set(row) == CHANGE_KEYS and _text(row["path"]) and row["path"].startswith("/"), "invalid detailed change row")
            _require(row["entity_id"] in current[collection] or row["entity_id"] in baseline[collection], "change references an unknown entity")
            _require(row["before"] != row["after"], "detailed diff contains an unchanged value")
    for kind in CHANGE_KINDS[:-1]:
        changes(impact[kind], kind)
    _require(isinstance(impact["repository_moves"], list) and isinstance(impact["unavailable_evidence"], list), "invalid repository impact arrays")
    for move in impact["repository_moves"]:
        _require(isinstance(move, dict) and set(move) == {"course_code", "before", "after", "files", "file_count", "tree_evidence"}, "invalid move preview schema")
        _require(move["course_code"] in descriptors or move["course_code"] in baseline["descriptors"], "move references an unknown course")
        _require(move["before"] != move["after"], "unchanged repository preview")
        _require((move["files"] is None and move["file_count"] is None and move["tree_evidence"] is None) or isinstance(move["files"], list) and type(move["file_count"]) is int and move["file_count"] == len(move["files"]) and isinstance(move["tree_evidence"], dict), "file count must be unknown without tree evidence")
    for item in impact["unavailable_evidence"]:
        _require(isinstance(item, dict) and {"kind", "entity_ids", "reason"} <= item.keys() and _text(item["kind"]) and _text(item["reason"]) and _strings(item["entity_ids"]), "invalid unavailable evidence")
    comparison = impact["four_way"]
    _require(isinstance(comparison, dict) and set(comparison) == {"status", "baseline_mode", *COMPARISONS}, "invalid four-way comparison schema")
    _require(comparison["status"] in {"complete", "unavailable"} and comparison["baseline_mode"] in {"classified", "legacy_compatibility", "compatibility_projection_without_snapshot"}, "invalid four-way status")
    for key in COMPARISONS:
        if comparison[key] is None:
            _require(comparison["status"] == "unavailable", "missing completed comparison")
        else:
            _require(isinstance(comparison[key], dict) and set(comparison[key]) == set(CHANGE_KINDS), "invalid comparison dimensions")
            for kind, rows in comparison[key].items():
                changes(rows, kind)
    gate = report["gate"]
    _require(isinstance(gate, dict) and set(gate) == {"status", "reasons", "approval_refs"} and gate["status"] in GATE_STATUSES and _strings(gate["reasons"]) and _strings(gate["approval_refs"]), "invalid gate schema")
    normalized = [dict(finding) for finding in findings]
    recalculated = _gate(normalized, approvals, report["input"], report["ruleset"])
    _require(gate == recalculated, "gate is inconsistent with findings or controlled approvals")
    _require(all(old["status"] == new["status"] and old["proposal_id"] == new["proposal_id"] for old, new in zip(findings, normalized)), "finding approval status is inconsistent with controlled approvals")
    return None

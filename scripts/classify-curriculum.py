#!/usr/bin/env python3
"""Generate an isolated, evidence-backed Registry candidate. Never contacts a remote."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import shutil
import subprocess
import sys

from classification_store import (COLLECTIONS, CONFIGS, REPORT, SCRIPTS, VERSION, bundle,
    copy_tree, encode, input_digest, integrity, load, materialize, replace, verify_output)
from classification_plan import classify_plan
from classification_course import classify_course
from classification_drift import build_report


def fixed_head(path):
    result = subprocess.run(['git','-C',str(path),'rev-parse','--show-toplevel','HEAD'], capture_output=True,text=True)
    if result.returncode: return None
    lines=result.stdout.splitlines()
    return lines[-1] if len(lines)==2 and Path(lines[0]).resolve()==path else None


def scopes(plans):
    result=[]
    for ident,plan in sorted(plans.items()):
        cap=plan.get('source_capture') or {}; checks=cap.get('checks') or {}
        ok=cap.get('complete') is True and all(checks.get(k) is True for k in ('authenticated','expected_headers','pagination_consistent'))
        result.append({'plan_id':ident,'interface':cap.get('endpoint') or 'unknown','query':cap.get('scope',{}),'complete':ok})
    return result


def generate(args):
    source=args.input_root.resolve(); dest=args.output_root.resolve(); cfgdir=args.rules_root.resolve()
    scripts=Path(__file__).resolve().parent
    baseline=args.baseline_root.resolve() if args.baseline_root else None
    for path in (source, cfgdir, scripts, baseline):
        if path and (path==dest or path in dest.parents or dest in path.parents):raise ValueError('output directory overlaps a protected input')
    if dest.exists():raise ValueError('output path must not exist')
    config,rhash,files=bundle(cfgdir,scripts)
    integrity.validate(source)
    store,current=load(source); facts=input_digest(current); old_store=old=None
    if baseline:
        if baseline==source:old_store,old=store,current
        else:old_store,old=load(baseline)
    previous=(old_store.raw.get('classification') or {}) if old_store else {}
    old_commit=(args.baseline_commit or fixed_head(baseline)) if baseline else None
    if baseline and not old_commit: raise ValueError('baseline requires a fixed git HEAD or --baseline-commit')
    if baseline and args.baseline_commit and fixed_head(baseline) not in (None,args.baseline_commit):raise ValueError('baseline commit mismatch')
    policy={'before_version':previous.get('ruleset_version'), 'before_digest':previous.get('ruleset_digest'),
            'after_version':str(config['rules']['version']), 'after_digest':rhash,'generator_version':VERSION,
            'taxonomy_version':str(config['taxonomy']['version']), **config}
    if previous and previous.get('ruleset_digest')!=rhash:
        old_cfg,oh,_=bundle(baseline/'config',baseline/'scripts')
        if oh!=previous.get('ruleset_digest'):raise ValueError('baseline policy identity mismatch')
        policy.update({'baseline_'+k:v for k,v in old_cfg.items()})
    by_plan=defaultdict(list);by_code=defaultdict(list)
    for row in current['records'].values():
        by_plan[row['source_plan']].append(row)
        if row.get('course_code'):by_code[row['course_code']].append(row)
    plans={k:dict(v,plan_traits=classify_plan(v,by_plan.get(k,[]),config['rules'])) for k,v in current['plans'].items()}
    descriptors={k:dict(v,course_attributes=classify_course(v,by_code.get(k,[]),plans,config['taxonomy'],config['overrides'])) for k,v in current['descriptors'].items()}
    current=dict(current,plans=plans,descriptors=descriptors)
    qs=scopes(plans); source_commit=fixed_head(source); input_info={'baseline_commit':old_commit,'candidate_input_sha256':facts,'capture_batch_id':args.capture_batch_id or source_commit or facts,'capture_complete':all(x['complete'] for x in qs),'query_scopes':qs}
    report=build_report(plans,current['records'],descriptors,*(old[k] if old else None for k in ('plans','records','descriptors')),input_info=input_info,ruleset=policy,approvals=config['overrides'].get('approvals',[]))
    status=report['gate']['status']; code={'pass':0,'review_required':3,'blocked':4}[status]
    if code and args.mode=='candidate':
        dest.mkdir(parents=True);replace(dest/REPORT,encode(report));return code
    copy_tree(source,dest)
    for name in SCRIPTS:replace(dest/'scripts'/name,(scripts/name).read_bytes())
    for name in CONFIGS.values():replace(dest/'config'/name,(cfgdir/name).read_bytes())
    replace(dest/REPORT,encode(report))
    manifest=dict(store.raw,classification={'schema_version':1,'mode':args.mode,'input_digest':facts,'ruleset_digest':rhash,'ruleset_version':policy['after_version'],'generator_version':VERSION,'taxonomy_version':policy['taxonomy_version'],'source_commit':source_commit or old_commit,'drift_report':REPORT,'gate':report['gate'],'ruleset_files':files,'evidence_index':{'plans':'curriculum/plans','records':'curriculum/records','descriptors':'curriculum/descriptors','rules':sorted(CONFIGS.values())}})
    materialize(dest,manifest,current)
    print(json.dumps({'output':str(dest),'mode':args.mode,'gate':status,'input_digest':facts,'ruleset_digest':rhash,'summary':report['summary']},ensure_ascii=False))
    return code


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--input-root',type=Path,required=True)
    b=p.add_mutually_exclusive_group(required=True);b.add_argument('--baseline-root',type=Path);b.add_argument('--initial',action='store_true')
    p.add_argument('--baseline-commit');p.add_argument('--capture-batch-id');p.add_argument('--rules-root',type=Path,required=True);p.add_argument('--output-root',type=Path,required=True);p.add_argument('--mode',choices=('shadow','candidate'),required=True)
    try:return generate(p.parse_args())
    except (OSError,ValueError,KeyError,TypeError) as e:print(f'分类输入或契约无效: {e}',file=sys.stderr);return 2

if __name__=='__main__':sys.exit(main())

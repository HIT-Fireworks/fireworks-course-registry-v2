"""Read and emit the existing content-addressed Registry format without mutating input."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil

_spec = importlib.util.spec_from_file_location('registry_integrity', Path(__file__).with_name('validate-registry.py'))
integrity = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(integrity)
COLLECTIONS = (('plans','curriculum_plans','plan_id','plan_traits'), ('records','curriculum_records','record_id',None), ('descriptors','course_descriptors','course_code','course_attributes'))
CONFIGS = {'taxonomy':'classification-taxonomy.v1.json','rules':'plan-classification-rules.v1.json','overrides':'classification-overrides.v1.json'}
SCRIPTS = ('classify-curriculum.py','classification_plan.py','classification_course.py','classification_drift.py','classification_store.py')
VERSION = '1.0.0'
REPORT = 'classification-drift-report.json'

def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()

def digest(data):
    return hashlib.sha256(data).hexdigest()

def bundle(cfg, scripts):
    hashes = {'config/'+n: digest((cfg/n).read_bytes()) for n in CONFIGS.values()}
    hashes.update({'scripts/'+n: digest((scripts/n).read_bytes()) for n in SCRIPTS})
    return {k:integrity.parse((cfg/n).read_bytes()) for k,n in CONFIGS.items()}, digest(encode({'files':hashes,'generator_version':VERSION})), hashes

def load(root):
    store = integrity.Store(root/'repository-manifest.json')
    store.raw = store.object()
    result = {}
    for kind,key,identity,_ in COLLECTIONS:
        items = {}
        for row in store.items(store.raw[key], 'array'):
            row = store.expand(row); ident = row[identity]
            if not isinstance(ident,str) or not ident or any(c in ident for c in '\t\r\n') or ident in items:
                raise ValueError(f'invalid or duplicate {kind} identity: {ident}')
            items[ident] = row
        result[kind] = items
    return store, result

def input_digest(snapshot):
    h = hashlib.sha256()
    for kind, _, _, attr in COLLECTIONS:
        for ident, row in sorted(snapshot[kind].items()):
            facts = {k:v for k,v in row.items() if k not in ('plan_traits','course_attributes')} if attr and attr in row else row
            h.update(f'{kind}\t{ident}\t{digest(encode(facts))}\n'.encode())
    return h.hexdigest()

def write_array(root, items):
    parts, batch, size = [], [], 2
    def flush():
        data = b'[' + b','.join(batch) + b']'; h = digest(data); target = root/'.fireworks-json'/(h+'.json')
        target.parent.mkdir(exist_ok=True)
        if not target.exists(): target.write_bytes(data)
        parts.append({'bytes':len(data),'sha256':h})
    for item in items:
        data = encode(item)
        if len(data)+2 > 8*1024*1024: raise ValueError('individual entity exceeds Registry size limit')
        if batch and size+len(data)+1 > 4*1024*1024:
            flush(); batch=[]; size=2
        batch.append(data); size+=len(data)+1
    if not parts: return [json.loads(v) for v in batch]
    if batch: flush()
    return {'$fireworks_shards':1,'kind':'array','parts':parts}

def copy_tree(source, dest):
    def link_or_copy(src, dst):
        if Path(src).is_symlink(): raise ValueError('unexpected symlink in candidate input')
        try: os.link(src,dst)
        except OSError: shutil.copyfile(src,dst)
    shutil.copytree(source,dest,copy_function=link_or_copy,ignore=shutil.ignore_patterns('.git','__pycache__'))

def replace(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    # Source and candidate may share immutable inodes: always install by rename.
    tmp=path.with_name('.'+path.name+'.classify-tmp')
    with tmp.open('xb') as f:f.write(data)
    os.replace(tmp,path)

def materialize(root, manifest, snapshot):
    for kind,key,_,attr in COLLECTIONS:
        if not attr:continue
        rows=snapshot[kind].values()
        manifest[key]=write_array(root,rows)
        for row in rows:
            rel=integrity.safe_path(row['metadata_path'])
            if not rel.startswith('curriculum/'+kind+'/'):raise ValueError('unexpected entity metadata path: '+rel)
            replace(root/rel,encode(row))
    replace(root/'repository-manifest.json',encode(manifest))

def write_report(root, report):
    # Keep the gate and summary directly readable. Large arrays share the
    # Registry's content-addressed format, including repeated comparison rows.
    def project(value):
        if isinstance(value, dict):
            return {key: project(child) for key, child in value.items()}
        if isinstance(value, list) and len(encode(value)) > 1024 * 1024:
            return write_array(root, value)
        return value

    replace(root / REPORT, encode(project(report)))


def verify_output(root):
    store,snapshot=load(root); meta=store.raw['classification']; cfg,rules_hash,_=bundle(root/'config',root/'scripts')
    report_store = integrity.Store(root / REPORT)
    report_store.verify()
    report = report_store.object()
    if (meta['schema_version']!=1 or meta['mode']!='candidate' or meta['gate']['status']!='pass' or
        meta['gate']!=report['gate'] or meta['input_digest']!=input_digest(snapshot) or
        report['input']['candidate_input_sha256']!=meta['input_digest'] or rules_hash!=meta['ruleset_digest'] or
        report['ruleset']['after_digest']!=rules_hash or meta['generator_version']!=VERSION): raise ValueError('invalid, stale or non-publishable classification projection')
    for kind,_,_,attr in COLLECTIONS:
        if not attr:continue
        for row in snapshot[kind].values():
            if not isinstance(row.get(attr),dict) or integrity.parse((root/integrity.safe_path(row['metadata_path'])).read_bytes())!=row:raise ValueError(f'inconsistent {attr}: {row["metadata_path"]}')
    return {'input_digest':meta['input_digest'],'ruleset_digest':rules_hash,'gate':meta['gate']['status']}

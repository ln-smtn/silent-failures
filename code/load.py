"""Загрузка траекторий DeepSeek-V4-Flash со всех бенчмарков в общий формат.
Траектория: dict(bench, task, run, success, system, events, final, extra)
events: список ('user'|'text', str) | ('call', name, args_str) | ('obs', str)
"""
import zipfile, json, csv, glob, re, os, collections
ROOT = os.environ.get('DATA_ROOT', os.path.expanduser('~/Project/Diplom'))  # папка с архивом трейсов и WorkBench
csv.field_size_limit(10**9)
ZIP = os.path.join(ROOT, 'Agentic_Behaviour_Distillation/deepseek-v4-flash-0731-clean-traces.zip')
WB_DIR = os.path.join(ROOT, 'diplom_workbench/traces/deepseek-v4-flash-0731-clean-traces/workbench/results/deepseek-v4-flash-0731.domains-t06-k3-pp0-mt2048')
WB_LABELS = os.path.join(ROOT, 'diplom_workbench/WorkBench/outputs/deepseek_workbench_per_task.csv')
P = 'deepseek-v4-flash-0731-clean-traces/'

def argstr(a):
    return a if isinstance(a, str) else json.dumps(a, ensure_ascii=False, sort_keys=True)

def load_tau2(z):
    r = json.loads(z.read(P + 'tau2/telecom/results.json'))
    for s in r['simulations']:
        if not s['reward_info']:
            continue
        ev = []
        for m in s['messages']:
            role = m.get('role')
            if role == 'user':
                ev.append(('user', m.get('content') or ''))
            elif role == 'assistant':
                if (m.get('content') or '').strip():
                    ev.append(('text', m['content']))
                for c in m.get('tool_calls') or []:
                    ev.append(('call', c['name'], argstr(c.get('arguments'))))
                ev.append(('msg_end', len(m.get('tool_calls') or []), bool((m.get('content') or '').strip())))
            elif role == 'tool':
                ev.append(('obs', m.get('content') or ''))
        final = next((e[1] for e in reversed(ev) if e[0] == 'text'), '')
        yield dict(bench='tau2', task=s['task_id'], run=s.get('trial'), success=s['reward_info']['reward'] >= 1,
                   system=s.get('policy') or '', events=ev, final=final, extra={})

def load_workplace(z):
    for l in z.open(P + 'workplace/deepseek-v4-flash-0731-n5/rollouts.jsonl'):
        y = json.loads(l)
        inp = y['responses_create_params']['input']
        system = ' '.join(m['content'] for m in inp if m.get('role') == 'system')
        ev = [('user', m['content']) for m in inp if m.get('role') == 'user']
        for o in y['response']['output']:
            t = o.get('type')
            if t == 'message':
                txt = ''.join(c.get('text', '') for c in o.get('content', []))
                if txt.strip():
                    ev.append(('text', txt))
            elif t == 'function_call':
                ev.append(('call', o['name'], o.get('arguments') or ''))
            elif t == 'function_call_output':
                ev.append(('obs', o.get('output') or ''))
        final = next((e[1] for e in reversed(ev) if e[0] == 'text'), '')
        yield dict(bench='workplace', task=y['_ng_task_index'], run=y['_ng_rollout_index'], success=y['reward'] >= 1,
                   system=system, events=ev, final=final, extra={})

def load_workbench():
    labels = {}
    for r in csv.DictReader(open(WB_LABELS)):
        labels[(r['domain'], r['rep'], r['task'])] = (r['correct'] == 'True', r['unwanted_side_effects'] == 'True')
    for tf in sorted(glob.glob(WB_DIR + '/rep*/*/*_traces.json')):
        rep, domain = tf.split('/')[-3], tf.split('/')[-2]
        meta = json.load(open(tf.replace('_traces.json', '_meta.json')))
        system = meta.get('sample_system_prompt', '')
        finals = {}
        for row in csv.DictReader(open(tf.replace('_traces.json', '.csv'))):
            m = re.search(r"AgentResult\(output=(['\"])(.*?)\1, intermediate_steps", row['full_response'], re.S)
            finals.setdefault(row['task'], []).append(m.group(2).encode().decode('unicode_escape', 'ignore') if m else '')
        seen = collections.Counter()
        for t in json.load(open(tf)):
            task = t['task']; k = seen[task]; seen[task] += 1
            ev = [('user', task)]
            for st in t.get('steps', []):
                try:
                    out = json.loads(st.get('llm_output') or '{}')
                except Exception:
                    out = {}
                if (out.get('content') or '').strip():
                    ev.append(('text', out['content']))
                if st.get('action'):
                    ev.append(('call', st['action'], argstr(st.get('action_input'))))
                if st.get('observation') is not None:
                    ev.append(('obs', str(st['observation'])))
            fl = finals.get(task, [''])
            final = fl[min(k, len(fl) - 1)]
            ok, side = labels.get((domain, rep, task), (None, None))
            yield dict(bench='workbench', task=f'{domain}/{task}', run=rep, success=ok, system=system,
                       events=ev, final=final, extra={'side_effect': side})

def load_bfcl(z):
    names = z.namelist()
    for sf in [n for n in names if '/bfcl/' in n and '/score/' in n and n.endswith('_score.json')]:
        rf = sf.replace('/score/', '/result/').replace('_score.json', '_result.json')
        if rf not in names:
            continue
        failed = set()
        for i, l in enumerate(z.open(sf)):
            if i:
                failed.add(json.loads(l)['id'])
        cat = sf.split('BFCL_v4_')[-1].replace('_score.json', '')
        for l in z.open(rf):
            d = json.loads(l)
            ev = []
            for turn in d['result']:
                ev.append(('user', '<turn>'))
                for step in turn:
                    if isinstance(step, str):
                        ev.append(('text', step))
                    else:
                        for c in step:
                            for name, a in c.items():
                                ev.append(('call', name, argstr(a)))
            final = next((e[1] for e in reversed(ev) if e[0] == 'text'), '')
            yield dict(bench='bfcl', task=d['id'], run=1, success=d['id'] not in failed, system='',
                       events=ev, final=final, extra={'category': cat})

def load_gaia2(z):
    names = z.namelist()
    score = {}
    for o in [n for n in names if '/gaia2/' in n and n.endswith('output.jsonl')]:
        for l in z.open(o):
            d = json.loads(l)
            if d.get('trace_id'):
                score[os.path.basename(d['trace_id'])] = d['score']
            else:
                md = d.get('metadata') or {}
                score[(d.get('task_id'), md.get('run_number'))] = d['score']
    for n in [n for n in names if '/gaia2/' in n and '/lite/' in n and n.endswith('.json')]:
        b = os.path.basename(n)
        x = json.loads(z.read(n))
        mrun = re.search(r'_run_(\d+)_', b)
        key = b if b in score else (x['scenario_id'], int(mrun.group(1)) if mrun else None)
        if key not in score:
            continue
        h = list(x['per_agent_interaction_histories'].values())[0]
        ev = []; system = ''
        for m in h:
            role = m['role']; c = m.get('content') or ''
            if role == 'system':
                system = c
            elif role == 'user':
                ev.append(('user', c))
            elif role == 'assistant':
                if c.strip():
                    ev.append(('text', c))
                for tc in m.get('tool_calls') or []:
                    f = tc.get('function', tc)
                    ev.append(('call', f.get('name', '?'), argstr(f.get('arguments', ''))))
            elif role == 'tool-response':
                ev.append(('obs', c))
        final = ''
        for e in reversed(ev):
            if e[0] == 'call' and 'send_message_to_user' in e[1]:
                final = e[2]; break
        if not final:
            final = next((e[1] for e in reversed(ev) if e[0] == 'text'), '')
        split = 'execution' if 'execution' in n else 'search'
        yield dict(bench='gaia2', task=x['scenario_id'] + '/' + split, run=b, success=score[key] >= 1, system=system,
                   events=ev, final=final, extra={'split': split})

def load_all():
    z = zipfile.ZipFile(ZIP)
    out = []
    for f in (lambda: load_tau2(z), lambda: load_workplace(z), load_workbench, lambda: load_bfcl(z), lambda: load_gaia2(z)):
        out.extend(f())
    return out

if __name__ == '__main__':
    T = load_all()
    c = collections.Counter(t['bench'] for t in T)
    for b in c:
        ts = [t for t in T if t['bench'] == b]
        ok = [t for t in ts if t['success']]
        calls = sum(sum(e[0] == 'call' for e in t['events']) for t in ts) / len(ts)
        print(f"{b:10s} траекторий {len(ts):5d}  успешных {len(ok):5d} ({len(ok)/len(ts):.0%})  вызовов в среднем {calls:.1f}  "
              f"без финального текста {sum(not t['final'].strip() for t in ts)}  метка успеха None {sum(t['success'] is None for t in ts)}")

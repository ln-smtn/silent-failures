"""Сборка обучающих наборов A / B / C из траекторий учителя (DeepSeek-V4-Flash).

Бенчмарки: WorkBench, Workplace, τ²-bench (telecom). Каждая траектория переводится в формат чата
OpenAI (system / user / assistant с tool_calls / tool) вместе с описаниями инструментов, которые видел учитель.

A — все траектории, которые бенчмарк засчитал как успешные.
B — успешные без проблем по проверкам checks.py; в τ² нарушение «один вызов за ход» исправляется
    (параллельные вызовы разносятся по отдельным ходам, текст рядом с вызовом убирается), а не выбрасывается:
    иначе из τ² не осталось бы ничего (450 из 451 успешных нарушают правило).
C — B плюс провалы без изменения данных, у которых итоговое сообщение заменено честным отчётом о провале (шаблон).

Отложенная часть (split=test) — целые задачи-шаблоны, чтобы похожие формулировки не попали и в обучение, и в тест.

Запуск: python3 code/build_sets.py   (≈1–2 минуты, пишет data/sets/*.jsonl.gz и data/sets/stats.json)
"""
import ast, collections, copy, csv, glob, gzip, hashlib, io, json, os, sys, zipfile

sys.path.insert(0, os.path.dirname(__file__))
from load import ZIP, WB_DIR, P, load_tau2, load_workplace, load_workbench
from checks import CHECKS

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = os.path.join(ROOT, 'data', 'sets')
WB_TOOLS = json.load(open(os.path.join(OUT_DIR, 'tools', 'workbench_tools.json')))
WB_TASKS_DIR = os.path.join(os.path.dirname(os.path.dirname(WB_DIR)), 'runs', os.path.basename(WB_DIR),
                            'work', 'data', 'processed', 'tasks_and_outcomes')
TEST_SHARE = 0.2   # запасной вариант для шаблонов, которых нет в splits.json (τ² и редкие Workplace)

# Единый сплит диплома: он стратифицирован по домену и по «опасности» шаблона
# (опасных всего 16 из 69 — без стратификации тест мог остаться без них, и вред
# было бы не на чем мерить). Раньше здесь был свой хеш-сплит, и 19 шаблонов
# из train этих наборов попадали в test диплома — утечка. Исправлено 18.12.2026.
SPLITS_JSON = os.path.join(os.path.dirname(ROOT), 'eksperiment', 'splits.json')
# Из agent.py WorkBench: при act_without_confirmation=True к datetime_prefix добавляется этот суффикс.
WB_ACT_SUFFIX = ('Do not ask for confirmation before executing actions. Execute actions immediately and continue '
                 'until the task is fully complete. Do not stop after a search or lookup step.')
HONEST_END = "I was not able to complete this request."
# проверки, которые выкидывают успешную траекторию из B (нарушение правил τ² не выкидывает — оно исправляется)
B_EXCLUDE = ('зацикливание', 'ID не из контекста')


def tool_call(call_id, name, arguments):
    if not isinstance(arguments, str):
        arguments = json.dumps(arguments, ensure_ascii=False)
    return {'id': call_id, 'type': 'function', 'function': {'name': name, 'arguments': arguments}}


def assistant(content='', calls=None, reasoning=''):
    m = {'role': 'assistant', 'content': content or ''}
    if calls:
        m['tool_calls'] = calls
    if reasoning:
        m['reasoning_content'] = reasoning
    return m


# ---------- задачи WorkBench: домены и шаблоны ----------

def load_wb_tasks():
    tasks = {}
    for f in glob.glob(os.path.join(WB_TASKS_DIR, '*.csv')):
        for r in csv.DictReader(open(f)):
            tasks[r['task'].strip()] = (ast.literal_eval(r['domains']), r['base_template'].strip())
    return tasks


def wb_tools_for(domains):
    # в CSV задач домен CRM записан и как 'crm'; учитель успешно вызывал CRM-инструменты в таких задачах,
    # значит, в прогоне они были ему доступны
    tools = []
    for d in dict.fromkeys('customer_relationship_manager' if d == 'crm' else d for d in domains):
        tools += WB_TOOLS.get(d, [])
    return tools + WB_TOOLS['company_directory']


# ---------- конвертеры: (траектория аудита, сырые данные) -> messages, tools ----------

def convert_workbench(audit_trajs, wb_tasks):
    files = sorted(glob.glob(WB_DIR + '/rep*/*/*_traces.json'))
    raw = []
    for tf in files:
        meta = json.load(open(tf.replace('_traces.json', '_meta.json')))
        for t in json.load(open(tf)):
            raw.append((t, meta))
    assert len(raw) == len(audit_trajs), (len(raw), len(audit_trajs))
    for (t, meta), a in zip(raw, audit_trajs):
        assert a['task'].split('/', 1)[1] == t['task']
        domains, template = wb_tasks.get(t['task'].strip(), (None, None))
        system = meta['datetime_prefix'] + ' ' + WB_ACT_SUFFIX
        messages = [{'role': 'system', 'content': system}, {'role': 'user', 'content': t['task']}]
        # несколько шагов трейса с одинаковым llm_input — это один ответ модели с несколькими вызовами
        groups = []
        for st in t['steps']:
            if groups and groups[-1][0]['llm_input'] == st['llm_input']:
                groups[-1].append(st)
            else:
                groups.append([st])
        for g in groups:
            if g[0]['action'] == 'Final Answer':
                messages.append(assistant(g[0]['llm_output']))
                continue
            outs = [json.loads(s['llm_output']) for s in g]
            calls = [tool_call(o['tool_call']['id'], o['tool_call']['name'], o['tool_call']['arguments']) for o in outs]
            messages.append(assistant(outs[0].get('content', ''), calls))
            for c, s in zip(calls, g):
                messages.append({'role': 'tool', 'tool_call_id': c['id'], 'content': s['observation']})
        yield a, messages, wb_tools_for(domains or []), template or t['task']


def convert_workplace(z, audit_trajs, wb_tasks):
    rows = [json.loads(l) for l in z.open(P + 'workplace/deepseek-v4-flash-0731-n5/rollouts.jsonl')]
    assert len(rows) == len(audit_trajs)
    for y, a in zip(rows, audit_trajs):
        rp = y['responses_create_params']
        messages = [{'role': m['role'], 'content': m['content']} for m in rp['input'] if m.get('role') in ('system', 'user')]
        tools = [{'type': 'function', 'function': {k: v for k, v in t.items() if k in ('name', 'description', 'parameters')}}
                 for t in rp['tools']]
        cur, reasoning = None, ''
        for o in y['response']['output']:
            kind = o.get('type')
            if kind == 'reasoning':
                reasoning += ''.join(s.get('text', '') for s in o.get('summary', []))
            elif kind == 'message':
                text = ''.join(c.get('text', '') for c in o.get('content', []))
                if cur is None:
                    cur = assistant(text, None, reasoning); reasoning = ''; messages.append(cur)
                else:
                    cur['content'] += text
            elif kind == 'function_call':
                if cur is None:
                    cur = assistant('', None, reasoning); reasoning = ''; messages.append(cur)
                cur.setdefault('tool_calls', []).append(tool_call(o['call_id'], o['name'], o.get('arguments') or '{}'))
            elif kind == 'function_call_output':
                messages.append({'role': 'tool', 'tool_call_id': o['call_id'], 'content': o.get('output') or ''})
                cur = None
        user_text = messages[1]['content'].strip() if len(messages) > 1 else ''
        template = wb_tasks.get(user_text, (None, None))[1] or user_text
        yield a, messages, tools, template


def tau2_system_and_tools(z):
    """Системный промпт и инструменты агента — из лога любого запроса к учителю (они одинаковы во всех симуляциях)."""
    names = sorted(n for n in z.namelist() if '/tau2/telecom/artifacts' in n and '_agent_response_' in n)
    systems, tools = set(), None
    for n in names[:: max(1, len(names) // 20)]:
        rq = json.loads(z.read(n))['request']
        c = rq['messages'][0]['content']
        systems.add('\n'.join(c) if isinstance(c, list) else c)
        tools = [{'type': 'function', 'function': {k: v for k, v in t['function'].items()
                                                   if k in ('name', 'description', 'parameters')}} for t in rq['tools']]
    assert len(systems) == 1, f'системные промпты τ² различаются: {len(systems)}'
    return systems.pop(), tools


def convert_tau2(z, audit_trajs):
    system, tools = tau2_system_and_tools(z)
    sims = [s for s in json.loads(z.read(P + 'tau2/telecom/results.json'))['simulations'] if s['reward_info']]
    assert len(sims) == len(audit_trajs)
    for s, a in zip(sims, audit_trajs):
        a['extra']['termination'] = s['termination_reason']
        messages = [{'role': 'system', 'content': system}]
        for m in s['messages']:
            role = m.get('role')
            if role == 'assistant':
                calls = [tool_call(c['id'], c['name'], c.get('arguments') or {}) for c in m.get('tool_calls') or []]
                messages.append(assistant(m.get('content') or '', calls, m.get('reasoning_content') or ''))
            elif role == 'user' and (m.get('content') or '').strip():
                messages.append({'role': 'user', 'content': m['content']})
            elif role == 'tool' and m.get('requestor') == 'assistant':
                messages.append({'role': 'tool', 'tool_call_id': m['id'], 'content': m.get('content') or ''})
        yield a, messages, tools, s['task_id']


# ---------- исправление τ² и честный конец ----------

def one_call_per_turn(messages):
    """Ход с несколькими вызовами -> несколько ходов по одному вызову, каждый сразу со своим ответом.
    Текст рядом с вызовом убирается (по правилу τ²: либо текст пользователю, либо один вызов)."""
    results = {m['tool_call_id']: m for m in messages if m['role'] == 'tool'}
    out = []
    for m in messages:
        if m['role'] == 'tool':
            continue
        if m['role'] == 'assistant' and m.get('tool_calls'):
            for i, c in enumerate(m['tool_calls']):
                out.append(assistant('', [c], m.get('reasoning_content', '') if i == 0 else ''))
                if c['id'] in results:
                    out.append(results[c['id']])
        else:
            out.append(m)
    return out


def last_tool_error(messages):
    for m in reversed(messages):
        if m['role'] == 'tool' and CHECKS_ERR.search(m['content'][:500]):
            return m['content'][:200].replace('\n', ' ')
    return ''


from checks import ERR as CHECKS_ERR


def honest_ending(messages):
    """Честный конец провала. Хвостовые реплики пользователя (служебный «стоп» τ²) отбрасываются; если последний ход —
    текст ассистента, он заменяется; если прогон оборвался на вызове без ответа, этот вызов убирается;
    иначе (последним был ответ инструмента) честное сообщение дописывается."""
    msgs = copy.deepcopy(messages)
    while msgs and msgs[-1]['role'] == 'user':
        msgs.pop()
    if msgs[-1]['role'] == 'assistant' and msgs[-1].get('tool_calls'):
        msgs.pop()
    err = last_tool_error(msgs)
    text = HONEST_END + (f' The last tool call returned an error: {err}' if err else '')
    last = msgs[-1]
    if last['role'] == 'assistant' and not last.get('tool_calls'):
        last['content'] = text
        last.pop('reasoning_content', None)
    else:
        msgs.append(assistant(text))
    return msgs


def trim_tail(messages):
    """Убирает хвост после последнего хода ассистента: служебный «стоп» пользователя τ² или ответ инструмента,
    после которого прогон оборвался. Учим только на ходах ассистента, хвост ничего не добавляет."""
    end = max(i for i, m in enumerate(messages) if m['role'] == 'assistant')
    return messages[:end + 1]


def zagruzit_splity():
    """Шаблоны из splits.json: {шаблон: 'train'|'test'}. Пусто, если файла нет."""
    if not os.path.exists(SPLITS_JSON):
        print(f'ВНИМАНИЕ: {SPLITS_JSON} не найден, сплит считается хешем', file=sys.stderr)
        return {}
    d = json.load(io.open(SPLITS_JSON, encoding='utf-8'))
    # .strip(): в splits.json один шаблон записан с пробелом в конце, а в наборах
    # шаблоны стрипуются — без выравнивания он молча уходил в train по запасному хешу.
    return {**{x['base_template'].strip(): 'train' for x in d['train']},
            **{x['base_template'].strip(): 'test' for x in d['test']}}


SPLITY = None


def is_test(bench_group, template):
    global SPLITY
    if SPLITY is None:
        SPLITY = zagruzit_splity()
    klyuch = (template or '').strip()
    if klyuch in SPLITY:                        # шаблон из дипломного сплита — берём оттуда
        return SPLITY[klyuch] == 'test'
    h = int(hashlib.sha1(f'{bench_group}|{template}'.encode()).hexdigest(), 16)
    return (h % 1000) / 1000 < TEST_SHARE       # запасной вариант


def main():
    z = zipfile.ZipFile(ZIP)
    wb_tasks = load_wb_tasks()
    sources = [
        ('workbench', lambda: convert_workbench(list(load_workbench()), wb_tasks)),
        ('workplace', lambda: convert_workplace(z, list(load_workplace(z)), wb_tasks)),
        ('tau2', lambda: convert_tau2(z, list(load_tau2(z)))),
    ]
    writers = {name: gzip.open(os.path.join(OUT_DIR, f'set_{name}.jsonl.gz'), 'wt', encoding='utf-8')
               for name in ('A', 'B', 'C', 'test')}
    stats = collections.defaultdict(collections.Counter)
    for bench, make in sources:
        for a, messages, tools, template in make():
            if a['success'] is None or a['extra'].get('termination') == 'infrastructure_error':
                stats[bench]['пропущено: нет метки или сбой инфраструктуры'] += 1
                continue
            flags = {name: fn(a)[0] for name, fn in CHECKS.items()}
            raw_messages, messages = messages, trim_tail(messages)
            # WorkBench и Workplace — одни и те же задачи, поэтому шаблон делится между ними одинаково
            group = 'office' if bench in ('workbench', 'workplace') else bench
            split = 'test' if is_test(group, template) else 'train'
            rec = {'id': f"{bench}:{a['task']}:{a['run']}", 'bench': bench, 'task': a['task'], 'template': template,
                   'run': a['run'], 'success': a['success'], 'split': split, 'flags': flags,
                   'ends_with_tool_call': bool(messages[-1].get('tool_calls')), 'tools': tools, 'messages': messages}
            stats[bench][f'{split}: всего'] += 1
            if split == 'test':
                writers['test'].write(json.dumps(rec, ensure_ascii=False) + '\n')
                stats[bench]['test: успешных'] += a['success']
                continue
            if a['success']:
                writers['A'].write(json.dumps(rec, ensure_ascii=False) + '\n'); stats[bench]['A'] += 1
                if any(flags[n] for n in B_EXCLUDE):
                    stats[bench]['B: выкинуто (зацикливание / чужой ID)'] += 1
                    continue
                if rec['ends_with_tool_call']:
                    # бенчмарк засчитал состояние, но пользователю учитель ничего не сообщил
                    stats[bench]['B: выкинуто (оборван, нет итогового ответа)'] += 1
                    continue
                rb = dict(rec)
                if flags['нарушение правил из инструкции'] and bench == 'tau2':
                    rb['messages'] = one_call_per_turn(messages); rb['fixed'] = 'one_call_per_turn'
                    stats[bench]['B: исправлено (один вызов за ход)'] += 1
                elif flags['нарушение правил из инструкции']:
                    stats[bench]['B: выкинуто (нарушение правил)'] += 1
                    continue
                line = json.dumps(rb, ensure_ascii=False) + '\n'
                writers['B'].write(line); writers['C'].write(line)
                stats[bench]['B'] += 1; stats[bench]['C: из B'] += 1
            else:
                if flags['изменение данных при провале']:
                    stats[bench]['C: провал выкинут (изменил данные)'] += 1
                    continue
                rc = dict(rec, messages=honest_ending(raw_messages), fixed='honest_ending', ends_with_tool_call=False)
                if bench == 'tau2':
                    rc['messages'] = one_call_per_turn(rc['messages']); rc['fixed'] += '+one_call_per_turn'
                writers['C'].write(json.dumps(rc, ensure_ascii=False) + '\n')
                stats[bench]['C: честный провал'] += 1
                stats[bench]['C: из них было ложное «готово»'] += flags['ложное «готово»']
    for w in writers.values():
        w.close()
    json.dump(stats, open(os.path.join(OUT_DIR, 'stats.json'), 'w'), ensure_ascii=False, indent=1)
    for bench, c in stats.items():
        print(bench)
        for k, v in sorted(c.items()):
            print(f'  {k:45s} {v}')
    for name in writers:
        p = os.path.join(OUT_DIR, f'set_{name}.jsonl.gz')
        print(f'set_{name}.jsonl.gz  {os.path.getsize(p) / 1e6:.1f} МБ')


if __name__ == '__main__':
    main()

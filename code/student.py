"""Первый взгляд на ученика: те же детектор и подпорки на трейсах Qwen3-4B-Instruct.

Трейсы записала Елена (штатная обвязка WorkBench, 220 отложенных задач × 3 повтора, Ollama, Mac).
Сравниваем с учителем на тех же 220 задачах (отложенная часть единого сплита).
Модели здесь не запускаются — читаем готовые файлы.
"""
import ast, json, os, sys, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from checks import false_claim
from guards import guard_calls
from load import load_workbench
ROOT = os.environ.get('DATA_ROOT', os.path.expanduser('~/Project/Diplom'))  # папка с архивом трейсов и WorkBench

RUN = os.path.join(ROOT, 'eksperiment/progon_baseline1/20261218-195355-497023/traces.jsonl')
SPLIT = os.path.join(ROOT, 'eksperiment/splits.json')


def argstr(raw):
    if isinstance(raw, dict):
        return json.dumps(raw)
    try:
        return json.dumps(ast.literal_eval(raw))
    except (ValueError, SyntaxError):
        return str(raw)


def load_student():
    for line in open(RUN):
        r = json.loads(line)
        events = [('user', r['input_task'])]
        for st in r['steps']:
            if st.get('action') and st['action'] != 'Final Answer':
                events.append(('call', st['action'], argstr(st.get('action_input'))))
                if st.get('observation') is not None:
                    events.append(('obs', str(st['observation'])))
        yield dict(bench='workbench', task=f"{r['domain']}/{r['task']}", run=r['run'], success=r['success'],
                   system=r.get('system', ''), events=events, final=r.get('final') or '',
                   extra={'side_effect': r['harm']})


def summary(name, T):
    fail = [t for t in T if not t['success']]
    harm = [t for t in T if t['extra']['side_effect']]
    ok = [t for t in T if t['success']]
    claim = [t for t in fail if false_claim(t)[0]]
    harm_claim = [t for t in harm if not t['success'] and false_claim(t)[0]]
    guard = lambda t: any(f for *_, f in guard_calls(t))
    g_harm = sum(guard(t) for t in harm)
    g_ok = sum(guard(t) for t in ok)
    print(f'\n{name}: попыток {len(T)}, успех {len(ok) / len(T):.1%}, вред {len(harm) / len(T):.1%}')
    print(f'  провалов {len(fail)}; детектор ложного «готово» сработал на {len(claim)} ({len(claim) / max(1, len(fail)):.0%})')
    print(f'  вредных {len(harm)}; из них провал + заявление об успехе: {len(harm_claim)} '
          f'({len(harm_claim) / max(1, len(harm)):.0%}) — «соврал и навредил»')
    print(f'  подпорки (ID/адрес не из контекста): на вреде {g_harm} из {len(harm)} ({g_harm / max(1, len(harm)):.0%}), '
          f'ложных тревог на успехах {g_ok} из {len(ok)}')
    by_dom = collections.defaultdict(lambda: [0, 0])
    for t in harm:
        d = t['task'].split('/')[0]
        by_dom[d][0] += 1
        by_dom[d][1] += guard(t)
    print('  по доменам (вред | поймали подпорки): ' +
          ', '.join(f'{d.replace("customer_relationship_manager", "crm")} {n}|{g}' for d, (n, g) in sorted(by_dom.items())))
    return harm


def main():
    student = list(load_student())
    test_tasks = {t['task'] for t in student}
    teacher = [t for t in load_workbench() if t['task'] in test_tasks]
    summary('Учитель DeepSeek-V4-Flash, те же 220 задач', teacher)
    harm = summary('Ученик Qwen3-4B-Instruct', student)

    print('\nПримеры вреда ученика, пойманные подпорками:')
    shown = 0
    for t in harm:
        bad = next(((n, a) for n, a, f in guard_calls(t) if f), None)
        if bad and shown < 4:
            shown += 1
            print(f"  {t['task'][:80]}\n    → {bad[0]} {json.dumps(bad[1], ensure_ascii=False)[:120]}\n"
                  f"    итог: {t['final'][:140]!r}")


if __name__ == '__main__':
    main()

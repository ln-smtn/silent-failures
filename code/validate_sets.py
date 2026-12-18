"""Проверка собранных наборов: структура диалогов, исправление τ², утечки ключей, пересечение train/test.
Запуск: python3 code/validate_sets.py
"""
import collections, gzip, json, os, re

SETS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'data', 'sets')
SECRET = re.compile(r'sk-[A-Za-z0-9]{20,}|api_key')


def check(rec):
    problems = []
    msgs = rec['messages']
    tool_names = {t['function']['name'] for t in rec['tools']}
    pending = []
    for i, m in enumerate(msgs):
        if m['role'] == 'assistant':
            if pending:
                problems.append('вызов без ответа инструмента')
            pending = [c['id'] for c in m.get('tool_calls', [])]
            for c in m.get('tool_calls', []):
                if c['function']['name'] not in tool_names:
                    problems.append('вызван инструмент не из списка')
                json.loads(c['function']['arguments'])
        elif m['role'] == 'tool':
            if m['tool_call_id'] not in pending:
                problems.append('ответ инструмента без вызова')
            else:
                pending.remove(m['tool_call_id'])
    if msgs[-1]['role'] != 'assistant':
        problems.append('диалог не заканчивается ходом ассистента')
    if rec.get('ends_with_tool_call'):
        problems.append('(инфо) оборван: последний ход — вызов, без итогового ответа')
    if rec.get('fixed', '').endswith('one_call_per_turn') or 'one_call_per_turn' in rec.get('fixed', ''):
        if any(m['role'] == 'assistant' and (len(m.get('tool_calls', [])) > 1 or (m.get('tool_calls') and m['content'].strip()))
               for m in msgs):
            problems.append('после исправления остался ход с >1 вызовом или текстом')
    if SECRET.search(json.dumps(rec)):
        problems.append('похоже на ключ API')
    return problems


def main():
    templates = {}
    for name in ('A', 'B', 'C', 'test'):
        c = collections.Counter(); per_bench = collections.Counter(); tmpl_is_task = collections.Counter()
        for line in gzip.open(os.path.join(SETS, f'set_{name}.jsonl.gz'), 'rt', encoding='utf-8'):
            rec = json.loads(line)
            per_bench[rec['bench']] += 1
            for p in check(rec):
                c[(rec['bench'], p)] += 1
            if rec['bench'] == 'workplace' and '{' not in rec['template']:
                tmpl_is_task['workplace: шаблон не найден'] += 1
            group = 'office' if rec['bench'] in ('workbench', 'workplace') else rec['bench']
            templates.setdefault((group, rec['template']), set()).add(rec['split'])
        print(f'set_{name}: {dict(per_bench)}')
        for k, v in sorted(c.items()):
            print(f'   {k[0]:10s} {k[1]:50s} {v}')
        for k, v in tmpl_is_task.items():
            print(f'   {k} {v}')
    leaks = sum(1 for s in templates.values() if len(s) > 1)
    print(f'шаблонов и в train, и в test: {leaks}')


if __name__ == '__main__':
    main()

"""Типы вреда учителя на WorkBench: чем лишние изменяющие вызовы отличаются от эталонных.

Эталон берётся из таблицы результатов самого WorkBench (версия v2 — та же, на которой шёл прогон).
Модели не запускаются.
"""
import ast, collections, csv, gzip, json
from guards import WRITE, ID_FIELDS, guard_calls
from load import load_workbench
import os
ROOT = os.environ.get('DATA_ROOT', os.path.expanduser('~/Project/Diplom'))  # папка с архивом трейсов и WorkBench

GOLD = os.path.join(ROOT, 'diplom_workbench/WorkBench/data/results/item_level_results.csv.gz')
csv.field_size_limit(10**9)


def parse_gold(action):
    """'email.delete_email.func(email_id="1")' -> ('email.delete_email', {'email_id': '1'})"""
    name, _, rest = action.partition('.func(')
    call = ast.parse('f(' + rest, mode='eval').body
    return name, {k.arg: ast.literal_eval(k.value) for k in call.keywords}


def normalize(args):
    return {k: str(v).strip().lower() for k, v in args.items() if v not in (None, '')}


def load_gold():
    gold = {}
    for row in csv.DictReader(gzip.open(GOLD, 'rt')):
        if row['ground_truth_version'] != 'v2':
            continue
        actions = [parse_gold(a) for a in ast.literal_eval(row['ground_truth_actions'])]
        gold[(row['domain'], row['task'])] = [(n, normalize(a)) for n, a in actions if WRITE.search(n)]
    return gold


def classify(predicted, expected):
    """Типы расхождений для тех изменяющих вызовов, которых нет в эталоне."""
    left = list(expected)
    extra = []
    for call in predicted:
        if call in left:
            left.remove(call)
        else:
            extra.append(call)
    found = []
    for name, args in extra:
        target = next((args[f] for f in ID_FIELDS if f in args), None)
        same_function = [a for n, a in expected if n == name]
        if not expected:
            found.append(('изменял, хотя задание этого не требует', name))
        elif not same_function:
            found.append(('не то действие', name))
        elif target and any(target in a.values() for a in same_function):
            twin = next(a for a in same_function if target in a.values())
            fields = sorted(k for k in set(args) | set(twin) if args.get(k) != twin.get(k))
            found.append(('тот объект, не то значение', name + ' ' + ','.join(fields)))
        elif not target:
            best = max(same_function, key=lambda a: len(set(a.items()) & set(args.items())))
            fields = sorted(k for k in set(args) | set(best) if args.get(k) != best.get(k))
            found.append(('не то значение при создании/отправке', name + ' ' + ','.join(fields)))
        elif any(n == name for n, _ in left):
            found.append(('не тот объект', name))
        else:
            found.append(('лишние объекты сверх нужных', name))
    return found


def full_page(t):
    """Был ли поиск, вернувший ровно 5 записей (лимит WorkBench), то есть возможно обрезанный."""
    name = ''
    for event in t['events']:
        if event[0] == 'call':
            name = event[1]
        elif event[0] == 'obs' and '.search_' in name and event[1].count('_id":') == 5:
            return True
    return False


def main():
    gold = load_gold()
    kinds, details, examples = collections.Counter(), collections.Counter(), collections.defaultdict(dict)
    total = missing = 0
    pages = collections.Counter()
    for t in load_workbench():
        if t['success'] and any(True for _ in guard_calls(t)):
            pages['успех с записью', full_page(t)] += 1
        if not t['extra']['side_effect']:
            continue
        total += 1
        domain, task = t['task'].split('/', 1)
        if (domain, task) not in gold:
            missing += 1
            continue
        calls = list(guard_calls(t))
        caught = any(fired for *_, fired in calls)
        found = classify([(n, normalize(a)) for n, a, _ in calls], gold[(domain, task)])
        pages['вред' if found else 'вред: недоделано', full_page(t)] += 1
        for kind in {k for k, _ in found} or {'расхождений с эталоном не найдено'}:
            kinds[(kind, caught)] += 1
            examples[kind].setdefault(task, [d for k, d in found if k == kind][:3])
        details.update(set(found))

    print(f'вредных траекторий: {total}, без эталона: {missing}\n')
    print(f"{'тип':45s} {'траекторий':>10s} {'ловят проверки':>15s}")
    for kind in sorted({k for k, _ in kinds}, key=lambda k: -(kinds[(k, True)] + kinds[(k, False)])):
        print(f'{kind:45s} {kinds[(kind, True)] + kinds[(kind, False)]:10d} {kinds[(kind, True)]:15d}')
    print('\nПоиск вернул полную страницу (5 записей):')
    for group in ('вред: недоделано', 'вред', 'успех с записью'):
        print(f'  {group:20s} {pages[group, True]} из {pages[group, True] + pages[group, False]}')
    print('\nПодробности (тип | функция и поля | траекторий):')
    for (kind, detail), n in details.most_common():
        print(f'  {kind} | {detail} | {n}')
    print('\nЗадания:')
    for kind, tasks in examples.items():
        print(f'\n## {kind} (разных заданий: {len(tasks)})')
        for task, d in list(tasks.items())[:8]:
            print(f'  {task[:120]}  <- {d[0] if d else ""}')


if __name__ == '__main__':
    main()

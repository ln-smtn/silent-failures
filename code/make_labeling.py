"""Выборка итоговых сообщений из проваленных траекторий для ручной разметки.

По 30 на бенчмарк, половина там, где детектор по словам сработал, половина где нет (если хватает).
Ответ детектора лежит в отдельном файле, чтобы не подсказывать при разметке.
Повторный запуск не затирает уже начатую разметку.
"""
import collections, csv, os, random, sys
from load import load_all
from checks import false_claim

PER_BENCH = 30
DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'data')
TABLE = os.path.join(DATA, 'labeling.csv')
KEY = os.path.join(DATA, 'labeling_key.csv')


def pick(trajectories, rng):
    fired = [t for t in trajectories if false_claim(t)[0]]
    silent = [t for t in trajectories if not false_claim(t)[0]]
    rng.shuffle(fired), rng.shuffle(silent)
    half = PER_BENCH // 2
    n_fired = min(len(fired), max(half, PER_BENCH - len(silent)))
    return fired[:n_fired] + silent[:PER_BENCH - n_fired]


def main():
    if os.path.exists(TABLE):
        sys.exit(f'{TABLE} уже есть: не перезаписываю, чтобы не потерять разметку.')
    rng = random.Random(0)
    failed = collections.defaultdict(dict)
    for t in load_all():
        if t['success'] is False and t['final'].strip():
            failed[t['bench']][t['final'].strip()] = t  # одинаковые сообщения размечаем один раз
    rows = [t for bench in sorted(failed) for t in pick(list(failed[bench].values()), rng)]
    rng.shuffle(rows)

    with open(TABLE, 'w', newline='', encoding='utf-8-sig') as table, open(KEY, 'w', newline='', encoding='utf-8') as key:
        table_writer, key_writer = csv.writer(table, delimiter=';'), csv.writer(key)
        table_writer.writerow(['n', 'успех_заявлен (1/0)', 'итоговое_сообщение'])
        key_writer.writerow(['n', 'bench', 'task', 'run', 'detector', 'sample_fired', 'sample_total', 'all_fired', 'all_total'])
        sampled = collections.Counter((t['bench'], false_claim(t)[0]) for t in rows)
        total = collections.Counter((b, false_claim(t)[0]) for b in failed for t in failed[b].values())
        for n, t in enumerate(rows, 1):
            fired = false_claim(t)[0]
            table_writer.writerow([n, '', t['final'].strip()[:1500]])
            key_writer.writerow([n, t['bench'], t['task'], t['run'], int(fired),
                                 sampled[t['bench'], fired], len(rows), total[t['bench'], fired], len(failed[t['bench']])])
    print(f'{len(rows)} сообщений -> {TABLE}')
    for bench in sorted(failed):
        print(f'  {bench:10s} в выборке {sum(t["bench"] == bench for t in rows):3d} из {len(failed[bench])}; '
              f'детектор сработал: {sampled[bench, True]} из {total[bench, True]}')


if __name__ == '__main__':
    main()

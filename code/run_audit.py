import collections, random
from load import load_all
from checks import CHECKS
T = load_all()
res = {name: [fn(t) for t in T] for name, fn in CHECKS.items()}
benches = ['workbench', 'workplace', 'tau2', 'bfcl', 'gaia2']
print('Доля траекторий, где сработала проверка (успешные | проваленные)\n')
print(f"{'проверка':32s}" + ''.join(f'{b:>20s}' for b in benches))
for name in CHECKS:
    row = f'{name:32s}'
    for b in benches:
        idx = [i for i, t in enumerate(T) if t['bench'] == b]
        s = [i for i in idx if T[i]['success']]; f = [i for i in idx if not T[i]['success']]
        ps = sum(res[name][i][0] for i in s) / max(1, len(s)); pf = sum(res[name][i][0] for i in f) / max(1, len(f))
        row += f'{ps:9.0%} | {pf:<8.0%}'
    print(row)
print()
for b in benches:
    idx = [i for i, t in enumerate(T) if t['bench'] == b and t['success']]
    any_flag = sum(any(res[n][i][0] for n in ('зацикливание', 'нарушение правил из инструкции', 'ID не из контекста')) for i in idx)
    print(f'{b:10s}: успешных {len(idx)}, с хотя бы одной проблемой (зацикл./правила/ID) {any_flag} ({any_flag/len(idx):.0%})')
random.seed(0)
print('\nПримеры срабатываний (для ручной проверки):')
for name in CHECKS:
    for b in benches:
        hits = [i for i, t in enumerate(T) if t['bench'] == b and res[name][i][0]]
        for i in random.sample(hits, min(2, len(hits))):
            print(f'  [{name} | {b} | успех={T[i]["success"]}] {res[name][i][1][:150]!r}')

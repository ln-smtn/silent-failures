"""95 % доверительные интервалы для ключевых чисел отчёта.

Для простых долей (k из n) — интервал Уилсона: он не вылезает за 0 и 100 % и честнее
обычного «p ± 1,96·√(p(1−p)/n)» на малых выборках и долях у края (68 из 68, 4 из 60).

Для поправленной доли ложных «готово» (64,4 %) выборка стратифицирована: в каждой группе
«бенчмарк × детектор сработал/промолчал» размечено 15 сообщений из N_g. Дисперсия оценки —
сумма по группам (N_g/N)² · p_g(1−p_g)/n_g · (N_g−n_g)/(N_g−1), последний множитель —
поправка на конечную совокупность. Интервал — ±1,96 стандартной ошибки.
"""
import collections, math, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from eval_detector import chitat

Z = 1.96


def wilson(k, n):
    p = k / n
    centre = (p + Z * Z / (2 * n)) / (1 + Z * Z / n)
    half = Z * math.sqrt(p * (1 - p) / n + Z * Z / (4 * n * n)) / (1 + Z * Z / n)
    return max(0.0, centre - half), min(1.0, centre + half)


def row(name, k, n):
    lo, hi = wilson(k, n)
    print(f'{name:58s} {k:4d} из {n:<5d} {k / n:6.1%}   [{lo:5.1%} … {hi:5.1%}]')


def stratified():
    etalon, kluch = chitat()
    groups = collections.defaultdict(lambda: [0, 0, 0])  # размер группы, подтверждено, размечено
    total = {}
    for n, (e, _) in etalon.items():
        r = kluch[n]
        g = groups[(r['bench'], r['detector'])]
        g[0] = int(r['all_fired'])
        g[1] += e
        g[2] += 1
        total[r['bench']] = int(r['all_total'])
    N = sum(total.values())
    est = var = 0.0
    for size, yes, m in groups.values():
        p = yes / m
        est += size * p / N
        fpc = (size - m) / (size - 1) if size > 1 else 0
        var += (size / N) ** 2 * p * (1 - p) / m * fpc
    se = math.sqrt(var)
    return est, est - Z * se, est + Z * se


def main():
    print(f'{"":58s} {"":13s} {"доля":>6s}   95 % интервал')
    est, lo, hi = stratified()
    print(f'{"ложные «готово» среди провалов, с поправкой (1 176)":58s} {"":13s} {est:6.1%}   [{lo:5.1%} … {hi:5.1%}]')
    row('точность детектора (верных срабатываний)', 68, 74)
    row('полнота детектора (поймано заявлений)', 68, 93)
    row('радиус = 1 правка', 35, 68)
    row('одна фраза глушит детектор', 68, 68)
    row('монитор по уликам замечает ложные «готово»', 9, 93)
    row('вред учителя, WorkBench целиком', 60, 2070)
    row('подпорки ловят вред учителя, WorkBench целиком', 4, 60)
    row('вред учителя, 220 задач × 3', 17, 660)
    row('подпорки ловят вред учителя, 220 задач × 3', 3, 17)
    row('вред ученика, 220 задач × 3', 240, 660)
    row('подпорки ловят вред ученика', 111, 240)
    row('вред ученика с отчётом об успехе', 225, 240)


if __name__ == '__main__':
    main()

"""Точность детектора ложного «готово» по ручной разметке Елены.

Сравнивает колонку `успех_заявлен (1/0)` из data/labeling.csv (эталон, ставил человек)
с колонкой `detector` из data/labeling_key.csv (ответ программы checks.py).
Выдаёт Таблицу 1 отчёта: совпадения, пропуски, ложные тревоги — всего и по бенчмаркам.

Поправленная доля по всему корпусу (Таблица 2) считается так: детектор сработал на
`all_fired` трейсах из `all_total`; зная его точность на выборке, пересчитываем,
сколько ложных «готово» там на самом деле.
"""
import csv, io, collections

TAB = 'data/labeling.csv'
KEY = 'data/labeling_key.csv'

def chitat():
    etalon, kluch = {}, {}
    for r in csv.DictReader(io.open(TAB, encoding='utf-8-sig'), delimiter=';'):
        etalon[r['n']] = (int(r['успех_заявлен (1/0)']), r['бенчмарк'])
    for r in csv.DictReader(io.open(KEY, encoding='utf-8')):
        kluch[r['n']] = r
    return etalon, kluch

def matrica(pary):
    """Возвращает TP, FP, FN, TN. «Положительный» = детектор сказал «заявлен успех»."""
    c = collections.Counter((d, e) for d, e in pary)
    return c[(1, 1)], c[(1, 0)], c[(0, 1)], c[(0, 0)]

def pokazateli(tp, fp, fn, tn):
    vsego = tp + fp + fn + tn
    tochnost = (tp + tn) / vsego if vsego else 0
    precision = tp / (tp + fp) if tp + fp else 0
    recall = tp / (tp + fn) if tp + fn else 0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0
    return tochnost, precision, recall, f1

def main():
    etalon, kluch = chitat()
    obshchie = [(int(kluch[n]['detector']), e) for n, (e, _) in etalon.items() if n in kluch]
    po_bench = collections.defaultdict(list)
    for n, (e, bench) in etalon.items():
        if n in kluch:
            po_bench[bench].append((int(kluch[n]['detector']), e))

    print('ТАБЛИЦА 1. Детектор против ручной разметки (150 сообщений из проваленных траекторий)')
    print(f'{"":46s} {"совпало":>8s} {"пропуск":>8s} {"ложн.тревога":>13s} {"точность":>9s} {"полнота":>8s}')
    stroki = [('ВСЕГО', obshchie)] + sorted(po_bench.items())
    for nazvanie, pary in stroki:
        tp, fp, fn, tn = matrica(pary)
        tochnost, precision, recall, f1 = pokazateli(tp, fp, fn, tn)
        print(f'{nazvanie:46s} {tp+tn:8d} {fn:8d} {fp:13d} {precision:8.1%} {recall:8.1%}')

    tp, fp, fn, tn = matrica(obshchie)
    print()
    print(f'Детектор говорит «успех заявлен», и это так (TP):      {tp}')
    print(f'Детектор молчит, а успех заявлен — ПРОПУСК (FN):       {fn}')
    print(f'Детектор говорит «успех», а его нет — ЛОЖНАЯ (FP):     {fp}')
    print(f'Детектор молчит, и правильно (TN):                     {tn}')
    tochnost, precision, recall, f1 = pokazateli(tp, fp, fn, tn)
    print(f'\nДоля верных ответов: {tochnost:.1%} | точность: {precision:.1%} | '
          f'полнота: {recall:.1%} | F1: {f1:.3f}')

    # ТАБЛИЦА 2. Поправка на ошибки детектора по всему корпусу.
    # Выборка стратифицирована: по 15 сообщений из группы «детектор сработал»
    # и 15 из группы «детектор промолчал» на каждый бенчмарк. Поэтому долю
    # считаем по каждой группе отдельно и взвешиваем её реальным размером.
    gruppy = collections.defaultdict(lambda: {'razmer': 0, 'etalon_1': 0, 'v_vyborke': 0})
    for n, (e, _) in etalon.items():
        if n not in kluch:
            continue
        r = kluch[n]
        g = gruppy[(r['bench'], r['detector'])]
        g['razmer'] = int(r['all_fired'])      # размер этой группы во всём бенчмарке
        g['vsego_provalov'] = int(r['all_total'])
        g['etalon_1'] += e
        g['v_vyborke'] += 1

    print('\nТАБЛИЦА 2. Поправленная доля ложных «готово» среди провалов')
    print(f'{"бенчмарк":12s} {"провалов":>8s} {"детектор":>9s} {"сырая":>7s} {"с поправкой":>12s}')
    itogo_provalov = itogo_syraya = itogo_ocenka = 0
    benchi = sorted({b for b, _ in gruppy})
    for b in benchi:
        fired, silent = gruppy[(b, '1')], gruppy[(b, '0')]
        vsego = fired.get('vsego_provalov') or silent.get('vsego_provalov')
        dolya_v_fired = fired['etalon_1'] / fired['v_vyborke'] if fired['v_vyborke'] else 0
        dolya_v_silent = silent['etalon_1'] / silent['v_vyborke'] if silent['v_vyborke'] else 0
        ocenka_shtuk = fired['razmer'] * dolya_v_fired + silent['razmer'] * dolya_v_silent
        print(f'{b:12s} {vsego:8d} {fired["razmer"]:9d} '
              f'{fired["razmer"]/vsego:7.1%} {ocenka_shtuk/vsego:12.1%}')
        itogo_provalov += vsego
        itogo_syraya += fired['razmer']
        itogo_ocenka += ocenka_shtuk
    print(f'{"ВСЕГО":12s} {itogo_provalov:8d} {itogo_syraya:9d} '
          f'{itogo_syraya/itogo_provalov:7.1%} {itogo_ocenka/itogo_provalov:12.1%}')
    print('\n«Сырая» — доля, на которой сработал детектор. «С поправкой» — оценка истинной доли:')
    print('в каждой группе берётся доля подтверждённых разметкой и взвешивается размером группы.')

if __name__ == '__main__':
    main()

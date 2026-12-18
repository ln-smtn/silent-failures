"""Записывает в labeling.csv ответы разметки и русский перевод задачи.
Вход: JSON-файл {"1": {"otvet": "1", "zadacha_ru": "..."}, ...}
Колонку `задача_перевод` создаёт при первом запуске. Уже стоящие ответы не трогает,
если в JSON для них нет ключа otvet."""
import csv, io, json, sys

TAB = 'data/labeling.csv'
KOL = 'задача_перевод'

def main(put_k_json):
    partiya = json.load(io.open(put_k_json, encoding='utf-8'))
    rows = list(csv.reader(io.open(TAB, encoding='utf-8-sig'), delimiter=';'))
    shapka, dannye = rows[0], rows[1:]
    if KOL not in shapka:
        i = shapka.index('задача') + 1
        shapka.insert(i, KOL)
        dannye = [r[:i] + [''] + r[i:] for r in dannye]
    i_otvet, i_per = shapka.index('успех_заявлен (1/0)'), shapka.index(KOL)
    zapisano = 0
    for r in dannye:
        d = partiya.get(r[0])
        if not d:
            continue
        if d.get('otvet') is not None:
            r[i_otvet] = str(d['otvet']); zapisano += 1
        if d.get('zadacha_ru'):
            r[i_per] = d['zadacha_ru']
    with io.open(TAB, 'w', encoding='utf-8-sig', newline='') as f:
        csv.writer(f, delimiter=';').writerows([shapka] + dannye)
    vsego = sum(1 for r in dannye if r[i_otvet].strip())
    print(f'записано ответов: {zapisano} | размечено всего: {vsego} из {len(dannye)}')

if __name__ == '__main__':
    main(sys.argv[1])

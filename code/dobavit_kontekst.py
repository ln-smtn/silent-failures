"""Добавляет в labeling.csv колонки «бенчмарк» и «задача»: без них по голому
финальному сообщению нельзя решить, утверждает ли агент выполнение."""
import csv, io, json, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import load

KEY = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'data', 'labeling_key.csv')
TAB = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'data', 'labeling.csv')
LIMIT = 700

IMYA_BENCHA = {'tau2': 'τ²-bench (разговор с клиентом)',
               'workbench': 'WorkBench (офис: почта, календарь, CRM)',
               'workplace': 'Workplace Assistant (офис)',
               'bfcl': 'BFCL (вызовы функций)',
               'gaia2': 'GAIA2 (помощник с приложениями)'}

def zadacha(t):
    """Что просили. Для каждого бенчмарка берём то, что реально описывает задачу."""
    repliki = [e[1].strip() for e in t['events'] if e[0] == 'user' and e[1].strip() not in ('', '<turn>')]
    if t['bench'] == 'bfcl':
        # у BFCL в трейсе нет текста запроса — ориентир даём по вызванным инструментам
        nazvaniya = []
        for e in t['events']:
            if e[0] == 'call' and e[1] not in nazvaniya:
                nazvaniya.append(e[1])
        return 'id задачи: ' + str(t['task']) + '. Агент вызывал: ' + (', '.join(nazvaniya[:12]) or 'ничего')
    if t['bench'] == 'tau2':
        # сценарий задачи зашит в её id, первая реплика клиента — сама проблема
        return 'сценарий: ' + str(t['task']).split('[PERSONA')[0] + '. Клиент: ' + (repliki[0] if repliki else '—')
    return repliki[0] if repliki else '—'

print('читаю трейсы...')
indeks = {}
for t in load.load_all():
    indeks[(t['bench'], str(t['task']), str(t['run']))] = t
print('трейсов в индексе:', len(indeks))

kontekst = {}
ne_nashlos = []
for r in csv.DictReader(io.open(KEY, encoding='utf-8')):
    t = indeks.get((r['bench'], r['task'], r['run']))
    if t is None:
        ne_nashlos.append(r['n']); continue
    tekst = ' '.join(zadacha(t).split())
    kontekst[r['n']] = (IMYA_BENCHA.get(r['bench'], r['bench']),
                        tekst[:LIMIT] + ('…' if len(tekst) > LIMIT else ''))

print('не нашлось траекторий:', len(ne_nashlos), ne_nashlos[:10])
json.dump(kontekst, io.open(os.path.join(tempfile.gettempdir(), 'kontekst.json'), 'w', encoding='utf-8'),
          ensure_ascii=False, indent=1)
print('готово, записей:', len(kontekst))

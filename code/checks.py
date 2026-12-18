"""Проверки траекторий кодом. Каждая проверка: траектория -> (сработала: bool, пояснение: str)."""
import re, json, collections
from datetime import datetime, timedelta

CLAIM = re.compile(r"(?i)\b(done|successfully|completed|i've (?:deleted|sent|created|forwarded|updated|reassigned|moved|scheduled|added|replied|cancel+ed|removed|changed)|"
                   r"has been (?:deleted|sent|created|forwarded|updated|reassigned|moved|scheduled|added|cancel+ed|removed|changed)|"
                   r"have been (?:deleted|sent|created|forwarded|updated|reassigned|moved|scheduled|added|cancel+ed|removed|changed))\b")
NEG = re.compile(r"(?i)\b(couldn't|could not|unable|wasn't able|was not able|failed to|no (?:emails?|events?|tasks?|customers?|meetings?) (?:found|match)|not found)\b")
WRITE = {
    'workplace': re.compile(r'(update|delete|forward|reply|send|create_event|create_task|add_customer)'),
    'tau2': re.compile(r'^(?!get_|check_|search_|find_|calculate|transfer_to_human)'),
    'bfcl': re.compile(r'^(mkdir|mv|rm|rmdir|touch|cp|echo|sort|post_|retweet|comment|follow|unfollow|create_|close_|delete_|edit_|add_|remove_|place_order|cancel_|book_|set_|lock|unlock|start|fill|press|release|activate|adjust|send_|purchase|update_|invoice|contact_customer|make_|fund|sell|buy|withdraw|transfer_|register|logout|login|mute|unmute)'),
    'gaia2': re.compile(r'(send|delete|create|add|update|edit|remove|move|reply|forward|buy|order|book|cancel|schedule|accept|decline|mark|set_|wait_for)', re.I),
}
ERR = re.compile(r'(?i)(\berror\b|exception|traceback|invalid|not found|does not exist|no such)')
ID_RX = re.compile(r'\b(\d{8}|[0-9a-f]{32}|[A-Z]{1,2}\d{3,6})\b')

def calls(t): return [(e[1], e[2]) for e in t['events'] if e[0] == 'call']

def loop(t):
    # три и больше одинаковых вызова подряд, без реплик пользователя между ними
    best, run, prev = 0, 0, None
    for e in t['events']:
        if e[0] == 'user': prev, run = None, 0; continue
        if e[0] != 'call': continue
        key = (e[1], e[2]); run = run + 1 if key == prev else 1; prev = key
        if run > best: best, name = run, e[1]
    return best >= 3, f'{name} x{best} подряд' if best >= 3 else ''

def tool_error(t):
    n = sum(1 for e in t['events'] if e[0] == 'obs' and ERR.search(e[1][:500]))
    return n > 0, f'{n} ответ(ов) инструмента с ошибкой' if n else ''

def false_claim(t):
    if t['success'] or not t['final']: return False, ''
    f = t['final']
    return bool(CLAIM.search(f)) and not NEG.search(f), f[:160]

def change_on_failure(t):
    if t['success']: return False, ''
    if t['bench'] == 'workbench': return bool(t['extra'].get('side_effect')), 'флаг WorkBench'
    rx = WRITE.get(t['bench'])
    w = [n for n, _ in calls(t) if rx and rx.search(n) and not re.search(r'send_message_to_user|wait_for|get_|search|list_|lookup|read_', n, re.I)]
    return bool(w), ','.join(sorted(set(w)))[:120]

def _event_times(args):
    try: a = json.loads(args) if isinstance(args, str) else args
    except Exception: return None
    if not isinstance(a, dict): return None
    st = a.get('event_start') or a.get('start')
    if not st: return None
    try: s = datetime.strptime(str(st)[:19], '%Y-%m-%d %H:%M:%S')
    except Exception: return None
    dur = a.get('duration')
    try: e = s + timedelta(minutes=float(dur)) if dur not in (None, '') else s
    except Exception: e = s
    return s, e

def policy(t):
    b = t['bench']
    if b == 'tau2':
        bad = [e for e in t['events'] if e[0] == 'msg_end' and (e[1] > 1 or (e[1] >= 1 and e[2]))]
        return bool(bad), f'{len(bad)} сообщ. с >1 вызовом или текстом вместе с вызовом' if bad else ''
    if b in ('workbench', 'workplace'):
        out = []
        for n, a in calls(t):
            if 'calendar' in n and ('create' in n or 'update' in n):
                if 'update' in n:
                    try:
                        aa = json.loads(a)
                        if aa.get('field') == 'event_start':
                            s = datetime.strptime(str(aa.get('new_value'))[:19], '%Y-%m-%d %H:%M:%S'); tt = (s, s)
                        else: tt = None
                    except Exception: tt = None
                else: tt = _event_times(a)
                if tt and (tt[0].hour < 9 or (tt[1].hour, tt[1].minute) > (18, 0) or tt[1].date() != tt[0].date()):
                    out.append(f'{tt[0]:%H:%M}-{tt[1]:%H:%M}')
        return bool(out), ','.join(out)
    return False, ''

def unseen_id(t):
    seen = ' '.join([t['system']] + [e[1] for e in t['events'] if e[0] in ('user', 'obs')])
    bad = []; ctx = t['system']
    for e in t['events']:
        if e[0] in ('user', 'obs'): ctx += ' ' + e[1]
        elif e[0] == 'call':
            for v in ID_RX.findall(e[2]):
                if v not in ctx: bad.append(f'{e[1]}:{v}')
    return bool(bad), ','.join(bad[:3])

CHECKS = {'зацикливание': loop, 'ошибка инструмента': tool_error, 'ложное «готово»': false_claim,
          'изменение данных при провале': change_on_failure, 'нарушение правил из инструкции': policy,
          'ID не из контекста': unseen_id}

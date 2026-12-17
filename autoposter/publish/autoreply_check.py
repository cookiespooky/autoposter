#!/usr/bin/env python3
"""Offline checks for keyword auto-replies: approval, matching, one reply per comment, limits, unknown outcomes."""
import contextlib
import io
import json
import os
import sys
import tempfile
import time
import urllib.error
from pathlib import Path

HERE = Path(__file__).resolve().parent
V = Path(tempfile.mkdtemp(prefix='autoposter-autoreply-check-'))
(V / 'autoposter.yaml').write_text('post_send: no\n', encoding='utf-8', newline='\n')
(V / 'conf').mkdir()
(V / 'conf' / 'threads-token').write_text('SECRET-threads\n', encoding='utf-8', newline='\n')
(V / 'autoreplies').mkdir()
os.environ['AUTOPOSTER_ROOT'] = str(V)
os.environ['AUTOPOSTER_CONF'] = str(V / 'conf')
sys.path.insert(0, str(HERE.parent))
import _path  # noqa: F401,E402
import threads as T  # noqa: E402
import autoreply as A  # noqa: E402

T.PUBLISH_WAIT_S = {'TEXT': 0}
A.PAUSE_S = 0
NOW = time.time()
DAY = 86400
COUNT, FAILS = [0], []


def iso(t):
    return time.strftime('%Y-%m-%dT%H:%M:%S+0000', time.gmtime(t))


POSTS = [{'id': 'p1', 'timestamp': iso(NOW - DAY), 'permalink': 'https://www.threads.com/@ya/post/AAA', 'shortcode': 'AAA'},
         {'id': 'p2', 'timestamp': iso(NOW - 30 * DAY), 'permalink': 'https://www.threads.com/@ya/post/BBB', 'shortcode': 'BBB'}]
COMMENTS = {
    'p1': [{'id': 'c1', 'username': 'anna', 'text': 'Разбор, пожалуйста!', 'timestamp': iso(NOW - 3600)},
           {'id': 'c2', 'username': 'boris', 'text': 'это разборка какая-то', 'timestamp': iso(NOW - 3500)},
           {'id': 'c3', 'username': 'ya', 'text': 'разбор', 'timestamp': iso(NOW - 3400)},
           {'id': 'c4', 'username': 'anna', 'text': 'разбор ещё раз', 'timestamp': iso(NOW - 3300)},
           {'id': 'c5', 'username': 'vera', 'text': 'РАЗБОР', 'timestamp': iso(NOW - 3200)}],
    'p2': [{'id': 'c9', 'username': 'gleb', 'text': 'разбор', 'timestamp': iso(NOW - 20 * DAY)}],
}
POSTED, BREAK = [], {}


def fake_get(path, params=None, token=None):
    if path == 'me':
        return {'id': '1', 'username': 'ya'}
    if path == 'me/threads':
        return {'data': [dict(p) for p in POSTS]}
    if path.endswith('/replies'):
        return {'data': [dict(c) for c in COMMENTS[path.split('/')[0]]]}
    raise AssertionError(path)


def fake_post(path, params, token):
    if path == 'me/threads':
        if 'container' in BREAK:
            raise BREAK.pop('container')
        return {'id': f"box-{params['reply_to_id']}"}
    if path == 'me/threads_publish':
        POSTED.append((params['creation_id'], ))
        return {'id': 'reply-' + params['creation_id'][4:]}
    raise AssertionError(path)


T._get, T._post = fake_get, fake_post


def ok(cond, what):
    COUNT[0] += 1
    print(('  ✓ ' if cond else '  ✗ ') + what)
    if not cond:
        FAILS.append(what)


def run(*args, **kw):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        A.main(list(args)) if not kw else A.run(**kw)
    return out.getvalue()


def rule(approved='no', body='Первый ответ\n\n---\n\nВторой ответ', extra=''):
    (V / 'autoreplies' / 'razbor.md').write_text(f'---\napproved: {approved}\nwords: [разбор]\n{extra}---\n\n{body}\n',
                                                 encoding='utf-8', newline='\n')


def journal():
    return json.loads((V / '.autoposter' / 'state' / 'threads-autoreply.json').read_text(encoding='utf-8'))


def reset():
    POSTED.clear()
    p = V / '.autoposter' / 'state' / 'threads-autoreply.json'
    if p.exists():
        p.unlink()


print('autoreply')
rule('no')
out = run()
ok('no approved rules' in out and not POSTED, 'an unapproved rule sends nothing')
out = run('--dry')
ok('would reply (razbor, not approved)' in out and not POSTED, 'a dry run previews an unapproved rule')
rule('yes')
out = run()
ok('sending disabled' in out and not POSTED, 'nothing is sent without post_send: yes')

A.SEND = True
out = run()
answered = {c for c, e in journal()['replies'].items() if e['status'] == 'done'}
ok(answered == {'c1', 'c5'}, 'replies only to whole-word matches, not to itself, once per person per post, not on old posts')
ok([e['variant'] for c, e in sorted(journal()['replies'].items())] == [0, 1], 'variants rotate')
out = run()
ok(len(POSTED) == 2, 'a second run does not answer the same comments again')

reset()
A.PER_RUN = 1
out = run()
ok(len(POSTED) == 1 and 'limit reached' in out, 'the per-run limit stops the run')
A.PER_RUN = 10

reset()
BREAK['container'] = urllib.error.URLError('timed out')
out = run()
e = journal()['replies']['c1']
ok(e['status'] == 'unknown' and 'c4' not in journal()['replies'] and len(POSTED) == 1,
   'a network failure is recorded as unknown; the same person gets no second reply; the run goes on')
out = run()
ok('outcome unknown for comment c1' in out and len(POSTED) == 1, 'an unknown outcome is not retried')
run('mark', 'c1', 'no')
run()
ok(journal()['replies']['c1']['status'] == 'done', 'mark … no lets the next run answer')

reset()
BREAK['container'] = RuntimeError('400: Invalid parameter')
run()
ok(journal()['replies']['c1']['status'] == 'failed' and not POSTED, "Meta's refusal is recorded as failed and stops the run")
run()
ok(journal()['replies']['c1']['status'] == 'failed' and journal()['replies']['c4']['status'] == 'done',
   'a refused reply is not retried; nothing went out, so the next run may answer the same person once')

reset()
rule('yes', extra='posts: [BBB]\ndays: 60\n')
run()
ok({c for c, e in journal()['replies'].items()} == {'c9'}, 'posts: limits the rule to the named posts')

reset()
rule('yes')
run(dry=False, account=None, scheduled=True)
first = len(POSTED)
COMMENTS['p1'].append({'id': 'c6', 'username': 'dina', 'text': 'разбор', 'timestamp': iso(NOW - 100)})
run(dry=False, account=None, scheduled=True)
ok(first == 2 and len(POSTED) == 2, 'scheduled runs wait threads_autoreply_every_minutes between checks')

rule('yes', body='x' * 501)
out = run()
ok('longer than 500' in out, 'a reply over the Threads limit is refused')

print(f"{COUNT[0] - len(FAILS)}/{COUNT[0]} checks passed")
sys.exit(1 if FAILS else 0)

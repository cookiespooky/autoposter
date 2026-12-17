#!/usr/bin/env python3
"""Public replies to comments that contain a keyword, under your own recent Threads posts.

The Threads API cannot send direct messages; it can publish a reply under a comment. A rule is a note in the
`autoreplies` folder: frontmatter with `approved: yes` and `words`, and the reply variants in the body, separated by
`---`. Nothing is sent unless the rule is approved and `post_send: yes` is set. Each comment gets at most one
reply, each person at most one per post; an unknown outcome is never retried blindly.

    autoposter threads autoreply [--dry-run] [--account <name>]
    autoposter threads autoreply mark <comment-id> <reply-id|no>
"""
import json
import os
import re
import sys
import time
import urllib.error

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import _path  # noqa: F401,E402
import threads as T  # noqa: E402
from paths import CONFIG, STATE, VAULT, _parse, cfg, path  # noqa: E402

RULES = path('autoreplies', 'autoreplies')
SEND = str(cfg.get('post_send', '')).strip().lower() in ('yes', 'true', 'да')
PER_RUN = int(cfg.get('threads_autoreply_per_run', 10) or 10)
PER_DAY = min(int(cfg.get('threads_autoreply_per_day', 100) or 100), 900)  # Meta allows 1000 API replies in 24 h
PAUSE_S = int(cfg.get('threads_autoreply_pause_seconds', 20) or 0)
EVERY_MIN = int(cfg.get('threads_autoreply_every_minutes', 15) or 15)
DAYS = 7
COMMENT_FIELDS = 'id,text,username,timestamp'
FRONT = re.compile(r'^---\s*\n(.*?)\n---\s*\n?', re.S)
SEP = re.compile(r'^[ \t]*---[ \t]*$', re.M)


def _journal_file():
    return os.path.join(STATE, f"threads-autoreply{'-' + T.ACCOUNT if T.ACCOUNT else ''}.json")


def journal():
    return T._load(_journal_file()) or {'replies': {}, 'checked': 0}


def save(j):
    os.makedirs(STATE, exist_ok=True)
    tmp = _journal_file() + '.tmp'
    with open(tmp, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(j, f, ensure_ascii=False, indent=1)
    os.replace(tmp, _journal_file())


def _list(value):
    items = value if isinstance(value, list) else [value] if value else []
    return [str(x).strip() for x in items if str(x).strip()]


def rules(account=None):
    """Rule notes for this account, approved or not; problems are reported, not raised."""
    out = []
    for f in sorted(RULES.glob('*.md')) if RULES.is_dir() else []:
        text = f.read_text(encoding='utf-8')
        m = FRONT.match(text)
        front = _parse(m.group(1)) if m else {}
        if (front.get('account') or None) != (account or None):
            continue
        variants = [v.strip() for v in SEP.split(text[m.end():] if m else text) if v.strip()]
        words = [w.lower() for w in _list(front.get('words'))]
        problem = ('no words' if not words else 'no reply text' if not variants else
                   next((f'a reply is longer than 500 characters' for v in variants if len(v) > 500), ''))
        try:
            days = int(front.get('days') or DAYS)
        except ValueError:
            days, problem = DAYS, problem or 'days must be a number'
        out.append({'name': f.stem, 'approved': str(front.get('approved', '')).strip().lower() in ('yes', 'true', 'да'),
                    'words': words, 'variants': variants, 'days': days, 'posts': _list(front.get('posts')),
                    'problem': problem})
    return out


def matches(rule, text):
    low = (text or '').lower()
    return any(re.search(r'(?<!\w)' + re.escape(w) + r'(?!\w)', low) for w in rule['words'])


def _recent_posts(token, days):
    since = time.time() - days * 86400
    (out, page) = ([], T._get('me/threads', {'fields': 'id,timestamp,permalink,shortcode,media_type', 'limit': 50}, token))
    while True:
        data = page.get('data', [])
        out += [p for p in data if T._ts(p) >= since and p.get('media_type') != 'REPOST_FACADE']
        nxt = (page.get('paging') or {}).get('next')
        if not nxt or not data or T._ts(data[-1]) < since:
            return out
        page = T._get(nxt)


def _applies(rule, post):
    if not rule['posts']:
        return T._ts(post) >= time.time() - rule['days'] * 86400
    keys = {post['id'], post.get('permalink') or '', post.get('shortcode') or ''}
    return any(p in keys or p.rstrip('/').rsplit('/', 1)[-1] in keys for p in rule['posts'])


def _variant(rule, j):
    used = [e.get('variant') for e in j['replies'].values() if e.get('rule') == rule['name']]
    return min(range(len(rule['variants'])), key=lambda i: (used.count(i), i))


def _sent_last_day(j):
    day_ago = time.time() - 86400
    return sum(1 for e in j['replies'].values() if e.get('status') in ('done', 'unknown', 'sending')
               and e.get('at', 0) >= day_ago)


def run(dry=False, account=None, scheduled=False):
    T.use(account)
    all_rules = rules(account)
    usable = [r for r in all_rules if not r['problem'] and (r['approved'] or dry)]
    for r in all_rules:
        if r['problem']:
            print(f"autoreply rule {r['name']}: {r['problem']}; skipped")
    if not usable:
        if not scheduled:
            print(f'autoreply: no approved rules in {RULES.relative_to(VAULT).as_posix()}')
        return 0
    if not dry and not SEND:
        print(f'autoreply: sending disabled (set post_send: yes in {CONFIG.name})')
        return 0
    j = journal()
    if scheduled and time.time() - j.get('checked', 0) < EVERY_MIN * 60:
        return 0
    stuck = [c for c, e in j['replies'].items() if e.get('status') in ('unknown', 'sending')]
    for c in stuck:
        print(f'autoreply: outcome unknown for comment {c}; check it, then autoposter threads autoreply mark {c} <reply-id|no>')
    token = T._read(T.TOKEN_FILE, 'token')
    me = T._get('me', {'fields': 'id,username'}, token)
    posts = _recent_posts(token, max(r['days'] for r in usable))
    room = min(PER_RUN, PER_DAY - _sent_last_day(j))
    (sent, seen) = (0, 0)
    answered = {(e.get('post'), e.get('user')) for e in j['replies'].values() if e.get('status') != 'failed'}
    for post in posts:
        mine = [r for r in usable if _applies(r, post)]
        if not mine:
            continue
        try:
            comments = T._pages(f"{post['id']}/replies", {'fields': COMMENT_FIELDS, 'limit': 100}, token)
        except RuntimeError as e:
            print(f"autoreply: replies of {post['id']} not read: {e}")
            if T.LIMIT.search(str(e)):
                break
            continue
        for c in sorted(comments, key=T._ts):
            if c.get('username') == me.get('username') or c['id'] in j['replies']:
                continue
            rule = next((r for r in mine if matches(r, c.get('text'))), None)
            if not rule or (post['id'], c.get('username')) in answered:
                continue
            seen += 1
            i = _variant(rule, j)
            label = f"@{c.get('username', '?')}: {' '.join((c.get('text') or '').split())[:60]}"
            if dry:
                print(f"would reply ({rule['name']}{'' if rule['approved'] else ', not approved'}) to {label}\n"
                      f"  → {rule['variants'][i][:120]}")
                j['replies'][c['id']] = {'variant': i, 'rule': rule['name']}  # rotate variants in the preview only
                answered.add((post['id'], c.get('username')))
                continue
            if sent >= room:
                print(f'autoreply: limit reached ({PER_RUN} a run, {PER_DAY} a day); the rest waits for the next run')
                break
            if sent and PAUSE_S:
                time.sleep(PAUSE_S)
            entry = {'status': 'sending', 'rule': rule['name'], 'variant': i, 'post': post['id'],
                     'user': c.get('username'), 'at': int(time.time())}
            j['replies'][c['id']] = entry
            save(j)
            try:
                (box, _) = T._container(rule['variants'][i], [], c['id'], token)
                entry['reply'] = T._post('me/threads_publish', {'creation_id': box}, token)['id']
                entry['status'] = 'done'
                sent += 1
                answered.add((post['id'], c.get('username')))
                print(f'replied ({rule["name"]}) to {label}')
            except RuntimeError as e:  # Meta answered with an error: nothing was published
                entry.update(status='failed', error=str(e))
                # a refusal may be a spam or rate signal: stop here rather than keep hitting the API this run
                print(f'autoreply: Meta refused the reply to {label}: {e}; stopping this run')
                save(j)
                break
            except (urllib.error.URLError, TimeoutError, OSError, T.Unknown) as e:
                entry.update(status='unknown', error=str(e))
                answered.add((post['id'], c.get('username')))  # it may have gone out: no second reply to this person
                print(f"autoreply: no answer from Meta for {label}; check it, then mark {c['id']}")
            save(j)
        else:
            continue
        break
    if dry:
        print(f'autoreply dry run: {seen} comments would get a reply' + ('' if SEND else f'; sending disabled in {CONFIG.name}'))
        return 0
    j['checked'] = int(time.time())
    save(j)
    if sent or not scheduled:
        print(f'autoreply: {sent} replies sent, {len(posts)} recent posts checked')
    return 0


def mark(comment, value, account=None):
    T.use(account)
    j = journal()
    entry = j['replies'].get(comment)
    if not entry:
        raise SystemExit(f'comment {comment} is not in the autoreply journal')
    if value == 'no':
        j['replies'].pop(comment)
        print(f'comment {comment}: no reply recorded; the next run may answer it')
    else:
        entry.update(status='done', reply=value, by='mark')
        entry.pop('error', None)
        print(f'comment {comment}: marked as answered by {value}')
    save(j)


def scheduled_runs(dry=False):
    """Called after `post run`: every account that has an approved rule, at most once in EVERY_MIN minutes."""
    accounts = set()
    for f in sorted(RULES.glob('*.md')) if RULES.is_dir() else []:
        m = FRONT.match(f.read_text(encoding='utf-8'))
        front = _parse(m.group(1)) if m else {}
        if str(front.get('approved', '')).strip().lower() in ('yes', 'true', 'да'):
            accounts.add(front.get('account') or None)
    for account in sorted(accounts, key=lambda a: a or ''):
        try:
            run(dry=dry, account=account, scheduled=True)
        except (RuntimeError, SystemExit) as e:
            print(f"autoreply{' ' + account if account else ''}: {e}")


def main(args, account=None):
    if args and args[0] == 'mark':
        if len(args) != 3:
            raise SystemExit('autoposter threads autoreply mark <comment-id> <reply-id|no>')
        return mark(args[1], args[2], account)
    return run(dry='--dry' in args, account=account)

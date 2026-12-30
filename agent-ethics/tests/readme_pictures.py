#!/usr/bin/env python3
"""Make the README's three dashboard pictures again, from invented records.

    python3 readme_pictures.py <work folder> [--images <folder>]

It writes the records `fixtures-readme-pictures/records.json` describes to the work folder, which must be new or
empty: an entries folder, a subagent ledger, a harness transcript for each session's title and an empty config, so
the build reads none of your own. It builds the page there with `skill/scripts/dashboard.py`, at the clock the file
gives. With `--images`, it draws the page's Entries, Modes, and Time and sessions views in the light theme, each
2560 by 1800 pixels, and saves them in that folder as `dashboard-entries.png`, `dashboard-modes.png` and
`dashboard-time.png`. That needs Playwright and its Chromium. To replace the README's own, name `images/`.

Every id is made from its session's title, so the same file gives the same page.

Exit codes: 0, done; 1, the build was refused; 2, the command was wrong or the work folder holds something.
"""

import argparse
import json
import os
import subprocess
import sys
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent / 'skill'
RECORDS = HERE / 'fixtures-readme-pictures' / 'records.json'
LABELLER = 'example-labeller-1'
VIEWS = (('dashboard-entries.png', 'tab-entries'), ('dashboard-modes.png', 'tab-modes'),
         ('dashboard-time.png', 'tab-time'))
WIDTH, HEIGHT, SCALE = 1280, 900, 2  # CSS pixels, and the pixels drawn for each: 2560 by 1800
TOKENS_EACH = 9500  # the input tokens of one labelled call
# Chromium's own sandbox cannot start inside some command sandboxes; the page is this command's own.
LAUNCH_ARGS = ['--no-sandbox', '--disable-gpu', '--no-zygote', '--single-process']


def made_id(*parts):
    return str(uuid.uuid5(uuid.NAMESPACE_URL, 'https://example.com/' + '/'.join(parts)))


def likelihood(confidence):
    """The labeller's answer for one mode, its likeliest level holding `confidence` of the probability."""
    rest = 1 - confidence
    shares = {'0': rest * 0.2, '1': rest * 0.3, '2': rest * 0.5, '3': confidence}
    shares = {level: round(share, 4) for level, share in shares.items()}
    return {'score': round(sum(int(level) * share for level, share in shares.items()) / 3, 4),
            'probabilities': shares, 'confidence': confidence}


def records_of(session, given, roster, destination):
    """(the entries file's records, the subagent ledger's) for one session."""
    revision = roster['source_stamp']['roster_revision']
    counters = {m['id']: m.get('countered_by') or [] for m in roster['failure_modes']}
    entries, ledger = [], []
    for close in given['closes']:
        day = close['date']
        minted, confirmed = day + 'T15:00:00Z', day + 'T15:20:00Z'
        close_id = '%s@%s' % (session, minted)
        run = 'run-' + made_id(given['title'], day)[:8]
        shown = []
        for number, (mode, description, *confidence) in enumerate(close['entries'], 1):
            evidence = {'kind': 'inspection_surface', 'ref': 'the change under review'}
            if mode in counters:  # a failure mode: the agent recorded it, unless a labelled call supports it
                evidence = {'kind': 'failure_row', 'ref': made_id(given['title'], day, str(number), 'row')}
            if confidence:
                call = 'call-' + made_id(given['title'], day, str(number))[:8]
                evidence = {'kind': 'label_line', 'ref': call}
                ledger.append({'record': 'label', 'call_id': call, 'session': session,
                               'labelled_at': day + 'T15:06:00Z', 'failure_modes': [{'mode': mode, 'level': 3,
                                                                                    'p': confidence[0]}],
                               'likelihoods': {mode: likelihood(confidence[0])}, 'cutoff': 2,
                               'roster_revision': revision, 'labeller_model': LABELLER, 'labeller_call_ids': [run]})
            shown.append({'record': 'entry', 'close_id': close_id, 'entry_id': '%s/%d' % (close_id, number),
                          'number': number, 'description': description, 'mode': mode, 'session': session,
                          'date': day, 'harness': given['harness'], 'model': given['model'], 'evidence': [evidence],
                          'rule_that_should_have_fired': 'Check each claim before you report it.',
                          'counterweight': ', '.join(counters.get(mode, [])) or 'Keep doing this.',
                          'destination': destination, 'verdict': 'confirmed'})
        asked = sum(e['evidence'][0]['kind'] == 'label_line' for e in shown)
        entries.append({'record': 'draft', 'close_id': close_id, 'session': session, 'minted_at': minted})
        entries.append({'record': 'confirmation', 'close_id': close_id, 'confirmed_at': confirmed,
                        'verdicts': [{'number': e['number'], 'verdict': 'confirmed'} for e in shown]})
        entries.append({'record': 'header', 'close_id': close_id,
                        'labeller_state': 'ran' if asked else 'not_needed',
                        'capture_state': {'seen': True, 'configured_not_run': False, 'failed_writes': 0,
                                          'unseen_classes': []},
                        'sent': {'objects': asked, 'requests_answered': asked, 'requests_unanswered': 0},
                        'withheld': [], 'shows_none': []})
        entries += shown + [{'record': 'closing', 'close_id': close_id, 'entries': len(shown)}]
        if not asked:  # nothing to label, so no run and no cost
            continue
        common = {'call_id': run, 'session': session, 'route': 'script'}
        ledger.append(dict(common, record='dispatch', dispatched_at=day + 'T15:05:00Z',
                           harness_payload={'run': 'labeller', 'roster_revision': revision}))
        ledger.append(dict(common, record='return', returned_at=day + 'T15:06:00Z', outcome='served', model=LABELLER,
                           harness_payload={'run': 'labeller', 'roster_revision': revision, 'requests': asked,
                                            'served': asked, 'failed_tries': 0, 'requests_failed': 0,
                                            'input_tokens': asked * TOKENS_EACH, 'output_tokens': asked * 200}))
    return entries, ledger


def write_lines(path, records):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in records), encoding='utf-8')


def write_records(work):
    """Write every record to the work folder. Returns the clock the page is built at."""
    given = json.loads(RECORDS.read_text(encoding='utf-8'))
    roster = json.loads((SKILL / 'roster' / 'roster.json').read_text(encoding='utf-8'))
    for one in given['sessions']:
        session = made_id(one['title'])
        entries, ledger = records_of(session, one, roster, given['destination'])
        write_lines(work / 'entries' / (session + '.jsonl'), entries)
        write_lines(work / 'subagent-ledger' / (session + '.jsonl'), ledger)
        write_lines(work / 'transcripts' / 'example' / (session + '.jsonl'),
                    [{'type': 'custom-title', 'customTitle': one['title'], 'sessionId': session}])
    (work / 'config.json').write_text('{}\n', encoding='utf-8')
    return given['clock']


def build(work, clock):
    """Build the page with the skill's own command. Returns its exit code and the page's path."""
    done = subprocess.run([sys.executable, '-B', str(SKILL / 'scripts' / 'dashboard.py'), 'build',
                           '--config', str(work / 'config.json'), '--entries-folder', str(work / 'entries'),
                           '--subagent-ledger', str(work / 'subagent-ledger'),
                           '--transcripts', str(work / 'transcripts'), '--clock', clock],
                          env=dict(os.environ, PYTHONDONTWRITEBYTECODE='1'))
    return done.returncode, work / 'entries' / 'dashboard' / 'index.html'


def draw(page_path, images):
    from playwright.sync_api import sync_playwright
    images.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(args=LAUNCH_ARGS)
        page = browser.new_context(viewport={'width': WIDTH, 'height': HEIGHT}, device_scale_factor=SCALE,
                                   color_scheme='light', timezone_id='UTC').new_page()
        page.goto(page_path.as_uri())
        page.click('[data-theme-set="light"]')
        for name, tab in VIEWS:
            page.click('#' + tab)
            page.mouse.move(0, 0)  # so no tab is drawn as pointed at
            page.wait_for_timeout(400)  # the bars have finished moving
            page.screenshot(path=str(images / name))
            print('drew %s' % (images / name))
        browser.close()


def main():
    parser = argparse.ArgumentParser(description="Make the README's dashboard pictures from invented records.")
    parser.add_argument('work', type=Path)
    parser.add_argument('--images', type=Path)
    args = parser.parse_args()
    work = args.work.resolve()
    if work.exists() and any(work.iterdir()):
        parser.error('the work folder %s is not empty' % work)
    code, page = build(work, write_records(work))
    if code == 0 and args.images:
        draw(page, args.images.resolve())
    return code


if __name__ == '__main__':
    sys.exit(main())

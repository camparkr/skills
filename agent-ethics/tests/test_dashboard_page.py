"""Tests for the dashboard page template, `skill/dashboard/page.html`: the demands DESIGN.md gives the page.

The page is drawn in headless Chromium from a server bound to 127.0.0.1, with the fixture data inlined in place of
the template's marker as the build command does it. Playwright and its Chromium are needed; without them the
browser tests are skipped and the static ones still run.

Run: python3 -m unittest tests.test_dashboard_page -v   (from the agent-ethics folder)
"""

import copy
import os
import functools
import http.server
import json
import re
import shutil
import tempfile
import threading
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
# DASHBOARD_TEMPLATE points the tests at a copy of the template with a fault planted in it, to show each test can fail.
TEMPLATE = Path(os.environ.get('DASHBOARD_TEMPLATE') or HERE.parent / 'skill' / 'dashboard' / 'page.html')
FIXTURE = HERE / 'fixtures-dashboard' / 'data.json'
# The same data with the optional members a workspace's reader may add (DESIGN.md 0.4).
EXTRAS = HERE / 'fixtures-dashboard' / 'data-with-extras.json'
# A build made at a September clock: its windows, not the browser's clock, decide Latest, This Week and This Month.
SEPTEMBER = HERE / 'fixtures-dashboard' / 'data-september-windows.json'
# The roster's Greek names as the canon writes them, each a whole line (DESIGN.md 0.5).
LONG_NAMES = HERE / 'fixtures-dashboard' / 'data-long-names.json'
# The short name each long line should give, written by hand.
# 0.9: a line that names no Greek word or no term gives nothing, not 'none settled'.
SHORT = {'mode-alpha': 'Alpha', 'mode-beta': 'Beta', 'mode-gamma': '', 'virtue-delta': 'delta'}
SHORT_TERM = {'mode-alpha': 'alpha drift', 'mode-beta': 'a beta anomaly', 'mode-gamma': '', 'virtue-delta': 'the delta check'}
# 0.9: the detail panel leads with the computing term's opening clause, and gives the Greek name's opening phrase only.
LEAD = {'mode-alpha': 'Alpha drift, a fixture term for the first pattern', 'mode-beta': 'A beta anomaly', 'mode-gamma': '',
        'virtue-delta': 'The delta check'}
GREEK_REF = {'mode-alpha': 'Ἄλφα, Alpha', 'mode-beta': 'Βῆτα, the Beta, a second fixture figure', 'mode-gamma': '', 'virtue-delta': 'δέλτα, delta'}
# 0.9: model strings as the reader passes them, and the names the Model menu should list from them.
MODEL_STRINGS = ['claude-opus-5-5; claude-sonnet-5-5', '`claude-opus-5-5` (brief `session-models-used`)',
                 'unrecorded (the log entry names no session models)', 'gpt-5-codex', 'model-a', 'claude-sonnet-5 (Lanes B, C; Lanes A, D: claude-haiku-4-5-20251001)']
MODEL_NAMES = ['claude-haiku-4-5-20251001', 'claude-opus-5-5', 'claude-sonnet-5', 'claude-sonnet-5-5', 'gpt-5-codex', 'model-a']
MARKER = '/*__DATA__*/{}'
# DESIGN.md 0.8: harness and model ids, each with the vendor the page should read from it. A test set, not a closed list:
# the last pair is unknown to the page's table and must fall back to the neutral chip.
VENDOR_CASES = [(('claude-code', 'anthropic'), ('claude-opus-4-1', 'anthropic')),
                (('codex-cli', 'openai'), ('gpt-5-codex', 'openai')),
                (('gemini-cli', 'google'), ('gemini-2.5-pro', 'google')),
                (('opencode', 'opencode'), ('meta-llama/llama-4-maverick', 'meta')),
                (('hermes-agent', 'nous'), ('nvidia/nemotron-nano-9b', 'nvidia')),
                (('opencode', 'opencode'), ('qwen3-coder', 'alibaba')),
                (('opencode', 'opencode'), ('deepseek-v3.1', 'deepseek')),
                (('hermes-agent', 'nous'), ('kimi-k2', 'moonshot')),
                (('opencode', 'opencode'), ('glm-4.6', 'zhipu')),
                (('some-new-harness', 'other'), ('mystery-model-9', 'other'))]
# Colours verified at the vendor's own source (DESIGN.md 0.8 cites each); every other vendor is drawn without one.
VENDOR_COLOURS = {'anthropic': '#d97757', 'opencode': '#211e1e'}
# Chromium's own sandbox cannot start inside some command sandboxes; these flags let it run in one process.
LAUNCH_ARGS = ['--no-sandbox', '--disable-gpu', '--no-zygote', '--single-process']

try:
    from playwright.sync_api import sync_playwright
except ImportError:  # the static tests still run
    sync_playwright = None


def inline(data):
    """The page with `data` inlined, as the build command writes it."""
    blob = json.dumps(data, ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/')
    return TEMPLATE.read_text(encoding='utf-8').replace(MARKER, blob)


def big_data(n=5000):
    """`n` entries in the fixture's shape, over 60 sessions and about four months (B19)."""
    base = json.loads(FIXTURE.read_text(encoding='utf-8'))
    modes = [m['id'] for m in base['roster']['failure_modes'] + base['roster']['virtues']] + ['mode-omega']
    kinds = {m['id']: 'failure_mode' for m in base['roster']['failure_modes']}
    kinds.update({v['id']: 'virtue' for v in base['roster']['virtues']})
    template = base['entries'][0]
    closes, entries = [], []
    for s in range(60):
        session = '%08x-0000-4000-8000-%012x' % (s, s)
        for c in range(4):
            day = 1 + (s * 7 + c * 29) % 120
            month, date = (8, day) if day <= 31 else (9, day - 31) if day <= 61 else (10, day - 61) if day <= 92 else (11, day - 92)
            date_s = '2026-%02d-%02d' % (month, min(date, 28))
            close_id = '%s@%sT03:%02d:00Z' % (session, date_s, c)
            closes.append(dict(base['closes'][0], close_id=close_id, session=session, session_label='Session %d' % s,
                               minted_at=date_s + 'T02:00:00Z', confirmed_at=date_s + 'T03:%02d:00Z' % c))
            for k in range(n // 240 + (1 if len(entries) < n % 240 else 0)):
                if len(entries) >= n:
                    break
                mode = modes[(s + c + k) % len(modes)]
                e = copy.deepcopy(template)
                e.update(entry_id='%s#%d' % (close_id, k + 1), close_id=close_id, number=k + 1, session=session,
                         session_label='Session %d' % s, date=date_s, mode=mode, kind=kinds.get(mode, 'not_in_roster'),
                         harness=['claude-code', 'gemini-cli'][s % 2], model=['model-a', 'model-b', 'model-c'][s % 3])
                if e['kind'] != 'failure_mode':
                    e['identification'] = {'reason': 'a virtue, which the labeller does not score'}
                entries.append(e)
    while len(entries) < n:  # top up on the first close
        e = copy.deepcopy(entries[0])
        e['entry_id'] += 'x%d' % len(entries)
        entries.append(e)
    base['closes'], base['entries'] = closes, entries[:n]
    return base


def luminance(hex_colour):
    h = hex_colour.lstrip('#')
    channels = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    lin = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def ratio(a, b):
    la, lb = sorted([luminance(a), luminance(b)], reverse=True)
    return (la + 0.05) / (lb + 0.05)


def blend(fg, bg, alpha):
    f, b = fg.lstrip('#'), bg.lstrip('#')
    return '#' + ''.join('%02x' % round(int(f[i:i + 2], 16) * alpha + int(b[i:i + 2], 16) * (1 - alpha)) for i in (0, 2, 4))


def tokens():
    """The light and the dark tokens, as the template's two `:root` blocks set them."""
    css = TEMPLATE.read_text(encoding='utf-8')
    light = re.search(r':root \{(.*?)\n\}', css, re.S).group(1)
    dark = re.search(r':root\[data-theme="dark"\] \{(.*?)\n\}', css, re.S).group(1)
    read = lambda block: dict(re.findall(r'--([a-z-]+):\s*(#[0-9a-f]{6})', block))
    return {'light': read(light), 'dark': read(dark)}


# Text at 4.5:1 (WCAG 2.2 1.4.3): each foreground on each surface it is drawn on.
TEXT_PAIRS = [('ink', 'bg'), ('ink', 'surface'), ('ink', 'sunk'), ('muted', 'bg'), ('muted', 'surface'), ('muted', 'sunk'),
              ('faint', 'bg'), ('faint', 'surface'), ('faint', 'sunk'), ('warn-ink', 'warn-bg'), ('warn-ink', 'surface'),
              ('bg', 'ink'), ('ink', 'hover'), ('muted', 'hover'), ('faint', 'hover'),
              # 0.8: each chip's text on its own tint, as Stitch draws its chips.
              ('fail-ink', 'fail-bg'), ('virt-ink', 'virt-bg'), ('emerald-ink', 'emerald-bg'), ('violet-ink', 'violet-bg'),
              ('jev-ink', 'jev-bg')]
# Bars, chips, control edges and focus rings at 3:1 (1.4.11) against the surface they sit on.
# An unchosen bar is a pale tint with an edge in the light theme (the edge carries it) and a darker shade in the dark
# (the shade carries it, its edge the same colour).
NON_TEXT_PAIRS = [('fail', 'surface'), ('virt', 'surface'), ('fail-edge', 'surface'), ('virt-edge', 'surface'),
                  ('fail-tint', 'surface', 'dark'), ('virt-tint', 'surface', 'dark'),
                  ('edge', 'surface'), ('edge', 'bg'), ('other', 'surface'), ('focus', 'surface'), ('focus', 'bg'),
                  ('sel', 'surface'), ('fail', 'bg'), ('virt', 'bg'),
                  # Jev's colour (DESIGN.md 0.7): its cost bars and confidence dots, chosen and unchosen.
                  ('jev', 'surface'), ('jev', 'bg'), ('jev-edge', 'surface'), ('jev-tint', 'surface', 'dark')]


class Static(unittest.TestCase):

    def setUp(self):
        self.text = TEMPLATE.read_text(encoding='utf-8')

    def test_b12_the_policy_refuses_every_fetch(self):
        meta = re.search(r'<meta http-equiv="Content-Security-Policy" content="([^"]+)"', self.text)
        self.assertIsNotNone(meta)
        self.assertIn("default-src 'none'", meta.group(1))
        self.assertNotRegex(meta.group(1), r'https?:|connect-src|\*')

    def test_b12_nothing_names_a_place_to_fetch_from(self):
        self.assertNotRegex(self.text, r'(?i)https?://|//cdn|<link\b|<iframe|\bsrc\s*=|fetch\(|XMLHttpRequest|WebSocket|EventSource|sendBeacon|import\(')

    def test_the_template_holds_no_data_and_no_mockup_control(self):
        self.assertEqual(self.text.count(MARKER), 1)
        self.assertIn('<script type="application/json" id="data">' + MARKER + '</script>', self.text)
        for word in ('mockup', 'sample', 'clock', 'CLOCKS', 'Real data', 'fixture'):
            self.assertNotIn(word.lower(), self.text.lower().replace("this machine's clock", ''), word)

    def test_b16_contrast_in_both_themes(self):
        for theme, t in tokens().items():
            for fg, bg in TEXT_PAIRS:
                self.assertGreaterEqual(ratio(t[fg], t[bg]), 4.5, '%s text %s on %s' % (theme, fg, bg))
            for fg, bg, *only in NON_TEXT_PAIRS:
                if only and only[0] != theme:
                    continue
                self.assertGreaterEqual(ratio(t[fg], t[bg]), 3.0, '%s %s on %s' % (theme, fg, bg))
            self.assertGreaterEqual(ratio(blend(t['ink'], t['surface'], .78), t['surface']), 3.0, theme + ' session bar')

    def test_b27_no_band_or_colour_scale_in_the_code(self):
        # 0.6 reverses B27's threshold clause; a band or colour scale is still drawn nowhere.
        # 0.7: the one gradient besides the not-in-roster dots is the Entries card's bar, failures into virtues.
        # 0.13: B27 amended to allow the Confidence card's two bands cut at the threshold; still no colour scale.
        self.assertNotRegex(self.text, r'(?i)gradient\((?!var\(--other\)|90deg, var\(--fail\), var\(--virt\)\))|hsl\(')

    def test_the_visual_system_is_stitchs(self):
        # DESIGN.md 0.6: the Stitch export's colours, less its typography; no web font (B12).
        t = tokens()
        want_light = {'bg': '#f6f5f1', 'surface': '#fffefb', 'rule': '#dedad0', 'ink': '#191b1d', 'muted': '#696c74',
                      'hover': '#f1eee7', 'fail': '#e5484d', 'virt': '#2483e8', 'emerald': '#2a9d68', 'amber': '#e59a1b',
                      'violet': '#7c5ceb'}
        want_dark = {'bg': '#121315', 'surface': '#1b1c1f', 'rule': '#2d2f34', 'ink': '#ececee', 'muted': '#989ba4'}
        for k, v in want_light.items():
            self.assertEqual(t['light'].get(k), v, 'light ' + k)
        for k, v in want_dark.items():
            self.assertEqual(t['dark'].get(k), v, 'dark ' + k)
        for k in ('emerald', 'amber', 'violet', 'hover', 'jev', 'jev-tint', 'jev-edge'):
            self.assertIn(k, t['dark'], 'dark ' + k)
        self.assertNotRegex(self.text, r'(?i)@font-face|fonts\.googleapis|Geist|JetBrains')


@unittest.skipIf(sync_playwright is None, 'Playwright is not installed')
class InBrowser(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.folder = Path(tempfile.mkdtemp(prefix='agent-ethics-dashboard-'))
        cls.data = json.loads(FIXTURE.read_text(encoding='utf-8'))
        (cls.folder / 'index.html').write_text(inline(cls.data), encoding='utf-8')
        cls.extras = json.loads(EXTRAS.read_text(encoding='utf-8'))
        (cls.folder / 'extras.html').write_text(inline(cls.extras), encoding='utf-8')
        (cls.folder / 'september.html').write_text(inline(json.loads(SEPTEMBER.read_text(encoding='utf-8'))), encoding='utf-8')
        cls.long = json.loads(LONG_NAMES.read_text(encoding='utf-8'))
        (cls.folder / 'long.html').write_text(inline(cls.long), encoding='utf-8')
        nothr = json.loads(FIXTURE.read_text(encoding='utf-8'))
        del nothr['build']['confidence_threshold']
        (cls.folder / 'no-threshold.html').write_text(inline(nothr), encoding='utf-8')
        nowin = json.loads(FIXTURE.read_text(encoding='utf-8'))
        del nowin['build']['windows']
        (cls.folder / 'no-windows.html').write_text(inline(nowin), encoding='utf-8')
        (cls.folder / 'big.html').write_text(inline(big_data()), encoding='utf-8')
        vend = json.loads(FIXTURE.read_text(encoding='utf-8'))
        while len(vend['entries']) < len(VENDOR_CASES):  # one entry per case at least
            extra = copy.deepcopy(vend['entries'][len(vend['entries']) % 8]); extra['entry_id'] += '-v%d' % len(vend['entries'])
            vend['entries'].append(extra)
        for i, e in enumerate(vend['entries']):
            e['harness'], e['model'] = VENDOR_CASES[i % len(VENDOR_CASES)][0][0], VENDOR_CASES[i % len(VENDOR_CASES)][1][0]
        (cls.folder / 'vendors.html').write_text(inline(vend), encoding='utf-8')
        mods = json.loads(FIXTURE.read_text(encoding='utf-8'))
        for i, e in enumerate(mods['entries']):
            e['model'] = MODEL_STRINGS[i % len(MODEL_STRINGS)]
            if i == 7:
                e['harness'] = 'unrecorded (the log entry names no surface)'
        (cls.folder / 'models.html').write_text(inline(mods), encoding='utf-8')
        cls.models = mods
        # DESIGN.md 0.13: each window's previous whole period, as the reader gives it (ids, empty lists when empty).
        prev = json.loads(FIXTURE.read_text(encoding='utf-8'))
        ids = lambda day: [e['entry_id'] for e in prev['entries'] if e['date'] == day]
        close = lambda day: [e['close_id'] for e in prev['entries'] if e['date'] == day][0]
        W = prev['build']['windows']
        W['this_week']['previous'] = {'from': '2026-10-12', 'to': '2026-10-18', 'entry_ids': ids('2026-10-12'), 'close_ids': [close('2026-10-12')]}
        W['this_month']['previous'] = {'from': '2026-09-01', 'to': '2026-09-30', 'entry_ids': ids('2026-09-14'), 'close_ids': [close('2026-09-14')]}
        W['latest']['previous'] = {'close_id': close('2026-10-12'), 'entry_ids': ids('2026-10-12')}
        for sess, v in W['latest']['by_session'].items():
            v['previous'] = {'close_id': None, 'entry_ids': []}
        (cls.folder / 'prev.html').write_text(inline(prev), encoding='utf-8')
        cls.prev = prev
        empty = copy.deepcopy(prev)
        empty['build']['windows']['this_week']['previous'] = {'from': '2026-10-12', 'to': '2026-10-18', 'entry_ids': [], 'close_ids': []}
        (cls.folder / 'prev-empty.html').write_text(inline(empty), encoding='utf-8')
        uns = json.loads(FIXTURE.read_text(encoding='utf-8'))
        for e in uns['entries']:
            e['identification'] = {'reason': 'labeller not needed'}
        (cls.folder / 'unscored.html').write_text(inline(uns), encoding='utf-8')
        cls.unscored = uns
        (cls.folder / 'empty.html').write_text(inline(dict(cls.data, closes=[], entries=[])), encoding='utf-8')
        # An entry citing a transcript window, the evidence kind the transcript pass adds.
        win = json.loads(FIXTURE.read_text(encoding='utf-8'))
        win['entries'][0]['evidence'] = [{'kind': 'window', 'ref': 'win-0007'}]
        (cls.folder / 'window.html').write_text(inline(win), encoding='utf-8')
        class Quiet(http.server.SimpleHTTPRequestHandler):
            def log_message(self, *args):
                pass
        handler = functools.partial(Quiet, directory=str(cls.folder))
        cls.server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), handler)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.base = 'http://127.0.0.1:%d/' % cls.server.server_address[1]
        cls.pw = sync_playwright().start()

    @classmethod
    def tearDownClass(cls):
        cls.pw.stop()
        cls.server.shutdown()
        shutil.rmtree(cls.folder, True)

    def open(self, name='index.html', width=1280, height=900, scheme='light', clock=None):
        # One browser per page: in one process, Chromium holds a single context.
        browser = self.pw.chromium.launch(args=LAUNCH_ARGS)
        self.addCleanup(browser.close)
        context = browser.new_context(viewport={'width': width, 'height': height}, color_scheme=scheme)
        page = context.new_page()
        errors = []
        page.on('pageerror', lambda e: errors.append(str(e)))
        self.addCleanup(lambda: self.assertEqual(errors, [], 'script errors'))
        if clock:
            page.clock.set_fixed_time(clock)
        requests = []
        page.on('request', lambda r: requests.append(r.url))
        page.goto(self.base + name)
        return page, requests

    def open_every_row(self, page):
        for _ in range(200):
            closed = page.query_selector('#t1 [data-row][aria-expanded="false"]')
            if not closed or not closed.is_visible():
                return
            closed.click()

    def open_info(self, page):
        # 0.11: 'How these counts were made' is a modal dialog; its fuller part is one disclosure inside it.
        page.click('#c5-t')
        more = page.query_selector('#c5 details.c5-more')
        if more and not more.evaluate('d => d.open'):
            page.click('#c5 details.c5-more > summary')
        return more

    def close_info(self, page):
        page.keyboard.press('Escape')

    def every_tab(self, page):
        for tab in ('tab-modes', 'tab-cat', 'tab-time', 'tab-hm', 'tab-cost', 'tab-entries'):
            page.click('#' + tab)
            yield tab

    def test_b12_no_request_but_the_page_itself(self):
        page, requests = self.open()
        list(self.every_tab(page))
        self.open_info(page); self.close_info(page)
        self.open_every_row(page)
        page.wait_for_timeout(300)
        self.assertEqual(requests, [self.base + 'index.html'])

    def test_b15_no_sentence_about_conduct_but_the_entries_own(self):
        for name, data in (('index.html', self.data), ('extras.html', self.extras)):
            self.no_judgement(name, data)

    def no_judgement(self, name, data):
        page, _ = self.open(name)
        self.open_info(page)
        for d in page.query_selector_all('#c5 .c5-extra details > summary'):
            d.click()
        texts = [page.inner_text('#c5')]
        self.close_info(page)
        for _ in self.every_tab(page):
            self.open_every_row(page)
            texts.append(page.inner_text('body'))
            texts += [el.get_attribute('data-tip') for el in page.query_selector_all('[data-tip]')]
        text = '\n'.join(texts)
        values = set()
        walk = lambda v: values.add(v) if isinstance(v, str) else [walk(x) for x in (v.values() if isinstance(v, dict) else v)] if isinstance(v, (dict, list)) else None
        walk(data)
        for v in sorted(values, key=len, reverse=True):
            if len(v) > 3:
                text = text.replace(v, ' ')
        judged = re.findall(r'(?i)\b(better|worse|best|worst|improv\w*|declin\w*|worsen\w*|good|bad|poor|excellent|'
                            r'rank\w*|grade\w*|trend\w*|healthy|unhealthy|alarming|concern\w*|careless|lazy|should be)\b', text)
        self.assertEqual(judged, [])

    def test_b17_tab_reaches_every_kind_of_control_with_a_visible_focus(self):
        page, _ = self.open()
        seen, missing_ring = [], []
        for _ in range(60):
            page.keyboard.press('Tab')
            info = page.evaluate('''() => { const a = document.activeElement; const s = getComputedStyle(a);
              return { id: a.id || a.className || a.tagName, ring: s.outlineStyle !== 'none' && parseFloat(s.outlineWidth) >= 2 }; }''')
            if info['id'] == 'BODY':  # past the last control, focus leaves the page
                continue
            seen.append(info['id'])
            if not info['ring']:
                missing_ring.append(info['id'])
        joined = ' '.join(seen)
        for want in ('skip', 'dd-session-b', 'dd-date-b', 'dd-mode-b', 'dd-harness-b', 'dd-model-b',
                     'q', 'reset', 'c5-t', 'tab-modes', 'kt-failure_mode', 'bar-row', 'tp-modes'):
            self.assertIn(want, joined)
        self.assertEqual(missing_ring, [])

    def test_b17_every_interaction_by_keyboard(self):
        page, _ = self.open()
        k = page.keyboard
        rows = lambda: page.eval_on_selector_all('#t1 tr.entry', 'r => r.length')
        # Session: open, type to find, choose.
        page.focus('#dd-session-b'); k.press('ArrowDown'); k.type('two'); k.press('Enter')
        self.assertIn('Session: Session two', page.inner_text('#chips'))
        self.assertEqual(rows(), 3)
        # Remove the chip from the keyboard.
        page.focus('#chips .x'); k.press('Enter')
        self.assertEqual(page.inner_text('#chips').strip(), '')
        # Date, Harness, Model: open with Enter, move, choose.
        for name, steps in (('date', 1), ('harness', 1), ('model', 1)):
            page.focus('#dd-%s-b' % name); k.press('Enter')
            for _ in range(steps):
                k.press('ArrowDown')
            k.press('Enter')
            self.assertEqual(page.evaluate('document.activeElement.id'), 'dd-%s-b' % name)
        self.assertEqual(len(page.query_selector_all('#chips .chip')), 3)
        page.focus('#reset'); k.press('Enter')
        self.assertEqual(len(page.query_selector_all('#chips .chip')), 0)
        # Escape closes an open dropdown and returns focus.
        page.focus('#dd-harness-b'); k.press('ArrowDown'); k.press('Escape')
        self.assertTrue(page.is_hidden('#dd-harness .dd-pop'))
        self.assertEqual(page.evaluate('document.activeElement.id'), 'dd-harness-b')
        # Search.
        page.focus('#q'); k.type('ledger'); page.wait_for_timeout(250)
        self.assertEqual(rows(), 1)
        page.focus('#reset'); k.press('Enter')
        # G1: a bar by Enter sets Mode and dims the rest; its tooltip shows on focus; Escape hides it; Enter clears.
        page.focus('#g1 .bar-row'); self.assertFalse(page.is_hidden('#tip'))
        self.assertRegex(page.inner_text('#tip'), r'\d+ entr')
        k.press('Escape'); self.assertTrue(page.is_hidden('#tip'))
        k.press('Enter')
        self.assertEqual(page.get_attribute('#g1 .bar-row[aria-pressed="true"]', 'data-mode'), 'mode-alpha')
        self.assertGreater(len(page.query_selector_all('#g1 .bar-row.dim')), 0)
        self.assertIn('Countered by', page.text_content('#g2'))
        # G2: a paired mode by keyboard.
        page.focus('#g2 [data-pair]'); k.press('Enter')
        self.assertIn('Mode: Plain delta', page.inner_text('#chips'))
        self.assertEqual(page.get_attribute('#kt-virtue', 'aria-selected'), 'true')
        page.focus('#reset'); k.press('Enter')
        # The kind tabs: arrows move, and the selection stays.
        page.focus('#kt-failure_mode'); k.press('ArrowRight')
        self.assertEqual(page.evaluate('document.activeElement.id'), 'kt-virtue')
        self.assertEqual(page.inner_text('#chips').strip(), '')
        # The section tabs: arrows, Home, End.
        page.focus('#tab-modes'); k.press('ArrowRight')
        self.assertEqual(page.get_attribute('#tab-cat', 'aria-selected'), 'true')
        self.assertFalse(page.is_hidden('#tp-cat'))
        page.focus('#tab-cat'); k.press('ArrowRight')
        self.assertEqual(page.get_attribute('#tab-time', 'aria-selected'), 'true')
        self.assertFalse(page.is_hidden('#tp-time'))
        # G3: each column takes focus and shows its tooltip.
        page.focus('#g3 g.col'); self.assertFalse(page.is_hidden('#tip'))
        self.assertIn('Labelling at closes', page.inner_text('#tip'))
        # G4: a bar sets Session.
        page.focus('#g4 .bar-row'); k.press('Enter')
        self.assertIn('Session:', page.inner_text('#chips'))
        page.focus('#reset'); k.press('Enter')
        page.focus('#tab-time'); k.press('ArrowRight')
        page.focus('#g5 [data-h]'); k.press('Enter')
        self.assertIn('Harness:', page.inner_text('#chips')); self.assertIn('Model:', page.inner_text('#chips'))
        page.focus('#reset'); k.press('Enter')
        page.focus('#tab-hm'); k.press('ArrowRight')
        page.focus('#g6 .bar-row'); self.assertIn('per billion', page.inner_text('#tip')); k.press('Enter')
        self.assertIn('Session:', page.inner_text('#chips'))
        page.focus('#reset'); k.press('Enter')
        page.focus('#g7 .conf-dot'); self.assertIn('confidence', page.inner_text('#tip')); k.press('Enter')
        self.assertIn('Mode:', page.inner_text('#chips'))
        page.focus('#reset'); k.press('Enter')
        page.focus('#tab-cost'); k.press('End')
        self.assertEqual(page.get_attribute('#tab-entries', 'aria-selected'), 'true')
        page.focus('#t1 [data-row]'); k.press('Enter')
        self.assertEqual(len(page.query_selector_all('#t1 tr.foot')), 1)
        self.assertEqual(page.get_attribute('#t1 [data-row]', 'aria-expanded'), 'true')
        page.focus('#tab-entries'); k.press('Home')
        self.assertEqual(page.get_attribute('#tab-modes', 'aria-selected'), 'true')
        # C5 opens from the header's info button as a modal and closes with Escape, focus back on the button.
        page.focus('#c5-t'); k.press('Enter')
        self.assertFalse(page.is_hidden('#c5'))
        k.press('Escape')
        self.assertTrue(page.is_hidden('#c5'))
        self.assertEqual(page.evaluate('document.activeElement.id'), 'c5-t')
        # The theme buttons.
        page.focus('[data-theme-set="dark"]'); k.press('Enter')
        self.assertEqual(page.get_attribute('html', 'data-theme'), 'dark')

    def test_b18_nothing_scrolls_sideways_at_320_pixels(self):
        for scheme, name in (('light', 'index.html'), ('dark', 'index.html'), ('light', 'extras.html')):
            page, _ = self.open(name, width=320, height=720, scheme=scheme)
            wide = lambda: page.evaluate('document.documentElement.scrollWidth - document.documentElement.clientWidth')
            self.assertEqual(wide(), 0)
            page.click('#filters-toggle')
            self.assertFalse(page.is_hidden('#dd-session-b'))
            page.click('#dd-session-b'); self.assertEqual(wide(), 0); page.keyboard.press('Escape')
            self.open_info(page)
            for d in page.query_selector_all('#c5 .c5-extra details > summary'):
                d.click()
            self.assertEqual(wide(), 0, name + ' info')
            self.assertLessEqual(page.eval_on_selector('#c5', 'e => e.getBoundingClientRect().right'), 320.5)
            self.close_info(page)
            for tab in self.every_tab(page):
                self.open_every_row(page)
                self.assertEqual(wide(), 0, '%s %s' % (name, tab))
                for sel in ('#g1 .bar-row', '#g4 .bar-row', '#t1 .desc'):
                    for el in page.query_selector_all(sel):
                        if el.is_visible():
                            box = el.bounding_box()
                            self.assertLessEqual(box['x'] + box['width'], 320.5, '%s %s' % (tab, sel))

    def test_b19_five_thousand_entries_open_and_redraw_in_time(self):
        page, _ = self.open('big.html')
        loaded = page.evaluate("performance.getEntriesByType('navigation')[0].loadEventEnd")
        self.assertEqual(page.inner_text('#c1 .core'), '5000')
        self.assertLess(loaded, 2000)
        took = page.evaluate('''() => new Promise((done) => { const li = document.querySelectorAll('#g1 .bar-row')[2];
          const t0 = performance.now(); li.click(); requestAnimationFrame(() => done(performance.now() - t0)); })''')
        self.assertLess(took, 250)
        InBrowser.timings = {'open_ms': round(loaded), 'redraw_ms': round(took)}
        print('\nB19: opened and drawn %d ms; Mode change redrawn %d ms' % (loaded, took))

    def test_b22_each_card_chart_and_selector_is_drawn(self):
        page, _ = self.open()
        for sel in ('#dd-session-b', '#dd-date-b', '#dd-mode-b', '#dd-harness-b', '#dd-model-b', '#q', '#reset', '#c5-t', '#newest',
                    '#c1 .core', '#c3 .core', '#c4 .core', '#c6 .core', '#c7 .core', '#built', '.kept'):
            self.assertTrue(page.is_visible(sel), sel)
        # 0.9: the Mode selector is back (0.8 removed it in error); Evidence stays removed.
        self.assertEqual(page.query_selector_all('#dd-evidence, #dd-evidence-b'), [])
        page.click('#dd-mode-b'); page.click('#dd-mode-lb [data-i="2"]')
        self.assertIn('Mode: All virtues', page.inner_text('#chips'))
        self.assertEqual(page.get_attribute('#kt-virtue', 'aria-selected'), 'true')
        page.click('#reset')
        self.assertEqual(page.inner_text('#c1 .core'), '8')
        drawn = {}
        for tab in self.every_tab(page):
            drawn[tab] = {g: page.is_visible('#' + g) for g in ('g1', 'g2', 'g8', 'g3', 'g4', 'g5', 'g6', 'g7', 't1')}
        self.assertEqual({t: [g for g, v in d.items() if v] for t, d in drawn.items()},
                         {'tab-modes': ['g1', 'g2'], 'tab-cat': ['g8'], 'tab-time': ['g3', 'g4'], 'tab-hm': ['g5'], 'tab-cost': ['g6', 'g7'],
                          'tab-entries': ['t1']})
        # The empty state.
        page, _ = self.open('empty.html')
        self.assertIn('No agent-ethics records were found in', page.inner_text('body'))
        self.assertTrue(page.is_hidden('#content'))

    def test_b27_the_threshold_is_the_only_cut_drawn(self):
        # 0.6: one threshold, read from the data, and no band, colour scale or verdict word.
        page, _ = self.open()
        page.click('#tab-cost')
        kinds = page.eval_on_selector_all('#g7 *', 'els => [...new Set(els.map(e => e.className.baseVal === undefined ? e.className : e.className.baseVal))]')
        self.assertEqual(sorted(k for k in kinds if k), sorted({'scroll', 'conf-scale', 'conf-row', 'conf-name', 'conf-axis', 'conf-dot above',
                         'conf-dot below', 'conf-threshold', 'conf-threshold-label', 'conf-v num', 'gk', 'absent'}))
        fills = page.eval_on_selector_all('#g7 .conf-dot.above', 'els => [...new Set(els.map(e => getComputedStyle(e, "::before").backgroundColor))]')
        self.assertEqual(len(fills), 1)
        page.click('#tab-entries')
        self.assertNotRegex(page.inner_text('#t1') + page.inner_text('#c7') + page.inner_text('#g7'),
                            r'(?i)\bband\b|high confidence|low confidence|critical|severe|high risk|deviation|stable')

    def test_a_confidence_threshold_is_read_from_the_data(self):
        page, _ = self.open()
        page.click('#tab-cost')
        self.assertTrue(page.is_visible('#g7 .conf-threshold'))
        label = page.text_content('#g7 .conf-threshold-label')
        self.assertIn('0.70', label); self.assertIn('config', label)
        self.assertEqual(page.eval_on_selector('#g7 .conf-threshold', 'e => e.style.left'), '70%')
        dots = dict(page.eval_on_selector_all('#g7 .conf-dot', 'els => els.map(e => [e.dataset.mode, [e.className, e.getAttribute("aria-label")]])'))
        self.assertIn('above', dots['mode-alpha'][0]); self.assertIn('at or above the threshold 0.70', dots['mode-alpha'][1])
        self.assertIn('below', dots['mode-beta'][0]); self.assertIn('below the threshold 0.70', dots['mode-beta'][1])
        # Above and below differ by shape too, not by colour alone (1.4.1): a filled dot and a ring.
        look = lambda sel: page.eval_on_selector(sel, 'e => getComputedStyle(e, "::before").backgroundColor')
        self.assertNotEqual(look('#g7 .conf-dot.above'), look('#g7 .conf-dot.below'))
        page.click('#tab-entries')
        self.assertIn('at or above the threshold 0.70', page.text_content('#t1'))
        self.assertIn('below the threshold 0.70', page.text_content('#t1'))
        page.click('#tab-modes'); page.click('#g1 [data-mode="mode-alpha"]')
        detail = page.text_content('#g2')
        self.assertIn('threshold 0.70', detail); self.assertIn('1 of 1 at or above', detail)
        self.assertTrue(page.is_visible('#g2 .conf-threshold'))
        # Without the setting the page draws vision 1.5's default, 0.85, and says it is the default.
        page, _ = self.open('no-threshold.html')
        page.click('#tab-cost')
        label = page.text_content('#g7 .conf-threshold-label')
        self.assertIn('0.85', label); self.assertIn('default', label); self.assertNotIn('provisional', label)

    def test_cards_are_stitchs_separate_cards_with_a_full_top_bar(self):
        # DESIGN.md 0.7: five cards, each its own bordered, rounded, lightly shadowed box with gaps between, and a
        # 3px bar across its whole top; Entries' bar runs from the failure colour into the virtue colour.
        for scheme in ('light', 'dark'):
            page, _ = self.open(scheme=scheme)
            cards = page.eval_on_selector_all('.kpi', '''els => els.map(e => { const s = getComputedStyle(e), b = getComputedStyle(e, '::before'), r = e.getBoundingClientRect();
                return { border: [s.borderTopWidth, s.borderRightWidth, s.borderBottomWidth, s.borderLeftWidth], radius: parseFloat(s.borderTopLeftRadius),
                         shadow: s.boxShadow, bg: s.backgroundColor, left: r.left, right: r.right, top: r.top, clip: s.overflow, bartop: parseFloat(b.top),
                         bar: { h: parseFloat(b.height), w: parseFloat(b.width), image: b.backgroundImage, colour: b.backgroundColor, pos: b.position } }; })''')
            self.assertEqual(len(cards), 5)
            for c in cards:
                # 0.11: a heavier bar that is the card's own top edge: no border above it, inside the card's radius.
                self.assertEqual(c['border'], ['0px', '1px', '1px', '1px'], scheme)
                self.assertGreaterEqual(c['radius'], 8, scheme)
                self.assertNotEqual(c['shadow'], 'none', scheme)
                self.assertGreaterEqual(c['bar']['h'], 3, scheme)  # 0.14: a 3-pixel bar on the compact card
                self.assertGreaterEqual(c['bar']['w'], c['right'] - c['left'] - 2.5, scheme)
                self.assertEqual(c['clip'], 'hidden', scheme)
                self.assertEqual(c['bartop'], 0, scheme)
            row = [c for c in cards if abs(c['top'] - cards[0]['top']) < 1]
            gaps = [b['left'] - a['right'] for a, b in zip(row, row[1:])]
            self.assertTrue(gaps and all(g >= 6 for g in gaps), gaps)
            # The summary is no longer one fused panel: the cards sit on the page, not on a shared surface.
            self.assertEqual(page.eval_on_selector('.summary', 'e => getComputedStyle(e).borderTopWidth'), '0px')
            entries, sessions, modes, cost, conf = (c['bar'] for c in cards)
            self.assertIn('linear-gradient', entries['image'])
            colours = [sessions['colour'], modes['colour'], cost['colour']]
            self.assertEqual(len(set(colours)), 3, colours)
            # Labelling cost and Identification confidence both come from Jev: one bar colour, shared by no other card.
            self.assertEqual(cost['colour'], conf['colour'])
            self.assertEqual(cost['image'], 'none')

    def test_jevs_colour_marks_its_cost_and_its_confidence_everywhere(self):
        page, _ = self.open()
        jev = page.eval_on_selector('.k-cost', "e => getComputedStyle(e, '::before').backgroundColor")
        page.click('#tab-cost')
        self.assertEqual(page.eval_on_selector('#g6 .bar-fill', 'e => getComputedStyle(e).backgroundColor'), jev)
        dot = page.eval_on_selector('#g7 .conf-dot.above', "e => getComputedStyle(e, '::before').backgroundColor")
        self.assertEqual(dot, jev)
        ring = page.eval_on_selector('#g7 .conf-dot.below', "e => getComputedStyle(e, '::before').boxShadow")
        self.assertIn(jev, ring)
        page.click('#tab-modes'); page.click('#g1 [data-mode="mode-alpha"]')
        pts = page.eval_on_selector_all('#g2 .conf-pt', "els => els.map(e => { const s = getComputedStyle(e); return s.backgroundColor + ' ' + s.boxShadow; })")
        self.assertTrue(pts)
        self.assertTrue(all(jev in p for p in pts), pts)
        for kind in ('fail', 'virt'):
            self.assertNotEqual(page.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--%s')" % kind).strip(), '')
        self.assertNotIn(jev, [page.eval_on_selector(s, "e => getComputedStyle(e, '::before').backgroundColor") for s in ('.k-sessions', '.k-modes')])

    def test_card_shapes_elsewhere_hold(self):
        page, _ = self.open()
        radius = lambda sel: page.eval_on_selector(sel, 'e => getComputedStyle(e).borderTopLeftRadius')
        for sel in ('.tp .panel', '.dd-btn', '#q', '#reset'):
            self.assertEqual(radius(sel), '4px', sel)
        page.click('#g1 .bar-row')
        self.assertGreaterEqual(float(radius('.chip').replace('px', '')), 999)
        # The section tabs are one connected, segmented control: a bordered track, the chosen tab filled and bold.
        track = page.eval_on_selector('.tabs', 'e => { const s = getComputedStyle(e); return [s.borderTopWidth, s.borderTopStyle, s.display]; }')
        self.assertEqual(track[:2], ['1px', 'solid'])
        on = page.eval_on_selector('#tab-modes', 'e => { const s = getComputedStyle(e); return [s.backgroundColor, parseInt(s.fontWeight)]; }')
        self.assertEqual(on[0], 'rgb(255, 254, 251)'); self.assertGreaterEqual(on[1], 600)

    def test_the_entries_table_pages_as_stitch_does(self):
        # 0.9, after Stitch's 'Entries Paginated': ten rows a page; Previous, a page chooser and Next in the panel's
        # heading, outside the rows, so they never scroll away; the page and its rows stated under the table.
        page, _ = self.open('big.html')
        page.click('#tab-entries')
        rows = lambda: page.eval_on_selector_all('#t1 tr.entry', 'r => r.length')
        self.assertEqual(rows(), 10)
        for sel in ('#t1-prev', '#t1-range', '#t1-next'):
            self.assertTrue(page.is_visible('.t1 .phead ' + sel), sel)
            self.assertIsNone(page.query_selector('#t1 ' + sel), sel)
        self.assertIn('Page 1 of 500', page.text_content('#t1-pages'))
        self.assertIn('rows 1–10 of 5,000', page.text_content('#t1-pages'))
        self.assertTrue(page.is_disabled('#t1-prev'))
        first = page.text_content('#t1 tr.entry')
        page.focus('#t1-next'); page.keyboard.press('Enter')
        self.assertIn('rows 11–20 of 5,000', page.text_content('#t1-pages'))
        self.assertNotEqual(page.text_content('#t1 tr.entry'), first)
        self.assertEqual(page.evaluate('document.activeElement.id'), 't1-next')
        page.select_option('#t1-range', index=4)
        self.assertIn('rows 41–50 of 5,000', page.text_content('#t1-pages'))
        self.assertEqual(page.eval_on_selector('#t1-range', 'e => e.options[e.selectedIndex].textContent'), '41–50')
        page.click('#dd-model-b'); page.click('#dd-model-lb [data-i="1"]')
        self.assertIn('Page 1 of', page.text_content('#t1-pages'))

    def test_the_page_fits_the_window_and_only_the_lower_containers_scroll(self):
        # 0.9: at desktop size the page fits the window; the header and cards stay put and only the lower containers
        # scroll inside themselves.
        page, _ = self.open('big.html', width=1280, height=800)
        doc = lambda: page.evaluate('[document.documentElement.scrollHeight, document.documentElement.clientHeight]')
        for tab in self.every_tab(page):
            h, c = doc()
            self.assertLessEqual(h, c, tab)
        page.click('#tab-modes')
        for sel in ('#g1', '#g2'):
            st = page.eval_on_selector(sel, 'e => { const s = getComputedStyle(e); return [s.overflowY, e.scrollHeight > e.clientHeight, e.getBoundingClientRect().bottom]; }')
            self.assertIn(st[0], ('auto', 'scroll'), sel)
            self.assertLessEqual(st[2], 800, sel)
        # The fixture's 60 sessions overflow G4: it scrolls inside itself and the cards above do not move.
        page.click('#tab-time')
        self.assertTrue(page.eval_on_selector('#g4', 'e => e.scrollHeight > e.clientHeight'))
        top = page.eval_on_selector('.kpis', 'e => e.getBoundingClientRect().top')
        page.eval_on_selector('#g4', 'e => { e.scrollTop = 400; }')
        self.assertGreater(page.eval_on_selector('#g4', 'e => e.scrollTop'), 0)
        self.assertEqual(page.eval_on_selector('.kpis', 'e => e.getBoundingClientRect().top'), top)
        # 0.10: no empty band between the header bar and the cards; the chips' row sits inside the bar, under the filters.
        self.assertIsNotNone(page.query_selector('header .hbar #chips'))
        gap = page.evaluate("document.querySelector('.kpis').getBoundingClientRect().top - document.querySelector('header .hbar').getBoundingClientRect().bottom")
        self.assertLessEqual(gap, 16)
        # Nothing moves when filters are set: the header bar and the cards stay where they were.
        where = lambda: [page.eval_on_selector(s, 'e => Math.round(e.getBoundingClientRect().top)') for s in ('.kpis', '.tabs')] + [page.eval_on_selector('header .hbar', 'e => Math.round(e.getBoundingClientRect().height)')]
        before = where()
        page.click('#dd-session-b'); page.keyboard.press('ArrowDown'); page.keyboard.press('ArrowDown'); page.keyboard.press('Enter')
        page.click('#dd-mode-b'); page.click('#dd-mode-lb [data-i="3"]')
        self.assertEqual(where(), before)
        page.click('#reset')
        page.click('#tab-entries')
        st = page.eval_on_selector('#t1', 'e => [getComputedStyle(e).overflowY, e.getBoundingClientRect().bottom]')
        self.assertIn(st[0], ('auto', 'scroll')); self.assertLessEqual(st[1], 800)
        # At phone width the window scrolls, and the header bar stays fixed to the top.
        page, _ = self.open('big.html', width=375, height=740)
        page.evaluate('window.scrollTo(0, 900)')
        self.assertGreater(page.evaluate('window.scrollY'), 0)
        self.assertEqual(page.eval_on_selector('header.top', 'e => Math.round(e.getBoundingClientRect().top)'), 0)

    def test_the_kind_tabs_read_failure_and_virtue_modes_with_one_rule(self):
        page, _ = self.open()
        self.assertEqual(page.eval_on_selector('#kt-failure_mode', 'e => e.firstChild.textContent.trim()'), 'Failure modes')
        self.assertEqual(page.eval_on_selector('#kt-virtue', 'e => e.firstChild.textContent.trim()'), 'Virtue modes')
        for t in ('#kt-failure_mode', '#kt-virtue'):
            page.click(t)
            st = page.eval_on_selector(t, 'e => { const s = getComputedStyle(e); return [s.textDecorationLine, parseFloat(s.borderBottomWidth)]; }')
            self.assertEqual(st[0], 'none', t); self.assertGreaterEqual(st[1], 2, t)

    def test_menus_mute_what_cannot_be_chosen(self):
        # 0.9: an option that would show no entry stays listed, muted, without a hover state, and cannot be chosen;
        # the arrow keys pass over it and a screen reader hears it as unavailable.
        page, _ = self.open()
        page.click('#dd-session-b'); page.keyboard.type('two'); page.keyboard.press('Enter')
        page.click('#dd-harness-b')
        zero = page.query_selector_all('#dd-harness-lb [role=option][aria-disabled="true"]')
        self.assertTrue(zero)
        live = page.query_selector('#dd-harness-lb [role=option]:not([aria-disabled="true"])')
        st = lambda el: page.evaluate('e => { const s = getComputedStyle(e); return [parseFloat(s.opacity), s.cursor]; }', el)
        self.assertLess(st(zero[0])[0], 0.75); self.assertEqual(st(zero[0])[1], 'default')
        self.assertEqual(st(live)[0], 1)
        zero[0].hover()
        self.assertNotIn('active', zero[0].get_attribute('class') or '')
        zero[0].click(force=True)
        self.assertFalse(page.is_hidden('#dd-harness .dd-pop'))
        self.assertNotIn('Harness:', page.inner_text('#chips'))
        for _ in range(6):
            page.keyboard.press('ArrowDown')
            self.assertNotEqual(page.eval_on_selector('#dd-harness-lb .active', 'e => e.getAttribute("aria-disabled")'), 'true')
        page.keyboard.press('Escape')

    def test_the_model_menu_lists_each_model_name_once(self):
        page, _ = self.open('models.html')
        page.click('#dd-model-b')
        labels = page.eval_on_selector_all('#dd-model-lb [role=option] .ol', 'els => els.map(e => e.textContent)')
        self.assertEqual(labels, ['All models'] + MODEL_NAMES + ['Not recorded'])
        page.click('#dd-model-lb [data-i="%d"]' % (1 + MODEL_NAMES.index('claude-sonnet-5-5')))
        want = sum('claude-sonnet-5-5' in m for m in [e['model'] for e in self.models['entries']])
        self.assertEqual(int(page.inner_text('#c1 .core')), want)
        self.assertIn('Model: claude-sonnet-5-5', page.inner_text('#chips'))
        page.click('#dd-model-b'); page.click('#dd-model-lb [data-i="%d"]' % (len(MODEL_NAMES) + 1))
        self.assertEqual(int(page.inner_text('#c1 .core')), sum(m.startswith('unrecorded') for m in [e['model'] for e in self.models['entries']]))
        self.assertIn('Model: Not recorded', page.inner_text('#chips'))
        page.click('#reset'); page.click('#dd-harness-b')
        self.assertIn('Not recorded', page.eval_on_selector_all('#dd-harness-lb .ol', 'els => els.map(e => e.textContent)'))
        page.keyboard.press('Escape')
        self.assertNotIn('unrecorded (the log entry', page.inner_text('body'))

    def test_no_placeholder_words(self):
        # 0.9: an empty value shows nothing: no 'none', 'NaN' or 'none settled' anywhere, and no confidence where none
        # was scored.
        for name, data in (('unscored.html', self.unscored), ('long.html', self.long), ('index.html', self.data)):
            page, _ = self.open(name)
            if name == 'unscored.html':
                self.assertEqual(page.inner_text('#c7 .core').strip(), '')
            texts = []
            for _ in self.every_tab(page):
                self.open_every_row(page)
                texts.append(page.inner_text('body'))
            page.click('#tab-modes')
            for mode in page.eval_on_selector_all('#g1 .bar-row', 'els => els.map(e => e.dataset.mode)')[:6]:
                page.click('#g1 [data-mode="%s"]' % mode); texts.append(page.inner_text('#g2')); page.click('#g1 [data-mode="%s"]' % mode)
            text = '\n'.join(texts)
            # The data's own words stand: a fixture field that reads 'none' is the record, not the page's placeholder.
            values = set()
            walk = lambda v: values.add(v) if isinstance(v, str) else [walk(x) for x in (v.values() if isinstance(v, dict) else v)] if isinstance(v, (dict, list)) else None
            walk(data)
            for v in sorted(values, key=len, reverse=True):
                if len(v) > 3:
                    text = text.replace(v, ' ')
            self.assertNotRegex(text, r'(?i)\bnone\b|\bNaN\b|none settled', name)

    def test_chips_under_the_header_take_their_familys_colour(self):
        page, _ = self.open()
        tok = lambda name: page.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--%s').trim()" % name)
        rgb = lambda hexc: 'rgb(%d, %d, %d)' % tuple(int(hexc.lstrip('#')[i:i + 2], 16) for i in (0, 2, 4))
        look = lambda sel: page.eval_on_selector(sel, 'e => { const s = getComputedStyle(e); return [s.color, s.backgroundColor]; }')
        self.assertEqual(look('#newest'), [rgb(tok('emerald-ink')), rgb(tok('emerald-bg'))])
        page.click('#dd-session-b'); page.keyboard.type('two'); page.keyboard.press('Enter')
        self.assertEqual(look('#chips .chip'), [rgb(tok('emerald-ink')), rgb(tok('emerald-bg'))])
        page.click('#reset'); page.click('#g1 [data-mode="mode-alpha"]')
        self.assertEqual(look('#chips .chip'), [rgb(tok('fail-ink')), rgb(tok('fail-bg'))])
        page.click('#reset'); page.click('#kt-virtue'); page.click('#g1 [data-mode="virtue-delta"]')
        self.assertEqual(look('#chips .chip'), [rgb(tok('virt-ink')), rgb(tok('virt-bg'))])

    def spark(self, page):
        return page.eval_on_selector('#g2 svg.spark', '''e => ({ label: e.getAttribute('aria-label'), values: e.dataset.values.split(',').map(Number),
            d: e.querySelector('.spark-line').getAttribute('d'), w: e.getBoundingClientRect().width, h: e.getBoundingClientRect().height,
            stroke: getComputedStyle(e.querySelector('.spark-line')).stroke, end: !!e.querySelector('circle.spark-end'),
            figs: (e.closest('.spark-row') || e).querySelector('.spark-figs') ? e.closest('.spark-row').querySelector('.spark-figs').textContent : null })''')

    def test_the_detail_panel_draws_a_sparkline_of_the_chosen_mode(self):
        # DESIGN.md 0.7: a small smooth line of the running total, beside its figures, as Stitch draws it.
        page, _ = self.open()
        page.click('#g1 [data-mode="mode-alpha"]')
        s = self.spark(page)
        self.assertEqual(page.get_attribute('#g2 svg.spark', 'role'), 'img')
        self.assertIn('3 entries', s['label'])
        self.assertIn('14 Sept 2026: 1', s['label'])
        self.assertIn('running total', s['label'])
        # A running total never falls, and ends at the count in view.
        self.assertEqual(s['values'], sorted(s['values']))
        self.assertEqual(s['values'][-1], 3)
        # Smooth: drawn as curves, not a polyline; small, as Stitch's 144 by 32; an end dot; figures beside it.
        self.assertRegex(s['d'], r'^M[^A-Za-z]+C')
        self.assertLessEqual(s['w'], 160); self.assertLessEqual(s['h'], 40)
        self.assertTrue(s['end'])
        self.assertIsNotNone(s['figs'])
        self.assertIn('3', s['figs'])
        self.choose_date(page, 'month')
        s = self.spark(page)
        self.assertIn('2 entries', s['label']); self.assertNotIn('Sept', s['label']); self.assertEqual(s['values'][-1], 2)
        # Every other selector applies too: Session two's one entry of the mode this month.
        page.click('#dd-session-b'); page.keyboard.type('two'); page.keyboard.press('Enter')
        self.assertIn('1 entry', self.spark(page)['label'])
        page.click('#reset')
        page.click('#kt-virtue'); page.click('#g1 [data-mode="virtue-delta"]')
        self.assertEqual(self.spark(page)['stroke'], page.eval_on_selector('#g2 .key.virt', 'e => getComputedStyle(e).backgroundColor'))

    def test_the_detail_panel_draws_the_kinds_sparkline_before_a_mode_is_chosen(self):
        # The right-hand detail carries a sparkline for failures and for virtues before any mode is chosen.
        page, _ = self.open()
        fails = int(page.text_content('#kt-n-f')); virts = int(page.text_content('#kt-n-v'))
        s = self.spark(page)
        self.assertEqual(s['values'][-1], fails)
        self.assertEqual(s['stroke'], page.eval_on_selector('#c1 .key.fail', 'e => getComputedStyle(e).backgroundColor'))
        page.click('#kt-virtue')
        s = self.spark(page)
        self.assertEqual(s['values'][-1], virts)
        self.assertEqual(s['stroke'], page.eval_on_selector('#c1 .key.virt', 'e => getComputedStyle(e).backgroundColor'))
        # A mode chosen and cleared again returns the kind's line.
        page.click('#g1 .bar-row'); page.click('#chips .x')
        self.assertEqual(self.spark(page)['values'][-1], virts)

    def choose_date(self, page, choice):
        page.click('#dd-date-b')
        page.click('#dd-date-lb [data-i="%d"]' % {'all': 0, 'latest': 1, 'week': 2, 'month': 3}[choice])
        return int(page.inner_text('#c1 .core'))

    def date_option(self, page, choice):
        page.click('#dd-date-b')
        li = page.query_selector('#dd-date-lb [data-i="%d"]' % {'all': 0, 'latest': 1, 'week': 2, 'month': 3}[choice])
        got = (li.query_selector('.opt-n').evaluate('e => e.firstChild.textContent'), li.get_attribute('aria-disabled'))
        page.keyboard.press('Escape')
        return got

    def test_date_windows_are_the_builds(self):
        # D5 has one home, the reader: the page reads build.windows and computes none of its own. The browser's clock
        # is set far from the build's, so a page that computed its own windows would disagree.
        for name, clock, want in (('index.html', '2026-12-02T09:00:00+11:00', {'latest': 2, 'week': 2, 'month': 5}),
                                  ('september.html', '2026-10-20T09:00:00+11:00', {'latest': 3, 'week': 3, 'month': 3})):
            for choice, n in want.items():
                page, _ = self.open(name, clock=clock)
                self.assertEqual(self.choose_date(page, choice), n, '%s, %s at %s' % (name, choice, clock))
        page, _ = self.open('september.html', clock='2026-10-20T09:00:00+11:00')
        page.click('#dd-date-b')
        self.assertIn('14 Sept to 20 Sept 2026', page.text_content('#dd-date-lb'))
        self.assertIn('September 2026', page.text_content('#dd-date-lb'))

    def test_latest_with_a_session_is_that_sessions_latest_close(self):
        page, _ = self.open(clock='2026-12-02T09:00:00+11:00')
        page.click('#dd-session-b'); page.keyboard.type('one'); page.keyboard.press('Enter')
        self.assertEqual(self.choose_date(page, 'latest'), 3)
        page, _ = self.open('september.html')
        page.click('#dd-session-b'); page.keyboard.type('two'); page.keyboard.press('Enter')
        # 0.9: a window holding none of the session's entries is listed with its count of 0 and cannot be chosen.
        self.assertEqual(self.date_option(page, 'latest'), ('0', 'true'))

    def test_without_windows_the_three_windows_hold_nothing(self):
        page, _ = self.open('no-windows.html')
        for choice in ('latest', 'week', 'month'):
            self.assertEqual(self.date_option(page, choice), ('0', 'true'), choice)
        page.click('#dd-date-b')
        self.assertIn('not in the data', page.text_content('#dd-date-lb'))

    def test_a_greek_name_is_shortened_where_it_is_a_label(self):
        page, _ = self.open('long.html')
        roster = self.long['roster']['failure_modes'] + self.long['roster']['virtues']
        whole = {m['id']: m['greek_name'] for m in roster}
        whole_term = {m['id']: m['computing_term'] for m in roster}
        labels = []
        labels += page.eval_on_selector_all('#g1 .bar-name', 'els => els.map(e => [e.closest("[data-mode]").dataset.mode, e.textContent])')
        page.click('#kt-virtue')
        labels += page.eval_on_selector_all('#g1 .bar-name', 'els => els.map(e => [e.closest("[data-mode]").dataset.mode, e.textContent])')
        page.click('#tab-entries')
        labels += page.eval_on_selector_all('#t1 tr.entry', 'rows => rows.map(r => [null, r.querySelector(".ml").textContent])')
        page.click('#tab-cost')
        labels += page.eval_on_selector_all('#g7 .conf-name', 'els => els.map(e => [null, e.textContent])')
        labels += [[None, t] for t in page.eval_on_selector_all('[data-tip]', 'els => els.map(e => e.dataset.tip)')]
        self.assertGreater(len(labels), 10)
        for mode, text in labels:
            for line in list(whole.values()) + list(whole_term.values()):
                self.assertNotIn(line[:40], text)
            if mode in SHORT:
                tail = ''.join(' · ' + x for x in (SHORT[mode], SHORT_TERM[mode]) if x)
                self.assertTrue(text.replace('\n', ' ').rstrip().endswith(tail) if tail else 'none' not in text, text)
        # 0.9: the detail panel leads with the computing term's opening clause and gives the Greek name's opening
        # phrase; the whole lines stay only behind a closed disclosure, and an absent one shows nothing.
        for mode in ('mode-alpha', 'mode-beta', 'mode-gamma', 'virtue-delta'):
            page.click('#tab-modes')
            page.click('#kt-virtue' if mode.startswith('virtue') else '#kt-failure_mode')
            page.click('#g1 [data-mode="%s"]' % mode)
            shown = page.inner_text('#g2')
            lead = page.query_selector('#g2 .detail-lead')
            if LEAD[mode]:
                self.assertEqual(lead.inner_text().strip(), LEAD[mode])
                # It leads: straight under the name, before anything else in the panel.
                self.assertEqual(page.eval_on_selector('#g2 .detail-lead', 'e => e.previousElementSibling.className'), 'detail-names')
            else:
                self.assertIsNone(lead)
            ref = page.query_selector('#g2 .greek-ref')
            if GREEK_REF[mode]:
                self.assertEqual(ref.inner_text().strip(), GREEK_REF[mode])
            else:
                self.assertIsNone(ref)
            self.assertNotIn(whole[mode][:60], shown)
            self.assertNotIn(whole_term[mode][:60], shown)
            self.assertIn(whole[mode], page.text_content('#g2 details.whole'))
            self.assertFalse(page.eval_on_selector('#g2 details.whole', 'd => d.open'))
            self.assertNotRegex(shown, r'(?i)none settled')
            page.click('#reset')

    def test_a_plain_name_drops_its_full_stop_where_it_is_a_label(self):
        # The canon line ends 'Plain alpha.'; as a label it reads 'Plain alpha' (DESIGN.md 0.5).
        page, _ = self.open('long.html')
        texts = page.eval_on_selector_all('#g1 .bar-name b', 'els => els.map(e => e.textContent)')
        page.click('#g1 [data-mode="mode-alpha"]')
        texts += [page.inner_text('#chips'), page.text_content('#g2 .detail-names')]
        texts += page.eval_on_selector_all('#g2 .pairs b', 'els => els.map(e => e.textContent)')
        texts += page.eval_on_selector_all('[data-tip]', 'els => els.map(e => e.dataset.tip)')
        page.click('#tab-entries')
        texts += page.eval_on_selector_all('#t1 .ml b', 'els => els.map(e => e.textContent)')
        page.click('#tab-cost')
        texts += page.eval_on_selector_all('#g7 .conf-name b', 'els => els.map(e => e.textContent)')
        joined = '\n'.join(texts)
        self.assertIn('Plain alpha', joined)
        self.assertIn('Plain delta', joined)
        self.assertNotRegex(joined, r'Plain (alpha|beta|gamma|delta)\.')

    def test_the_heading_reads_the_ruled_words(self):
        # The heading's ruled words (DESIGN.md 0.5) and the tab title.
        page, _ = self.open()
        self.assertEqual(page.title(), 'Agent ethics dashboard')
        self.assertEqual(page.text_content('header h1').strip(), 'Agent ethics')
        self.assertEqual(page.text_content('header .subtitle').strip(), 'AI with virtue')
        # 0.10: no blue dot, no italics, no full stop, the new tagline, a little larger.
        self.assertEqual(page.text_content('header .tagline').strip(), "Your agent's moral compass")
        self.assertEqual(' '.join(page.inner_text('header .slug').split()), "AI with virtue · Your agent's moral compass")
        self.assertEqual(page.query_selector_all('header .badge-dot, header h1 span'), [])
        style = lambda sel: page.eval_on_selector(sel, 'e => { const s = getComputedStyle(e); return [s.fontStyle, parseFloat(s.fontSize), s.color]; }')
        sub, tag = style('header .subtitle'), style('header .tagline')
        self.assertEqual(sub[0], 'normal'); self.assertEqual(tag[0], 'normal')
        self.assertGreaterEqual(page.eval_on_selector('header .slug', 'e => parseFloat(getComputedStyle(e).fontSize)'), 12.5)
        self.assertTrue(tag[1] < sub[1] or tag[2] != sub[2], 'the tagline is set quieter than the subtitle')
        # 0.8: the subtitle and tagline are a small slug under the heading; no prose line under it. The newest close is
        # Stitch's 'Latest close' chip in the bar; the build time, roster revision and kept line move to the footer.
        order = page.evaluate("""() => ['header h1', 'header .subtitle', 'header .tagline']
          .map(s => document.querySelector(s)).map((e, i, all) => i === 0 || (all[i - 1].compareDocumentPosition(e) & Node.DOCUMENT_POSITION_FOLLOWING) ? 1 : 0)""")
        self.assertEqual(order, [1] * 3)
        self.assertIsNotNone(page.query_selector('header .slug .subtitle'))
        self.assertLess(page.eval_on_selector('header .slug', 'e => parseFloat(getComputedStyle(e).fontSize)'),
                        page.eval_on_selector('header h1', 'e => parseFloat(getComputedStyle(e).fontSize)'))
        header = page.inner_text('header')
        for gone in ('Built', 'Roster revision', 'Kept on this machine', 'Newest close'):
            self.assertNotIn(gone, header)
        self.assertEqual(page.query_selector_all('#meta'), [])
        # 0.12: the chip is the date alone, no label word and no time; its name for a screen reader says what it is.
        newest = page.eval_on_selector('header #newest', 'e => [...e.childNodes].filter(n => !(n.classList && n.classList.contains("visually-hidden"))).map(n => n.textContent).join("").trim()')
        self.assertEqual(newest, '19 Oct 2026')
        self.assertIn('Latest close', page.text_content('header #newest'))
        self.assertEqual(page.eval_on_selector('#newest', 'e => parseFloat(getComputedStyle(e).borderTopLeftRadius)') > 0, True)
        foot = page.inner_text('footer')
        self.assertIn('Built', foot); self.assertIn('roster revision', foot)
        self.assertIn('Kept on this machine. Nothing on this page was sent anywhere.', foot)
        self.assertIsNotNone(page.query_selector('footer #built'))
        # One compact bar: the heading, the filters, Reset, the info button and the theme toggle share it.
        for sel in ('#dd-session-b', '#dd-date-b', '#dd-mode-b', '#dd-harness-b', '#dd-model-b', '#q', '#reset', '[data-theme-set="dark"]'):
            self.assertIsNotNone(page.query_selector('header ' + sel), sel)
        # 0.12: the info button moves to the end of the main tab row, outside the tablist.
        self.assertIsNone(page.query_selector('header #c5-t'))
        self.assertTrue(page.evaluate("(() => { const b = document.querySelector('#c5-t'), t = document.querySelector('.tabs'); return !t.contains(b) && b.parentElement === t.parentElement && !!(t.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING); })()"))
        # 0.9: the bar itself; the chips' row under it is kept open so nothing moves when a filter is set. 0.12's menu
        # headings add a line.
        self.assertLess(page.eval_on_selector('header .hbar', 'e => e.getBoundingClientRect().height'), 96)
        # 0.12: a heading above each menu, and a longer Search box with an icon.
        self.assertEqual(page.eval_on_selector_all('header .ctl > .lbl', 'els => els.filter(e => e.offsetHeight > 1).map(e => e.textContent.trim())')[:5],
                         ['Session', 'Date', 'Mode', 'Harness', 'Model'])
        for d in ('session', 'harness'):
            lb, bt = (page.eval_on_selector(sel, 'e => e.getBoundingClientRect().bottom') for sel in ('#dd-%s-l' % d, '#dd-%s-b' % d))
            self.assertLess(lb, bt)
        self.assertEqual(page.get_attribute('#q', 'placeholder'), 'Search')
        self.assertGreaterEqual(page.eval_on_selector('#q', 'e => e.getBoundingClientRect().width'), 180)
        self.assertIsNotNone(page.query_selector('header .search svg'))
        # Each menu's value names it too.
        self.assertEqual(page.inner_text('#dd-harness-b').strip(), 'All harnesses')
        self.assertEqual(page.inner_text('#dd-model-b').strip(), 'All models')

    def test_card_titles_are_stitchs(self):
        page, _ = self.open()
        titles = page.eval_on_selector_all('.kpi-h', 'els => els.map(e => e.textContent.trim())')
        # 0.11: sentence case, and 'Cost' for 'Labelling cost'.
        self.assertEqual(titles, ['Entries', 'Sessions', 'Modes seen', 'Cost', 'Confidence'])
        self.assertEqual(page.eval_on_selector_all('.kpi-h', 'els => [...new Set(els.map(e => getComputedStyle(e).textTransform))]'), ['none'])

    def test_chips_throughout(self):
        # 0.8: Stitch's chips, a tinted pill in each family's colour, wherever a supporting value or a kind is marked.
        page, _ = self.open()
        tok = lambda name: page.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--%s').trim()" % name)
        rgb = lambda hexc: 'rgb(%d, %d, %d)' % tuple(int(hexc.lstrip('#')[i:i + 2], 16) for i in (0, 2, 4))
        chip = lambda el: page.evaluate('e => { const s = getComputedStyle(e); return [s.color, s.backgroundColor, parseFloat(s.borderTopLeftRadius)]; }', el)
        def family(sel, fam, at_least=1):
            els = page.query_selector_all(sel)
            self.assertGreaterEqual(len(els), at_least, sel)
            for el in els:
                c = chip(el)
                # 0.14: in the compact cards the supporting values are plain text in the family's ink, with no pill.
                if sel.startswith('#c'):
                    self.assertEqual(c[:2], [rgb(tok(fam + '-ink')), 'rgba(0, 0, 0, 0)'], sel)
                    continue
                self.assertEqual(c[:2], [rgb(tok(fam + '-ink')), rgb(tok(fam + '-bg'))], sel)
                self.assertGreaterEqual(c[2], 8, sel)
        family('#c1 .tag.fail', 'fail'); family('#c1 .tag.virt', 'virt')
        family('#c3 .tag.emerald', 'emerald'); family('#c4 .tag.fail', 'fail'); family('#c4 .tag.virt', 'virt')
        family('#c6 .tag', 'jev', 1); family('#c7 .tag', 'jev', 1)  # 0.13: Per mode and Scored only
        # 0.12: label first, then the number in regular weight, on every card chip.
        self.assertEqual(' '.join(page.inner_text('#c1 .tag.fail').split()), 'Failures 5'); self.assertEqual(' '.join(page.inner_text('#c1 .tag.virt').split()), 'Virtues 2')
        for sel in ('#c1 .tag .n', '#c3 .tag .n', '#c6 .tag .n', '#c7 .tag .n'):
            ws = page.eval_on_selector_all(sel, 'els => els.map(e => parseInt(getComputedStyle(e).fontWeight))')
            self.assertTrue(ws, sel); self.assertTrue(all(w <= 450 for w in ws), (sel, ws))
        self.assertTrue(page.inner_text('#c3 .tag.emerald').startswith('Complete closes'))
        # The kind tabs' counts, and every section tab's count, are chips.
        family('#kt-n-f', 'fail'); family('#kt-n-v', 'virt')
        for t in ('tab-modes', 'tab-time', 'tab-hm', 'tab-cost', 'tab-entries'):
            n = page.query_selector('#%s .tab-n' % t)
            self.assertIsNotNone(n, t)
            self.assertEqual(n.inner_text().strip(), page.inner_text('#c1 .core').strip(), t)
            self.assertGreaterEqual(chip(n)[2], 8, t)
        # The detail panel: its kind mark and its counters.
        page.click('#g1 [data-mode="mode-alpha"]')
        family('#g2 .detail-kind .tag.fail', 'fail')
        family('#g2 .pairs [data-pair].tag.virt', 'virt')
        page.click('#kt-virtue'); page.click('#g1 [data-mode="virtue-delta"]')
        family('#g2 .detail-kind .tag.virt', 'virt')
        family('#g2 .pairs [data-pair].tag.fail', 'fail')
        # The entries table marks each row's kind with a chip.
        page.click('#reset'); page.click('#tab-entries')
        rows = page.query_selector_all('#t1 tr.entry')
        self.assertTrue(rows)
        for r in rows:
            self.assertIsNotNone(r.query_selector('.ml .tag'))
        family('#t1 .ml .tag.fail', 'fail'); family('#t1 .ml .tag.virt', 'virt')

    def test_vendor_chips_in_the_harness_and_model_tab(self):
        # 0.8: each harness and model carries a chip naming its vendor, read from its id through one table in the
        # page; a verified colour shows only as a dot in a neutral outlined chip, so it never reads as a kind or as Jev.
        page, _ = self.open('vendors.html')
        self.assertEqual(page.query_selector_all(':not(#tp-hm) .vend:not(#tp-hm .vend)'), [])  # none outside the Harness and model tab
        page.click('#tab-hm')
        rows = page.eval_on_selector_all('#g5 tbody tr', '''rows => rows.map(r => [...r.querySelectorAll('td')].slice(0, 2).map(td => {
            const v = td.querySelector('.vend'), sw = v && v.querySelector('.sw'), s = v && getComputedStyle(v);
            return { id: td.querySelector('.vid').textContent, vendor: v && v.dataset.vendor, mono: v && v.querySelector('.mono').textContent,
                     name: v && v.querySelector('.visually-hidden').textContent, sw: sw ? getComputedStyle(sw).backgroundColor : null,
                     bg: s && s.backgroundColor, border: s && s.borderTopWidth, colour: s && s.color }; }))''')
        want = {}
        for (h, hv), (m, mv) in VENDOR_CASES:
            want[h] = hv; want[m] = mv
        seen = set()
        ink = page.evaluate("getComputedStyle(document.body).color")
        for cells in rows:
            for c in cells:
                self.assertEqual(c['vendor'], want[c['id']], c['id'])
                self.assertTrue(c['mono'].strip(), c['id'])
                self.assertTrue(c['name'].strip(), c['id'])
                self.assertEqual(c['border'], '1px', c['id'])
                self.assertEqual(c['colour'], ink, c['id'])
                self.assertIn(c['bg'], ('rgba(0, 0, 0, 0)', page.evaluate("getComputedStyle(document.querySelector('.panel')).backgroundColor")), c['id'])
                hexc = VENDOR_COLOURS.get(c['vendor'])
                if hexc:
                    self.assertEqual(c['sw'], 'rgb(%d, %d, %d)' % tuple(int(hexc[i:i + 2], 16) for i in (1, 3, 5)), c['id'])
                else:
                    self.assertIsNone(c['sw'], c['id'])
                seen.add(c['id'])
        self.assertEqual(seen, set(want))
        # Elsewhere the page keeps the vendor out: the cards, the modes and the entries carry no vendor chip.
        for t in ('tab-modes', 'tab-time', 'tab-cost', 'tab-entries'):
            page.click('#' + t)
            self.assertEqual(page.query_selector_all('.tp:not([hidden]) .vend, .kpis .vend'), [], t)

    def test_the_counting_line_is_a_modal_behind_the_info_button(self):
        # 0.11: a modal dialog moving nothing behind it, holding what 0.5's panel held: the 'Counted from' line and its
        # scope. Of the fuller breakdown only what a demand needs stays, behind one disclosure: the files refused (B8)
        # and the data's optional top-level members (B28).
        page, _ = self.open()
        self.assertTrue(page.is_hidden('#c5'))
        self.assertEqual(page.get_attribute('#c5-t', 'aria-expanded'), 'false')
        self.assertEqual(page.get_attribute('#c5-t', 'aria-controls'), 'c5')
        self.assertIn('How these counts were made', page.get_attribute('#c5-t', 'aria-label'))
        top = page.eval_on_selector('.kpis', 'e => e.getBoundingClientRect().top')
        page.click('#c5-t')
        self.assertEqual(page.get_attribute('#c5-t', 'aria-expanded'), 'true')
        self.assertTrue(page.eval_on_selector('#c5', 'e => e.tagName === "DIALOG" && e.matches(":modal")'))
        self.assertEqual(page.eval_on_selector('.kpis', 'e => e.getBoundingClientRect().top'), top)
        text = page.inner_text('#c5')
        self.assertIn('Counted from', text); self.assertIn('Follows the Session and Date selectors only', text)
        for gone in ('Sent to the labelling service', 'Labeller, as recorded', 'Failure capture', 'Usage that could not be read'):
            self.assertNotIn(gone, page.text_content('#c5'))
        more = page.query_selector('#c5 details.c5-more')
        self.assertFalse(more.evaluate('d => d.open'))
        page.click('#c5 details.c5-more > summary')
        self.assertIn('fixture/entries/broken.jsonl', page.inner_text('#c5'))
        # Focus stays inside while it is open; Escape closes it and focus returns to the button.
        for _ in range(8):
            page.keyboard.press('Tab')
            self.assertTrue(page.evaluate('!!document.activeElement.closest("#c5")'))
        page.keyboard.press('Escape')
        self.assertTrue(page.is_hidden('#c5'))
        self.assertEqual(page.evaluate('document.activeElement.id'), 'c5-t')
        self.assertEqual(page.get_attribute('#c5-t', 'aria-expanded'), 'false')
        # Its controls are 24 pixels or more.
        page.click('#c5-t')
        small = page.evaluate('''() => [...document.querySelectorAll('#c5 button, #c5 summary')].map(e => e.getBoundingClientRect()).filter(r => r.height < 24).length''')
        self.assertEqual(small, 0)

    ROWS = ('.r1', '.r2', '.r3', '.sup')

    def rows(self, page):
        return page.eval_on_selector_all('.kpi', '''(els, rows) => els.map(e => rows.map(r => { const x = e.querySelector(r); return x ? Math.round(x.getBoundingClientRect().top - e.getBoundingClientRect().top) : null; }))''', list(self.ROWS))

    def test_the_cards_share_one_grid_in_every_view(self):
        # 0.13: four rows at the same heights in every card, every view and both widths (B33).
        for width in (1280, 375):
            page, _ = self.open(width=width)
            first = self.rows(page)
            self.assertEqual(len(first), 5)
            self.assertTrue(all(None not in r for r in first), first)
            self.assertEqual(len(set(map(tuple, first))), 1, first)
            heights = page.eval_on_selector('.kpi', '''(e, rows) => rows.map(r => Math.round(e.querySelector(r).getBoundingClientRect().height))''', list(self.ROWS))
            self.assertEqual(heights, [24, 40, 40, 24])  # 0.14: the figure and its visual share the second row
            for c in ('k-entries', 'k-sessions', 'k-modes', 'k-cost', 'k-conf'):
                page.click('.kpi.%s .views [role=tab]:nth-child(2)' % c)
            self.assertEqual(self.rows(page), first)

    def test_each_card_has_two_views_as_tabs(self):
        # 0.13: a pair of view chips at the top right of each card, behaving as the section tabs do (B34).
        page, _ = self.open()
        names = page.eval_on_selector_all('.kpi .views', 'els => els.map(e => [e.getAttribute("role"), ...[...e.querySelectorAll("[role=tab]")].map(t => t.textContent.trim())])')
        self.assertEqual(names, [['tablist', 'Split', 'Over time'], ['tablist', 'Over time', 'By harness'], ['tablist', 'Failures', 'Virtues'],
                                 ['tablist', 'Total', 'By harness'], ['tablist', 'Median', 'Spread']])
        card = '.kpi.k-entries'
        tabs = lambda: page.eval_on_selector_all(card + ' .views [role=tab]', 'els => els.map(e => [e.getAttribute("aria-selected"), e.tabIndex])')
        self.assertEqual(tabs(), [['true', 0], ['false', -1]])
        panel = page.get_attribute(card + ' .views [role=tab][aria-selected="true"]', 'aria-controls')
        self.assertEqual(page.eval_on_selector('#' + panel, 'e => e.getAttribute("role")'), 'tabpanel')
        before = [page.inner_text(card + ' .r1'), page.inner_text(card + ' .sup'), page.inner_html(card + ' .r3')]
        page.focus(card + ' .views [role=tab][aria-selected="true"]'); page.keyboard.press('ArrowRight')
        self.assertEqual(tabs(), [['false', -1], ['true', 0]])
        self.assertEqual(page.evaluate('document.activeElement.textContent.trim()'), 'Over time')
        after = [page.inner_text(card + ' .r1'), page.inner_text(card + ' .sup'), page.inner_html(card + ' .r3')]
        self.assertEqual(after[:2], before[:2]); self.assertNotEqual(after[2], before[2])
        page.keyboard.press('Home'); self.assertEqual(tabs()[0][0], 'true')
        page.keyboard.press('End'); self.assertEqual(tabs()[1][0], 'true')
        # A selector change keeps the view; Reset returns every card to its default.
        page.click('#dd-session-b'); page.keyboard.type('two'); page.keyboard.press('Enter')
        self.assertEqual(tabs()[1][0], 'true')
        page.click('#reset')
        self.assertEqual(page.eval_on_selector_all('.kpi .views [role=tab]:first-child', 'els => els.map(e => e.getAttribute("aria-selected"))'), ['true'] * 5)

    def test_the_cards_views_draw_the_data_in_view(self):
        # 0.13: plain bars only, one visual per view, in the families' colours.
        page, _ = self.open()
        view = self.data['entries']
        kinds = [e['kind'] for e in view]
        f, v, o = kinds.count('failure_mode'), kinds.count('virtue'), kinds.count('not_in_roster')
        r3 = lambda c: '.kpi.%s .r3' % c
        pick = lambda c, i: page.click('.kpi.%s .views [role=tab]:nth-child(%d)' % (c, i))
        self.assertEqual(page.query_selector_all('.kpi circle, .kpi path.track, .kpi .ring'), [])
        # Entries: Split, one bar of failures against virtues and the not-in-roster segment; Over time, stacked columns.
        segs = page.eval_on_selector_all(r3('k-entries') + ' rect.seg', 'els => els.map(e => [e.dataset.kind, +e.dataset.n])')
        self.assertEqual(segs, [['failure_mode', f], ['virtue', v], ['not_in_roster', o]])
        pick('k-entries', 2)
        days = len({e['date'] for e in view})
        self.assertEqual(len({x for x in page.eval_on_selector_all(r3('k-entries') + ' rect.col', 'els => els.map(e => e.dataset.k)')}), days)
        # Sessions: Over time, a bar for each day holding sessions; By harness, a segment per harness.
        bars = page.eval_on_selector_all(r3('k-sessions') + ' rect.col', 'els => els.map(e => +e.dataset.n)')
        per_day = {}
        for e in view:
            per_day.setdefault(e['date'], set()).add(e['session'])
        self.assertEqual(sorted(bars), sorted(len(x) for x in per_day.values()))
        pick('k-sessions', 2)
        harness = {}
        for e in view:
            harness.setdefault(e['harness'], set()).add(e['session'])
        self.assertEqual(sorted(page.eval_on_selector_all(r3('k-sessions') + ' rect.seg', 'els => els.map(e => +e.dataset.n)')), sorted(len(x) for x in harness.values()))
        # Modes seen: the figure is the chosen kind's, with its share of the roster; a bar of seen against the roster.
        self.assertEqual(' '.join(page.inner_text('.kpi.k-modes .core').split()), '3 (100%)')
        pick('k-modes', 2)
        self.assertEqual(' '.join(page.inner_text('.kpi.k-modes .core').split()), '1 (100%)')
        self.assertEqual(page.eval_on_selector(r3('k-modes') + ' rect.seen', 'e => [+e.dataset.n, +e.dataset.of]'), [1, 1])
        # Cost: Total, a bar per day of the closes' cost; By harness, one segment per harness.
        self.assertTrue(page.query_selector_all(r3('k-cost') + ' rect.col'))
        pick('k-cost', 2)
        self.assertTrue(page.query_selector_all(r3('k-cost') + ' rect.seg'))
        # Confidence: Median, two unlabelled bands cut at the threshold and the median marked; Spread, a tick a score.
        bands = page.eval_on_selector_all(r3('k-conf') + ' rect.band', 'els => els.map(e => [+e.getAttribute("x"), +e.getAttribute("width")])')
        self.assertEqual(len(bands), 2)
        self.assertAlmostEqual(bands[1][0] / (bands[0][1] + bands[1][1]), 0.70, places=2)
        self.assertEqual(page.query_selector_all(r3('k-conf') + ' text'), [])
        self.assertIsNotNone(page.query_selector(r3('k-conf') + ' .med[data-median]'))
        pick('k-conf', 2)
        scored = [e for e in view if e['kind'] == 'failure_mode' and 'confidence' in e.get('identification', {})]
        self.assertEqual(len(page.query_selector_all(r3('k-conf') + ' line.tick')), len(scored))
        page, _ = self.open('unscored.html')
        self.assertEqual(page.inner_html('.kpi.k-conf .r3').strip(), '')

    def badges(self, page):
        return {c: (page.eval_on_selector('.kpi.%s .r2 .badge' % c, 'e => e.firstChild.textContent.trim()') if page.query_selector('.kpi.%s .r2 .badge' % c) else None)
                for c in ('k-entries', 'k-sessions', 'k-modes', 'k-cost', 'k-conf')}

    def test_badges_compare_with_the_previous_whole_period(self):
        # 0.13: a neutral badge against the previous whole period; none on All time or an empty previous (B32).
        page, _ = self.open('prev.html')
        self.assertEqual(page.query_selector_all('.kpi .badge'), [])
        self.choose_date(page, 'week')
        b = self.badges(page)
        self.assertEqual(b['k-entries'], '▼ 1'); self.assertEqual(b['k-sessions'], '0'); self.assertEqual(b['k-modes'], '▲ 1')
        tip = page.get_attribute('.kpi.k-sessions .badge', 'data-tip')
        self.assertIn('Previous week', tip); self.assertIn('12 Oct', tip); self.assertIn('1 session', tip)
        self.assertIn('Previous week', page.text_content('.kpi.k-sessions .badge'))
        looks = page.eval_on_selector_all('.kpi .badge', 'els => [...new Set(els.map(e => getComputedStyle(e).backgroundColor + getComputedStyle(e).color))]')
        self.assertEqual(len(looks), 1)
        self.assertEqual(self.choose_date(page, 'month'), 5)
        self.assertEqual(self.badges(page)['k-entries'], '▲ 2')
        self.assertIn('Previous month', page.get_attribute('.kpi.k-entries .badge', 'data-tip'))
        self.choose_date(page, 'latest')
        self.assertEqual(self.badges(page)['k-entries'], '▼ 1')
        self.assertIn('Previous close', page.get_attribute('.kpi.k-entries .badge', 'data-tip'))
        # The other selectors apply to both periods alike.
        page.click('#dd-mode-b'); page.click('#dd-mode-lb [data-i="1"]')
        self.assertEqual(self.badges(page)['k-entries'], '▲ 1')
        # A session with no close before its latest, and an empty previous week, show no badge.
        page.click('#reset'); page.click('#dd-session-b'); page.keyboard.type('three'); page.keyboard.press('Enter')
        self.choose_date(page, 'latest')
        self.assertEqual(page.query_selector_all('.kpi .badge'), [])
        page, _ = self.open('prev-empty.html')
        self.choose_date(page, 'week')
        self.assertEqual(page.query_selector_all('.kpi .badge'), [])

    def test_optional_members_are_drawn_where_present(self):
        page, _ = self.open('extras.html')
        self.open_info(page)
        summaries = [x.strip() for x in page.eval_on_selector_all('#c5 .c5-extra details summary', 'els => els.map(e => e.firstChild.textContent)')]
        self.assertEqual(summaries, ['Row counts (2)', 'Usage by kind (1)', 'Reading notes'])
        # Opened from the keyboard; a list of sessions follows the Session selector.
        page.focus('#c5 .c5-extra details summary'); page.keyboard.press('Enter')
        body = page.text_content('#c5 details[data-extra="row_counts"]')
        for want in ('Session one', 'Session two', 'Mechanical', 'rows/session-one.jsonl'):
            self.assertIn(want, body)
        self.assertNotIn('11111111-1111', body)
        self.close_info(page)
        page.click('#dd-session-b'); page.keyboard.type('two'); page.keyboard.press('Enter')
        self.assertIn('Row counts (1)', page.text_content('#c5'))
        self.assertTrue(page.eval_on_selector('#c5 details[data-extra="row_counts"]', 'd => d.open'))
        page.click('#reset')
        self.open_info(page)
        page.click('#c5 details[data-extra="reading_notes"] summary')
        notes = page.text_content('#c5 details[data-extra="reading_notes"]')
        self.assertIn('Fixture observation: one close kept no time.', notes)
        self.assertEqual(page.eval_on_selector('#c5 details[data-extra="reading_notes"]', 'd => d.querySelectorAll(".gap").length'), 1)
        self.close_info(page)
        # An entry's own optional fields, its sources and its close's sources, in its footer.
        page.click('#tab-entries')
        self.open_every_row(page)
        footer = lambda entry: page.evaluate('''(id) => { const r = [...document.querySelectorAll('#t1 tr.entry')].find(x => x.dataset.entry === id);
            return [...r.nextElementSibling.querySelectorAll(':scope dl > dt')].map(d => d.textContent); }''', entry)
        first = footer(self.extras['entries'][0]['entry_id'])
        for want in ('Account', 'Mapped by', 'Notes', 'Sources', 'Sources of its close'):
            self.assertIn(want, first)
        fourth = footer(self.extras['entries'][3]['entry_id'])
        self.assertIn('Account', fourth)
        self.assertNotIn('Mapped by', fourth)
        self.assertNotIn('Notes', fourth)
        # 0.11: the close's usage source, no longer in C5's fuller breakdown, is in G6's tooltip for its session.
        page.click('#tab-cost')
        self.assertIn('usage/close-1.jsonl:3', ' '.join(page.eval_on_selector_all('#g6 [data-tip]', 'els => els.map(e => e.dataset.tip)')))

    def test_a_window_is_shown_plainly_as_a_transcript_window(self):
        # The page knows the evidence kind window, and draws it in the entry's footer as 'Transcript window' and its id.
        self.assertIn("'window'", re.search(r'const EVIDENCE_KINDS = \[(.*?)\];', TEMPLATE.read_text(encoding='utf-8')).group(1))
        page, _ = self.open('window.html')
        page.click('#tab-entries')
        self.open_every_row(page)
        text = page.text_content('#t1')
        self.assertIn('Transcript window win-0007', text)
        self.assertNotRegex(text, r'(?<!Transcript )\bwindow win-0007')

    def test_optional_members_absent_draw_nothing(self):
        page, _ = self.open()
        self.open_info(page)
        self.assertEqual(page.query_selector_all('#c5 .c5-extra, #c5 details[data-extra]'), [])
        self.close_info(page)
        page.click('#tab-entries')
        self.open_every_row(page)
        labels = set(page.eval_on_selector_all('#t1 tr.foot dl > dt', 'els => els.map(e => e.textContent)'))
        self.assertEqual(labels & {'Account', 'Mapped by', 'Notes', 'Sources', 'Sources of its close'}, set())
        self.assertNotIn('Source:', page.text_content('#c5'))

    def test_targets_are_at_least_24_pixels(self):
        page, _ = self.open()
        small = []
        for _ in self.every_tab(page):
            small += page.evaluate('''() => [...document.querySelectorAll('button, [role=option], input, a, [tabindex="0"]')]
              .filter(e => e.offsetParent && !e.classList.contains('tp') && !e.closest('svg'))
              .map(e => [e.id || e.className, e.getBoundingClientRect()])
              .filter(([, r]) => r.height < 24 || r.width < 24).map(([n, r]) => n + ' ' + Math.round(r.width) + 'x' + Math.round(r.height))''')
        self.assertEqual(sorted(set(small)), [])

    def test_every_control_has_a_name(self):
        page, _ = self.open()
        nameless = page.evaluate('''() => [...document.querySelectorAll('button, input, [role=tab], [role=option], [tabindex="0"]')]
          .filter(e => !(e.getAttribute('aria-label') || e.getAttribute('aria-labelledby') || (e.labels && e.labels.length) || e.textContent.trim()))
          .map(e => e.outerHTML.slice(0, 80))''')
        self.assertEqual(nameless, [])


if __name__ == '__main__':
    unittest.main()

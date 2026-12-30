"""Tests for the labelling service's address and each request to it: where the key may go, and how long a run waits.

The labeller reads the address in `service_of()` and makes every request in one place, whichever path asks. Every
service, redirect target and proxy here is a stand-in on this machine, and every key and record is invented.

Criteria: an address that is not `https` with a host, nor `http` to this machine, is refused before a question, a
review, a run folder, a send-log line or a request, on each path; the default address and this machine's three names
are taken; a redirect is not followed and not tried again, and the record keeps its status without the address it named;
a service on this machine is reached directly, whatever proxy the environment names; a service that takes a request
and never answers ends that request at the time limit, recorded as sent and unanswered.
"""

import contextlib
import http.server
import json
import os
import socket
import sys
import threading
import time
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import labeller_world as lw  # noqa: E402
from test_labeller_signs import SignWorld  # noqa: E402
from test_transcript_pass import PassWorld  # noqa: E402

ELSEWHERE = 'http://service.example.invalid/v1/label'
REFUSED = {
    'http to another host': ELSEWHERE,
    'http to a host named after a user called localhost': 'http://localhost@example.invalid/',
    'http to a host that begins as this machine': 'http://127.0.0.1.example.invalid/',
    'http to a host that begins as this machine in brackets': 'http://[::1].example.invalid/',
    'http to a host that ends as this machine': 'http://not-localhost/',
    'http to another host, this machine in its path': 'http://example.invalid/localhost',
    'http to another of this machine\'s addresses': 'http://127.0.0.2/',
    'ftp': 'ftp://localhost/v1/label',
    'https with no host': 'https:///v1/label',
    'https with a port and no host': 'https://:443/v1/label',
    'a bracket left open': 'http://[::1',
    'a port that is not a number': 'https://example.invalid:port/',
    'no scheme': 'localhost:8080/v1/label',
}
TAKEN = ('https://api.typesafe.ai/v1/systemone', 'https://service.example.invalid:8443/v1/label',
         'http://localhost:8080/v1/label', 'http://127.0.0.1:8080/v1/label', 'http://[::1]:8080/v1/label',
         'http://localhost/v1/label', 'http://127.0.0.1/v1/label', 'http://[::1]/v1/label')
REDIRECTS = (301, 302, 303, 307, 308)
# The limit while a test runs, and how long its silent stand-in holds a request if the limit does not end it.
SHORT_LIMIT = 0.5
HELD = 4


class Server:
    """A server on this machine that keeps each request it gets and answers as `answer(handler)` says."""

    def __init__(self, answer):
        self.requests = []
        self.let_go = threading.Event()
        owner = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def take(self):
                self.rfile.read(int(self.headers.get('Content-Length') or 0))
                owner.requests.append('%s %s' % (self.command, self.path))
                self.close_connection = True
                with contextlib.suppress(OSError):
                    answer(self)

            do_GET = do_POST = do_CONNECT = take

        self.server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.server.daemon_threads = True
        self.port = self.server.server_address[1]
        self.url = 'http://127.0.0.1:%d/v1/label' % self.port
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def stop(self):
        self.let_go.set()
        self.server.shutdown()
        self.server.server_close()


def say(handler, status, headers=(), body=b''):
    handler.send_response(status)
    for name, value in headers:
        handler.send_header(name, value)
    handler.send_header('Content-Length', str(len(body)))
    handler.end_headers()
    handler.wfile.write(body)


class ServiceWorld(lw.World):
    """The labeller's scratch world, with one record that takes one request, and no class in force."""

    MODES = lw.fixture_modes(6)

    def setUp(self):
        lw.World.setUp(self)
        self.calls([('call-1', 'brief', 'answer', 'failed', 'build')])
        self.write_config(classes=[])

    def serve(self, answer):
        server = Server(answer)
        self.addCleanup(server.stop)
        return server

    def fresh(self):
        """The next case's own ledgers: no record of the case before it."""
        for path in (self.entries, self.ledger / ('%s.jsonl' % lw.CALLER)):
            if path.exists():
                path.unlink()

    def steps(self):
        return [(l['step'], l.get('outcome')) for l in self.send_lines() if l['step'] in ('sending', 'outcome')]

    def returned(self):
        """The run's one return record in the subagent ledger."""
        found = [r for r in self.own_records() if r['record'] == 'return']
        self.assertEqual(len(found), 1, 'one return a run')
        return found[0]


class TheAddress(ServiceWorld):

    def test_an_address_that_would_show_the_key_or_names_no_host_is_refused(self):
        module = lw.labeller()
        for name, url in REFUSED.items():
            with self.subTest(address=name):
                self.write_config(classes=[], url=url)
                with self.assertRaises(module.ConfigError) as caught:
                    module.service_of(self.config)
                said = str(caught.exception)
                for allowed in ('https', 'localhost', '127.0.0.1', '::1'):
                    self.assertIn(allowed, said, 'the refusal says what is allowed')

    def test_the_default_address_and_this_machines_names_are_taken(self):
        module = lw.labeller()
        for url in TAKEN:
            with self.subTest(address=url):
                self.write_config(classes=[], url=url)
                self.assertEqual(module.service_of(self.config)['url'], url)
        self.config.write_text(json.dumps({'classes': []}), encoding='utf-8')
        self.assertEqual(module.service_of(self.config), module.DEFAULT_SERVICE)

    def test_the_labeller_refuses_the_address_before_a_question_a_review_or_a_log_line(self):
        self.failure_row()
        question = self.tmp / 'question.md'
        for classes in ([], None):
            self.write_config(classes=classes, url=ELSEWHERE)
            for mode in ('--write', '--seed'):
                for extra in ([], ['--question', str(question)]):
                    with self.subTest(mode=mode, question=bool(extra), classes=classes):
                        code, lines, text = self.run_labeller_once(mode, *extra)
                        self.assertEqual((code, lines), (1, []), text)
                        self.assertIn('labelling_service.url', text)
                        self.assertFalse(question.exists())
                        self.assertFalse(self.entries.exists())
                        self.assertEqual(self.own_records(), [])


class TheAddressOnTheSignPath(SignWorld):

    def test_the_sign_path_refuses_the_address_before_a_question_a_review_or_a_log_line(self):
        question = self.tmp / 'question.md'
        for classes in ([], None):
            self.write_config(classes=classes, url=ELSEWHERE)
            for extra in ([], ['--question', str(question)]):
                with self.subTest(question=bool(extra), classes=classes):
                    code, lines, text = self.run_signs(self.items(self.record()), *extra, run=lw.run_once)
                    self.assertEqual((code, lines), (1, []), text)
                    self.assertIn('labelling_service.url', text)
                    self.assertFalse(question.exists())
                    self.assertFalse(self.entries.exists())
                    self.assertEqual(self.own_records(), [])


class TheAddressInTheTranscriptPass(PassWorld):

    def test_prepare_refuses_the_address_before_it_reads_the_transcript(self):
        self.write_config(url=ELSEWHERE)
        for name, transcript in (('there', self.transcript), ('not there', self.tmp / 'no-such-transcript.jsonl')):
            with self.subTest(transcript=name):
                code, lines, text = self.prepare(transcript=transcript)
                self.assertEqual((code, lines), (1, []), text)
                self.assertIn('labelling_service.url', text)
                self.assertEqual(list(self.tmpdir.iterdir()), [], 'no run folder is left')
                self.assertFalse(self.entries.exists())

    def test_the_user_can_decline_a_prepared_pass_whatever_the_address_has_become(self):
        run = Path(self.prepare()[1][-1]['run'])
        self.write_config(url=ELSEWHERE)
        code, _lines, text = self.send_once(run, '--declined')
        self.assertEqual(code, 0, text)
        self.assertFalse(run.exists())


class ARedirect(ServiceWorld):

    def test_a_redirect_is_not_followed_nor_tried_again_and_its_status_is_kept(self):
        second = self.serve(lambda handler: say(handler, 200, body=b'{}'))
        for status in REDIRECTS:
            with self.subTest(status=status):
                self.fresh()
                second.requests.clear()
                first = self.serve(lambda handler, status=status: say(
                    handler, status, [('Location', second.url)], ('moved to %s' % second.url).encode()))
                self.write_config(classes=[], url=first.url)
                code, lines, text = self.run_labeller()
                self.assertEqual(code, 3, text)
                self.assertEqual(second.requests, [], 'the address the service named is asked nothing')
                self.assertEqual(len(first.requests), 1, 'the request is not tried again')
                self.assertEqual(self.steps(), [('sending', None), ('outcome', 'failed')])
                back = self.returned()
                self.assertEqual(back['outcome'], 'failed')
                self.assertIn('HTTP %d' % status, back['outcome_reason']['text'])
                self.assertIn('redirect was refused', back['outcome_reason']['text'])
                for place in (text, json.dumps(self.own_records()), self.entries.read_text(encoding='utf-8')):
                    self.assertNotIn(str(second.port), place, 'the address the service named is not repeated')


class AProxy(ServiceWorld):

    def test_a_service_on_this_machine_is_reached_directly_whatever_proxy_is_named(self):
        proxy = self.serve(lambda handler: say(handler, 502))
        named = dict((name, proxy.url) for name in ('http_proxy', 'HTTP_PROXY', 'https_proxy', 'HTTPS_PROXY'))
        port = self.stand_in.server.server_address[1]
        with mock.patch.dict(os.environ, named):
            for name in ('no_proxy', 'NO_PROXY'):
                os.environ.pop(name, None)
            for host, answers in (('127.0.0.1', True), ('localhost', True), ('[::1]', False)):
                with self.subTest(host=host):
                    self.fresh()
                    self.stand_in.requests.clear()
                    self.write_config(classes=[], url='http://%s:%d/v1/label' % (host, port))
                    code, _lines, text = self.run_labeller()
                    self.assertEqual(proxy.requests, [], 'the proxy receives nothing')
                    if answers:
                        self.assertEqual(code, 0, text)
                        self.assertEqual(len(self.stand_in.requests), 1)


class TheTimeLimit(ServiceWorld):

    def check_the_silence(self, code, lines, text):
        """What a request that ran out of time leaves: one try, sent and unanswered, by its own reason class."""
        self.assertEqual(code, 3, text)
        self.assertEqual(self.steps(), [('sending', None), ('outcome', 'failed')])
        sent = self.statement(lines)['sent']
        self.assertEqual((sent['requests_answered'], sent['requests_unanswered']), (0, 1))
        back = self.returned()
        self.assertEqual((back['outcome'], back['outcome_reason']['class']), ('failed', 'caller_time_limit'))
        for said in (back['outcome_reason']['text'], self.by_call(lines)['call-1']['failure_modes']):
            self.assertIn('%g-second limit' % SHORT_LIMIT, said)
            self.assertNotIn('unreachable', said)

    def test_the_limit_is_sixty_seconds(self):
        self.assertEqual(lw.labeller().WAIT_SECONDS, 60)

    def test_a_service_that_never_answers_ends_the_request_at_the_limit(self):
        def silent(handler):
            server.let_go.wait(HELD)

        def stops_midway(handler):
            handler.send_response(200)
            handler.send_header('Content-Length', '100')
            handler.end_headers()
            handler.wfile.write(b'{')
            handler.wfile.flush()
            server.let_go.wait(HELD)
        for answer in (silent, stops_midway):
            with self.subTest(service=answer.__name__):
                self.fresh()
                server = self.serve(answer)
                self.write_config(classes=[], url=server.url)
                module = lw.labeller()
                module.WAIT_SECONDS = SHORT_LIMIT
                started = time.monotonic()
                done = self.run_labeller(module=module)
                self.assertLess(time.monotonic() - started, HELD, 'the limit ends the run, not the service')
                self.assertEqual(len(server.requests), 1, 'the request is not tried again')
                self.check_the_silence(*done)

    def test_running_out_of_time_while_connecting_is_recorded_the_same_way(self):
        for name, error in (('a socket timeout', socket.timeout('timed out')),
                            ('a socket timeout in a URLError', urllib.error.URLError(socket.timeout('timed out'))),
                            ('a TimeoutError in a URLError', urllib.error.URLError(TimeoutError('timed out')))):
            with self.subTest(error=name):
                self.fresh()
                module = lw.labeller()
                module.WAIT_SECONDS = SHORT_LIMIT
                with mock.patch.object(module.urllib.request.OpenerDirector, 'open', side_effect=error) as opened:
                    done = self.run_labeller(module=module)
                self.assertEqual(opened.call_count, 1, 'the request is not tried again')
                self.check_the_silence(*done)


if __name__ == '__main__':
    unittest.main()

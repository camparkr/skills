"""Tests for secrets_mask.py, which masks the secrets in a text and keeps its lines.

Every made-up secret is put together when a test runs, so none is committed. No test shows one when it fails either:
a comparison that holds a secret goes through same() or unseen(), whose messages name the case and not the text.
"""

import sys

sys.dont_write_bytecode = True

import random  # noqa: E402
import string  # noqa: E402
import time  # noqa: E402
import unittest  # noqa: E402

from support import SCRIPTS, ScratchCase, make_fixtures  # noqa: E402

sys.path.insert(0, str(SCRIPTS))
import secrets_mask  # noqa: E402

PASSWORD = "[masked: a password]"
NAMED = "[masked: a password, token or key]"
ADDRESS = "[masked: a password in an address]"
KEY = "[masked: a private key]"


def made_up(length, letters=string.ascii_letters):
    """A made-up value of letters and digits that holds one of each."""
    return "a1" + "".join(random.choices(letters + string.digits, k=length - 2))


def capitals(length):
    return "".join(random.choices(string.ascii_uppercase + string.digits, k=length))


def private_key(kind="RSA ", rows=4, block=""):
    """A made-up private key, one row to a line."""
    edge = "-----{} " + kind + "PRIVATE KEY" + block + "-----"
    return "\n".join([edge.format("BEGIN"), *(made_up(40) for _ in range(rows)), edge.format("END")])


class MaskCase(unittest.TestCase):
    def same(self, got, wanted, case):
        self.assertTrue(got == wanted, f"{case}: the masked text is not the text expected")

    def unseen(self, value, text, case):
        self.assertFalse(value in text, f"{case}: the made-up value is in the output")

    def masks(self, before, value, after, mark, case):
        out = secrets_mask.mask(before + value + after)
        self.unseen(value, out, case)
        self.same(out, before + mark + after, case)

    def prints(self, text):
        """A text with no secret in it prints as it is, so this one may be shown."""
        self.assertEqual(secrets_mask.mask(text), text)
        self.assertEqual(secrets_mask.found(text), [])


class TestForms(MaskCase):
    """Each published form of key, wherever it stands in a line."""

    def forms(self):
        return {
            "sk-ant": ("sk-" + "ant-" + made_up(30), "an Anthropic API key"),
            "sk": ("sk-" + made_up(30), "an API key"),
            "sk-proj": ("sk-" + "proj-" + made_up(30), "an API key"),
            "pplx": ("pplx-" + made_up(30), "a Perplexity API key"),
            "AIza": ("AIza" + made_up(35), "a Google API key"),
            "ghp": ("ghp_" + made_up(36), "a GitHub token"),
            "github_pat": ("github_pat_" + made_up(50), "a GitHub token"),
            "xoxb": ("xoxb-" + made_up(20), "a Slack token"),
            "AKIA": ("AKIA" + capitals(16), "an AWS access key"),
            "ya29": ("ya29." + made_up(30), "a Google access token"),
            "bearer": ("Bearer " + made_up(30), "a bearer token"),
            "private key": (private_key().replace("\n", " "), "a private key"),
            "PGP private key": (private_key("PGP ", block=" BLOCK").replace("\n", " "), "a private key"),
        }

    def test_each_form_is_masked_with_its_kind(self):
        for name, (value, kind) in self.forms().items():
            for before, after in (("", ""), ("Send ", " with each call."), ("`", "`"), ("key: '", "'")):
                with self.subTest(form=name, before=before):
                    self.masks(before, value, after, f"[masked: {kind}]", name)

    def test_every_kind_a_form_prints_is_tested(self):
        self.assertEqual({kind for kind, _ in secrets_mask.FORMS}, {kind for _, kind in self.forms().values()})

    def test_a_key_after_an_escaped_character_is_masked(self):
        for before in ("\\n", "\\t", "%20", "_"):
            with self.subTest(before=before):
                self.masks("x" + before, "sk-" + "A" + made_up(30), " end", "[masked: an API key]", before)

    def test_a_password_in_an_address(self):
        value = "reader:" + made_up(9)
        self.masks("see postgres://", value, "@db.example/x now", ADDRESS, "address")
        self.masks("see postgres://", "${DB_USER}:" + made_up(9), "@db.example/x", ADDRESS, "address, user a reference")

    def test_a_password_given_as_an_option_or_with_an_equals_sign(self):
        for before in ("password=", "PASSWD=", "--password ", "--password  ", "--password=", "DB_PASSWORD="):
            for value in (made_up(10), "Invented", "in-vented", "'invented'", '"invented"', "'invented " + made_up(9) + "'",
                          '"invented;' + made_up(9) + '"'):
                for after in (" -h db", "`.", "", ".", "),"):
                    with self.subTest(before=before, after=after):
                        self.masks("run " + before, value, after, PASSWORD, before)

    def test_a_word_after_the_option_is_not_a_password(self):
        """In a sentence the option is followed by ordinary words. With an equals sign or a quotation mark it is not."""
        for text in ("Use --password only in a test.", "Never pass --password.", "Ask before --password  prompts, then wait.",
                     "(such as --password flags)"):
            with self.subTest(text=text):
                self.prints(text)
        for before, after in (("password=", " -h db"), ("--password=", "."), ('--password "', " -h db"),
                              ("--password ${NAME:-", "} -h db")):
            with self.subTest(before=before):
                out = secrets_mask.mask(before + "invented" + after)
                self.unseen("invented", out, before)
                self.assertIn(PASSWORD, out)

    def test_a_password_whose_quote_is_never_closed(self):
        self.masks('password="', made_up(10), "\nnext", PASSWORD, "open quote")


class TestNamedValues(MaskCase):
    """A value given to a name such as `token`: eight characters or more, with a letter and a digit."""

    NAMES = ("password", "passwd", "secret", "token", "api_key", "apikey", "access_key", "private_key",
             "secret_key", "DB_PASSWORD", "clientSecret", "GITHUB_TOKEN", "AWS_SECRET_ACCESS_KEY", "x_api_key", "x-api-key",
             "X-Api-Key", "access-key", "private-key", "STRIPE_SECRET_KEY", "secret-key")

    def test_each_name_and_each_way_of_writing_it(self):
        for name in self.NAMES:
            for before, after in ((f"{name}: ", ""), (f"  {name}: '", "'"), (f'{{"{name}": "', '"}'),
                                  (f"{name} = `", "`, then"), (f"**{name}:** ", " is new"), (f"**{name}**: ", " is new"),
                                  (f"`{name}`: ", ". Next")):
                with self.subTest(before=before):
                    self.masks(before, made_up(8), after, NAMED, name)

    def test_what_is_not_such_a_value(self):
        for text in ("max_tokens: 4000", "max_tokens: abcdefg1", "token: abcdef1", "token: abcdef1.",
                     "token: abcdefghij", "token: 1234567890", "the password is wrong", "password reset failed",
                     "secret:", "token: \nabcdefg1", "a token of abcdefg1", "token_count: abcdefg1",
                     "password=", "password=...", "Use `--password ` here"):
            with self.subTest(text=text):
                self.prints(text)

    def test_a_name_that_is_itself_a_value(self):
        self.masks("token: secret: ", made_up(9), " end", NAMED, "one name after another")
        self.masks("token: my_secret = ", made_up(9), " end", NAMED, "one name after another, spaced")


class TestQuotedValues(MaskCase):
    """A value in quotation marks or backticks is masked up to its closing mark, whatever spaces it holds. Its first
    word is tested as an unquoted value is, so a sentence prints."""

    # What stands before and after a value in each way of quoting it.
    QUOTED = (('password = "', '"'), ("password: '", "'"), ('"password": "', '"'), ("token='", "'"),
              ("token: `", "`"), ('{"token":"', '","model":"opus"}'), ("{'token':'", "'}"), ('api_key: "**', '**"'),
              ('token=" ', '" # new'), ('{"token":" ', '"}'), ('"token:" "', '" and "x"'),
              ("DB_PASSWORD: '", "' # it's new"), ('token = """', '"""'), ('{\\"token\\": \\"', '\\"}'),
              ("x = 'token: \\'", "\\''"))

    def values(self):
        """Made-up values of more than one word."""
        first, last = made_up(9), made_up(8)
        return {"two words": f"{first} {last}", "three words": f"{first} in  {last}",
                "a bracket at its end": f"{first} {last})"}

    def test_the_whole_value_is_masked(self):
        for before, after in self.QUOTED:
            for case, value in self.values().items():
                with self.subTest(before=before, case=case):
                    end = "**" if after.startswith("**") else ""
                    self.masks(before, value + end, after[len(end):], NAMED, case)

    def test_after_an_equals_sign_or_the_option(self):
        """Quotation marks are masked with the value there. Backticks and an escaped `'` are not."""
        for before in ("password=", "--password ", "DB_PASSWORD=", 'x = "--password='):
            for case, value in self.values().items():
                for opening in ('"', "'", '\\"'):
                    with self.subTest(before=before, opening=opening, case=case):
                        self.masks(before, opening + value + opening, " -h db", PASSWORD, case)
                for opening in ("`", "\\'"):
                    with self.subTest(before=before, opening=opening, case=case):
                        self.masks(before + opening, value, opening + " -h db", PASSWORD, case)

    def test_an_empty_escaped_pair_before_the_value(self):
        self.masks("password=\\'\\'", made_up(9), " -h db", PASSWORD, "an empty pair")

    def test_a_mark_of_a_sentence_at_the_end_of_one_word(self):
        for before in ('token: "', "token: '", "token: `", "token:\n  '"):
            for end in ".,;)]}>":
                with self.subTest(before=before, end=end):
                    self.masks(before, made_up(9) + end, before[-1], NAMED, "one word")

    def test_a_mark_inside_the_value(self):
        """One that is escaped, doubled as in YAML, or of another kind does not close it."""
        for opening, inside in (('"', '\\"'), ("'", "\\'"), ("'", "''"), ("'", "''''"), ('"', "'"), ("'", '"'),
                                ('\\"', '\\\\\\"')):
            for space in ("", " "):
                value = made_up(9) + space + inside + space + made_up(8)
                with self.subTest(opening=opening, inside=inside, space=space):
                    self.masks("token: " + opening, value, opening + " # new", NAMED, "a mark inside")
                    self.masks("password=", opening + value + opening, " # new", PASSWORD, "a mark inside")

    def test_a_backslash_at_the_end_does_not_hide_the_closing_mark(self):
        value = self.values()["two words"] + "\\"
        self.masks("token: '", value, "'\nnext", NAMED, "a backslash at the end")
        self.masks("password=", f"'{value}'", "\nnext", PASSWORD, "a backslash at the end")

    def test_a_value_below_its_name(self):
        for before, mark in (("token:\n  ", NAMED), ("- token: |\n    - ", NAMED), ("password=|\n  ", PASSWORD)):
            for quote in ("'", '"', "`"):
                for case, value in self.values().items():
                    with self.subTest(before=before, quote=quote, case=case):
                        self.masks(before + quote, value, quote + "\nnext 'one'", mark, case)

    def test_a_sentence_prints(self):
        for sentence in ("Read step 3 of the guide before you start", "Use version2024 of it, then stop.",
                         "Bearer ${API_KEY_2}", "${API_KEY} in step2 of the guide", "It's in vault2, under 'keys'."):
            for before in ('token: "', '"token": "', 'token="', 'token:\n  "'):
                with self.subTest(before=before, sentence=sentence):
                    self.prints(f'{before}{sentence}" and "more"')

    def test_with_no_closing_mark_on_the_line_it_ends_at_the_space(self):
        for before, mark in (('token: "', NAMED), ("token: '", NAMED), ("password=`", PASSWORD)):
            with self.subTest(before=before):
                self.masks(before, made_up(9), f" then more\nand {before[-1]}more{before[-1]}", mark, "no closing mark")

    def test_a_mark_that_closes_the_name_opens_no_value(self):
        for before, after in (("`token:` ", " and `x`"), ('"token:" ', ' and "x"'), ("**`DB_TOKEN:`** ", ", or `x`")):
            with self.subTest(before=before):
                self.masks(before, made_up(9), after, NAMED, "the name's own mark")

    def test_masked_again_it_is_the_same(self):
        for before, after in (*self.QUOTED, ('password="', '" -h db'), ("password=`", "`")):
            once = secrets_mask.mask(before + self.values()["two words"] + after)
            with self.subTest(before=before):
                self.same(secrets_mask.mask(once), once, "masked again")


class TestValuesBelowTheirName(MaskCase):
    """Where nothing but a YAML block mark follows a name on its line, the value is the first line below it."""

    MARKS = ("", " ", " |", " >", " |-", " >+", " |2", " >2-", " | ")

    def test_an_indented_value_is_masked(self):
        for name in ("password", "DB_PASSWORD", "x-api-key", '"token"', "- secret", "    - token", "**Token"):
            indent = " " * (len(name) - len(name.lstrip(" -")) + 1)
            for sign in (":", " ="):
                for mark in self.MARKS:
                    for blank in ("", "\n", "   \n\n", "\r"):
                        with self.subTest(name=name, sign=sign, mark=mark, blank=blank):
                            before = f"one\n{name}{sign}{mark}{blank}\n{indent}"
                            for around in ("", "'"):
                                self.masks(before + around, made_up(8), around + "\nlast", NAMED, name)
                            self.masks(before + "- ", made_up(8), "\nlast", NAMED, f"{name}, a list")

    def test_it_is_found_on_its_own_line(self):
        self.assertEqual(secrets_mask.found("env:\n  token: |\n\n    " + made_up(9) + "\n"), [(4, "a password, token or key")])

    def test_a_line_that_is_not_indented_further_is_not_its_value(self):
        for text in ("token:\nabcdefg1", "  token:\n  abcdefg1", "- token:\n  abcdefg1", "  token: |\n abcdefg1",
                     "token:\n\nabcdefg1\n  abcdefg1"):
            with self.subTest(text=text):
                self.prints(text)

    def test_it_meets_the_same_test_as_a_value_on_the_same_line(self):
        for value in ("abcdef1", "abcdefghij", "1234567890", "${DB_PASSWORD}", "$DB_PASSWORD", "${{ secrets.PW_2 }}",
                      "- the one in the vault, by its name", "- Ask for one, and wait.\n  - abcdefg1", "step 2 of abcdefg1"):
            with self.subTest(value=value):
                self.prints(f"token:\n  {value}")
        self.masks("password=|\n  ", "invented", "\n", PASSWORD, "any value is a password after `password=`")

    def test_something_else_on_the_line_of_the_name(self):
        for rest in ("see below", "| x", "|x", "# a comment"):
            with self.subTest(rest=rest):
                self.prints(f"token: {rest}\n  abcdefg1")

    def test_only_the_first_line_counts(self):
        """The report's limits on secrets say so."""
        self.masks("token: |\n  ", made_up(9), "\n  abcdefg1\n", NAMED, "a block of two lines")

    def test_masked_again_it_is_the_same(self):
        once = secrets_mask.mask("token: |\n  " + made_up(9) + "\n  next")
        self.assertEqual(secrets_mask.mask(once), once)


class TestReferences(MaskCase):
    """A reference names a secret and does not hold it, but only where it is the whole value."""

    WHOLE = ("${DB_PASSWORD}", "${S3_TOKEN}", "${db_password_2}", "${{ secrets.DB_PASSWORD_2 }}", "${{secrets.PW}}",
             "${{ vars.DB_PASSWORD_2 }}", "$DB_PASSWORD", "$PASSWORD", "${DB_PASSWORD_2:-}", "${DB_PASSWORD_2:-${PW}}")
    BEFORE = ("password=", "--password ", 'password="', "token: ", 'api_key: "', "`password=")
    AFTER = ("", ".", ",", ";", ")", "]", "}", ").", " -h db")

    def test_a_reference_prints(self):
        for reference in self.WHOLE:
            for before in self.BEFORE:
                for after in self.AFTER:
                    quote = before[-1] if before[-1] == '"' else "`" if before[0] == "`" else ""
                    with self.subTest(before=before, reference=reference, after=after):
                        self.prints(before + reference + quote + after)
                        self.prints(before + reference + after + quote if after != " -h db" else "")

    def test_a_reference_in_an_address_prints(self):
        for reference in self.WHOLE:
            with self.subTest(reference=reference):
                self.prints(f"postgres://reader:{reference}@db.example/x")

    def test_a_reference_with_more_straight_after_it_is_masked(self):
        for reference in self.WHOLE:
            value = reference + made_up(6)
            for before, mark in (("password=", PASSWORD), ("--password ", PASSWORD), ("token: ", NAMED)):
                with self.subTest(before=before, reference=reference):
                    self.masks(before, value, " end", mark, reference)
            with self.subTest(address=reference):
                self.masks("postgres://", "reader:" + value, "@db", ADDRESS, reference)

    def test_a_bare_form_with_a_digit_or_a_small_letter_is_masked(self):
        for value in ("$S3_TOKEN", "$" + made_up(9, string.ascii_lowercase), "$mypassword", "$DB_PASSWORDx", "$db"):
            for before, mark in (("password=", PASSWORD), ("--password ", PASSWORD), ("token: ", NAMED)):
                with self.subTest(before=before):
                    self.masks(before, value, " end", mark, "a bare form")
            self.masks("postgres://", "reader:" + value, "@db", ADDRESS, "a bare form in an address")

    def test_a_default_is_tested_as_a_value(self):
        for before, default, mark in (("password=", "invented", PASSWORD), ("password=", made_up(9), PASSWORD),
                                      ("password=", "two words", PASSWORD), ("token: ", made_up(9), NAMED)):
            with self.subTest(before=before):
                out = secrets_mask.mask(f"{before}${{NAME:-{default}}} end")
                self.unseen(default, out, "a default")
                self.same(out, f"{before}{mark}}} end", "a default")
        self.prints("token: ${NAME:-short1} end")


class TestLines(MaskCase):
    """The whole text is masked before a line is taken from it, and every line keeps its number."""

    def test_every_line_of_a_private_key_is_masked(self):
        for kind, block in (("RSA ", ""), ("", ""), ("OPENSSH ", ""), ("PGP ", " BLOCK")):
            for indent in ("", "    "):
                key = private_key(kind, block=block)
                text = "before\n" + "\n".join(indent + row for row in key.split("\n")) + "\nafter\n"
                out = secrets_mask.mask(text)
                with self.subTest(kind=kind, indent=indent):
                    for row in key.split("\n"):
                        self.unseen(row, out, "a row of the key")
                    self.same(out, f"before\n{indent}{KEY}\n" + f"{KEY}\n" * 5 + "after\n", "a private key")
                    self.assertEqual(secrets_mask.found(text), [(2, "a private key")])

    def test_a_private_key_with_no_end_line(self):
        key = private_key().rsplit("\n", 1)[0]
        out = secrets_mask.mask("before\n" + key + "\ntail\n\n")
        self.same(out, "before\n" + f"{KEY}\n" * 6 + "\n", "a key with no end")

    def test_a_quoted_opening_line_masks_the_rest(self):
        """It cannot be told from a key whose end is missing, and a printed key cannot be taken back."""
        out = secrets_mask.mask("Look for `" + private_key(rows=0).split("\n")[0] + "` in a file.\nThen stop.\n")
        self.same(out, f"Look for `{KEY}\n{KEY}\n", "a quoted opening line")

    def test_each_secret_is_found_by_line_and_kind(self):
        text = "one\npassword=" + made_up(9) + "\n\ntoken: " + made_up(9) + " ghp_" + made_up(36) + "\n"
        self.assertEqual(secrets_mask.found(text), [(2, "a password"), (4, "a password, token or key"),
                                                    (4, "a GitHub token")])

    def test_two_forms_over_one_value_are_masked_once(self):
        self.masks("token: ", "sk-" + "ant-" + made_up(30), " end", "[masked: an Anthropic API key]", "two forms")
        self.masks("password=", "ghp_" + made_up(36) + "&x=1", " end", "[masked: a GitHub token]", "one inside another")

    def test_a_masked_text_masked_again_is_the_same(self):
        texts = ["password=" + made_up(9), "--password " + made_up(9) + " -h db", "token: " + made_up(9) + ".",
                 "postgres://reader:" + made_up(9) + "@db", private_key(), "Bearer " + made_up(30),
                 'password="invented ' + made_up(9) + '"', "password=${NAME:-" + made_up(9) + "}"]
        for text in texts:
            once = secrets_mask.mask(text)
            with self.subTest(text=once):
                self.assertEqual(secrets_mask.mask(once), once)


class TestMadeUpProject(ScratchCase, MaskCase):
    def test_no_secret_of_the_test_project_is_left(self):
        folder = self.project("k1")
        texts = {p.name: p.read_text(encoding="utf-8") for p in (folder / ".claude/agents").iterdir()}
        found = {}
        for name, text in sorted(texts.items()):
            out = secrets_mask.mask(text)
            found[name] = secrets_mask.found(text)
            for kind, value in make_fixtures.secrets(folder).items():
                for row in value.split("\n"):
                    self.unseen(row, out, f"{name}, {kind}")
        self.assertEqual([len(found[name]) for name in sorted(found)], [1, 3], found)

    def test_the_password_in_a_command_is_masked(self):
        folder = self.project("r1")
        text = (folder / ".codex/agents/nightly-report.toml").read_text(encoding="utf-8")
        value = make_fixtures.secrets(folder)["VALUE"]
        self.assertTrue(value in text)
        self.unseen(value, secrets_mask.mask(text), "nightly-report.toml")
        self.assertIn(f"`tools/nightly.sh --password {PASSWORD}`.", secrets_mask.mask(text))


class TestHarmless(MaskCase):
    def test_the_three_harmless_strings_print(self):
        for text in ("task-decomposition-expert", "max_tokens: 4000", "password=${DB_PASSWORD}"):
            with self.subTest(text=text):
                self.prints(text)

    def test_ordinary_names_and_addresses_print(self):
        for text in ("", "risk-assessment-and-review-lead", "desk-research-coordinator-agent",
                     "task-2026-12-28-agent-identity-skill", "http://localhost:8080/path",
                     "https://example.com/@name/post", "Bearer tokens are sent in a header.",
                     '{"url":"http://localhost:8080","email":"reader@mail.example"}',
                     "Ask the team (data-platform@example.com) before 30 June 2027."):
            with self.subTest(text=text):
                self.prints(text)


class TestSpeed(MaskCase):
    """A long file made of near-matches is still masked quickly, so no file can stall a review."""

    SIZE = 1 << 20
    UNITS = ("password=", "password=&", "--password ;", "token: ", "token", "token: secret: ", "secret='", 'token="${',
             "password=${", "password=${{", "password=${A:-", "://a:b/", "://a:${{", "[masked: ", "token  ", "token***",
             "password=a1b2c3d4 ", "-----BEGIN A PRIVATE KEY----", "token:\n", "token: |\n ", 'token:"a1b2c3d4 ',
             'token:""a1b2c3d4 ', 'token:"a1b2c3d4\\" ', "token:`a1b2c3d4 token:'a1b2c3d4 ", 'password=""a ',
             "`token:`a1b2c3d4 ")

    def test_a_megabyte_of_near_matches(self):
        texts = {unit: (unit * (self.SIZE // len(unit) + 1))[: self.SIZE] for unit in self.UNITS}
        texts["nested defaults"] = "password=" + "${A:-" * 100_000 + "x" + "}" * 100_000
        texts["blank lines below a name"] = "token:" + " \n" * (self.SIZE // 2)
        texts["one long value"] = "password=" + "a" * self.SIZE
        texts["one long quoted value"] = 'token: "a1b2c3d4' + " \\\"" * (self.SIZE // 3) + '"'
        texts["backslashes before a value"] = "token:" + "\\" * self.SIZE + "a1b2c3d4"
        texts["more backslashes at each mark"] = " ".join("token:" + "\\" * n + '"a1b2c3d4' for n in range(1400))
        for name, text in texts.items():
            with self.subTest(unit=name):
                began = time.process_time()
                secrets_mask.mask(text)
                self.assertLess(time.process_time() - began, 3)


if __name__ == "__main__":
    unittest.main()

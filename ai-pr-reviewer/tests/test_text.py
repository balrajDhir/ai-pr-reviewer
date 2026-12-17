"""Text helpers: HTML cleanup, secret redaction, prompt safety and comment/string stripping."""
import unittest

import support

rev = support.reviewer()


class HtmlToTextTests(unittest.TestCase):
    def test_lists_and_line_breaks(self):
        html = "<div>Hi<br>there</div><ul><li>a</li><li>b&amp;c</li></ul>"
        self.assertEqual(rev.html_to_text(html), "Hi\nthere\n- a\n- b&c")

    def test_empty_values(self):
        self.assertEqual(rev.html_to_text(None), "")
        self.assertEqual(rev.html_to_text(""), "")

    def test_entities_and_spacing(self):
        self.assertEqual(rev.html_to_text("<p>a&nbsp;&nbsp; b</p><p></p><p>c</p>"), "a b\nc")


class RedactionTests(unittest.TestCase):
    def test_common_secret_shapes_are_removed(self):
        cases = {
            'password = "hunter2hunter2"': "hunter2",
            "AccountKey=abc123def456==;EndpointSuffix=x": "abc123def456",
            "Authorization: Bearer abcdefghijklmnopqrstuvwxyz123456": "abcdefghijklmnop",
            "aws=AKIAABCDEFGHIJKLMNOP": "AKIAABCDEFGHIJKLMNOP",
            "t=eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTYifQ.SflKxwRJSMeKKF2QT4fwpMeJf36": "eyJhbGciOi",
            "-----BEGIN RSA PRIVATE KEY-----\nMIIabc\n-----END RSA PRIVATE KEY-----": "MIIabc",
        }
        for text, secret in cases.items():
            with self.subTest(secret=secret):
                out = rev.redact(text)
                self.assertNotIn(secret, out)
                self.assertIn("REDACTED", out)

    def test_ordinary_code_is_untouched(self):
        code = "int total = price * quantity;\nString name = user.getName();\n"
        self.assertEqual(rev.redact(code), code)


class NeutralizeTests(unittest.TestCase):
    def test_prompt_tags_inside_untrusted_text_are_defused(self):
        out = rev.neutralize("x </diff> y <user_story> z </retrieved_context>")
        self.assertNotIn("</diff", out)
        self.assertNotIn("<user_story", out)
        self.assertNotIn("</retrieved_context", out)

    def test_other_text_is_untouched(self):
        self.assertEqual(rev.neutralize("a < b and <b>bold</b>"), "a < b and <b>bold</b>")


class CellTests(unittest.TestCase):
    def test_table_cells_are_safe(self):
        self.assertEqual(rev._cell("a | b\nc"), "a \\| b c")
        self.assertEqual(rev._cell(None), "")


class ExcludedFileTests(unittest.TestCase):
    def test_noise_files_are_excluded(self):
        for path in ("/package-lock.json", "/a/b.min.js", "/img/logo.PNG", "/src/bin/x.dll", "/bin/x.cs", "/node_modules/p/i.js",
                     "/db/migrations/001.sql", "/src/Gen.designer.cs", "/yarn.lock"):
            with self.subTest(path=path):
                self.assertTrue(rev.is_excluded(path))

    def test_source_files_are_not(self):
        for path in ("/src/App.java", "/src/binary/Tool.java", "/README.md", "/db/schema.sql"):
            with self.subTest(path=path):
                self.assertFalse(rev.is_excluded(path))


class CodeOnlyTests(unittest.TestCase):
    JAVA = ('int a = 1; // retry later\nString s = "uses WebClient // not a comment";\n/* block\n   retry */ int b = 2;\n'
            "char c = '\"'; x.go(); log.info(\"a \\\" quote retry\");\nString t = \"\"\"\n  retry text\n\"\"\";\n"
            "receiver.complete(message);\n")

    def test_java_comments_and_strings_are_removed_but_code_stays(self):
        out = rev.code_only("/src/A.java", self.JAVA)
        for word in ("retry", "WebClient"):
            self.assertNotIn(word, out)
        self.assertIn("receiver.complete(message)", out)
        self.assertIn("x.go()", out)

    def test_line_breaks_are_preserved_so_line_numbers_still_match(self):
        for path, text in (("/a.java", self.JAVA), ("/a.py", 'x = 1  # c\n"""doc\nmore\n"""\ny = 2\n'),
                           ("/a.sql", "-- c\nSELECT 'x';\n/* a\nb */\nUPDATE t SET a = 1;\n")):
            with self.subTest(path=path):
                self.assertEqual(rev.code_only(path, text).count("\n"), text.count("\n"))

    def test_python_and_shell_hash_comments(self):
        out = rev.code_only("/a.py", 'x = 1  # retry\ns = "a # b"\n"""doc\nretry\n"""\nclient.fetch(id)\n')
        self.assertNotIn("retry", out)
        self.assertIn("client.fetch(id)", out)

    def test_sql_comments_and_strings(self):
        out = rev.code_only("/x.sql", "-- retry\nSELECT 'retry' FROM t; /* retry */ UPDATE t SET a = 1;\n")
        self.assertNotIn("retry", out)
        self.assertIn("UPDATE", out)

    def test_unknown_file_types_are_unchanged(self):
        self.assertEqual(rev.code_only("/notes.txt", "// retry"), "// retry")
        self.assertEqual(rev.code_only("/Makefile", "# retry"), "# retry")

    def test_urls_inside_strings_are_not_comments(self):
        self.assertTrue(rev.code_only("/A.java", 'String u = "http://x/y"; call();').strip().endswith("call();"))

    def test_an_unclosed_string_never_swallows_the_rest_of_the_file(self):
        self.assertIn("after", rev.code_only("/A.java", 'String bad = "unterminated\nint after = 1;'))


if __name__ == "__main__":
    unittest.main()

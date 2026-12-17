"""Configuration: environment handling, the .env loader and the command line."""
import contextlib
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import support
from support import args, empty_env, isolated_env

rev = support.reviewer()


class EnvHelperTests(unittest.TestCase):
    def test_blank_and_unexpanded_pipeline_variables_count_as_missing(self):
        env = {"BLANK": "   ", "MACRO": "$(Some.Variable)", "SET": "  value  "}
        with mock.patch.dict(os.environ, env, clear=True):
            self.assertIsNone(rev._env("BLANK"))
            self.assertEqual(rev._env("MACRO", "default"), "default")
            self.assertEqual(rev._env("SET"), "value")
            self.assertEqual(rev._env("ABSENT", "fallback"), "fallback")

    def test_integer_settings_are_validated(self):
        with mock.patch.dict(os.environ, {"N": "12", "BAD": "twelve", "MACRO": "$(N)"}, clear=True):
            self.assertEqual(rev._env_int("N", 1), 12)
            self.assertEqual(rev._env_int("MACRO", 5), 5)
            self.assertEqual(rev._env_int("ABSENT", 9), 9)
            with self.assertRaises(rev.ConfigError):
                rev._env_int("BAD", 1)


class ConfigTests(unittest.TestCase):
    def build(self, namespace=None, **env):
        with isolated_env(**env):
            return rev.Config.from_env(namespace or args())

    def test_defaults(self):
        cfg = self.build()
        self.assertEqual((cfg.pr_id, cfg.project, cfg.repo), (7, "Proj", None))
        self.assertEqual(cfg.ado_token, "pipeline-token")
        self.assertFalse(cfg.ado_token_is_pat)
        self.assertEqual((cfg.temperature, cfg.api_version, cfg.json_mode), (0.1, "2024-10-21", True))
        self.assertEqual((cfg.max_diff_chars, cfg.max_file_chars, cfg.max_context_chars), (60000, 20000, 24000))
        self.assertEqual((cfg.max_inline, cfg.inline, cfg.post, cfg.force, cfg.strict), (15, True, False, False, False))

    def test_organization_name_builds_the_collection_url(self):
        with mock.patch.dict(os.environ, {**support.BASE_ENV, "ADO_ORG": "acme"}, clear=True):
            del os.environ["ADO_COLLECTION_URI"]
            self.assertEqual(rev.Config.from_env(args()).collection_uri, "https://dev.azure.com/acme/")

    def test_a_personal_access_token_is_used_when_there_is_no_pipeline_token(self):
        with mock.patch.dict(os.environ, {**support.BASE_ENV, "ADO_PAT": "pat"}, clear=True):
            del os.environ["SYSTEM_ACCESSTOKEN"]
            cfg = rev.Config.from_env(args())
        self.assertEqual((cfg.ado_token, cfg.ado_token_is_pat), ("pat", True))

    def test_missing_settings_give_clear_errors(self):
        with mock.patch.dict(os.environ, support.BASE_ENV, clear=True):
            for name, expected in (("ADO_PR_ID", "pull request"), ("AZURE_OPENAI_ENDPOINT", "AZURE_OPENAI_ENDPOINT"),
                                   ("AZURE_OPENAI_DEPLOYMENT", "AZURE_OPENAI_DEPLOYMENT"), ("ADO_PROJECT", "ADO_PROJECT"),
                                   ("SYSTEM_ACCESSTOKEN", "SYSTEM_ACCESSTOKEN")):
                saved = os.environ.pop(name)
                try:
                    with self.assertRaises(rev.ConfigError) as ctx:
                        rev.Config.from_env(args())
                    self.assertIn(expected, str(ctx.exception))
                finally:
                    os.environ[name] = saved

    def test_a_pull_request_id_must_be_a_number(self):
        with self.assertRaises(rev.ConfigError):
            self.build(ADO_PR_ID="abc")

    def test_a_manual_run_without_a_pull_request_is_explained(self):
        with self.assertRaises(rev.ConfigError) as ctx:
            self.build(ADO_PR_ID="$(System.PullRequest.PullRequestId)")
        self.assertIn("not set", str(ctx.exception))

    def test_temperature(self):
        self.assertIsNone(self.build(AZURE_OPENAI_TEMPERATURE="none").temperature)
        self.assertEqual(self.build(AZURE_OPENAI_TEMPERATURE="0.3").temperature, 0.3)
        with self.assertRaises(rev.ConfigError):
            self.build(AZURE_OPENAI_TEMPERATURE="warm")

    def test_posting_is_off_unless_asked_and_dry_run_always_wins(self):
        self.assertFalse(self.build().post)
        self.assertTrue(self.build(AI_REVIEW_POST="1").post)
        self.assertTrue(self.build(args(post=True)).post)
        self.assertFalse(self.build(args(dry_run=True, post=True), AI_REVIEW_POST="1").post)
        self.assertFalse(self.build(AI_REVIEW_POST="0").post)

    def test_force_strict_and_inline_switches(self):
        self.assertTrue(self.build(AI_REVIEW_FORCE="1").force)
        self.assertTrue(self.build(args(force=True)).force)
        self.assertTrue(self.build(AI_REVIEW_STRICT="1").strict)
        self.assertFalse(self.build(AI_REVIEW_INLINE="0").inline)
        self.assertTrue(self.build(AI_REVIEW_INLINE="1").inline)

    def test_numeric_limits_can_be_changed(self):
        cfg = self.build(MAX_CONTEXT_CHARS="40000", MAX_INLINE_COMMENTS="5", MAX_DIFF_CHARS="1000", MAX_FILE_CHARS="200")
        self.assertEqual((cfg.max_context_chars, cfg.max_inline, cfg.max_diff_chars, cfg.max_file_chars),
                         (40000, 5, 1000, 200))
        with self.assertRaises(rev.ConfigError):
            self.build(MAX_CONTEXT_CHARS="lots")

    def test_optional_pipeline_variables_that_are_not_defined_use_the_defaults(self):
        """Azure DevOps passes the literal text $(Name) for a variable nobody defined."""
        optional = ("AZURE_OPENAI_TEMPERATURE", "AZURE_OPENAI_API_VERSION", "MAX_CONTEXT_CHARS", "MAX_DIFF_CHARS",
                    "MAX_FILE_CHARS", "MAX_INLINE_COMMENTS", "AI_REVIEW_INLINE", "AI_REVIEW_STRICT", "AI_REVIEW_POST",
                    "AI_REVIEW_FORCE", "KNOWLEDGE_DIR")
        cfg = self.build(**{name: f"$({name})" for name in optional})
        self.assertEqual((cfg.post, cfg.force, cfg.strict, cfg.inline, cfg.max_inline, cfg.max_context_chars, cfg.temperature),
                         (False, False, False, True, 15, 24000, 0.1))
        self.assertEqual(cfg.knowledge_dir, support.AI_DIR)

    def test_the_knowledge_folder_can_be_set(self):
        self.assertEqual(self.build(KNOWLEDGE_DIR="/some/where").knowledge_dir, Path("/some/where"))

    def test_output_path(self):
        self.assertEqual(self.build(args(out="x/review.json")).out_path, Path("x/review.json"))
        self.assertIsNone(self.build().out_path)


class EnvFileTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)

    def write(self, text, name=".env"):
        return str(support.write(self.dir.name, name, text))

    def test_parsing_rules(self):
        path = self.write('\ufeff# a comment\n\nADO_ORG=myorg\nexport ADO_PROJECT = "My Project"\n'
                          "KEY='k e y'\nENDPOINT=https://x.example/  # trailing comment\n"
                          "URL=https://a.b/c?x=1#frag\nnot a setting line\nEMPTY=\n")
        with empty_env():
            count = rev.load_env_file(path)
            self.assertEqual(os.environ["ADO_ORG"], "myorg")
            self.assertEqual(os.environ["ADO_PROJECT"], "My Project")
            self.assertEqual(os.environ["KEY"], "k e y")
            self.assertEqual(os.environ["ENDPOINT"], "https://x.example/")
            self.assertEqual(os.environ["URL"], "https://a.b/c?x=1#frag")       # '#' without a space is not a comment
            self.assertEqual(os.environ["EMPTY"], "")
        self.assertEqual(count, 6)

    def test_variables_that_are_already_set_win(self):
        path = self.write("A=from-file\nB=from-file\n")
        with mock.patch.dict(os.environ, {"A": "from-env"}, clear=True):
            self.assertEqual(rev.load_env_file(path), 1)
            self.assertEqual((os.environ["A"], os.environ["B"]), ("from-env", "from-file"))

    def test_the_shipped_settings_template_loads(self):
        with empty_env():
            rev.load_env_file(str(support.ROOT / ".env.example"))
            cfg = rev.Config.from_env(args(dry_run=True))
        self.assertEqual((cfg.pr_id, cfg.project, cfg.deployment), (123, "YourProject", "your-deployment-name"))
        self.assertEqual(cfg.collection_uri, "https://dev.azure.com/your-organization/")
        self.assertFalse(cfg.post)

    def test_main_reports_a_missing_env_file_and_missing_settings(self):
        with empty_env():
            self.assertEqual(rev.main(["--env-file", os.path.join(self.dir.name, "missing.env")]), 2)
            self.assertEqual(rev.main([]), 2)                                   # no settings at all


class CommandLineTests(unittest.TestCase):
    def test_version(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), self.assertRaises(SystemExit) as ctx:
            rev.parse_args(["--version"])
        self.assertEqual(ctx.exception.code, 0)
        self.assertIn(rev.__version__, out.getvalue())

    def test_flags(self):
        ns = rev.parse_args(["--post", "--force", "--dry-run", "--out", "r.json", "--env-file", ".env", "-v"])
        self.assertTrue(ns.post and ns.force and ns.dry_run and ns.verbose)
        self.assertEqual((ns.out, ns.env_file), ("r.json", ".env"))
        self.assertFalse(hasattr(ns, "mode"))                      # the specialist-agent mode was removed


if __name__ == "__main__":
    unittest.main()

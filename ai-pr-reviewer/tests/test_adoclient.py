"""The Azure DevOps client: URLs, authentication, error hints, paging and the comment calls (no network)."""
import unittest
from unittest import mock

import support
from support import make_config

rev = support.reviewer()


def reply(status=200, data=None, text="", method="GET", url="https://dev.azure.com/x"):
    return mock.Mock(ok=status < 400, status_code=status, text=text, url=url, request=mock.Mock(method=method),
                     json=mock.Mock(return_value=data))


def client(**config):
    ado = rev.AdoClient(make_config(**config))
    ado.session.request = mock.Mock(return_value=reply(data={"value": []}))
    return ado


class SetupTests(unittest.TestCase):
    def test_urls_and_authentication(self):
        self.assertEqual(rev.AdoClient(make_config(project="My Project")).base, "https://dev.azure.com/org/My%20Project/_apis")
        self.assertEqual(rev.AdoClient(make_config()).session.headers["Authorization"], "Bearer pipeline-token")
        pat = rev.AdoClient(make_config(ado_token="secret", ado_token_is_pat=True))
        self.assertEqual(pat.session.auth, ("", "secret"))
        self.assertNotIn("Authorization", pat.session.headers)
        self.assertTrue(pat.session.headers["User-Agent"].startswith("ai-pr-reviewer/"))

    def test_only_reads_are_retried_because_a_repeated_post_would_duplicate_a_comment(self):
        retry = rev.AdoClient(make_config()).session.get_adapter("https://dev.azure.com/").max_retries
        self.assertEqual(set(retry.allowed_methods), {"GET"})
        self.assertIn(429, retry.status_forcelist)


class RequestTests(unittest.TestCase):
    def test_get_sends_the_api_version_and_returns_json(self):
        ado = client()
        ado.session.request.return_value = reply(data={"value": [1]})
        self.assertEqual(ado.get("git/pullrequests/7", **{"$expand": "relations"}), {"value": [1]})
        method, url = ado.session.request.call_args[0]
        kwargs = ado.session.request.call_args[1]
        self.assertEqual((method, url), ("GET", "https://dev.azure.com/org/Proj/_apis/git/pullrequests/7"))
        self.assertEqual(kwargs["params"], {"api-version": rev.ADO_API_VERSION, "$expand": "relations"})
        self.assertEqual(kwargs["timeout"], (10, 60))

    def test_errors_explain_what_to_check(self):
        ado = client()
        for status, hint in ((404, "cannot read the repo"), (401, "Contribute to pull requests"),
                             (403, "Contribute to pull requests")):
            with self.subTest(status=status):
                ado.session.request.return_value = reply(status, text='{"message":"TF401180"}')
                with self.assertRaises(rev.AdoError) as ctx:
                    ado.get("x")
                self.assertIn(hint, str(ctx.exception))
                self.assertIn("TF401180", str(ctx.exception))
        ado.session.request.return_value = reply(500, text="server broke")
        with self.assertRaises(rev.AdoError) as ctx:
            ado.get("x")
        self.assertNotIn("Hint", str(ctx.exception))

    def test_the_pull_request_is_found_by_project_or_by_repository(self):
        ado = client()
        ado.get_pr(7, None)
        ado.get_pr(7, "my-repo")
        urls = [call[0][1] for call in ado.session.request.call_args_list]
        self.assertEqual(urls[0].split("/_apis/")[1], "git/pullrequests/7")
        self.assertEqual(urls[1].split("/_apis/")[1], "git/repositories/my-repo/pullrequests/7")

    def test_changes_are_read_page_by_page(self):
        ado = client()
        pages = [{"changeEntries": [1, 2], "nextSkip": 2}, {"changeEntries": [3], "nextSkip": 0}]
        with mock.patch.object(ado, "get", side_effect=pages) as get:
            self.assertEqual(ado.iteration_changes("R", 7, 3), [1, 2, 3])
        self.assertEqual([c[1]["$skip"] for c in get.call_args_list], [0, 2])

    def test_an_empty_pull_request_has_no_iteration(self):
        ado = client()
        with mock.patch.object(ado, "get", return_value={"value": []}):
            with self.assertRaises(rev.AdoError):
                ado.latest_iteration("R", 7)
        with mock.patch.object(ado, "get", return_value={"value": [{"id": 1}, {"id": 2}]}):
            self.assertEqual(ado.latest_iteration("R", 7), {"id": 2})

    def test_file_content(self):
        ado = client()
        ado.session.request.return_value = reply(404)
        self.assertIsNone(ado.file_text("R", "/a.java", "c" * 40))
        ado.session.request.return_value = reply(200, text="class A {}")
        self.assertEqual(ado.file_text("R", "/a.java", "c" * 40), "class A {}")
        params = ado.session.request.call_args[1]["params"]
        self.assertEqual((params["path"], params["versionDescriptor.version"], params["versionDescriptor.versionType"]),
                         ("/a.java", "c" * 40, "commit"))
        ado.session.request.return_value = reply(500, text="x")
        with self.assertRaises(rev.AdoError):
            ado.file_text("R", "/a.java", "c" * 40)

    def test_work_item_calls(self):
        ado = client()
        with mock.patch.object(ado, "get", return_value={"value": [{"id": "5"}, {"id": 6}]}):
            self.assertEqual(ado.linked_work_item_ids("R", 7), [5, 6])
        with mock.patch.object(ado, "get", return_value={}) as get:
            ado.work_item(5)
        self.assertEqual((get.call_args[0][0], get.call_args[1]), ("wit/workitems/5", {"$expand": "relations"}))


class CommentCallTests(unittest.TestCase):
    def sent(self, ado):
        method, url = ado.session.request.call_args[0]
        return method, url.split("/_apis/")[1], ado.session.request.call_args[1].get("json")

    def test_a_summary_thread(self):
        ado = client()
        ado.create_thread("R", 7, "hello")
        method, path, body = self.sent(ado)
        self.assertEqual((method, path), ("POST", "git/repositories/R/pullrequests/7/threads"))
        self.assertEqual(body["status"], "active")
        self.assertEqual(body["comments"], [{"parentCommentId": 0, "content": "hello", "commentType": 1}])
        self.assertNotIn("threadContext", body)

    def test_an_inline_thread_is_anchored_to_one_line(self):
        ado = client()
        ado.create_file_thread("R", 7, "body", "/src/A.java", 15, 30)
        _, _, body = self.sent(ado)
        self.assertEqual(body["threadContext"], {"filePath": "/src/A.java", "rightFileStart": {"line": 15, "offset": 1},
                                                 "rightFileEnd": {"line": 15, "offset": 31}})

    def test_an_empty_line_still_gets_a_valid_range(self):
        ado = client()
        ado.create_file_thread("R", 7, "body", "/src/A.java", 3, 0)
        self.assertEqual(self.sent(ado)[2]["threadContext"]["rightFileEnd"], {"line": 3, "offset": 2})

    def test_updating_replying_and_changing_status(self):
        ado = client()
        ado.update_comment("R", 7, 4, 9, "new text")
        self.assertEqual(self.sent(ado), ("PATCH", "git/repositories/R/pullrequests/7/threads/4/comments/9", {"content": "new text"}))
        ado.reply("R", 7, 4, 1, "reply")
        self.assertEqual(self.sent(ado), ("POST", "git/repositories/R/pullrequests/7/threads/4/comments",
                                          {"parentCommentId": 1, "content": "reply", "commentType": 1}))
        ado.set_thread_status("R", 7, 4, "fixed")
        self.assertEqual(self.sent(ado), ("PATCH", "git/repositories/R/pullrequests/7/threads/4", {"status": "fixed"}))

    def test_a_rejected_write_is_an_error(self):
        ado = client()
        ado.session.request.return_value = reply(403, text="no")
        for call in (lambda: ado.create_thread("R", 7, "x"), lambda: ado.create_file_thread("R", 7, "x", "/a", 1, 1),
                     lambda: ado.update_comment("R", 7, 1, 1, "x"), lambda: ado.reply("R", 7, 1, 1, "x"),
                     lambda: ado.set_thread_status("R", 7, 1, "fixed")):
            with self.assertRaises(rev.AdoError):
                call()

    def test_threads_are_listed(self):
        ado = client()
        ado.session.request.return_value = reply(data={"value": [{"id": 1}]})
        self.assertEqual(ado.threads("R", 7), [{"id": 1}])

    def test_a_parent_link_is_read_from_a_work_item(self):
        self.assertEqual(rev._parent_id(support.story_item(1, parent=42)), 42)
        self.assertIsNone(rev._parent_id(support.story_item(1)))


if __name__ == "__main__":
    unittest.main()

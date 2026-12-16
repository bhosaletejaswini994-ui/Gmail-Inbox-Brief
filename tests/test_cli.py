import contextlib
import io
import os
import sys
import tempfile
import unittest
from unittest import mock

import main
from inbox_brief import APP_NAME, __version__
from inbox_brief.paths import DATA_DIR_ENV


class CliTests(unittest.TestCase):
    def test_version_flag(self):
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            with self.assertRaises(SystemExit) as ctx:
                main.main(["--version"])
        self.assertEqual(ctx.exception.code, 0)
        self.assertEqual(buffer.getvalue().strip(), f"{APP_NAME} {__version__}")

    def test_parse_args_defaults(self):
        args = main._parse_args([])
        self.assertFalse(args.demo)
        self.assertFalse(args.self_test)

    def test_parse_args_demo(self):
        args = main._parse_args(["--demo"])
        self.assertTrue(args.demo)

    def test_self_test_runs_offline_in_isolated_data_dir(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            buffer = io.StringIO()
            with mock.patch.dict(os.environ, {DATA_DIR_ENV: temp_dir}):
                with contextlib.redirect_stdout(buffer):
                    code = main.main(["--self-test"])
            self.assertEqual(os.listdir(temp_dir), [])
        self.assertEqual(code, 0)
        output = buffer.getvalue()
        self.assertIn(f"{APP_NAME} {__version__} — self-test", output)
        self.assertIn("Self-test passed.", output)

    def test_self_test_handles_missing_standard_streams(self):
        # Windowed Windows bundles have no stdout/stderr.
        with mock.patch("sys.stdout", None), mock.patch("sys.stderr", None):
            code = main.main(["--self-test"])
            self.assertIsNotNone(sys.stdout)
            self.assertIsNotNone(sys.stderr)
        self.assertEqual(code, 0)

    def test_self_test_failure_returns_nonzero(self):
        with mock.patch(
            "inbox_brief.self_test.run_self_test",
            side_effect=AssertionError("boom"),
        ):
            buffer = io.StringIO()
            with contextlib.redirect_stderr(buffer):
                code = main.main(["--self-test"])
        self.assertEqual(code, 1)
        self.assertIn("Self-test failed: boom", buffer.getvalue())

    def test_self_test_unexpected_error_returns_nonzero(self):
        with mock.patch(
            "inbox_brief.self_test.run_self_test",
            side_effect=RuntimeError("broken"),
        ):
            buffer = io.StringIO()
            with contextlib.redirect_stderr(buffer):
                code = main.main(["--self-test"])
        self.assertEqual(code, 1)
        self.assertIn("Self-test error: RuntimeError: broken", buffer.getvalue())

    def test_demo_flag_launches_app_in_demo_mode(self):
        fake_app = mock.MagicMock()
        with mock.patch("inbox_brief.ui.app.InboxBriefApp", return_value=fake_app) as cls:
            code = main.main(["--demo"])
        self.assertEqual(code, 0)
        cls.assert_called_once_with(demo=True)
        fake_app.mainloop.assert_called_once_with()

    def test_normal_launch(self):
        fake_app = mock.MagicMock()
        with mock.patch("inbox_brief.ui.app.InboxBriefApp", return_value=fake_app) as cls:
            code = main.main([])
        self.assertEqual(code, 0)
        cls.assert_called_once_with(demo=False)
        fake_app.mainloop.assert_called_once_with()

    def test_launch_failure_returns_nonzero_with_friendly_message(self):
        with mock.patch(
            "inbox_brief.ui.app.InboxBriefApp", side_effect=RuntimeError("no display")
        ):
            buffer = io.StringIO()
            with contextlib.redirect_stderr(buffer):
                code = main.main([])
        self.assertEqual(code, 1)
        self.assertIn("Couldn't open the Inbox Brief window", buffer.getvalue())
        self.assertNotIn("Traceback", buffer.getvalue())


if __name__ == "__main__":
    unittest.main()

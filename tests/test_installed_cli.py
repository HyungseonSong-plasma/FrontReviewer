"""Unit coverage of stable command routes and bundled runtime lookup."""
import contextlib
import io
from pathlib import Path
import unittest
from unittest.mock import patch
from frontreviewer import __version__
from frontreviewer.cli import COMMANDS, main
from frontreviewer.assets import web_asset

class InstalledCLI(unittest.TestCase):
    def test_cli_version(self):
        with contextlib.redirect_stdout(io.StringIO()) as capture:
            with self.assertRaises(SystemExit) as caught:main(["--version"])
        self.assertEqual(caught.exception.code,0)
        self.assertEqual(capture.getvalue().strip(),__version__)

    def test_help_routes(self):
        with contextlib.redirect_stdout(io.StringIO()) as capture:
            with self.assertRaises(SystemExit) as caught:main(["--help"])
        self.assertEqual(caught.exception.code,0)
        for command in COMMANDS:
            self.assertIn(command,capture.getvalue())

    def test_unknown_command(self):
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as caught:main(["not-a-command"])
        self.assertEqual(caught.exception.code,2)

    def test_dispatch_preserves_arguments_and_status(self):
        with patch("frontreviewer.cli.importlib.import_module") as loader:
            loader.return_value.main.return_value=3
            self.assertEqual(main(["browser","doctor","--out","my path.json"]),3)
            loader.assert_called_once_with(".browser_cli","frontreviewer")
            loader.return_value.main.assert_called_once_with(["doctor","--out","my path.json"])

    def test_bundled_web_assets(self):
        for name in ("contract_probe.js","state_adapter_runner.js","value_validation.js"):
            self.assertEqual(web_asset(name).name,name)
            self.assertTrue(web_asset(name).is_file())
        with self.assertRaises(ValueError):web_asset("../private.html")

"""Use isolated Firefox profiles. No desktop or real browsing data required."""
import os
import sqlite3
import subprocess
import tempfile
import unittest
from contextlib import closing
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
from pathlib import Path
from unittest.mock import Mock, patch

SCRIPT = Path(__file__).resolve().parents[1] / "src/gnome-firefox-history"
loader = SourceFileLoader("history", str(SCRIPT))
history = module_from_spec(spec_from_loader(loader.name, loader))
loader.exec_module(history)


class HistoryTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        config = self.home / ".config"
        pin = config / "gnome-firefox-history/profile"
        overrides = patch.multiple(history, HOME=self.home, CONFIG=config, PIN=pin)
        overrides.start()
        self.addCleanup(overrides.stop)

    def profile(self, base=".config/mozilla/firefox"):
        directory = self.home / base / "test.default-release"
        directory.mkdir(parents=True)
        (directory.parent / "profiles.ini").write_text(
            "[Profile0]\nIsRelative=1\nPath=test.default-release\n"
        )
        path = directory / "places.sqlite"
        with closing(sqlite3.connect(path)) as db:
            db.execute("CREATE TABLE moz_places (guid, title, url, last_visit_date, hidden)")
            db.executemany("INSERT INTO moz_places VALUES (?, ?, ?, ?, ?)", [
                ("page00000001", "ŁÓDŹ", "https://example.org/city?q=1#map", 1, 0),
                ("page00000002", "ĄĆĘŁŃÓŚŹŻ", "https://example.org/letters", 2, 0),
                ("page00000003", "Hidden", "https://example.org/private", 3, 1),
                ("page00000004", "Bookmark", "https://example.org/saved", None, 0),
                ("page00000005", "Local", "file:///example.org", 5, 0),
            ])
            db.commit()
        return path

    def test_polish_case_and_multiple_terms(self):
        self.profile()
        self.assertEqual(history.search(["łódź", "CITY"]), ["page00000001"])
        self.assertEqual(history.search(["ąćęłńóśźż"]), ["page00000002"])
        self.assertEqual(history.search(["łódź", "letters"]), [])

    def test_visible_http_visits_newest_first(self):
        self.profile()
        self.assertEqual(history.search(["example.org"]), ["page00000002", "page00000001"])
        self.assertEqual(history.search(["%_"]), [])

    def test_reads_committed_history_during_wal_write(self):
        path = self.profile()
        with closing(sqlite3.connect(path)) as writer:
            writer.execute("PRAGMA journal_mode=WAL")
            writer.execute("UPDATE moz_places SET title='Kraków' WHERE guid='page00000001'")
            writer.commit()
            writer.execute("UPDATE moz_places SET title='Wrocław' WHERE guid='page00000001'")
            self.assertEqual(history.search(["KRAKÓW"]), ["page00000001"])
            self.assertEqual(history.search(["Wrocław"]), [])
            writer.commit()
            self.assertEqual(history.search(["WROCŁAW"]), ["page00000001"])

    def test_read_only(self):
        self.profile()
        with closing(history.connect()) as db, self.assertRaises(sqlite3.OperationalError):
            db.execute("DELETE FROM moz_places")

    def test_explicit_profile_overrides_native_default(self):
        self.profile()
        snap = self.profile("snap/firefox/common/.mozilla/firefox")
        history.PIN.parent.mkdir(parents=True)
        history.PIN.write_text(str(snap.parent))
        self.assertEqual(history.database(), snap)

    def test_snap_paths(self):
        for subdir in ("common/.mozilla/firefox", "common/.config/mozilla/firefox",
                       "current/.config/mozilla/firefox"):
            with self.subTest(subdir=subdir):
                path = self.profile("snap/firefox/" + subdir)
                self.assertEqual(history.database(), path)
                path.unlink()

    def test_browser_process_detection(self):
        process = self.home / "123"
        process.mkdir()
        for name in ("firefox", "firefox-bin", "firefox-esr"):
            (process / "comm").write_text(name + "\n")
            self.assertTrue(history.firefox_running(self.home))
        (process / "comm").write_text("firefox-helper")
        self.assertFalse(history.firefox_running(self.home))
        (process / "exe").symlink_to("/snap/firefox/current/usr/lib/firefox/firefox")
        self.assertTrue(history.firefox_running(self.home))
        with patch.object(history.os, "getuid", return_value=os.getuid() + 1):
            self.assertFalse(history.firefox_running(self.home))

    def request(self, method="GetInitialResultSet", terms=("łódź",)):
        invocation = Mock()
        params = history.GLib.Variant("(as)", (list(terms),))
        if method == "GetSubsearchResultSet":
            params = history.GLib.Variant("(asas)", ([], list(terms)))
        history.call(None, None, None, None, method, params, invocation)
        return invocation.return_value.call_args.args[0].unpack()[0]

    def enable_filter(self):
        history.PIN.parent.mkdir(parents=True)
        flag = history.PIN.parent / "hide-when-running"
        flag.touch()
        return flag

    def test_no_process_check_by_default(self):
        self.profile()
        with patch.object(history, "firefox_running", return_value=True) as running:
            self.assertEqual(self.request(), ["page00000001"])
            running.assert_not_called()

    def test_no_process_check_if_database_unavailable_or_no_match(self):
        self.enable_filter()
        with patch.object(history, "firefox_running") as running:
            self.assertEqual(self.request(), [])
            self.profile()
            self.assertEqual(self.request(terms=["missing"]), [])
            with patch.object(history, "connect", side_effect=sqlite3.OperationalError("busy")):
                self.assertEqual(self.request(), [])
            running.assert_not_called()

    def test_filter_runs_after_database_read_and_reloads_live(self):
        self.profile()
        flag = self.enable_filter()
        with patch.object(history, "search", wraps=history.search) as search:
            def check_process():
                search.assert_called_once()
                return True

            with patch.object(history, "firefox_running", side_effect=check_process):
                self.assertEqual(self.request(), [])
        with patch.object(history, "firefox_running", return_value=True) as running:
            self.assertEqual(self.request("GetSubsearchResultSet"), [])
            self.assertEqual(self.request("GetResultMetas", ["page00000001"]), [])
            running.return_value = False
            self.assertEqual(self.request(), ["page00000001"])
            running.return_value = True
            flag.unlink()
            self.assertEqual(self.request(), ["page00000001"])
            self.assertEqual(running.call_count, 3)

    def test_dbus_search_with_firefox_closed(self):
        self.profile()
        env = dict(os.environ, HOME=str(self.home), XDG_CONFIG_HOME=str(history.CONFIG),
                   XDG_DATA_HOME=str(self.home / ".local/share"))
        services = Path(env["XDG_DATA_HOME"]) / "dbus-1/services"
        services.mkdir(parents=True)
        service = SCRIPT.parents[1] / "packaging/local.FirefoxHistory.service"
        (services / service.name).write_text(
            service.read_text().replace("/usr/bin/gnome-firefox-history", f'"{SCRIPT}"')
        )
        result = subprocess.check_output([
            "dbus-run-session", "--", "gdbus", "call", "--session",
            "--dest", history.NAME, "--object-path", history.OBJECT,
            "--method", history.IFACE + ".GetInitialResultSet", "['łódź']",
        ], env=env, text=True, timeout=10)
        self.assertIn("page00000001", result)

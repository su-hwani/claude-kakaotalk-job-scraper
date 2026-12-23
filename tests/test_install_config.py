import json
import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import launchd  # noqa: E402
import settings  # noqa: E402


class SettingsTest(unittest.TestCase):
    def test_defaults_come_from_example_and_user_values_override(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / "config.example.json").write_text(json.dumps(
                {"rooms": [], "output_dir": "~/Downloads/x", "claude_path": "", "model": "sonnet",
                 "port": 8765, "daily_time": "08:00"}), encoding="utf-8")
            (base / "config.json").write_text(json.dumps({"rooms": ["A방"], "port": 9000}), encoding="utf-8")
            with mock.patch.object(settings, "BASE", base), mock.patch.dict(os.environ, {"KJD_PORT": ""}):
                cfg = settings.load()
        self.assertEqual(cfg["rooms"], ["A방"])
        self.assertEqual(cfg["port"], 9000)
        self.assertEqual(cfg["output_dir"], os.path.expanduser("~/Downloads/x"))
        self.assertEqual(cfg["model"], "sonnet")

    def test_configured_claude_path_wins_when_executable(self):
        with tempfile.TemporaryDirectory() as tmp:
            fake = Path(tmp) / "claude"
            fake.write_text("#!/bin/sh\n")
            fake.chmod(fake.stat().st_mode | stat.S_IXUSR)
            self.assertEqual(settings.find_claude(str(fake)), str(fake))
            with mock.patch("shutil.which", return_value=None), \
                 mock.patch.object(settings, "CLAUDE_CANDIDATES", [str(fake)]):
                self.assertEqual(settings.find_claude("/없는/경로/claude"), str(fake))


class LaunchdTest(unittest.TestCase):
    def test_agents_use_install_folder_and_daily_time(self):
        base = Path("/설치/폴더")
        agents = launchd.agents({"daily_time": "07:30"}, base)
        self.assertEqual(set(agents), set(launchd.ALL_LABELS))
        daily = agents[settings.LABEL]
        self.assertEqual(daily["StartCalendarInterval"], {"Hour": 7, "Minute": 30})
        self.assertIn('/usr/bin/open -g "/설치/폴더/KakaoJobScraper.app"', daily["ProgramArguments"][2])
        self.assertEqual(agents[f"{settings.LABEL}.watcher"]["ProgramArguments"], ["/설치/폴더/watcher"])
        self.assertEqual(agents[f"{settings.LABEL}.server"]["WorkingDirectory"], "/설치/폴더")

    def test_no_daily_agent_when_daily_time_is_empty(self):
        agents = launchd.agents({"daily_time": None}, Path("/x"))
        self.assertNotIn(settings.LABEL, agents)


if __name__ == "__main__":
    unittest.main()

import unittest

from realink.engine.apps import App, launcher_entry


class LauncherTest(unittest.TestCase):
    def test_entry_quotes_and_rejects_bad_package(self):
        text = launcher_entry(App("My \"Chat\"\nApp", "org.example.chat"), "/home/x/My Apps/rea")
        self.assertIn("Name=My \"Chat\" App\n", text)
        self.assertIn('Exec=env "PYTHONPATH=/home/x/My Apps/rea" python3 -m realink --open-app org.example.chat\n', text)
        with self.assertRaises(ValueError):
            launcher_entry(App("x", "bad;rm"), "/s")

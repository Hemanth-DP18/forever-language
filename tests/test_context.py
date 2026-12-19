import unittest

from forever.context import ContextEngine
from forever.session import ForeverSession


class ContextEngineTests(unittest.TestCase):
    def test_context_tracks_symbols_across_snippets(self):
        session = ForeverSession(output=lambda value: None)
        session.execute("let score = 10")
        session.execute("fn double(value) { return value * 2 }")
        session.execute("class Player {}")
        session.execute("interface Renderable {}")
        context = session.context()
        self.assertIn("score", context["variables"])
        self.assertIn("double", context["functions"])
        self.assertIn("Player", context["classes"])
        self.assertIn("Renderable", context["interfaces"])

    def test_completion_suggests_declared_names_and_keywords(self):
        session = ForeverSession(output=lambda value: None)
        session.execute("let player_score = 10")
        session.execute("fn play() { return player_score }")
        self.assertEqual(
            session.complete("play"),
            ["play", "player_score"],
        )

    def test_completion_limit_is_validated(self):
        session = ForeverSession(output=lambda value: None)
        with self.assertRaises(ValueError):
            session.complete("", 0)

    def test_context_is_a_snapshot(self):
        session = ForeverSession(output=lambda value: None)
        session.execute("let first = 1")
        before = session.context()
        session.execute("let second = 2")
        self.assertNotIn("second", before["variables"])
        self.assertIn("second", session.context()["variables"])


if __name__ == "__main__":
    unittest.main()

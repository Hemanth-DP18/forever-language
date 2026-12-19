import unittest

from forever.session import ForeverSession


class ForeverSessionTests(unittest.TestCase):
    def test_variables_are_available_to_the_next_snippet(self):
        output = []
        session = ForeverSession(output=output.append)
        session.execute("let score = 10")
        session.execute("score = score + 5")
        session.execute("print score")
        self.assertEqual(output, [15])

    def test_functions_are_available_to_later_snippets(self):
        output = []
        session = ForeverSession(output=output.append)
        session.execute("fn double(value) { return value * 2 }")
        session.execute("print double(8)")
        self.assertEqual(output, [16])

    def test_collections_keep_their_state_between_snippets(self):
        output = []
        session = ForeverSession(output=output.append)
        session.execute('let profile = {"name": "Forever"}')
        session.execute('profile["version"] = 2')
        session.execute('print profile["version"]')
        self.assertEqual(output, [2])

    def test_separate_sessions_do_not_share_variables(self):
        first = ForeverSession(output=lambda value: None)
        second = ForeverSession(output=lambda value: None)
        first.execute("let private_value = 42")
        with self.assertRaises(Exception):
            second.execute("print private_value")


if __name__ == "__main__":
    unittest.main()

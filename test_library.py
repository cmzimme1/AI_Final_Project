import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from ollama import Message
from streamlit.testing.v1 import AppTest

import library_tools
from library_agent import ask_agent, new_history


# Test data

PROJECT = Path(__file__).resolve().parent


class LibraryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        copy = Path(temp.name) / "library.db"
        with closing(sqlite3.connect(copy)) as db:
            db.executescript((PROJECT / "seed.sql").read_text(encoding="utf-8"))
        patch_path = patch.object(library_tools, "DB_PATH", copy)
        patch_path.start()
        self.addCleanup(patch_path.stop)

    def query(self, sql):
        with closing(library_tools.connect()) as db:
            return [tuple(row) for row in db.execute(sql)]

    def ask(self, question, history=None):
        return ask_agent(question, new_history() if history is None else history)

    def book_ids(self, reply):
        return [book["id"] for book in reply["books"]]

    def app_request(self):
        app = AppTest.from_file(str(PROJECT / "app.py"), default_timeout=120).run()
        app.chat_input[0].set_value("I want to borrow book #2.").run()
        self.assertFalse(app.exception)
        self.assertIsNotNone(app.session_state.pending, app.session_state.chat[-1]["content"])
        self.assertEqual(app.session_state.pending["id"], 2)
        self.assertEqual(self.query("SELECT * FROM loans"), [])
        self.assertEqual(self.query("SELECT available_copies FROM books WHERE id = 2"), [(1,)])
        return app

    def button(self, app, label):
        return next(button for button in app.button if button.label == label)

    # test scenarios

    def test_01_find_machine_learning_books(self):
        reply = self.ask("Find books about machine learning.")
        self.assertEqual(self.book_ids(reply), [1, 2, 3])
        self.assertEqual([book["available_copies"] for book in reply["books"]], [2, 1, 0])

    def test_02_filter_available_books(self):
        reply = self.ask("Show only available machine learning books.")
        self.assertEqual(self.book_ids(reply), [1, 2])

    def test_03_check_rating_by_id(self):
        reply = self.ask("What is the rating of book #1?")
        self.assertIn("4.67/5 from 3 reviews", reply["content"])

    def test_04_resolve_title_then_rate(self):
        history = new_history()
        reply = self.ask("What is the rating of Python Crash Course?", history)
        calls = [message["tool_name"] for message in history
                 if isinstance(message, dict) and message["role"] == "tool"]
        self.assertEqual(calls, ["search_books", "get_book_rating"])
        self.assertEqual(self.book_ids(reply), [7])
        self.assertIn("(#7) averages 4.67/5 from 3 reviews", reply["content"])

    def test_05_follow_up(self):
        history = new_history()
        self.ask("Find books about machine learning.", history)
        reply = self.ask("What is the rating of the second book?", history)
        self.assertIn("Introduction to Machine Learning with Python (#2)", reply["content"])
        self.assertIn("4.50/5 from 2 reviews", reply["content"])

    def test_06_cancel_loan_in_streamlit(self):
        app = self.app_request()
        self.assertTrue(app.chat_input[0].disabled)
        self.button(app, "Cancel").click().run()
        self.assertFalse(app.exception)
        self.assertIsNone(app.session_state.pending)
        self.assertIn("Loan canceled.", app.session_state.chat[-1]["content"])
        self.assertEqual(self.query("SELECT * FROM loans"), [])
        self.assertEqual(self.query("SELECT available_copies FROM books WHERE id = 2"), [(1,)])

    def test_07_confirm_loan_in_streamlit(self):
        app = self.app_request()
        self.assertTrue(self.button(app, "Confirm").disabled)
        name = next(field for field in app.text_input if field.label == "Borrower name")
        name.set_value("Demo Student").run()
        self.button(app, "Confirm").click().run()
        self.assertFalse(app.exception)
        self.assertIsNone(app.session_state.pending)
        self.assertIn("Loan #1 confirmed", app.session_state.chat[-1]["content"])
        self.assertEqual(self.query("SELECT book_id, borrower FROM loans"), [(2, "Demo Student")])
        self.assertEqual(self.query("SELECT available_copies FROM books WHERE id = 2"), [(0,)])
        self.button(app, "Reset conversation").click().run()
        self.assertEqual(app.session_state.chat, [])
        self.assertEqual(self.query("SELECT COUNT(*) FROM loans"), [(1,)])

    def test_08_unavailable_and_missing_books(self):
        reply = self.ask("I want to borrow Pattern Recognition and Machine Learning.")
        self.assertIsNone(reply["pending_loan"])
        self.assertIn("has no available copies", reply["content"])
        reply = self.ask("Find a book called Unicorn Quantum Cooking.")
        self.assertIn("No matching books were found", reply["content"])
        self.assertEqual(self.query("SELECT * FROM loans"), [])

    # Database checks

    def test_missing_and_unreviewed_are_different(self):
        self.assertEqual(library_tools.get_book_rating(12)["review_count"], 0)
        self.assertIsNone(library_tools.get_book_rating(12)["average_rating"])
        self.assertIn("error", library_tools.get_book_rating(999))

    def test_second_confirm_cannot_overdraw_last_copy(self):
        self.assertIn("pending_loan", library_tools.request_loan(2))
        self.assertIn("pending_loan", library_tools.request_loan(2))
        with ThreadPoolExecutor(max_workers=2) as pool:
            notices = list(pool.map(lambda name: library_tools.confirm_loan(2, name), ["A", "B"]))
        self.assertEqual(sum("confirmed" in notice for notice in notices), 1)
        self.assertEqual(self.query("SELECT COUNT(*) FROM loans"), [(1,)])
        self.assertEqual(self.query("SELECT available_copies FROM books WHERE id = 2"), [(0,)])

    def test_failed_insert_rolls_back_copy_count(self):
        with closing(library_tools.connect()) as db, db:
            db.execute("""
                CREATE TRIGGER reject_loan BEFORE INSERT ON loans
                BEGIN
                    SELECT RAISE(ABORT, 'test insert failure');
                END
            """)
        with self.assertRaises(sqlite3.IntegrityError):
            library_tools.confirm_loan(2, "Demo Student")
        self.assertEqual(self.query("SELECT * FROM loans"), [])
        self.assertEqual(self.query("SELECT available_copies FROM books WHERE id = 2"), [(1,)])

    # Agent regression

    def test_repeated_tool_call_keeps_grounded_results(self):
        response = SimpleNamespace(message=Message(role="assistant", tool_calls=[
            {"function": {"name": "search_books", "arguments": {"query": "machine learning"}}},
        ]))
        with patch("library_agent.CLIENT.chat", return_value=response) as chat:
            reply = self.ask("Find books about machine learning.")
        self.assertEqual(chat.call_count, 2)
        self.assertEqual(self.book_ids(reply), [1, 2, 3])


if __name__ == "__main__":
    unittest.main()

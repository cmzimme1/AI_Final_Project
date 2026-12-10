import sqlite3
from contextlib import closing
from pathlib import Path


# Database

DB_PATH = Path(__file__).with_name("library.db")


def connect():
    db = sqlite3.connect(f"{DB_PATH.as_uri()}?mode=rw", uri=True)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    return db


# Agent tools

def search_books(query: str = "", available_only: bool = False):
    if not isinstance(query, str) or type(available_only) is not bool:
        return {"error": "Search needs a text query and a true or false availability filter."}

    sql = """
        SELECT id, title, author, category, published_year, available_copies, description
        FROM books
        WHERE (instr(lower(title), lower(?)) > 0
            OR instr(lower(author), lower(?)) > 0
            OR instr(lower(category), lower(?)) > 0)
    """
    query = query.strip()
    if available_only:
        sql += " AND available_copies > 0"
    sql += " ORDER BY id"

    with closing(connect()) as db:
        books = db.execute(sql, (query, query, query)).fetchall()
    return {
        "query": query,
        "available_only": available_only,
        "books": [dict(book) for book in books],
    }


def get_book_rating(book_id: int):
    if type(book_id) is not int or not 0 < book_id < 2**63:
        return {"error": "Use a positive integer book ID."}

    with closing(connect()) as db:
        rating = db.execute("""
            SELECT books.id, title, AVG(rating) AS average_rating,
                   COUNT(reviews.id) AS review_count
            FROM books
            LEFT JOIN reviews ON reviews.book_id = books.id
            WHERE books.id = ?
            GROUP BY books.id
        """, (book_id,)).fetchone()

    if rating is None:
        return {"error": f"No book was found with ID {book_id}."}
    return dict(rating)


def request_loan(book_id: int):
    if type(book_id) is not int or not 0 < book_id < 2**63:
        return {"error": "Use a positive integer book ID."}

    with closing(connect()) as db:
        book = db.execute("""
            SELECT id, title, author, available_copies FROM books WHERE id = ?
        """, (book_id,)).fetchone()

    if book is None:
        return {"error": f"No book was found with ID {book_id}."}
    if book["available_copies"] == 0:
        return {"error": f"{book['title']} has no available copies."}
    return {"pending_loan": dict(book)}


# Confirmation

def confirm_loan(book_id: int, borrower: str):
    borrower = borrower.strip()
    if not 1 <= len(borrower) <= 80:
        return "Enter a borrower name between 1 and 80 characters."

    with closing(connect()) as db, db:
        update = db.execute("""
            UPDATE books SET available_copies = available_copies - 1
            WHERE id = ? AND available_copies > 0
        """, (book_id,))
        if update.rowcount == 0:
            return "This book is no longer available. No loan was recorded."

        loan = db.execute(
            "INSERT INTO loans (book_id, borrower) VALUES (?, ?)", (book_id, borrower)
        )
        title = db.execute("SELECT title FROM books WHERE id = ?", (book_id,)).fetchone()["title"]

    return f"Loan #{loan.lastrowid} confirmed for {title}."

import json
import re

import ollama

from library_tools import get_book_rating, request_loan, search_books


# Model

DEFAULT_MODEL = "granite4.2:3b"
CLIENT = ollama.Client(host="http://127.0.0.1:11434", timeout=120, trust_env=False)

TOOLS = {
    "search_books": search_books,
    "get_book_rating": get_book_rating,
    "request_loan": request_loan,
}

SYSTEM_PROMPT = """
You are a university library assistant. Help users find books, check ratings,
check availability, and request loans. Use tools for all catalog facts.
When a user gives a title, immediately search for it using a tool call.
Searching is a read-only action and needs no permission or confirmation.
If the user asks to borrow by book ID, immediately call request_loan with that ID.

1. Use search_books with a short title, author, or subject query.
   A normal search must include all matches, including books with zero copies.
   Set available_only=false unless the user explicitly wants only available books.
   For a specific title's availability, set available_only=false to show its count.
   For all available books, use query="" and available_only=true.
   For "Which of those are available?", call search_books again with the previous
   query and available_only=true. Use a fresh tool call for current availability.
2. For a rating or loan by title, search first to find the book ID, then call
   get_book_rating or request_loan with the ID. Use an ID supplied by the user
   or an unambiguous ID from earlier results directly. Never guess IDs.
3. Use earlier results for references like "that one" or "the second book."
   If multiple books could be the intended book, ask which one.
4. For "I want to borrow <title>", call search_books with that title and
   available_only=false right away. If one book matches, call request_loan
   with its ID even if it has zero copies, so the tool can report why.
   Stage at most one book per turn. Confirmation happens in the app after
   request_loan returns a pending loan. Never ask for confirmation or a borrower
   name in chat. request_loan only prepares the request.
5. After the necessary tools finish, output just one response label.
   Use RESULTS for tool results. Use CHOOSE_BOOK when a search yields choices
   and the user needs to pick one. Use ASK_BOOK when you need a title or ID.
   Use HELP to explain what the app can do. Do not add facts or other text.

Examples:
"Find books about machine learning" -> search_books(query="machine learning", available_only=false).
"Show only available machine learning books" -> search_books(query="machine learning", available_only=true).
"What is the rating of book #7?" -> get_book_rating(book_id=7).
"I want to borrow book #11" -> request_loan(book_id=11).
"I want to borrow Python Crash Course" -> search_books(query="Python Crash Course", available_only=false), then request_loan(book_id=7) when search returns ID 7.
"""


def new_history():
    return [{"role": "system", "content": SYSTEM_PROMPT}]


# Replies

def make_reply(label, results):
    answer = []
    searches = {}
    loan_options = {}

    for result in results:
        if "books" in result:
            searches[result["query"].lower()] = result
        elif "review_count" in result:
            count = result["review_count"]
            if count:
                answer.append(
                    f"{result['title']} (#{result['id']}) averages "
                    f"{result['average_rating']:.2f}/5 from {count} "
                    f"{'review' if count == 1 else 'reviews'}."
                )
            else:
                answer.append(f"{result['title']} (#{result['id']}) has no reviews yet.")
        elif "pending_loan" in result:
            book = result["pending_loan"]
            loan_options[book["id"]] = book
        elif "error" in result:
            answer.append(result["error"])

    books = {}
    for search in searches.values():
        books.update({book["id"]: book for book in search["books"]})
    if searches and not books and not answer:
        if all(search["available_only"] for search in searches.values()):
            answer.append("No matching books have available copies.")
        else:
            answer.append("No matching books were found.")

    pending = None
    if len(loan_options) == 1:
        pending = next(iter(loan_options.values()))
        answer.append(f"Review the loan for {pending['title']} below.")
    elif len(loan_options) > 1:
        answer.append("Choose one book to borrow at a time.")
    elif label == "CHOOSE_BOOK" and books:
        answer.append("Which title or book ID did you mean?")
    elif books and not answer:
        book = next(iter(books.values()))
        if len(books) == 1 and book["available_copies"] == 0:
            answer.append(f"{book['title']} has no available copies.")
        else:
            answer.append("Here are the matching books.")

    if not answer:
        if label in {"ASK_BOOK", "CHOOSE_BOOK"} or any("retry" in result for result in results):
            answer.append("Which book did you mean? Enter a title or book ID.")
        else:
            answer.append("I can search for books, check ratings and availability, or request a loan.")

    return {
        "role": "assistant",
        "content": "\n\n".join(dict.fromkeys(answer)),
        "books": list(books.values()),
        "pending_loan": pending,
    }


# Agent loop

def known_book_ids(messages):
    ids = set()
    for message in messages:
        if isinstance(message, dict) and message["role"] == "user":
            ids.update(int(number) for number in re.findall(r"\b[0-9]{1,19}\b", message["content"]))
        if isinstance(message, dict) and message.get("tool_name") == "search_books":
            result = json.loads(message["content"])
            ids.update(book["id"] for book in result.get("books", []))
    return ids


def ask_agent(question, history, model=DEFAULT_MODEL):
    messages = history + [{"role": "user", "content": question}]
    loan_by_id = re.fullmatch(
        r"(?:i want to |can i |please )?borrow\s+book\s+#?([0-9]{1,19})[.?!]?",
        question.strip(),
        flags=re.IGNORECASE,
    )
    if loan_by_id:
        answer = make_reply("RESULTS", [request_loan(int(loan_by_id.group(1)))])
        messages.append({"role": "assistant", "content": answer["content"]})
        history[:] = messages
        return answer

    results = []
    known_ids = known_book_ids(messages)
    label = ""
    previous_calls = []

    for _ in range(6):
        response = CLIENT.chat(
            model=model, messages=messages, tools=list(TOOLS.values()),
            think=False, options={"temperature": 0, "num_ctx": 8192, "num_predict": 384},
        )
        reply = response.message
        if not reply.tool_calls:
            label = (reply.content or "").strip().upper()
            break

        calls = [call.function for call in reply.tool_calls]
        if calls == previous_calls:
            break
        previous_calls = calls

        messages.append(reply)
        for call in calls:
            name = call.name
            tool = TOOLS.get(name)
            args = call.arguments
            if tool is None:
                result = {"error": "That tool is not available."}
            elif name != "search_books" and type(args.get("book_id")) is int and args["book_id"] not in known_ids:
                result = {"retry": "Use search_books to look up the requested title before using a book ID."}
            else:
                try:
                    result = tool(**args)
                except TypeError:
                    result = {"error": "The tool received invalid arguments."}
            known_ids.update(book["id"] for book in result.get("books", []))
            results.append(result)
            messages.append({
                "role": "tool",
                "tool_name": name,
                "content": json.dumps(result, ensure_ascii=False),
            })

    answer = make_reply(label, results)
    messages.append({"role": "assistant", "content": answer["content"]})
    history[:] = messages
    return answer

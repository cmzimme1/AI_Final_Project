import sqlite3

import httpx
import ollama
import streamlit as st

from library_agent import DEFAULT_MODEL, ask_agent, new_history
from library_tools import confirm_loan


# Session state

def reset_chat():
    st.session_state.history = new_history()
    st.session_state.chat = []
    st.session_state.pending = None


def loan_notice(action, answer):
    st.session_state.history.extend([
        {"role": "user", "content": action},
        {"role": "assistant", "content": answer},
    ])
    st.session_state.chat.append({"role": "assistant", "content": answer})
    st.session_state.pending = None


# Display

def show_message(message):
    with st.chat_message(message["role"]):
        st.markdown(message["content"])
        if message.get("books"):
            st.dataframe(
                [
                    {
                        "ID": book["id"],
                        "Title": book["title"],
                        "Author": book["author"],
                        "Category": book["category"],
                        "Year": book["published_year"],
                        "Available": book["available_copies"],
                        "Description": book["description"],
                    }
                    for book in message["books"]
                ],
                hide_index=True,
                width="stretch",
            )


st.set_page_config(page_title="University Library Assistant")
if "history" not in st.session_state:
    reset_chat()

st.title("University Library Assistant")
st.caption("Search the catalog, check ratings, or request a loan.")

with st.sidebar:
    model = st.text_input("Ollama model", value=DEFAULT_MODEL).strip() or DEFAULT_MODEL
    if st.button("Reset conversation"):
        reset_chat()
        st.rerun()

for message in st.session_state.chat:
    show_message(message)


# Loan controls

pending = st.session_state.pending
if pending:
    st.subheader("Review loan")
    st.write(f"{pending['title']} (#{pending['id']})")
    borrower = st.text_input("Borrower name", max_chars=80)
    confirm, cancel = st.columns(2)
    if confirm.button("Confirm", type="primary", disabled=not borrower.strip()):
        try:
            answer = confirm_loan(pending["id"], borrower)
        except sqlite3.Error:
            st.error("The database could not save the loan. Try confirming again.")
        else:
            loan_notice(f"I clicked Confirm for book #{pending['id']}.", answer)
            st.rerun()
    if cancel.button("Cancel"):
        loan_notice("I clicked Cancel for the pending loan.", "Loan canceled.")
        st.rerun()


# Chat input

question = st.chat_input("Ask about a book", disabled=pending is not None, max_chars=1000)
if question and question.strip():
    user_message = {"role": "user", "content": question.strip()}
    st.session_state.chat.append(user_message)
    show_message(user_message)
    with st.spinner("Checking the library..."):
        try:
            reply = ask_agent(question.strip(), st.session_state.history, model)
        except (ConnectionError, httpx.HTTPError, ollama.ResponseError) as error:
            reply = {
                "role": "assistant",
                "content": "Ollama could not answer. Check that it is running and the selected model is installed.",
            }
            if isinstance(error, ollama.ResponseError):
                reply["content"] += f"\n\nOllama reported: {error.error}"
        except sqlite3.Error:
            reply = {
                "role": "assistant",
                "content": "The catalog could not be opened. Check that library.db is beside app.py.",
            }

    st.session_state.chat.append(reply)
    st.session_state.pending = reply.get("pending_loan")
    st.rerun()

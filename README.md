# University Library Assistant

A local Streamlit app for finding books, checking ratings and availability, and borrowing books from a sample catalog.

## Run the app

With Ollama running, open a terminal in the project folder and run:

```sh
python -m pip install -r requirements.txt
ollama pull granite4.2:3b
python -m streamlit run app.py --server.address 127.0.0.1
```

Open [http://localhost:8501](http://localhost:8501). Try “Find available books about machine learning” or “I want to borrow book #2.” Click **Confirm** to save a loan.

## Run the tests

```sh
python -m unittest -v
```
the fresh_library.db just exists so i can test for demo

## For presentation demo
"Show only available machine learning books."
“What is the rating of the second book?
“I want to borrow book #2.”

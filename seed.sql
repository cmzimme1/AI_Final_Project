PRAGMA foreign_keys = ON;

CREATE TABLE books (
    id INTEGER PRIMARY KEY,
    title TEXT NOT NULL,
    author TEXT NOT NULL,
    category TEXT NOT NULL,
    published_year INTEGER NOT NULL,
    available_copies INTEGER NOT NULL CHECK (available_copies >= 0),
    description TEXT NOT NULL
);

CREATE TABLE reviews (
    id INTEGER PRIMARY KEY,
    book_id INTEGER NOT NULL REFERENCES books(id),
    rating REAL NOT NULL CHECK (rating BETWEEN 1 AND 5)
);

CREATE TABLE loans (
    id INTEGER PRIMARY KEY,
    book_id INTEGER NOT NULL REFERENCES books(id),
    borrower TEXT NOT NULL CHECK (length(trim(borrower)) BETWEEN 1 AND 80),
    borrowed_at TEXT NOT NULL DEFAULT (datetime('now'))
);

INSERT INTO books VALUES
    (1, 'Hands-On Machine Learning with Scikit-Learn, Keras, and TensorFlow', 'Aurélien Géron', 'Machine Learning', 2022, 2, 'Practical machine learning projects in Python.'),
    (2, 'Introduction to Machine Learning with Python', 'Andreas C. Müller and Sarah Guido', 'Machine Learning', 2016, 1, 'An introduction to machine learning with scikit-learn.'),
    (3, 'Pattern Recognition and Machine Learning', 'Christopher M. Bishop', 'Machine Learning', 2006, 0, 'A mathematical treatment of statistical pattern recognition.'),
    (4, 'Artificial Intelligence: A Modern Approach', 'Stuart Russell and Peter Norvig', 'Artificial Intelligence', 2020, 2, 'A survey of AI topics, including search and reasoning.'),
    (5, 'Database System Concepts', 'Abraham Silberschatz, Henry F. Korth, and S. Sudarshan', 'Databases', 2019, 2, 'Relational databases, SQL, and transaction processing.'),
    (6, 'Designing Data-Intensive Applications', 'Martin Kleppmann', 'Databases', 2017, 1, 'Design tradeoffs in data storage and distributed systems.'),
    (7, 'Python Crash Course', 'Eric Matthes', 'Programming', 2023, 3, 'A hands-on introduction to Python programming.'),
    (8, 'The Pragmatic Programmer', 'David Thomas and Andrew Hunt', 'Programming', 2019, 0, 'Software development practices and habits.'),
    (9, 'Introduction to Linear Algebra', 'Gilbert Strang', 'Mathematics', 2023, 1, 'Vectors, matrices, and linear transformations.'),
    (10, 'Practical Statistics for Data Scientists', 'Peter Bruce, Andrew Bruce, and Peter Gedeck', 'Statistics', 2020, 1, 'Statistical methods for data analysis.'),
    (11, 'Computer Networking: A Top-Down Approach', 'James F. Kurose and Keith W. Ross', 'Networking', 2021, 2, 'Networking concepts from applications down to physical links.'),
    (12, 'The Algorithm Design Manual', 'Steven S. Skiena', 'Algorithms', 2020, 1, 'Algorithm design techniques and examples.');

INSERT INTO reviews (book_id, rating) VALUES
    (1, 5), (1, 4), (1, 5),
    (2, 4), (2, 5),
    (3, 5), (3, 4),
    (4, 4), (4, 5),
    (5, 4), (5, 4), (5, 5),
    (6, 5), (6, 5),
    (7, 4), (7, 5), (7, 5),
    (8, 5), (8, 4),
    (9, 4), (10, 4), (11, 5);

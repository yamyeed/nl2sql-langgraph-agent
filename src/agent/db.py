import sqlite3

DB_PATH = "ecommerce.db"


def init_db():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    cur.execute("""
    CREATE TABLE IF NOT EXISTS customers (
        id INTEGER PRIMARY KEY,
        name TEXT,
        age INTEGER,
        city TEXT
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS orders (
        order_id INTEGER PRIMARY KEY,
        customer_id INTEGER,
        product TEXT,
        amount REAL,
        order_date TEXT,
        FOREIGN KEY(customer_id) REFERENCES customers(id)
    )
    """)

    cur.execute("DELETE FROM customers")
    cur.execute("DELETE FROM orders")

    customers = [
        (1, "Alice", 30, "New York"),
        (2, "Bob", 24, "Los Angeles"),
        (3, "Charlie", 29, "New York"),
        (4, "Diana", 35, "Chicago"),
    ]

    orders = [
        (1, 1, "Laptop", 1200, "2023-01-01"),
        (2, 1, "Mouse", 25, "2023-01-03"),
        (3, 3, "Keyboard", 75, "2023-02-10"),
    ]

    cur.executemany("INSERT INTO customers VALUES (?, ?, ?, ?)", customers)
    cur.executemany("INSERT INTO orders VALUES (?, ?, ?, ?, ?)", orders)

    conn.commit()
    conn.close()

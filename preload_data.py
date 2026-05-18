import sqlite3

def preload():
    conn = sqlite3.connect('sample_data.db')
    cursor = conn.cursor()

    customers = [("Raj Sharma", "9876543210", "raj@example.com")]
    products = [("Laptop", 45000, "Electronics"), ("Mouse", 800, "Accessories")]

    cursor.executemany("INSERT INTO Customers (name, contact, email) VALUES (?, ?, ?)", customers)
    cursor.executemany("INSERT INTO Products (name, price, category) VALUES (?, ?, ?)", products)

    conn.commit()
    conn.close()
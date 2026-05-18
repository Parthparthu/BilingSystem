import sqlite3
from datetime import datetime

def record_payment(bill_id, amount, method):
    conn = sqlite3.connect('sample_data.db')
    cursor = conn.cursor()

    try:
        cursor.execute('INSERT INTO Payments (bill_id, amount, payment_date, method) VALUES (?, ?, ?, ?)',
                       (bill_id, amount, datetime.now().strftime("%Y-%m-%d %H:%M"), method))
        cursor.execute('UPDATE Bills SET status = "Paid" WHERE bill_id = ?', (bill_id,))
        conn.commit()
    except Exception as e:
        print("Error in payment:", e)
    finally:
        conn.close()
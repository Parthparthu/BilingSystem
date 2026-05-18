import tkinter as tk
from tkinter import ttk, messagebox
import sqlite3
from datetime import datetime
from database import init_db
from preload_data import preload
from payment_processor import record_payment
from bill_generator import generate_invoice

init_db()
preload()

PALETTE = {
    "primary": "#4A6572",       # blue-grey
    "accent": "#A8D5BA",        # mint green
    "background": "#F8F9FA",    # soft white
    "cards": "#E1E8EB",         # light cool grey
    "text": "#2E3A59",          # dark blue-grey
    "success": "#4CAF50",
    "warning": "#FFC107",
    "error": "#F44336",
    "info": "#2196F3",
}

class App:
    def __init__(self, root):
        self.root = root
        self.root.title("Billing System")
        self.root.configure(bg=PALETTE["background"])

        # ------------------- THEME -------------------
        style = ttk.Style()
        style.theme_use("clam")

        # Notebook tabs
        style.configure("TNotebook.Tab", background=PALETTE["primary"], foreground="white",
                        padding=(12, 8), font=("Segoe UI", 10, "bold"))
        style.map("TNotebook.Tab",
                  background=[("selected", PALETTE["accent"])],
                  foreground=[("selected", PALETTE["text"])])

        # Frames like cards
        style.configure("Card.TFrame", background=PALETTE["cards"], relief="flat")

        # Labels
        style.configure("TLabel", background=PALETTE["cards"], foreground=PALETTE["text"],
                        font=("Segoe UI", 10))

        # Rounded entries
        style.configure("Rounded.TEntry", relief="flat", padding=6, fieldbackground=PALETTE["background"],
                        borderwidth=1)

        # Buttons with hover effect
        style.configure("Accent.TButton", background=PALETTE["accent"], foreground=PALETTE["text"],
                        font=("Segoe UI", 10, "bold"), padding=8, relief="flat")
        style.map("Accent.TButton",
                  background=[("active", PALETTE["success"]), ("pressed", PALETTE["primary"])],
                  relief=[("pressed", "sunken")])

        # ------------------- MAIN TABS -------------------
        self.tabs = ttk.Notebook(root)
        self.tabs.pack(expand=1, fill="both", padx=10, pady=10)

        self.customer_tab = ttk.Frame(self.tabs, style="Card.TFrame")
        self.product_tab = ttk.Frame(self.tabs, style="Card.TFrame")
        self.bill_tab = ttk.Frame(self.tabs, style="Card.TFrame")
        self.payment_tab = ttk.Frame(self.tabs, style="Card.TFrame")
        self.report_tab = ttk.Frame(self.tabs, style="Card.TFrame")

        self.tabs.add(self.customer_tab, text="Customers")
        self.tabs.add(self.product_tab, text="Products")
        self.tabs.add(self.bill_tab, text="Bills")
        self.tabs.add(self.payment_tab, text="Payments")
        self.tabs.add(self.report_tab, text="Reports")

        self.init_customer_tab()
        self.init_product_tab()
        self.init_bill_tab()
        self.init_payment_tab()
        self.init_report_tab()

    # ------------------- CUSTOMERS -------------------
    def init_customer_tab(self):
        frame = ttk.Frame(self.customer_tab, style="Card.TFrame", padding=20)
        frame.pack(pady=20)

        ttk.Label(frame, text="Name:").grid(row=0, column=0, sticky="e", pady=5, padx=5)
        self.cust_name = ttk.Entry(frame, width=30, style="Rounded.TEntry")
        self.cust_name.grid(row=0, column=1, pady=5)

        ttk.Label(frame, text="Contact:").grid(row=1, column=0, sticky="e", pady=5, padx=5)
        self.cust_contact = ttk.Entry(frame, width=30, style="Rounded.TEntry")
        self.cust_contact.grid(row=1, column=1, pady=5)

        ttk.Label(frame, text="Email:").grid(row=2, column=0, sticky="e", pady=5, padx=5)
        self.cust_email = ttk.Entry(frame, width=30, style="Rounded.TEntry")
        self.cust_email.grid(row=2, column=1, pady=5)

        ttk.Button(frame, text="Add Customer", style="Accent.TButton",
                   command=self.add_customer).grid(row=3, column=0, columnspan=2, pady=15)

    def add_customer(self):
        name = self.cust_name.get()
        contact = self.cust_contact.get()
        email = self.cust_email.get()

        if not contact.isdigit() or len(contact) != 10:
            messagebox.showerror("Invalid Contact", "Contact number must be 10 digits.")
            return

        conn = sqlite3.connect('sample_data.db')
        cursor = conn.cursor()
        cursor.execute("INSERT INTO Customers (name, contact, email) VALUES (?, ?, ?)", (name, contact, email))
        conn.commit()
        conn.close()
        messagebox.showinfo("Success", f"Customer {name} added successfully.")

    # ------------------- PRODUCTS -------------------
    def init_product_tab(self):
        frame = ttk.Frame(self.product_tab, style="Card.TFrame", padding=20)
        frame.pack(pady=20)

        ttk.Label(frame, text="Product Name:").grid(row=0, column=0, sticky="e", pady=5, padx=5)
        self.prod_name = ttk.Entry(frame, width=30, style="Rounded.TEntry")
        self.prod_name.grid(row=0, column=1, pady=5)

        ttk.Label(frame, text="Price (₹):").grid(row=1, column=0, sticky="e", pady=5, padx=5)
        self.prod_price = ttk.Entry(frame, width=30, style="Rounded.TEntry")
        self.prod_price.grid(row=1, column=1, pady=5)

        ttk.Label(frame, text="Category:").grid(row=2, column=0, sticky="e", pady=5, padx=5)
        self.prod_cat = ttk.Entry(frame, width=30, style="Rounded.TEntry")
        self.prod_cat.grid(row=2, column=1, pady=5)

        ttk.Button(frame, text="Add Product", style="Accent.TButton",
                   command=self.add_product).grid(row=3, column=0, columnspan=2, pady=15)

    def add_product(self):
        name = self.prod_name.get()
        price = self.prod_price.get()
        category = self.prod_cat.get()

        try:
            price = float(price)
        except ValueError:
            messagebox.showerror("Invalid Price", "Please enter a numeric value.")
            return

        conn = sqlite3.connect('sample_data.db')
        cursor = conn.cursor()
        cursor.execute("INSERT INTO Products (name, price, category) VALUES (?, ?, ?)", (name, price, category))
        conn.commit()
        conn.close()
        messagebox.showinfo("Success", f"Product '{name}' added successfully.")

    # ------------------- BILLS -------------------
    def init_bill_tab(self):
        frame = ttk.Frame(self.bill_tab, style="Card.TFrame", padding=20)
        frame.pack(pady=20)

        ttk.Label(frame, text="Customer ID:").grid(row=0, column=0, sticky="e", pady=5, padx=5)
        self.bill_cust_id = ttk.Entry(frame, width=30, style="Rounded.TEntry")
        self.bill_cust_id.grid(row=0, column=1, pady=5)

        ttk.Label(frame, text="Product IDs (comma-separated):").grid(row=1, column=0, sticky="e", pady=5, padx=5)
        self.bill_prod_ids = ttk.Entry(frame, width=30, style="Rounded.TEntry")
        self.bill_prod_ids.grid(row=1, column=1, pady=5)

        ttk.Button(frame, text="Generate Bill", style="Accent.TButton",
                   command=self.create_bill).grid(row=2, column=0, columnspan=2, pady=15)

    def create_bill(self):
        cust_id = self.bill_cust_id.get()
        prod_ids = self.bill_prod_ids.get().split(',')

        try:
            cust_id = int(cust_id)
            prod_ids = [int(pid.strip()) for pid in prod_ids]
        except ValueError:
            messagebox.showerror("Invalid IDs", "Please enter valid numeric IDs.")
            return

        conn = sqlite3.connect('sample_data.db')
        cursor = conn.cursor()

        cursor.execute("SELECT name FROM Customers WHERE id=?", (cust_id,))
        customer = cursor.fetchone()
        if not customer:
            messagebox.showerror("Not Found", "Customer ID not found.")
            return

        customer_name = customer[0]
        products = []
        total = 0

        for pid in prod_ids:
            cursor.execute("SELECT name, price FROM Products WHERE id=?", (pid,))
            prod = cursor.fetchone()
            if prod:
                products.append(prod)
                total += prod[1]

        gst = round(total * 0.18, 2)
        final = round(total + gst, 2)
        date = datetime.now().strftime("%Y-%m-%d %H:%M")

        cursor.execute("INSERT INTO Bills (customer_id, date, total_amount, status) VALUES (?, ?, ?, ?)",
                       (cust_id, date, final, "Pending"))
        bill_id = cursor.lastrowid
        conn.commit()
        conn.close()

        generate_invoice(bill_id, customer_name, products, total, gst, final)
        messagebox.showinfo("Success", f"Bill #{bill_id} generated.")

    # ------------------- PAYMENTS -------------------
    def init_payment_tab(self):
        frame = ttk.Frame(self.payment_tab, style="Card.TFrame", padding=20)
        frame.pack(pady=20)

        ttk.Label(frame, text="Bill ID:").grid(row=0, column=0, sticky="e", pady=5, padx=5)
        self.pay_bill_id = ttk.Entry(frame, width=30, style="Rounded.TEntry")
        self.pay_bill_id.grid(row=0, column=1, pady=5)

        ttk.Label(frame, text="Amount:").grid(row=1, column=0, sticky="e", pady=5, padx=5)
        self.pay_amount = ttk.Entry(frame, width=30, style="Rounded.TEntry")
        self.pay_amount.grid(row=1, column=1, pady=5)

        ttk.Label(frame, text="Payment Method (Cash/Card/UPI):").grid(row=2, column=0, sticky="e", pady=5, padx=5)
        self.pay_method = ttk.Entry(frame, width=30, style="Rounded.TEntry")
        self.pay_method.grid(row=2, column=1, pady=5)

        ttk.Button(frame, text="Record Payment", style="Accent.TButton",
                   command=self.make_payment).grid(row=3, column=0, columnspan=2, pady=15)

    def make_payment(self):
        try:
            bill_id = int(self.pay_bill_id.get())
            amount = float(self.pay_amount.get())
            method = self.pay_method.get().strip().title()
        except ValueError:
            messagebox.showerror("Invalid Input", "Enter correct Bill ID and Amount.")
            return

        record_payment(bill_id, amount, method)
        messagebox.showinfo("Payment", "Payment recorded successfully.")

    # ------------------- REPORTS -------------------
    def init_report_tab(self):
        frame = ttk.Frame(self.report_tab, style="Card.TFrame", padding=10)
        frame.pack(expand=True, fill="both", pady=20)

        ttk.Button(frame, text="Show All Bills", style="Accent.TButton",
                   command=self.show_bills).pack(pady=5)

        self.report_text = tk.Text(frame, wrap="none", bg=PALETTE["cards"], fg=PALETTE["text"],
                                   font=("Courier", 10), height=20, width=100, relief="flat", bd=8)
        self.report_text.pack(fill="both", expand=True, padx=10, pady=10)

    def show_bills(self):
        self.report_text.delete("1.0", tk.END)
        conn = sqlite3.connect("sample_data.db")
        cursor = conn.cursor()
        cursor.execute("SELECT bill_id, customer_id, date, total_amount, status FROM Bills")
        for bill in cursor.fetchall():
            self.report_text.insert(tk.END,
                f"Bill ID: {bill[0]}, Customer ID: {bill[1]}, Date: {bill[2]}, Amount: Rs. {bill[3]}, Status: {bill[4]}\n")
        conn.close()

# ------------------- RUN -------------------
if __name__ == "__main__":
    root = tk.Tk()
    root.geometry("800x600")
    app = App(root)
    root.mainloop()


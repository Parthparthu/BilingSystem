from fpdf import FPDF
import os

def generate_invoice(bill_id, customer_name, products, total_amount, gst_amount, final_amount):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Arial", size=12)

    pdf.cell(200, 10, txt="INVOICE", ln=1, align='C')
    pdf.cell(200, 10, txt=f"Bill ID: {bill_id}", ln=1)
    pdf.cell(200, 10, txt=f"Customer: {customer_name}", ln=1)
    pdf.cell(200, 10, txt="Products:", ln=1)

    for name, price in products:
        pdf.cell(200, 10, txt=f"- {name}: Rs.{price}", ln=1)

    pdf.cell(200, 10, txt=f"Subtotal: Rs.{total_amount}", ln=1)
    pdf.cell(200, 10, txt=f"GST (18%): Rs.{gst_amount}", ln=1)
    pdf.cell(200, 10, txt=f"Total: Rs.{final_amount}", ln=1)

    os.makedirs("invoices", exist_ok=True)
    pdf.output(f"invoices/invoice_{bill_id}.pdf")

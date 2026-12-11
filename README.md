# Billing System (INR / ₹)

A desktop billing, invoicing, payment-tracking, and reporting application built with Python, Tkinter/ttk, SQLite, and FPDF.

## Features

- **Dashboard**: Live KPIs (billed revenue, collected payments, outstanding balance, overdue/pending counts, active customers & products), monthly billed-vs-collected bar chart, invoice status breakdown, top-selling products, and recent transactions—driven strictly by persisted SQLite data.
- **Customer Management**: Searchable directory, active/archived filtering, inline validation (10-digit contact, optional email & GSTIN), customer detail view with invoice history, and delete protection for customers with existing invoices.
- **Product Catalog**: Category & status filtering, SKU/HSN-SAC fields, exact integer-paise pricing, configurable GST rate per product, and snapshot isolation so editing products never alters historical invoices.
- **Itemized Invoice Builder & Preview**: Searchable customer & product selection, quantities, unit price overrides, invoice-level discount, configurable tax treatments (`CGST + SGST`, `IGST`, `No Tax`), pre-confirmation preview modal, and atomic invoice + line-item + PDF persistence.
- **Payment Management**: Full and partial payment tracking, payment methods (`Cash`, `UPI`, `Card`, `Bank Transfer`, `Cheque`), duplicate-reference & overpayment prevention, automatic outstanding balance recalculation, and dynamic `Unpaid` / `Partially Paid` / `Paid` / `Overdue` status derivation.
- **Reporting & Exports**: Six reconciled reports (Invoice Report, Outstanding Payments, Monthly Summary, Customer-wise Billing, Product-wise Sales, Payment-method Breakdown) with date/customer/status filters and CSV/PDF export.
- **Print-Ready PDFs**: Unicode-capable `₹` formatting, wrapped long product descriptions, multi-page table header repetition, GST breakdown, and configurable business details.
- **Database Integrity & Migrations**: SQLite `PRAGMA foreign_keys = ON`, integer-paise monetary storage, automatic timestamped pre-migration backup when upgrading legacy v1 databases (`sample_data.db`), and built-in backup/restore in Settings.

## Installation & Running

### Requirements
- Python 3.11+ (with Tkinter)
- Dependencies in `requirements.txt`:
  ```powershell
  python -m pip install -r requirements.txt
  ```

### Launch Application
```powershell
python main.py
```

Optional CLI flags:
- `--db <path>`: Use a specific SQLite database path instead of the default application data directory.
- `--seed-demo`: Explicitly insert sample demo customers and products (idempotent; never runs automatically on launch).

## Data Directory, Migration, Backup & Restore

- **Default Storage**: Data is stored outside the working directory under `%LOCALAPPDATA%\BillingSystem\` on Windows (`~/.local/share/billing_system/` on Linux/macOS), containing `billing.db`, `invoices/`, `backups/`, and `logs/`.
- **Legacy Database Preservation**: On first run, if `billing.db` does not exist and `sample_data.db` is present in the project root, a copy is archived in `backups/` and migrated into `billing.db`. The original `sample_data.db` file is never modified or deleted.
- **Backup & Restore**: Open **Settings → Database Maintenance** in the app to create an online SQLite backup (`Backup Database Now`) or restore from a `.db` backup (`Restore from Backup`, which automatically takes a pre-restore safety backup first).

## Running Tests

```powershell
python -m pytest -v
```

All tests run against isolated temporary databases (`tmp_path`) and never mutate user or legacy databases.

## Project Structure

```text
BillingSystem_Project/
├── app/
│   ├── config.py                  # OS-safe paths & runtime configuration
│   ├── models.py                  # Domain dataclasses & enums
│   ├── database/
│   │   ├── connection.py          # SQLite connection & transaction manager
│   │   ├── migrations.py          # v1 -> v2 migration, integrity checks, backups
│   │   └── repositories.py        # Parameterised SQL repositories
│   ├── services/
│   │   ├── backup_service.py      # Backup, restore, bootstrap & demo seeding
│   │   ├── customer_service.py    # Customer validation & lifecycle
│   │   ├── invoice_service.py     # Decimal tax/discount math & atomic PDF save
│   │   ├── payment_service.py     # Transactional payment state machine
│   │   ├── pdf_service.py         # Multi-page Unicode PDF generator
│   │   ├── product_service.py     # Product catalog service
│   │   ├── report_service.py      # Reconciled reports & CSV/PDF export
│   │   └── settings_service.py    # Business & tax defaults service
│   ├── ui/
│   │   ├── app_window.py          # Sidebar desktop shell & navigation
│   │   ├── theme.py               # Design tokens & ttk styles
│   │   ├── components/            # Reusable widgets, charts, dialogs
│   │   └── views/                 # Dashboard, Customers, Products, Invoices, Payments, Reports, Settings
│   └── utils/
│       ├── currency.py            # Decimal arithmetic & Indian ₹ formatting
│       ├── logging_config.py      # Rotating PII-safe file logger
│       └── validation.py          # Shared domain validators
├── tests/                         # Unit, migration, PDF, report & Tkinter UI tests
├── main.py                        # Desktop entry point
├── database.py                    # Compatibility facade
├── bill_generator.py              # Compatibility facade
├── payment_processor.py           # Compatibility facade
├── preload_data.py                # Explicit idempotent demo seeder
├── requirements.txt
└── sample_data.db                 # Untouched legacy v1 database
```

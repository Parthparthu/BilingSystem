<div align="center">

# Billing System - Desktop Invoicing, Payments & Analytics (INR / &#8377;)

**A modern, transactional desktop billing & business-management suite built with Python, Tkinter/ttk, SQLite, and FPDF.**

[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![GUI Tkinter](https://img.shields.io/badge/UI-Tkinter%20%2F%20ttk-1D4ED8?style=for-the-badge&logo=windows&logoColor=white)](#-features-overview)
[![Database SQLite](https://img.shields.io/badge/Database-SQLite%203%20(FK%20Strict)-003B57?style=for-the-badge&logo=sqlite&logoColor=white)](#-database--migrations)
[![Currency INR](https://img.shields.io/badge/Currency-INR%20(Rs.)%20Decimal-15803D?style=for-the-badge)](#exact-financial-arithmetic)
[![PDF Export](https://img.shields.io/badge/PDF-Multi--Page%20Unicode-B45309?style=for-the-badge&logo=adobeacrobatreader&logoColor=white)](#print-ready-pdf-generation)
[![Tests Passing](https://img.shields.io/badge/Pytest-25%20Passing-16A34A?style=for-the-badge&logo=pytest&logoColor=white)](#-testing--verification)

<br/>

[Features](#-features-overview) &bull;
[How to Install](#-how-to-install) &bull;
[How to Use](#-how-to-use) &bull;
[How It Works](#-how-it-works) &bull;
[Database & Migrations](#-database--migrations) &bull;
[Testing](#-testing--verification)

</div>

---

> [!TIP]
> **Zero-Loss Legacy Upgrade:** Existing v1 databases (`sample_data.db`) are automatically copied into your OS application data directory, backed up with a timestamp, and migrated cleanly to Schema `v2` &mdash; while leaving the original `sample_data.db` completely untouched.

---

## Features Overview

![Dashboard](https://img.shields.io/badge/View%201-Dashboard-2563EB?style=flat-square)
![Customers](https://img.shields.io/badge/View%202-Customers-0891B2?style=flat-square)
![Products](https://img.shields.io/badge/View%203-Products-7C3AED?style=flat-square)
![Invoices](https://img.shields.io/badge/View%204-Invoices%20%26%20Builder-15803D?style=flat-square)
![Payments](https://img.shields.io/badge/View%205-Payments-D97706?style=flat-square)
![Reports](https://img.shields.io/badge/View%206-Reports-DC2626?style=flat-square)
![Settings](https://img.shields.io/badge/View%207-Settings%20%26%20Backup-334155?style=flat-square)

| Module | What It Delivers | Key Safeguards |
|---|---|---|
| **Dashboard** | Live KPI cards (Total Billed, Collected Payments, Outstanding Balance, Invoices, Overdue, Unpaid/Partial, Active Customers & Products), interactive Monthly Billed vs. Collected bar chart, Invoice Status breakdown bar, Top-Selling Products table, and Recent Invoices & Payments. | 100% live SQLite aggregates &mdash; never uses fabricated or hardcoded statistics. |
| **Customers** | Searchable directory (`name`, `contact`, `email`, `GSTIN`), Active/Archived/All filters, Add/Edit modal with inline validation, Customer Detail modal with full invoice history, and Archive/Restore lifecycle. | Blocks deleting customers who have historical invoices; enforces 10-digit Indian contact numbers, valid email format, and optional 15-character GSTIN. |
| **Products** | Searchable catalog (`name`, `SKU`, `category`, `HSN/SAC`), category & active/inactive filters, configurable per-product GST rate (`%`), and unit price management. | Positive finite pricing (`Decimal` &rarr; integer paise); editing a product **never** alters historical invoice snapshots. |
| **Invoices & Builder** | Two-tab workspace: **Invoice Registry** (search, status filter, double-click details, PDF export/open) and **Create New Invoice** (itemized product picker, quantities, unit price override, invoice discount, `CGST+SGST` / `IGST` / `No Tax`, live totals, pre-save preview modal). | Atomic DB + PDF transaction: if PDF generation fails, the database transaction rolls back cleanly so no orphaned invoice is saved without its PDF. |
| **Payments** | Record payments against open invoices with `"Pay Full Balance"` shortcut, payment method (`Cash`, `UPI`, `Card`, `Bank Transfer`, `Cheque`), date, UTR/reference, notes, and searchable history. | Prevents negative/zero amounts, nonexistent invoices, overpayments beyond remaining balance, and duplicate payment references; derives invoice status transactionally. |
| **Reports & Exports** | Six reconciled views: **Invoice Report**, **Outstanding Payments**, **Monthly Summary**, **Customer-wise Billing**, **Product-wise Sales**, and **Payment-method Breakdown** with date/customer/status/method filters. | Every total reconciles with persisted invoices and payments; **CSV exports neutralize formula injection** (`=`, `+`, `-`, `@`); **PDF exports** support multi-page tables. |
| **Settings & Backup** | Configure Business Name, Address, Phone, Email, GSTIN, Payment Instructions, Invoice Prefix, Default GST %, Default Tax Mode, and Default Due Days; view data paths; create/restore backups; load demo data on demand. | Never invents fake business info; restores validate SQLite integrity and automatically take a pre-restore safety backup first. |

---

## How to Install

### 1. Prerequisites
- **Python 3.11+** (verified on Python `3.13.13` with `Tkinter` included)
- **Git** (optional, for cloning)

### 2. Clone the Repository
```powershell
git clone https://github.com/Parthparthu/BilingSystem.git
cd BilingSystem
```

### 3. Install Dependencies
```powershell
python -m pip install -r requirements.txt
```

<details>
<summary><strong>Dependencies installed from requirements.txt</strong></summary>

| Package | Purpose |
|---|---|
| `fpdf>=1.7.2,<2.0` | Print-ready multi-page invoice & report PDF generation with Unicode TTF (`&#8377;`) support |
| `pytest>=8.0.0` | Automated unit, migration, integration, PDF, and Tkinter UI test suite |

</details>

### 4. Verify Your Setup
Run the full automated test suite against isolated temporary databases:
```powershell
python -m pytest -v
```
Expected result: **`25 passed`** with zero modifications to your production database or `sample_data.db`.

---

## How to Use

### Launching the Application

```powershell
# Launch with the default OS application-data database
python main.py

# Launch with a custom SQLite database file
python main.py --db C:\path\to\custom_billing.db

# Explicitly seed idempotent sample demo customers & products (optional)
python main.py --seed-demo
```

> [!NOTE]
> **Where your data lives:** On Windows, databases, PDFs, backups, and logs are stored outside the working directory under `%LOCALAPPDATA%\BillingSystem\` (`billing.db`, `invoices/`, `backups/`, `logs/`). On Linux/macOS, they live under `~/.local/share/billing_system/`.

### Keyboard Shortcuts

| Shortcut | Action |
|---|---|
| `Ctrl + N` | Jump directly to **Create New Invoice** |
| `F5` | Refresh the active view from SQLite |
| `Alt + 1` &hellip; `Alt + 7` | Switch between **Dashboard (1)**, **Customers (2)**, **Products (3)**, **Invoices (4)**, **Payments (5)**, **Reports (6)**, and **Settings (7)** |
| `Esc` | Close active modal dialogs |
| `Enter` | Submit active customer/product dialog |

### Daily Business Workflow

1. **Configure Your Business Profile (One-Time)**
   - Go to **Settings (`Alt+7`)** &rarr; enter your **Business Name**, **Address**, **Phone**, **Email**, **GSTIN**, **Payment Instructions**, **Invoice Prefix** (default `INV-`), **Default GST Rate** (`18.00%`), **Tax Treatment** (`Intra-State CGST + SGST`, `Inter-State IGST`, or `No Tax`), and **Due Days** (`15`).
   - Click **Save All Settings**.
2. **Add Customers & Products**
   - In **Customers (`Alt+2`)**, click **+ Add Customer**. Enter a valid name, 10-digit phone number, and optional email/address/GSTIN.
   - In **Products (`Alt+3`)**, click **+ Add Product**. Enter product name, positive price in `&#8377;`, category, optional SKU/HSN-SAC, and GST %.
3. **Create an Itemized Invoice**
   - Press `Ctrl + N` (or open **Invoices &rarr; + Create New Invoice**).
   - Select the **Customer**, **Issue/Due Dates**, and **Tax Treatment**.
   - Pick each **Product**, set **Quantity** (and optional unit price override), and click **+ Add Item**. Adjust `+1` / `-1` qty or add an **Invoice Discount** if needed.
   - Click **Preview Invoice** to verify the customer snapshot, itemized GST breakdown, and Grand Total, then click **Confirm & Generate Invoice + PDF**.
4. **Track & Record Payments**
   - Open **Payments (`Alt+5`)** &rarr; **+ Record Payment** (or select an invoice in **Invoices** and click **Record Payment**).
   - Choose an open invoice, enter a partial or full amount (or click **Pay Full Balance**), pick the payment method (`Cash`, `UPI`, `Card`, `Bank Transfer`, `Cheque`), add an optional reference/UTR, and save.
   - The invoice status automatically updates across **`Unpaid` &rarr; `Partially Paid` &rarr; `Paid`** (or **`Overdue`** when unpaid past due date).
5. **Run Reports & Export**
   - Open **Reports (`Alt+6`)**, pick any of the 6 reports, apply date/customer/status filters, click **Run Report**, and export via **Export CSV** or **Export PDF**.
6. **Backup & Restore**
   - Open **Settings (`Alt+7`) &rarr; Database Maintenance** and click **Backup Database Now** or **Restore from Backup**.

---

## How It Works

### Layered Architecture

```mermaid
flowchart LR
    UI["Tkinter UI Shell & Views (app/ui/)"] --> SVC["Domain Services & Validators (app/services/ + app/utils/)"]
    SVC --> REPO["Parameterised Repositories (app/database/repositories.py)"]
    REPO --> DB["SQLite Connection & Transactions (PRAGMA foreign_keys = ON)"]
    SVC --> PDF["Atomic Unicode PDF Engine (app/services/pdf_service.py)"]
    SVC --> CSV["Formula-Safe CSV & Backup (report_service / backup_service)"]
```

### Exact Financial Arithmetic
- Binary floating-point (`float`) is **never** used for money calculations.
- User monetary inputs are parsed with `Decimal`, quantized to 2 decimal places using `ROUND_HALF_UP`, and stored in SQLite as **exact integer paise** (`100.50` &rarr; `10050`).
- Tax rates are stored as **integer basis points** (`18.00%` &rarr; `1800`).
- Invoice-level discounts are allocated proportionally across line items using exact integer arithmetic with remainder adjustment on the final line so `sum(line_taxable) == subtotal - discount` and `cgst + sgst == tax_total` always reconcile to the exact paisa.
- Currency display uses Indian numbering grouping (e.g., `&#8377;1,08,914.00`).

### Payment & Invoice Status State Machine

```mermaid
stateDiagram-v2
    [*] --> Unpaid : Invoice created (paid = 0)
    Unpaid --> PartiallyPaid : 0 < paid < total
    Unpaid --> Paid : paid == total
    Unpaid --> Overdue : balance > 0 and due_date < today
    PartiallyPaid --> Paid : remaining balance paid
    PartiallyPaid --> Overdue : balance > 0 and due_date < today
    Overdue --> Paid : full balance paid
```

### Print-Ready PDF Generation
- Automatically locates a Unicode TrueType font on the system (`Segoe UI` / `Arial` / `Calibri` on Windows; `DejaVuSans` / `LiberationSans` on Linux) to render the `&#8377;` symbol cleanly, falling back to `INR ` only if no Unicode TTF font is available.
- Wraps long product names dynamically, repeats table headers across page breaks, displays customer snapshots + GST breakdowns + paid/balance summary, and writes via temp file + `os.replace()` so failed exports never corrupt existing files.

---

## Database & Migrations

### Database Schema (`v2`)

| Table | Purpose | Integrity Guarantees |
|---|---|---|
| `schema_migrations` | Tracks applied schema versions | Primary key on `version` |
| `app_settings` | Business profile & tax/numbering defaults | Key/value primary key |
| `customers` | Customer directory (`name`, `contact`, `email`, `address`, `gstin`, `is_active`) | `NOT NULL`, `CHECK (is_active IN (0, 1))`, indexed |
| `products` | Catalog (`sku`, `name`, `category`, `hsn_sac`, `price_paise`, `tax_rate_bps`, `is_active`) | `CHECK (price_paise >= 0)`, `CHECK (tax_rate_bps BETWEEN 0 AND 10000)` |
| `invoices` | Immutable customer snapshots, tax totals, `total_paise`, `paid_paise`, `status`, `due_date`, `pdf_path` | `UNIQUE(invoice_number)`, `ON DELETE RESTRICT` FK to `customers(id)` |
| `invoice_items` | Persisted line items with product name, unit price, quantity, tax rate & totals at issue time | `ON DELETE CASCADE` FK to `invoices(id)`, `CHECK (quantity > 0)` |
| `payments` | Payment ledger (`amount_paise`, `payment_date`, `method`, `reference`, `notes`) | `CHECK (amount_paise > 0)`, `ON DELETE RESTRICT` FK to `invoices(id)`, unique partial index preventing duplicate references per invoice |

### Safe v1 &rarr; v2 Migration Flow

> [!IMPORTANT]
> When upgrading an existing v1 database (`Customers`, `Products`, `Bills`, `Payments`), `ensure_migrated()` creates a timestamped SQLite online backup first, migrates via `*_v2` staging tables (safe on case-insensitive Windows filesystems), recalculates true `paid_paise` and `status` from `Payments`, verifies row counts plus `PRAGMA foreign_key_check` and `PRAGMA integrity_check`, and rolls back completely if anything fails.

---

## Project Structure

```text
BillingSystem_Project/
├── app/
│   ├── config.py                  # OS-safe app-data paths & environment overrides
│   ├── models.py                  # Domain dataclasses & enums
│   ├── database/
│   │   ├── connection.py          # SQLite connection manager (PRAGMA foreign_keys=ON, transactions)
│   │   ├── migrations.py          # Schema v2 DDL & safe v1->v2 migration with backup
│   │   └── repositories.py        # Parameterised SQL repositories
│   ├── services/
│   │   ├── backup_service.py      # Online backup, verified restore, bootstrap & demo seeder
│   │   ├── customer_service.py    # Customer validation, archive & delete guards
│   │   ├── invoice_service.py     # Decimal tax/discount calculation & atomic DB+PDF creation
│   │   ├── payment_service.py     # Transactional payment validation & status transitions
│   │   ├── pdf_service.py         # Multi-page Unicode invoice & report PDF renderer
│   │   ├── product_service.py     # Product validation & lifecycle
│   │   ├── report_service.py      # Reconciled analytics & formula-safe CSV/PDF export
│   │   └── settings_service.py    # Business & billing configuration validation
│   ├── ui/
│   │   ├── app_window.py          # Sidebar desktop shell, toast banner & keyboard shortcuts
│   │   ├── theme.py               # Design tokens, typography & ttk styles
│   │   ├── components/            # DataTable, StatCard, SearchBar, Canvas charts, modal dialogs
│   │   └── views/                 # Dashboard, Customers, Products, Invoices, Payments, Reports, Settings
│   └── utils/
│       ├── currency.py            # Decimal arithmetic, ROUND_HALF_UP & Indian INR formatting
│       ├── logging_config.py      # Rotating file logger with masked PII
│       └── validation.py          # Shared domain validators & safe path resolution
├── tests/                         # 25 unit, migration, PDF, report & Tkinter UI tests
├── main.py                        # Desktop entry point (--db, --seed-demo)
├── database.py                    # Thin compatibility facade
├── bill_generator.py              # Thin compatibility facade
├── payment_processor.py           # Thin compatibility facade
├── preload_data.py                # Explicit idempotent demo seeder (CLI / Settings)
├── requirements.txt
└── sample_data.db                 # Preserved legacy v1 database
```

---

## Testing & Verification

Run the full test suite (all tests execute against isolated temporary databases in `tmp_path`):

```powershell
python -m pytest -v
```

| Test Suite | Coverage |
|---|---|
| `tests/test_validation_and_currency.py` | Decimal precision (zero float drift), INR Indian grouping, contact/email/GSTIN/date/path-traversal validation |
| `tests/test_customers.py` | CRUD, search, invalid input rejection, archive/restore, delete guard with existing invoices |
| `tests/test_products.py` | Catalog CRUD, negative/zero/non-numeric price rejection, historical invoice snapshot isolation |
| `tests/test_invoices.py` | Multi-item calculations, `CGST+SGST` / `IGST` / `NONE`, discount allocation, PDF failure rollback, restart persistence |
| `tests/test_payments.py` | Partial & full payment state transitions, `Overdue` status, negative/zero/overpayment/duplicate-reference rejection |
| `tests/test_database_and_migrations.py` | `PRAGMA foreign_keys=ON`, rollback, real `sample_data.db` copy migration + untouched source hash check, backup/restore |
| `tests/test_reports_and_pdf.py` | Report reconciliation against source records, CSV formula-injection neutralization, 45-item multi-page PDF export |
| `tests/test_ui.py` | Navigation across all 7 views, empty states, window resizing, 60+ row datasets, invoice builder, dialog validation |

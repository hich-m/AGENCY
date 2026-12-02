# Travel Agency Management System (ADM & ACD Portal)

A specialized management and compliance portal for Algerian travel agencies, built with **Python 3.13 & Django 5**.

---

## 🚀 Quick Start

### 1. Activate Environment & Run Development Server
```bash
# Windows PowerShell
.venv\Scripts\Activate.ps1

# Start the web server
python manage.py runserver
```
Visit **[http://127.0.0.1:8000/](http://127.0.0.1:8000/)** in your browser.

---

## 👥 Seed User Credentials

The database has already been initialized and seeded with the official sample dataset from the system specification.

| Role | Username | Password | Access Level |
| :--- | :--- | :--- | :--- |
| **Admin** | `admin` | `admin123` | Full control + Edit ACD list + Set Zone A ACD amounts |
| **Agent** | `agent_samira` | `agent123` | Manage tickets, ADMs, disputes, payments & bank ACDs |
| **Manager** | `manager_karim` | `manager123` | Financial monitoring, reports & audits |

To re-seed the test database at any time:
```bash
python manage.py seed_data
```

---

## 📌 Business Features Implemented

### 1. ADM (Agency Debit Memo) Module
- **Lifecycle tracking**: `RECEIVED` $\rightarrow$ `UNDER_REVIEW` $\rightarrow$ `DISPUTED` $\rightarrow$ `ACCEPTED` $\rightarrow$ `PAID` / `CLOSED`.
- **Dispute management**: Ground reasons, deadline dates, renegotiated amounts accepted (`amount_final`).
- **Responsibility attribution**: `CLIENT`, `AGENCY` (absorbed loss), `AIRLINE` (airline error).
- **Rule R12 Enforced**: Nothing can be billed to the client if absorbed by the agency or airline at fault.
- **Multi-currency payment settlements**:
  - Two-way: to airline / from client.
  - Many-to-many allocations with database-level over-allocation guards.
  - Cross-currency settlement support (e.g., client pays in DZD for EUR ADM).
- **Overdue tracking**: Computes days overdue dynamically.

### 2. ACD (Attestation Cession Devis) Module
- **Automatic Itinerary Classification Engine (Rules R1–R5)**:
  - **Zone C**: Domestic flights (e.g. Alger-Adrar) $\rightarrow$ No ACD.
  - **Zone B**: First departure abroad (e.g. Paris-Alger) $\rightarrow$ ACD required for 100% of ticket price.
  - **Zone A**: Outbound international from Algeria $\rightarrow$ No ACD.
  - **Zone A_ACD**: Outbound international touching an airport or country on the active ACD list (e.g. JFK, US) $\rightarrow$ ACD required for Admin-specified amount.
- **Admin Trigger List**: Dynamic airport/country list with activation/deactivation toggles.
- **Bank Document Registration**: Tolerance check ($\le 0.01$ DZD) on exchange rates.
- **ACD State Tracking (`v_ticket_acd_status` & `v_ticket_acd_pending`)**:
  - `NOT_CLASSIFIED`, `NOT_REQUIRED`, `AMOUNT_PENDING`, `MISSING`, `PARTIAL`, `COVERED`.

---

## ⚙️ Switching between SQLite and MySQL

By default, the application runs on **SQLite** for zero-configuration local development.

To connect to your **MySQL 8.0** server:
Create or edit `.env` in the root folder:
```env
USE_MYSQL=True
DB_NAME=travel_agency
DB_USER=root
DB_PASSWORD=your_mysql_password
DB_HOST=127.0.0.1
DB_PORT=3306
```
Then run:
```bash
python manage.py migrate
```

---

## 🧪 Automated Test Suite

To run all unit and integration tests:
```bash
python manage.py test
```
All 9 core business rule tests verify rules R1 through R12, composite foreign key constraints, allocation caps, math tolerances, and view routing.

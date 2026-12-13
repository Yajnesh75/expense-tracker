import os
import sqlite3
from datetime import date
from flask import Flask, render_template, request, redirect, url_for, flash

app = Flask(__name__)
app.secret_key = "dev-secret-key-change-in-prod"
DATABASE = "expenses.db"


def get_db():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    if not os.path.exists(DATABASE):
        with get_db() as conn:
            with open("schema.sql", "r", encoding="utf-8") as f:
                conn.executescript(f.read())


# --- READ: Dashboard & Filtered Ledger ---
@app.route("/")
def index():
    selected_category = request.args.get("category", type=int)
    conn = get_db()

    # 1. Category breakdown with total spent per category
    category_stats = conn.execute("""
        SELECT 
            c.id, 
            c.name, 
            c.monthly_limit, 
            COALESCE(SUM(e.amount), 0) AS spent
        FROM categories c
        LEFT JOIN expenses e ON c.id = e.category_id
        GROUP BY c.id
        ORDER BY c.name
    """).fetchall()

    # 2. Overall totals
    total_spent = sum(row["spent"] for row in category_stats)
    total_budget = sum(row["monthly_limit"] for row in category_stats)

    # 3. Fetch expenses (filtered if category query param is present)
    if selected_category:
        expenses = conn.execute("""
            SELECT e.*, c.name AS category_name
            FROM expenses e
            JOIN categories c ON e.category_id = c.id
            WHERE e.category_id = ?
            ORDER BY e.date DESC, e.id DESC
        """, (selected_category,)).fetchall()
    else:
        expenses = conn.execute("""
            SELECT e.*, c.name AS category_name
            FROM expenses e
            JOIN categories c ON e.category_id = c.id
            ORDER BY e.date DESC, e.id DESC
        """).fetchall()

    conn.close()
    return render_template(
        "index.html",
        category_stats=category_stats,
        expenses=expenses,
        total_spent=total_spent,
        total_budget=total_budget,
        selected_category=selected_category,
        today=date.today().isoformat(),
    )


# --- CREATE: Add New Expense ---
@app.route("/add", methods=["POST"])
def add_expense():
    title = request.form.get("title", "").strip()
    amount = request.form.get("amount", type=float)
    category_id = request.form.get("category_id", type=int)
    expense_date = request.form.get("date", "").strip()
    is_recurring = 1 if request.form.get("is_recurring") else 0

    if not title or amount is None or amount <= 0 or not category_id or not expense_date:
        flash("Please fill in all fields with a valid positive amount.", "danger")
        return redirect(url_for("index"))

    conn = get_db()
    conn.execute(
        """
        INSERT INTO expenses (title, amount, category_id, date, is_recurring)
        VALUES (?, ?, ?, ?, ?)
        """,
        (title, amount, category_id, expense_date, is_recurring),
    )
    conn.commit()
    conn.close()

    flash("Expense added successfully!", "success")
    return redirect(url_for("index"))


# --- CREATE: Add New Category ---
@app.route("/categories/add", methods=["POST"])
def add_category():
    name = request.form.get("name", "").strip()
    monthly_limit = request.form.get("monthly_limit", type=float) or 0.0

    if not name or monthly_limit < 0:
        flash("Provide a valid category name and non-negative budget.", "danger")
        return redirect(url_for("index"))

    conn = get_db()
    try:
        conn.execute(
            "INSERT INTO categories (name, monthly_limit) VALUES (?, ?)",
            (name, monthly_limit),
        )
        conn.commit()
        flash(f"Category '{name}' added!", "success")
    except sqlite3.IntegrityError:
        flash(f"Category '{name}' already exists.", "warning")
    finally:
        conn.close()

    return redirect(url_for("index"))


# --- UPDATE: Edit Existing Expense ---
@app.route("/edit/<int:expense_id>", methods=["GET", "POST"])
def edit_expense(expense_id):
    conn = get_db()

    if request.method == "POST":
        title = request.form.get("title", "").strip()
        amount = request.form.get("amount", type=float)
        category_id = request.form.get("category_id", type=int)
        expense_date = request.form.get("date", "").strip()
        is_recurring = 1 if request.form.get("is_recurring") else 0

        if not title or amount is None or amount <= 0 or not category_id or not expense_date:
            flash("Invalid input. Please check all fields.", "danger")
            conn.close()
            return redirect(url_for("edit_expense", expense_id=expense_id))

        conn.execute(
            """
            UPDATE expenses
            SET title = ?, amount = ?, category_id = ?, date = ?, is_recurring = ?
            WHERE id = ?
            """,
            (title, amount, category_id, expense_date, is_recurring, expense_id),
        )
        conn.commit()
        conn.close()
        flash("Expense updated!", "success")
        return redirect(url_for("index"))

    expense = conn.execute("SELECT * FROM expenses WHERE id = ?", (expense_id,)).fetchone()
    categories = conn.execute("SELECT * FROM categories ORDER BY name").fetchall()
    conn.close()

    if expense is None:
        flash("Expense not found.", "danger")
        return redirect(url_for("index"))

    return render_template("edit.html", expense=expense, categories=categories)


# --- DELETE: Remove Expense ---
@app.route("/delete/<int:expense_id>", methods=["POST"])
def delete_expense(expense_id):
    conn = get_db()
    conn.execute("DELETE FROM expenses WHERE id = ?", (expense_id,))
    conn.commit()
    conn.close()
    flash("Expense deleted.", "info")
    return redirect(url_for("index"))


if __name__ == "__main__":
    init_db()
    app.run(debug=True)
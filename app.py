import os
import re
import sqlite3
from flask import Flask, flash, redirect, render_template, request, url_for

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "job_verify.db")

app = Flask(__name__)
app.secret_key = "job-verify-ai-secret-key"

RISK_RULES = [
    (r"\bfees?\b", 40),
    (r"\bdeposits?\b", 40),
    (r"\badvance\b", 40),
    (r"\bbkash\b", 40),
    (r"\bnagad\b", 40),
    (r"\brocket\b", 30),
    (r"\bregistration\b", 30),
    (r"\bwhatsapp\b", 25),
    (r"\btelegram\b", 25),
    (r"\burgent\b", 10),
]

POSITIVE_PATTERNS = [
    r"\bcv\b",
    r"\bresume\b",
    r"\binterview\b",
    r"\bemail\b",
    r"\boffice\b",
]


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def calculate_trust(job_title, company_name, salary, description):
    combined = f"{job_title} {company_name} {salary} {description}".lower()
    score = 95
    risk_hits = 0

    for pattern, penalty in RISK_RULES:
        if re.search(pattern, combined):
            score -= penalty
            risk_hits += 1

    if risk_hits == 0 and len(description.strip()) >= 30:
        if any(re.search(pattern, combined) for pattern in POSITIVE_PATTERNS):
            score += 5

    score = max(0, min(100, score))

    if score >= 75:
        status = "Verified"
    elif score >= 60:
        status = "Needs Review"
    else:
        status = "Suspicious"

    return score, status


def init_db():
    conn = get_db()
    try:
        existing = conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'users'"
        ).fetchone()

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                full_name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                phone TEXT NOT NULL,
                location TEXT NOT NULL,
                role TEXT NOT NULL
            )
            """
        )

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS jobs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                job_title TEXT NOT NULL,
                company_name TEXT NOT NULL,
                salary TEXT NOT NULL,
                description TEXT NOT NULL,
                trust_score INTEGER NOT NULL,
                status TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            )
            """
        )

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS reports (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                job_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                reason TEXT NOT NULL,
                rating INTEGER NOT NULL,
                note TEXT NOT NULL,
                FOREIGN KEY (job_id) REFERENCES jobs(id) ON DELETE CASCADE,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            )
            """
        )

        if existing is None:
            sample_users = [
                ("Md. Tanvir Hasan", "tanvir.hasan@example.com", "01712-345678", "Dhaka", "Recruiter"),
                ("Nusrat Jahan", "nusrat.jahan@example.com", "01819-234567", "Chattogram", "Job Seeker"),
                ("Ariful Islam", "ariful.islam@example.com", "01911-876543", "Sylhet", "Recruiter"),
                ("Farhana Yasmin", "farhana.yasmin@example.com", "01615-445566", "Rajshahi", "Job Seeker"),
                ("Kamrul Chowdhury", "kamrul.chowdhury@example.com", "01755-998877", "Khulna", "Moderator"),
            ]
            conn.executemany(
                "INSERT INTO users (full_name, email, phone, location, role) VALUES (?, ?, ?, ?, ?)",
                sample_users,
            )

            sample_jobs_raw = [
                (
                    1,
                    "Junior Python Developer",
                    "Brain Station 23",
                    "35,000 BDT",
                    "Full-time backend developer role in Mohakhali, Dhaka. Apply with your CV via official email for an interview.",
                ),
                (
                    3,
                    "Customer Support Executive",
                    "Pathao Ltd.",
                    "22,000 BDT",
                    "Handle customer queries at our Banani office. Send updated resume to our HR email before the interview.",
                ),
                (
                    1,
                    "Data Entry Operator (Work From Home)",
                    "Rapid Earn BD",
                    "28,000 BDT",
                    "Pay 500 BDT registration fee via bKash or Nagad to activate your account and start earning.",
                ),
                (
                    3,
                    "Warehouse Coordinator",
                    "ShopUp",
                    "20,000 BDT",
                    "Coordinate daily delivery schedules in Chattogram hub. Contact our hiring manager on WhatsApp.",
                ),
                (
                    1,
                    "Delivery and Office Assistant",
                    "QuickLink Agency",
                    "24,000 BDT",
                    "Office assistant position in Dhaka. Send 1,000 BDT deposit in advance to confirm your joining.",
                ),
            ]

            sample_jobs = []
            for user_id, job_title, company_name, salary, description in sample_jobs_raw:
                trust_score, status = calculate_trust(job_title, company_name, salary, description)
                sample_jobs.append(
                    (user_id, job_title, company_name, salary, description, trust_score, status)
                )

            conn.executemany(
                """
                INSERT INTO jobs (user_id, job_title, company_name, salary, description, trust_score, status)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                sample_jobs,
            )

            sample_reports = [
                (1, 2, "Verified Company Process", 5, "Attended official interview at Mohakhali office with no hidden charges."),
                (2, 4, "Genuine Job Posting", 5, "Received official HR email response within two days."),
                (3, 2, "Registration Fee Scam", 1, "Asked for 500 BDT through bKash before giving any work details."),
                (4, 5, "Unverified Contact Channel", 3, "Company is genuine, though hiring via WhatsApp needs verification."),
                (5, 4, "Advance Deposit Demand", 1, "Demanded advance money via mobile banking for ID card and uniform."),
            ]
            conn.executemany(
                "INSERT INTO reports (job_id, user_id, reason, rating, note) VALUES (?, ?, ?, ?, ?)",
                sample_reports,
            )

        conn.commit()
    finally:
        conn.close()


@app.route("/")
def index():
    return redirect(url_for("users"))


@app.route("/users", methods=["GET", "POST"])
def users():
    conn = get_db()
    try:
        if request.method == "POST":
            full_name = request.form.get("full_name", "").strip()
            email = request.form.get("email", "").strip()
            phone = request.form.get("phone", "").strip()
            location = request.form.get("location", "").strip()
            role = request.form.get("role", "").strip()

            if not all([full_name, email, phone, location, role]):
                flash("Please fill in all user fields.", "error")
                return redirect(url_for("users"))

            try:
                conn.execute(
                    "INSERT INTO users (full_name, email, phone, location, role) VALUES (?, ?, ?, ?, ?)",
                    (full_name, email, phone, location, role),
                )
                conn.commit()
                flash("User added successfully.", "success")
            except sqlite3.IntegrityError:
                flash("A user with this email already exists.", "error")

            return redirect(url_for("users"))

        q = request.args.get("q", "").strip()
        if q:
            like = f"%{q}%"
            rows = conn.execute(
                """
                SELECT * FROM users
                WHERE full_name LIKE ? OR email LIKE ? OR phone LIKE ? OR location LIKE ? OR role LIKE ?
                ORDER BY id DESC
                """,
                (like, like, like, like, like),
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM users ORDER BY id DESC").fetchall()

        return render_template("users.html", users=rows, edit_user=None, q=q)
    finally:
        conn.close()


@app.route("/users/edit/<int:user_id>", methods=["GET", "POST"])
def edit_user(user_id):
    conn = get_db()
    try:
        user_row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if user_row is None:
            flash("User not found.", "error")
            return redirect(url_for("users"))

        if request.method == "POST":
            full_name = request.form.get("full_name", "").strip()
            email = request.form.get("email", "").strip()
            phone = request.form.get("phone", "").strip()
            location = request.form.get("location", "").strip()
            role = request.form.get("role", "").strip()

            if not all([full_name, email, phone, location, role]):
                flash("Please fill in all user fields.", "error")
                return redirect(url_for("edit_user", user_id=user_id))

            try:
                conn.execute(
                    """
                    UPDATE users
                    SET full_name = ?, email = ?, phone = ?, location = ?, role = ?
                    WHERE id = ?
                    """,
                    (full_name, email, phone, location, role, user_id),
                )
                conn.commit()
                flash("User updated successfully.", "success")
                return redirect(url_for("users"))
            except sqlite3.IntegrityError:
                flash("Another user already uses that email.", "error")
                return redirect(url_for("edit_user", user_id=user_id))

        rows = conn.execute("SELECT * FROM users ORDER BY id DESC").fetchall()
        return render_template("users.html", users=rows, edit_user=user_row, q="")
    finally:
        conn.close()


@app.route("/users/delete/<int:user_id>", methods=["POST"])
def delete_user(user_id):
    conn = get_db()
    try:
        cur = conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
        conn.commit()
        if cur.rowcount > 0:
            flash("User deleted successfully.", "success")
        else:
            flash("User not found.", "error")
        return redirect(url_for("users"))
    finally:
        conn.close()


@app.route("/jobs", methods=["GET", "POST"])
def jobs():
    conn = get_db()
    try:
        if request.method == "POST":
            user_id_raw = request.form.get("user_id", "").strip()
            job_title = request.form.get("job_title", "").strip()
            company_name = request.form.get("company_name", "").strip()
            salary = request.form.get("salary", "").strip()
            description = request.form.get("description", "").strip()

            if not all([user_id_raw, job_title, company_name, salary, description]):
                flash("Please fill in all job fields.", "error")
                return redirect(url_for("jobs"))

            try:
                user_id = int(user_id_raw)
            except ValueError:
                flash("Invalid user selected.", "error")
                return redirect(url_for("jobs"))

            trust_score, status = calculate_trust(job_title, company_name, salary, description)

            try:
                conn.execute(
                    """
                    INSERT INTO jobs (user_id, job_title, company_name, salary, description, trust_score, status)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (user_id, job_title, company_name, salary, description, trust_score, status),
                )
                conn.commit()
                flash(f"Job added with Trust Score {trust_score}/100 ({status}).", "success")
            except sqlite3.IntegrityError:
                flash("Selected user does not exist.", "error")

            return redirect(url_for("jobs"))

        q = request.args.get("q", "").strip()
        status_filter = request.args.get("status", "").strip()

        query = """
            SELECT jobs.*, users.full_name AS poster_name
            FROM jobs
            JOIN users ON jobs.user_id = users.id
            WHERE 1 = 1
        """
        params = []

        if q:
            like = f"%{q}%"
            query += """
                AND (
                    jobs.job_title LIKE ?
                    OR jobs.company_name LIKE ?
                    OR jobs.salary LIKE ?
                    OR jobs.description LIKE ?
                    OR users.full_name LIKE ?
                )
            """
            params.extend([like, like, like, like, like])

        if status_filter:
            query += " AND jobs.status = ?"
            params.append(status_filter)

        query += " ORDER BY jobs.id DESC"

        job_rows = conn.execute(query, params).fetchall()
        user_rows = conn.execute("SELECT id, full_name, role FROM users ORDER BY full_name").fetchall()

        return render_template(
            "jobs.html",
            jobs=job_rows,
            users=user_rows,
            edit_job=None,
            q=q,
            status_filter=status_filter,
        )
    finally:
        conn.close()


@app.route("/jobs/edit/<int:job_id>", methods=["GET", "POST"])
def edit_job(job_id):
    conn = get_db()
    try:
        job_row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        if job_row is None:
            flash("Job not found.", "error")
            return redirect(url_for("jobs"))

        if request.method == "POST":
            user_id_raw = request.form.get("user_id", "").strip()
            job_title = request.form.get("job_title", "").strip()
            company_name = request.form.get("company_name", "").strip()
            salary = request.form.get("salary", "").strip()
            description = request.form.get("description", "").strip()

            if not all([user_id_raw, job_title, company_name, salary, description]):
                flash("Please fill in all job fields.", "error")
                return redirect(url_for("edit_job", job_id=job_id))

            try:
                user_id = int(user_id_raw)
            except ValueError:
                flash("Invalid user selected.", "error")
                return redirect(url_for("edit_job", job_id=job_id))

            trust_score, status = calculate_trust(job_title, company_name, salary, description)

            try:
                conn.execute(
                    """
                    UPDATE jobs
                    SET user_id = ?, job_title = ?, company_name = ?, salary = ?, description = ?, trust_score = ?, status = ?
                    WHERE id = ?
                    """,
                    (user_id, job_title, company_name, salary, description, trust_score, status, job_id),
                )
                conn.commit()
                flash(f"Job updated with Trust Score {trust_score}/100 ({status}).", "success")
                return redirect(url_for("jobs"))
            except sqlite3.IntegrityError:
                flash("Selected user does not exist.", "error")
                return redirect(url_for("edit_job", job_id=job_id))

        job_rows = conn.execute(
            """
            SELECT jobs.*, users.full_name AS poster_name
            FROM jobs
            JOIN users ON jobs.user_id = users.id
            ORDER BY jobs.id DESC
            """
        ).fetchall()
        user_rows = conn.execute("SELECT id, full_name, role FROM users ORDER BY full_name").fetchall()

        return render_template(
            "jobs.html",
            jobs=job_rows,
            users=user_rows,
            edit_job=job_row,
            q="",
            status_filter="",
        )
    finally:
        conn.close()


@app.route("/jobs/delete/<int:job_id>", methods=["POST"])
def delete_job(job_id):
    conn = get_db()
    try:
        cur = conn.execute("DELETE FROM jobs WHERE id = ?", (job_id,))
        conn.commit()
        if cur.rowcount > 0:
            flash("Job deleted successfully.", "success")
        else:
            flash("Job not found.", "error")
        return redirect(url_for("jobs"))
    finally:
        conn.close()


@app.route("/reports", methods=["GET", "POST"])
def reports():
    conn = get_db()
    try:
        if request.method == "POST":
            job_id_raw = request.form.get("job_id", "").strip()
            user_id_raw = request.form.get("user_id", "").strip()
            reason = request.form.get("reason", "").strip()
            rating_raw = request.form.get("rating", "").strip()
            note = request.form.get("note", "").strip()

            if not all([job_id_raw, user_id_raw, reason, rating_raw, note]):
                flash("Please fill in all report fields.", "error")
                return redirect(url_for("reports"))

            try:
                job_id = int(job_id_raw)
                user_id = int(user_id_raw)
                rating = int(rating_raw)
            except ValueError:
                flash("Invalid job, user, or rating value.", "error")
                return redirect(url_for("reports"))

            if rating < 1 or rating > 5:
                flash("Rating must be between 1 and 5.", "error")
                return redirect(url_for("reports"))

            try:
                conn.execute(
                    "INSERT INTO reports (job_id, user_id, reason, rating, note) VALUES (?, ?, ?, ?, ?)",
                    (job_id, user_id, reason, rating, note),
                )
                conn.commit()
                flash("Report added successfully.", "success")
            except sqlite3.IntegrityError:
                flash("Selected job or user does not exist.", "error")

            return redirect(url_for("reports"))

        q = request.args.get("q", "").strip()

        query = """
            SELECT
                reports.*,
                jobs.job_title AS job_title,
                jobs.company_name AS company_name,
                jobs.status AS job_status,
                users.full_name AS reporter_name
            FROM reports
            JOIN jobs ON reports.job_id = jobs.id
            JOIN users ON reports.user_id = users.id
        """
        params = []

        if q:
            like = f"%{q}%"
            query += """
                WHERE jobs.job_title LIKE ?
                OR jobs.company_name LIKE ?
                OR users.full_name LIKE ?
                OR reports.reason LIKE ?
                OR reports.note LIKE ?
                OR CAST(reports.rating AS TEXT) LIKE ?
            """
            params.extend([like, like, like, like, like, like])

        query += " ORDER BY reports.id DESC"

        report_rows = conn.execute(query, params).fetchall()
        user_rows = conn.execute("SELECT id, full_name, role FROM users ORDER BY full_name").fetchall()
        job_rows = conn.execute(
            "SELECT id, job_title, company_name FROM jobs ORDER BY id DESC"
        ).fetchall()

        total_users = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        total_jobs = conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]
        avg_rating = conn.execute("SELECT COALESCE(ROUND(AVG(rating), 1), 0.0) FROM reports").fetchone()[0]

        return render_template(
            "reports.html",
            reports=report_rows,
            users=user_rows,
            jobs=job_rows,
            edit_report=None,
            q=q,
            total_users=total_users,
            total_jobs=total_jobs,
            avg_rating=avg_rating,
        )
    finally:
        conn.close()


@app.route("/reports/edit/<int:report_id>", methods=["GET", "POST"])
def edit_report(report_id):
    conn = get_db()
    try:
        report_row = conn.execute("SELECT * FROM reports WHERE id = ?", (report_id,)).fetchone()
        if report_row is None:
            flash("Report not found.", "error")
            return redirect(url_for("reports"))

        if request.method == "POST":
            job_id_raw = request.form.get("job_id", "").strip()
            user_id_raw = request.form.get("user_id", "").strip()
            reason = request.form.get("reason", "").strip()
            rating_raw = request.form.get("rating", "").strip()
            note = request.form.get("note", "").strip()

            if not all([job_id_raw, user_id_raw, reason, rating_raw, note]):
                flash("Please fill in all report fields.", "error")
                return redirect(url_for("edit_report", report_id=report_id))

            try:
                job_id = int(job_id_raw)
                user_id = int(user_id_raw)
                rating = int(rating_raw)
            except ValueError:
                flash("Invalid job, user, or rating value.", "error")
                return redirect(url_for("edit_report", report_id=report_id))

            if rating < 1 or rating > 5:
                flash("Rating must be between 1 and 5.", "error")
                return redirect(url_for("edit_report", report_id=report_id))

            try:
                conn.execute(
                    """
                    UPDATE reports
                    SET job_id = ?, user_id = ?, reason = ?, rating = ?, note = ?
                    WHERE id = ?
                    """,
                    (job_id, user_id, reason, rating, note, report_id),
                )
                conn.commit()
                flash("Report updated successfully.", "success")
                return redirect(url_for("reports"))
            except sqlite3.IntegrityError:
                flash("Selected job or user does not exist.", "error")
                return redirect(url_for("edit_report", report_id=report_id))

        report_rows = conn.execute(
            """
            SELECT
                reports.*,
                jobs.job_title AS job_title,
                jobs.company_name AS company_name,
                jobs.status AS job_status,
                users.full_name AS reporter_name
            FROM reports
            JOIN jobs ON reports.job_id = jobs.id
            JOIN users ON reports.user_id = users.id
            ORDER BY reports.id DESC
            """
        ).fetchall()
        user_rows = conn.execute("SELECT id, full_name, role FROM users ORDER BY full_name").fetchall()
        job_rows = conn.execute(
            "SELECT id, job_title, company_name FROM jobs ORDER BY id DESC"
        ).fetchall()

        total_users = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        total_jobs = conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]
        avg_rating = conn.execute("SELECT COALESCE(ROUND(AVG(rating), 1), 0.0) FROM reports").fetchone()[0]

        return render_template(
            "reports.html",
            reports=report_rows,
            users=user_rows,
            jobs=job_rows,
            edit_report=report_row,
            q="",
            total_users=total_users,
            total_jobs=total_jobs,
            avg_rating=avg_rating,
        )
    finally:
        conn.close()


@app.route("/reports/delete/<int:report_id>", methods=["POST"])
def delete_report(report_id):
    conn = get_db()
    try:
        cur = conn.execute("DELETE FROM reports WHERE id = ?", (report_id,))
        conn.commit()
        if cur.rowcount > 0:
            flash("Report deleted successfully.", "success")
        else:
            flash("Report not found.", "error")
        return redirect(url_for("reports"))
    finally:
        conn.close()


init_db()

if __name__ == "__main__":
    app.run(debug=True)

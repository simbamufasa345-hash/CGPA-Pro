import io
import json
from datetime import datetime, timezone
from flask import Flask, jsonify, render_template, request, send_file
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from db import DEFAULT_GRADE_POINTS, DEFAULT_SETTINGS, get_db, init_db

app = Flask(__name__, template_folder=".", static_folder=".", static_url_path="")
init_db()


@app.after_request
def add_cors_headers(response):
    response.headers["Access-Control-Allow-Origin"] = "*"
    response.headers["Access-Control-Allow-Headers"] = "Content-Type"
    response.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, DELETE, OPTIONS"
    return response

VALID_GRADES = ("O", "A+", "A", "B+", "B", "C", "U")


def get_settings_dict(conn):
    """Return all settings as a dictionary with parsed grade_points."""
    rows = conn.execute("SELECT key, value FROM settings;").fetchall()
    settings = dict(DEFAULT_SETTINGS)
    for row in rows:
        settings[row["key"]] = row["value"]
    try:
        grade_points = json.loads(settings.get("grade_points", "{}"))
    except json.JSONDecodeError:
        grade_points = dict(DEFAULT_GRADE_POINTS)
    settings["grade_points"] = grade_points
    return settings


def compute_student_cgpa(conn, register_number):
    """Compute cumulative CGPA across all saved semesters for a register number."""
    row = conn.execute(
        """
        SELECT
            COALESCE(SUM(total_grade_points), 0) AS sum_gp,
            COALESCE(SUM(total_credits), 0) AS sum_cr,
            COUNT(*) AS sem_count
        FROM records
        WHERE LOWER(register_number) = LOWER(?);
        """,
        (register_number.strip(),),
    ).fetchone()
    if not row or row["sum_cr"] <= 0:
        return 0.0, 0
    return round(row["sum_gp"] / row["sum_cr"], 2), row["sem_count"]


def validate_record_payload(data, grade_points_map, conn=None):
    """Validate incoming student record payload and return (cleaned_data, error_msg)."""
    if not isinstance(data, dict):
        return None, "Invalid JSON payload."

    student_name = str(data.get("student_name", "")).strip()
    register_number = str(data.get("register_number", "")).strip()
    semester = str(data.get("semester", "")).strip()
    subjects = data.get("subjects")

    if not student_name or not register_number:
        next_num = 1
        if conn is not None:
            row = conn.execute("SELECT COUNT(*) AS cnt FROM records;").fetchone()
            next_num = (row["cnt"] if row else 0) + 1
        if not student_name:
            student_name = f"Student {next_num}"
        if not register_number:
            register_number = f"REG-{next_num}"

    if not semester:
        semester = "Semester 1"

    if not isinstance(subjects, list) or len(subjects) == 0:
        return None, "At least one subject is required."

    cleaned_subjects = []
    total_credits = 0.0
    total_grade_points = 0.0

    for idx, subj in enumerate(subjects, start=1):
        if not isinstance(subj, dict):
            return None, f"Subject #{idx} has invalid format."
        subj_name = str(subj.get("subject_name", "")).strip() or f"Subject {idx}"
        grade = str(subj.get("grade", "")).strip().upper()

        if grade not in VALID_GRADES:
            return None, f"Subject #{idx}: Grade '{grade}' is invalid. Allowed: {', '.join(VALID_GRADES)}."

        try:
            credits = float(subj.get("credits", 0))
        except (TypeError, ValueError):
            return None, f"Subject #{idx}: Credits must be a valid number."

        if credits <= 0 or credits > 20:
            return None, f"Subject #{idx}: Credits must be between 0.5 and 20."

        gp = float(grade_points_map.get(grade, DEFAULT_GRADE_POINTS[grade]))
        total_credits += credits
        total_grade_points += credits * gp

        cleaned_subjects.append(
            {
                "subject_name": subj_name,
                "credits": round(credits, 2),
                "grade": grade,
                "grade_point": round(gp, 2),
            }
        )

    if total_credits <= 0:
        return None, "Total credits must be greater than 0."

    gpa = round(total_grade_points / total_credits, 2)
    return {
        "student_name": student_name,
        "register_number": register_number,
        "semester": semester,
        "gpa": gpa,
        "total_credits": round(total_credits, 2),
        "total_grade_points": round(total_grade_points, 2),
        "subjects": cleaned_subjects,
    }, None


def serialize_record(conn, row):
    """Convert a record row + its subjects + cumulative CGPA into a JSON-ready dict."""
    subjects = conn.execute(
        "SELECT id, subject_name, credits, grade, grade_point FROM subjects WHERE record_id = ? ORDER BY id ASC;",
        (row["id"],),
    ).fetchall()
    cgpa, sem_count = compute_student_cgpa(conn, row["register_number"])
    return {
        "id": row["id"],
        "student_name": row["student_name"],
        "register_number": row["register_number"],
        "semester": row["semester"],
        "gpa": row["gpa"],
        "cgpa": cgpa,
        "semesters_count": sem_count,
        "total_credits": row["total_credits"],
        "total_grade_points": row["total_grade_points"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "subjects": [dict(s) for s in subjects],
    }


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/records", methods=["GET"])
def list_records():
    query = request.args.get("q", "").strip()
    semester = request.args.get("semester", "").strip()

    sql = "SELECT * FROM records WHERE 1=1"
    params = []
    if query:
        sql += " AND (LOWER(student_name) LIKE LOWER(?) OR LOWER(register_number) LIKE LOWER(?))"
        like_q = f"%{query}%"
        params.extend([like_q, like_q])
    if semester:
        sql += " AND semester = ?"
        params.append(semester)
    sql += " ORDER BY updated_at DESC, id DESC;"

    with get_db() as conn:
        rows = conn.execute(sql, params).fetchall()
        records = [serialize_record(conn, r) for r in rows]
    return jsonify({"records": records})


@app.route("/api/records/<int:record_id>", methods=["GET"])
def get_record(record_id):
    with get_db() as conn:
        row = conn.execute("SELECT * FROM records WHERE id = ?;", (record_id,)).fetchone()
        if not row:
            return jsonify({"error": "Record not found."}), 404
        return jsonify({"record": serialize_record(conn, row)})


@app.route("/api/records", methods=["POST"])
def create_record():
    data = request.get_json(silent=True)
    with get_db() as conn:
        settings = get_settings_dict(conn)
        cleaned, err = validate_record_payload(data, settings["grade_points"], conn=conn)
        if err:
            return jsonify({"error": err}), 400

        now = datetime.now(timezone.utc).isoformat()
        cur = conn.execute(
            """
            INSERT INTO records (student_name, register_number, semester, gpa, total_credits, total_grade_points, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (
                cleaned["student_name"],
                cleaned["register_number"],
                cleaned["semester"],
                cleaned["gpa"],
                cleaned["total_credits"],
                cleaned["total_grade_points"],
                now,
                now,
            ),
        )
        record_id = cur.lastrowid
        for subj in cleaned["subjects"]:
            conn.execute(
                """
                INSERT INTO subjects (record_id, subject_name, credits, grade, grade_point)
                VALUES (?, ?, ?, ?, ?);
                """,
                (record_id, subj["subject_name"], subj["credits"], subj["grade"], subj["grade_point"]),
            )
        row = conn.execute("SELECT * FROM records WHERE id = ?;", (record_id,)).fetchone()
        return jsonify({"record": serialize_record(conn, row), "message": "Record saved successfully."}), 201


@app.route("/api/records/<int:record_id>", methods=["PUT"])
def update_record(record_id):
    data = request.get_json(silent=True)
    with get_db() as conn:
        existing = conn.execute("SELECT * FROM records WHERE id = ?;", (record_id,)).fetchone()
        if not existing:
            return jsonify({"error": "Record not found."}), 404

        settings = get_settings_dict(conn)
        cleaned, err = validate_record_payload(data, settings["grade_points"], conn=conn)
        if err:
            return jsonify({"error": err}), 400

        now = datetime.now(timezone.utc).isoformat()
        conn.execute(
            """
            UPDATE records
            SET student_name = ?, register_number = ?, semester = ?, gpa = ?, total_credits = ?, total_grade_points = ?, updated_at = ?
            WHERE id = ?;
            """,
            (
                cleaned["student_name"],
                cleaned["register_number"],
                cleaned["semester"],
                cleaned["gpa"],
                cleaned["total_credits"],
                cleaned["total_grade_points"],
                now,
                record_id,
            ),
        )
        conn.execute("DELETE FROM subjects WHERE record_id = ?;", (record_id,))
        for subj in cleaned["subjects"]:
            conn.execute(
                """
                INSERT INTO subjects (record_id, subject_name, credits, grade, grade_point)
                VALUES (?, ?, ?, ?, ?);
                """,
                (record_id, subj["subject_name"], subj["credits"], subj["grade"], subj["grade_point"]),
            )
        row = conn.execute("SELECT * FROM records WHERE id = ?;", (record_id,)).fetchone()
        return jsonify({"record": serialize_record(conn, row), "message": "Record updated successfully."})


@app.route("/api/records/<int:record_id>", methods=["DELETE"])
def delete_record(record_id):
    with get_db() as conn:
        existing = conn.execute("SELECT id FROM records WHERE id = ?;", (record_id,)).fetchone()
        if not existing:
            return jsonify({"error": "Record not found."}), 404
        conn.execute("DELETE FROM records WHERE id = ?;", (record_id,))
        return jsonify({"message": "Record deleted successfully."})


@app.route("/api/settings", methods=["GET"])
def get_settings():
    with get_db() as conn:
        return jsonify({"settings": get_settings_dict(conn)})


@app.route("/api/settings", methods=["PUT"])
def update_settings():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Invalid JSON payload."}), 400

    credit_mode = data.get("credit_mode", "manual")
    if credit_mode not in ("manual", "auto"):
        return jsonify({"error": "credit_mode must be 'manual' or 'auto'."}), 400

    try:
        auto_credit_val = float(data.get("auto_credit_value", 3))
        if auto_credit_val <= 0 or auto_credit_val > 20:
            raise ValueError
    except (TypeError, ValueError):
        return jsonify({"error": "auto_credit_value must be between 0.5 and 20."}), 400

    grade_mode = data.get("grade_mode", "auto")
    if grade_mode not in ("auto", "manual"):
        return jsonify({"error": "grade_mode must be 'auto' or 'manual'."}), 400

    grade_points = data.get("grade_points", DEFAULT_GRADE_POINTS)
    if not isinstance(grade_points, dict):
        return jsonify({"error": "grade_points must be an object."}), 400

    cleaned_gp = {}
    for g in VALID_GRADES:
        try:
            val = float(grade_points.get(g, DEFAULT_GRADE_POINTS[g]))
            if val < 0 or val > 10:
                raise ValueError
            cleaned_gp[g] = round(val, 2)
        except (TypeError, ValueError):
            return jsonify({"error": f"Grade point for '{g}' must be between 0 and 10."}), 400

    if grade_mode == "auto":
        cleaned_gp = dict(DEFAULT_GRADE_POINTS)

    institution_name = str(data.get("institution_name", "Student Academic Portal")).strip() or "Student Academic Portal"
    theme = data.get("theme", "light")
    if theme not in ("light", "dark"):
        theme = "light"

    updates = {
        "credit_mode": credit_mode,
        "auto_credit_value": str(round(auto_credit_val, 2)),
        "grade_mode": grade_mode,
        "grade_points": json.dumps(cleaned_gp),
        "institution_name": institution_name,
        "theme": theme,
    }

    with get_db() as conn:
        for k, v in updates.items():
            conn.execute(
                "INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value;",
                (k, v),
            )
        return jsonify({"settings": get_settings_dict(conn), "message": "Settings saved."})


@app.route("/api/export/excel", methods=["GET"])
def export_excel():
    record_id = request.args.get("id", type=int)
    with get_db() as conn:
        settings = get_settings_dict(conn)
        if record_id:
            row = conn.execute("SELECT * FROM records WHERE id = ?;", (record_id,)).fetchone()
            if not row:
                return jsonify({"error": "Record not found."}), 404
            records = [serialize_record(conn, row)]
        else:
            rows = conn.execute("SELECT * FROM records ORDER BY updated_at DESC, id DESC;").fetchall()
            records = [serialize_record(conn, r) for r in rows]

    wb = Workbook()
    ws = wb.active
    ws.title = "CGPA Report"

    header_fill = PatternFill(start_color="1E3A8A", end_color="1E3A8A", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True, size=11)
    title_font = Font(bold=True, size=14, color="1E3A8A")

    ws.append([settings["institution_name"] + " — Student CGPA Report"])
    ws["A1"].font = title_font
    ws.append([f"Generated on: {datetime.now().strftime('%Y-%m-%d %H:%M')}"])
    ws.append([])

    headers = [
        "Student Name",
        "Register Number",
        "Semester",
        "Subject Name",
        "Credits",
        "Grade",
        "Grade Point",
        "Semester GPA",
        "Cumulative CGPA",
    ]
    ws.append(headers)
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=4, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center")

    for rec in records:
        for subj in rec["subjects"]:
            ws.append(
                [
                    rec["student_name"],
                    rec["register_number"],
                    rec["semester"],
                    subj["subject_name"],
                    subj["credits"],
                    subj["grade"],
                    subj["grade_point"],
                    rec["gpa"],
                    rec["cgpa"],
                ]
            )

    for col in ws.columns:
        max_len = max((len(str(cell.value or "")) for cell in col), default=12)
        ws.column_dimensions[col[0].column_letter].width = min(max_len + 4, 36)

    output = io.BytesIO()
    wb.save(output)
    output.seek(0)
    filename = f"cgpa_report_{record_id}.xlsx" if record_id else "cgpa_history_report.xlsx"
    return send_file(
        output,
        as_attachment=True,
        download_name=filename,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


@app.route("/api/export/pdf", methods=["GET"])
def export_pdf():
    record_id = request.args.get("id", type=int)
    with get_db() as conn:
        settings = get_settings_dict(conn)
        if record_id:
            row = conn.execute("SELECT * FROM records WHERE id = ?;", (record_id,)).fetchone()
            if not row:
                return jsonify({"error": "Record not found."}), 404
            records = [serialize_record(conn, row)]
        else:
            rows = conn.execute("SELECT * FROM records ORDER BY updated_at DESC, id DESC;").fetchall()
            records = [serialize_record(conn, r) for r in rows]

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, rightMargin=16 * mm, leftMargin=16 * mm, topMargin=16 * mm, bottomMargin=16 * mm)
    styles = getSampleStyleSheet()
    elements = [
        Paragraph(f"<b>{settings['institution_name']}</b>", styles["Title"]),
        Paragraph(f"Student CGPA Report • Generated {datetime.now().strftime('%Y-%m-%d %H:%M')}", styles["Normal"]),
        Spacer(1, 10),
    ]

    if not records:
        elements.append(Paragraph("No student records found.", styles["Normal"]))
    else:
        for rec in records:
            elements.append(
                Paragraph(
                    f"<b>{rec['student_name']}</b> ({rec['register_number']}) — {rec['semester']} | "
                    f"<b>GPA: {rec['gpa']:.2f}</b> | <b>CGPA: {rec['cgpa']:.2f}</b> | Credits: {rec['total_credits']}",
                    styles["Heading3"],
                )
            )
            table_data = [["Subject Name", "Credits", "Grade", "Grade Point"]]
            for s in rec["subjects"]:
                table_data.append([s["subject_name"], str(s["credits"]), s["grade"], str(s["grade_point"])])

            tbl = Table(table_data, colWidths=[85 * mm, 25 * mm, 25 * mm, 30 * mm])
            tbl.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E3A8A")),
                        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                        ("ALIGN", (1, 0), (-1, -1), "CENTER"),
                        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                        ("TOPPADDING", (0, 0), (-1, -1), 6),
                    ]
                )
            )
            elements.append(tbl)
            elements.append(Spacer(1, 14))

    doc.build(elements)
    buffer.seek(0)
    filename = f"cgpa_report_{record_id}.pdf" if record_id else "cgpa_history_report.pdf"
    return send_file(buffer, as_attachment=True, download_name=filename, mimetype="application/pdf")


if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=5000)

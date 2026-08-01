from flask import Blueprint, render_template, session, redirect, request
import sqlite3
from datetime import datetime
import csv
import os
from utils.email_service import send_email

hospital_bp = Blueprint("hospital", __name__)
DATABASE = "database/blood_supply.db"


# -------------------------------------------------
# DB CONNECTION
# -------------------------------------------------
def get_db():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn


# -------------------------------------------------
# LOAD OPERATION REQUIRED UNITS FROM CSV
# -------------------------------------------------
def get_required_units_from_csv(surgery_name):

    file_path = os.path.join("ml_model", "operation_units.csv")

    try:
        with open(file_path, newline="") as csvfile:
            reader = csv.DictReader(csvfile)

            for row in reader:
                if row["surgery_name"].strip().lower() == surgery_name.strip().lower():
                    return int(row["required_units"])

    except Exception as e:
        print("CSV Error:", e)

    return 0


# =================================================
# HOSPITAL DASHBOARD
# =================================================
@hospital_bp.route("/hospital/dashboard", methods=["GET", "POST"])
def hospital_dashboard():

    if "user_id" not in session or session["role"] != "hospital":
        return redirect("/login")

    db = get_db()
    cursor = db.cursor()

    cursor.execute("SELECT * FROM users WHERE id=?", (session["user_id"],))
    user = cursor.fetchone()

    cursor.execute("SELECT * FROM hospitals WHERE user_id=?", (session["user_id"],))
    hospital = cursor.fetchone()

    if not hospital:
        cursor.execute("""
            INSERT INTO hospitals (user_id, hospital_name, location, contact)
            VALUES (?, ?, ?, ?)
        """, (
            session["user_id"],
            user["name"],
            "Not Updated",
            "Not Updated"
        ))
        db.commit()

        cursor.execute("SELECT * FROM hospitals WHERE user_id=?", (session["user_id"],))
        hospital = cursor.fetchone()

    # =================================================
    # HANDLE POST
    # =================================================
    # =================================================
    # HANDLE POST
    # =================================================
    if request.method == "POST":

        form_type = request.form.get("form_type")

        # ---------------- PROFILE UPDATE ----------------
        if form_type == "update_profile":

            cursor.execute("""
                UPDATE users
                SET name=?, email=?, password=?
                WHERE id=?
            """, (
                request.form["name"],
                request.form["email"],
                request.form["password"],
                session["user_id"]
            ))

            cursor.execute("""
                UPDATE hospitals
                SET hospital_name=?, location=?, contact=?
                WHERE user_id=?
            """, (
                request.form["name"],
                request.form["location"],
                request.form["phone"],
                session["user_id"]
            ))

            db.commit()
            return redirect("/hospital/dashboard")


        # ---------------- ADD SURGERY ----------------
        if form_type == "add_surgery":

            required_units = get_required_units_from_csv(
                request.form["surgery_name"]
            )

            cursor.execute("""
                INSERT INTO surgeries
                (hospital_id, patient_name, surgery_name,
                surgery_date, blood_group, required_units, status)
                VALUES (?, ?, ?, ?, ?, ?, 'Scheduled')
            """, (
                hospital["hospital_id"],
                request.form["patient_name"],
                request.form["surgery_name"],
                request.form["surgery_date"],
                request.form["surgery_blood_group"],
                required_units
            ))

            db.commit()
            return redirect("/hospital/dashboard")


        # ---------------- ADD STOCK ----------------
        if form_type == "add_stock":

            cursor.execute("""
                INSERT INTO hospital_stock
                (hospital_id, blood_group, units, received_date)
                VALUES (?, ?, ?, DATE('now'))
            """, (
                hospital["hospital_id"],
                request.form["stock_blood_group"],
                request.form["stock_units"]
            ))

            db.commit()
            return redirect("/hospital/dashboard")


        # ---------------- HOSPITAL REQUEST BLOOD ----------------
        if form_type == "blood_request":

            cursor.execute("""
                INSERT INTO hospital_requests
                (hospital_id, blood_group, units, request_date, status)
                VALUES (?, ?, ?, DATE('now'), 'Pending')
            """, (
                hospital["hospital_id"],
                request.form["blood_group"],
                request.form["units"]
            ))

            # Notify Eligible Donors
            cursor.execute("""
                SELECT u.email, u.name
                FROM donors d
                JOIN users u ON d.user_id = u.id
                WHERE d.blood_group=?
            """, (request.form["blood_group"],))

            donors_list = cursor.fetchall()

            for donor in donors_list:
                subject = "🩸 Blood Required Urgently"
                body = f"""
    Dear {donor['name']},

    Hospital {hospital['hospital_name']} requires
    {request.form['units']} units of {request.form['blood_group']} blood.

    Please donate if eligible.

    AI Blood Supply System
    """
                send_email(donor["email"], subject, body)

            db.commit()
            return redirect("/hospital/dashboard")


    # =================================================
    # AUTO UPDATE SURGERY STATUS
    # =================================================
    today = datetime.now().date()

    cursor.execute("""
        SELECT * FROM surgeries
        WHERE hospital_id=?
    """, (hospital["hospital_id"],))

    all_surgeries = cursor.fetchall()

    for s in all_surgeries:

        surgery_date = datetime.strptime(
            s["surgery_date"], "%Y-%m-%d"
        ).date()

        if surgery_date <= today and s["status"] == "Scheduled":

            blood_group = s["blood_group"]
            required_units = s["required_units"]

            cursor.execute("""
                SELECT SUM(units) as total
                FROM hospital_stock
                WHERE hospital_id=? AND blood_group=?
            """, (hospital["hospital_id"], blood_group))

            result = cursor.fetchone()
            available = result["total"] if result["total"] else 0

            if available >= required_units:

                cursor.execute("""
                    INSERT INTO hospital_stock
                    (hospital_id, blood_group, units, received_date)
                    VALUES (?, ?, ?, ?)
                """, (
                    hospital["hospital_id"],
                    blood_group,
                    -required_units,
                    today
                ))

                cursor.execute("""
                    UPDATE surgeries
                    SET status='Completed'
                    WHERE surgery_id=?
                """, (s["surgery_id"],))

            else:

                cursor.execute("""
                    UPDATE surgeries
                    SET status='Failed'
                    WHERE surgery_id=?
                """, (s["surgery_id"],))

                message = f"Emergency! {blood_group} blood required for surgery: {s['surgery_name']} (Patient: {s['patient_name']})"

                cursor.execute("""
                    INSERT INTO alerts (blood_group, message, created_at, status)
                    VALUES (?, ?, ?, 'Active')
                """, (
                    blood_group,
                    message,
                    today
                ))

                cursor.execute("""
                    SELECT u.email, u.name
                    FROM donors d
                    JOIN users u ON d.user_id = u.id
                    WHERE d.blood_group=?
                """, (blood_group,))

                donors_list = cursor.fetchall()

                for donor in donors_list:
                    subject = "🚨 Emergency Blood Required"
                    body = f"""
Dear {donor['name']},

Urgent blood requirement for:

Patient: {s['patient_name']}
Surgery: {s['surgery_name']}
Blood Group: {blood_group}
Required Units: {required_units}

Please donate if eligible.

AI Blood Supply System
"""
                    send_email(donor["email"], subject, body)

                subject = "⚠ Surgery Failed Due To Blood Shortage"
                body = f"""
Dear {user['name']},

Surgery failed due to insufficient blood.

Patient: {s['patient_name']}
Blood Group: {blood_group}
Required Units: {required_units}

Emergency alert has been created.

AI Blood Supply System
"""
                send_email(user["email"], subject, body)

    # =================================================
    # 🔄 AUTO RETRY FAILED SURGERIES
    # =================================================
    cursor.execute("""
        SELECT * FROM surgeries
        WHERE hospital_id=? AND status='Failed'
    """, (hospital["hospital_id"],))

    failed_surgeries = cursor.fetchall()

    for s in failed_surgeries:

        blood_group = s["blood_group"]
        required_units = s["required_units"]

        cursor.execute("""
            SELECT SUM(units) as total
            FROM hospital_stock
            WHERE hospital_id=? AND blood_group=?
        """, (hospital["hospital_id"], blood_group))

        result = cursor.fetchone()
        available = result["total"] if result["total"] else 0

        if available >= required_units:

            cursor.execute("""
                UPDATE surgeries
                SET status='Scheduled'
                WHERE surgery_id=?
            """, (s["surgery_id"],))

            cursor.execute("""
                UPDATE alerts
                SET status='Resolved'
                WHERE blood_group=? AND status='Active'
            """, (blood_group,))

    # =================================================
    # 🏕 FETCH ACTIVE BLOOD CAMPS (LOCATION BASED)
    # =================================================
    cursor.execute("""
        SELECT camp_area, camp_date, camp_time
        FROM blood_camps
        WHERE status='Active'
        AND camp_area=?
        AND camp_date >= ?
        ORDER BY camp_date ASC
    """, (hospital["location"], today))

    active_camps = cursor.fetchall()

    # =================================================
    # DISPLAY SURGERIES
    # =================================================
    cursor.execute("""
        SELECT * FROM surgeries
        WHERE hospital_id=?
        ORDER BY surgery_date ASC
    """, (hospital["hospital_id"],))

    surgeries = cursor.fetchall()


    # =================================================
    # 📦 FETCH HOSPITAL BLOOD STOCK FOR DISPLAY
    # =================================================
    cursor.execute("""
        SELECT blood_group, SUM(units) as total_units
        FROM hospital_stock
        WHERE hospital_id=?
        GROUP BY blood_group
    """, (hospital["hospital_id"],))

    stock = cursor.fetchall()
    
    # =================================================
    # 📜 FETCH HOSPITAL REQUEST HISTORY
    # =================================================
    cursor.execute("""
        SELECT request_date, blood_group, units, status
        FROM hospital_requests
        WHERE hospital_id=?
        ORDER BY request_id DESC
    """, (hospital["hospital_id"],))

    requests = cursor.fetchall()




    # =================================================
    # 🧠 SMART UPCOMING SURGERY ALLOCATION ENGINE
    # =================================================

    today = datetime.now().date()

    # Get live hospital stock
    cursor.execute("""
        SELECT blood_group, SUM(units) as total_units
        FROM hospital_stock
        WHERE hospital_id=?
        GROUP BY blood_group
    """, (hospital["hospital_id"],))

    stock_data = cursor.fetchall()

    stock_map = {}
    for s in stock_data:
        stock_map[s["blood_group"]] = s["total_units"] if s["total_units"] else 0

    # Fetch only future surgeries
    cursor.execute("""
        SELECT * FROM surgeries
        WHERE hospital_id=? AND surgery_date >= ?
        ORDER BY surgery_date ASC
    """, (hospital["hospital_id"], today))

    future_surgeries = cursor.fetchall()

    virtual_stock = stock_map.copy()
    updated_surgeries = []

    for s in future_surgeries:

        blood_group = s["blood_group"]
        required = s["required_units"]
        available = virtual_stock.get(blood_group, 0)

        if available >= required:
            status_message = "🟢 Ready"
            virtual_stock[blood_group] -= required
        else:
            shortage = required - available
            status_message = f"🔴 Need {shortage} more units"
            virtual_stock[blood_group] = 0

        updated_surgeries.append({
            "patient_name": s["patient_name"],
            "surgery_name": s["surgery_name"],
            "surgery_date": s["surgery_date"],
            "blood_group": blood_group,
            "required_units": required,
            "status_message": status_message
        })

    db.commit()
    db.close()

    return render_template(
        "hospital/hospital_dashboard.html",
        hospital=hospital,
        user=user,
        stock=stock,
        surgeries=updated_surgeries,
        active_camps=active_camps,
        requests=requests
    )
from flask import Blueprint, render_template, session, redirect, request, send_file
import sqlite3
from datetime import datetime, timedelta
from utils.email_service import send_email
from fpdf import FPDF
import os

donor_bp = Blueprint("donor", __name__)
DATABASE = "database/blood_supply.db"

def get_db():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn


# -------------------------------------------------
# DONOR DASHBOARD
# -------------------------------------------------
@donor_bp.route("/donor/dashboard", methods=["GET", "POST"])
def donor_dashboard():

    if "user_id" not in session:
        return redirect("/login")

    db = get_db()
    cur = db.cursor()

    # ===============================
    # SAVE / UPDATE PROFILE
    # ===============================
    if request.method == "POST":

        name = request.form["name"]
        age = request.form["age"]
        weight = request.form["weight"]
        phone = request.form["phone"]
        place = request.form["place"]
        blood_group = request.form["blood_group"]

        cur.execute("""
            UPDATE users
            SET name=?
            WHERE id=?
        """, (name, session["user_id"]))

        cur.execute("SELECT * FROM donors WHERE user_id=?",
                    (session["user_id"],))
        existing = cur.fetchone()

        if existing:
            cur.execute("""
                UPDATE donors
                SET blood_group=?, age=?, weight=?, phone=?, place=?
                WHERE user_id=?
            """, (blood_group, age, weight, phone, place,
                  session["user_id"]))
        else:
            cur.execute("""
                INSERT INTO donors
                (user_id, blood_group, age, weight, phone, place, last_donation_date)
                VALUES (?, ?, ?, ?, ?, ?, NULL)
            """, (session["user_id"], blood_group, age,
                  weight, phone, place))

        db.commit()

    # ===============================
    # FETCH DONOR
    # ===============================
    cur.execute("SELECT * FROM donors WHERE user_id=?",
                (session["user_id"],))
    donor = cur.fetchone()

    cur.execute("SELECT * FROM users WHERE id=?",
                (session["user_id"],))
    user = cur.fetchone()

    # ===============================
    # ELIGIBILITY
    # ===============================
    eligible = True
    next_date = None

    if donor and donor["last_donation_date"]:
        last = datetime.strptime(
            donor["last_donation_date"], "%Y-%m-%d")
        next_date = last + timedelta(days=90)
        if datetime.today() < next_date:
            eligible = False

    # ===============================
    # DONATION HISTORY
    # ===============================
    history = []
    if donor:
        cur.execute("""
            SELECT donation_id, donation_date, blood_group, units
            FROM donations
            WHERE donor_id=?
            ORDER BY donation_date DESC
        """, (donor["donor_id"],))
        history = cur.fetchall()

    total_donations = len(history)
    
    # ===============================
    # LATEST DONATION REQUEST STATUS
    # ===============================
    request_status = None
    request_date = None

    if donor:
        cur.execute("""
            SELECT status, request_date
            FROM donation_requests
            WHERE donor_id=?
            ORDER BY request_id DESC
            LIMIT 1
        """, (donor["donor_id"],))

        latest_request = cur.fetchone()

        if latest_request:
            request_status = latest_request["status"]
            request_date = latest_request["request_date"]







    # ===============================
    # DONATION REQUEST HISTORY
    # ===============================
    request_history = []

    if donor:
        cur.execute("""
            SELECT request_date, blood_group, status
            FROM donation_requests
            WHERE donor_id=?
            ORDER BY request_id DESC
        """, (donor["donor_id"],))

        request_history = cur.fetchall()




    # ===============================
    # HOSPITAL NOTIFICATIONS
    # ===============================
    notifications = []

    if donor:
        cur.execute("""
    SELECT dn.notification_id,
           hr.blood_group,
           hr.units,
           h.hospital_name
    FROM donor_notifications dn
    JOIN hospital_requests hr 
        ON dn.hospital_request_id = hr.request_id
    JOIN hospitals h 
        ON hr.hospital_id = h.hospital_id
    WHERE dn.donor_id=? AND dn.status='Pending'
""", (donor["donor_id"],))

        notifications = cur.fetchall()

    # ===============================
    # ALERTS
    # ===============================
    alerts = []
    if donor:
        cur.execute("""
            SELECT message FROM alerts
            WHERE status='Active'
            AND blood_group=?
        """, (donor["blood_group"],))
        alerts = cur.fetchall()
    

    # ===============================
    # FETCH ACTIVE BLOOD CAMPS (Location Based)
    # ===============================

    active_camps = []

    if donor:
        today = datetime.now().date()

        cur.execute("""
            SELECT camp_area, camp_date, camp_time
            FROM blood_camps
            WHERE status IN ('Scheduled','Active')
            AND camp_area=?
            AND camp_date >= ?
            ORDER BY camp_date ASC
        """, (donor["place"], today))

        active_camps = cur.fetchall()




    db.close()

    return render_template(
        "donor/donor_dashboard.html",
        donor=donor,
        user=user,
        eligible=eligible,
        next_date=next_date,
        history=history,
        alerts=alerts,
        request_status=request_status,
        request_date=request_date,
        request_history=request_history,
        notifications=notifications,
        total_donations=total_donations,
        active_camps=active_camps
    )

# -------------------------------------------------
# REQUEST DONATION (Manual Request)
# -------------------------------------------------
@donor_bp.route("/donor/request", methods=["POST"])
def donor_request():

    if "user_id" not in session:
        return redirect("/login")

    db = get_db()
    cur = db.cursor()

    cur.execute("""
        SELECT donor_id, blood_group
        FROM donors
        WHERE user_id=?
    """, (session["user_id"],))
    donor = cur.fetchone()

    if donor:

        today = datetime.now().date()

        # Prevent duplicate pending request
        cur.execute("""
            SELECT * FROM donation_requests
            WHERE donor_id=? AND status='Pending'
        """, (donor["donor_id"],))

        existing = cur.fetchone()

        if not existing:
            cur.execute("""
                INSERT INTO donation_requests
                (donor_id, blood_group, request_date, status)
                VALUES (?, ?, ?, 'Pending')
            """, (
                donor["donor_id"],
                donor["blood_group"],
                today
            ))

            db.commit()

    db.close()
    return redirect("/donor/dashboard")




# -------------------------------------------------
# DIRECT DONATE TO HOSPITAL
# -------------------------------------------------
@donor_bp.route("/donor/donate/<int:notification_id>")
def donate_to_hospital(notification_id):

    if "user_id" not in session:
        return redirect("/login")

    db = get_db()
    cur = db.cursor()

    cur.execute("""
        SELECT * FROM donor_notifications
        WHERE notification_id=? AND status='Pending'
    """, (notification_id,))
    notification = cur.fetchone()

    if notification:

        donor_id = notification["donor_id"]
        request_id = notification["hospital_request_id"]
        cur.execute("""
            SELECT blood_group FROM hospital_requests
            WHERE request_id=?
        """, (request_id,))
        req = cur.fetchone()
        blood_group = req["blood_group"]
        today = datetime.now().date()

        # Get hospital id
        cur.execute("""
            SELECT hospital_id FROM hospital_requests
            WHERE request_id=?
        """, (request_id,))
        hospital = cur.fetchone()

        if hospital:

            # 1️⃣ Add 1 unit to hospital stock
            cur.execute("""
                INSERT INTO hospital_stock
                (hospital_id, blood_group, units, received_date)
                VALUES (?, ?, 1, ?)
            """, (hospital["hospital_id"], blood_group, today))

            # 2️⃣ Add to donation history
            cur.execute("""
                INSERT INTO donations
                (donor_id, donation_date, blood_group, units)
                VALUES (?, ?, ?, 1)
            """, (donor_id, today, blood_group))

            # 3️⃣ Update donor last donation
            cur.execute("""
                UPDATE donors
                SET last_donation_date=?
                WHERE donor_id=?
            """, (today, donor_id))

            # 4️⃣ Reduce hospital required units
            cur.execute("""
                UPDATE hospital_requests
                SET units = units - 1
                WHERE request_id=?
            """, (request_id,))

            # 5️⃣ Auto complete request
            cur.execute("""
                UPDATE hospital_requests
                SET status='Completed'
                WHERE request_id=? AND units<=0
            """, (request_id,))

            # 6️⃣ Mark notification donated
            cur.execute("""
                UPDATE donor_notifications
                SET status='Donated'
                WHERE notification_id=?
            """, (notification_id,))

            # 7️⃣ Email hospital
            cur.execute("""
                SELECT u.email, u.name
                FROM hospitals h
                JOIN users u ON h.user_id = u.id
                WHERE h.hospital_id=?
            """, (hospital["hospital_id"],))
            hospital_info = cur.fetchone()

            if hospital_info:
                subject = "Blood Donation Received ❤️"
                body = f"""
Dear {hospital_info['name']},

1 unit of {blood_group} blood has been donated successfully.

Date: {today}

AI Blood Supply System
"""
                send_email(hospital_info["email"], subject, body)

        db.commit()

    db.close()
    return redirect("/donor/dashboard")


# -------------------------------------------------
# DOWNLOAD CERTIFICATE
# -------------------------------------------------
@donor_bp.route("/donor/certificate/<int:donation_id>")
def download_certificate(donation_id):

    if "user_id" not in session:
        return redirect("/login")

    db = get_db()
    cur = db.cursor()

    cur.execute("""
        SELECT d.donation_date, d.blood_group, u.name
        FROM donations d
        JOIN donors dn ON d.donor_id = dn.donor_id
        JOIN users u ON dn.user_id = u.id
        WHERE d.donation_id=?
    """, (donation_id,))

    data = cur.fetchone()
    db.close()

    if not data:
        return "Invalid Donation ID"

    file_path = f"certificate_{donation_id}.pdf"

    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Arial", "B", 16)
    pdf.cell(0, 10, "Blood Donation Certificate", ln=True, align="C")
    pdf.ln(20)
    pdf.set_font("Arial", "", 14)

    pdf.cell(0, 10, f"Donor Name: {data['name']}", ln=True)
    pdf.cell(0, 10, f"Blood Group: {data['blood_group']}", ln=True)
    pdf.cell(0, 10, f"Donation Date: {data['donation_date']}", ln=True)
    pdf.ln(10)
    pdf.cell(0, 10, "Thank you for saving lives!", ln=True)

    pdf.output(file_path)

    return send_file(file_path, as_attachment=True)
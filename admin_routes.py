from flask import Blueprint, render_template, session, redirect, request
import sqlite3
import csv
import os
from ml_model.predict import predict_demand
from datetime import datetime
from utils.email_service import send_email

admin_bp = Blueprint("admin", __name__)

DATABASE = "database/blood_supply.db"

def get_db():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn


# =================================================
# BLOOD CAMP AI RECOMMENDATION
# =================================================
def get_camp_recommendations(season):
    file_path = os.path.join("ml_model", "blood_camp_recommendation.csv")
    places = []

    try:
        with open(file_path, newline="") as csvfile:
            reader = csv.DictReader(csvfile)
            for row in reader:
                if row["season"].lower() == season.lower():
                    places.append(row["district"])
    except:
        pass

    return places[:3]


# =================================================
# ADMIN DASHBOARD
# =================================================
@admin_bp.route("/admin/dashboard", methods=["GET", "POST"])
def admin_dashboard():

    if "user_id" not in session or session["role"] != "admin":
        return redirect("/login")

    db = get_db()
    cur = db.cursor()

    prediction = None
    recommended_places = None

    # =================================================
    # HANDLE POST
    # =================================================
    if request.method == "POST":

        form_type = request.form.get("form_type")

        # -------------------------------
        # AI BLOOD DEMAND PREDICTION
        # -------------------------------
        if form_type == "predict_blood":

            blood_group = request.form["blood_group"]
            season = request.form["season"]

            prediction = predict_demand(blood_group, season)

            cur.execute("""
                INSERT INTO predictions (prediction_date, blood_group, predicted_units, season)
                VALUES (?,?,?,?)
            """, (datetime.now().date(), blood_group, prediction, season))

            db.commit()

            # SHORTAGE CHECK
            cur.execute("""
                SELECT units FROM blood_stock
                WHERE blood_group=?
            """, (blood_group,))
            stock_data = cur.fetchone()

            if stock_data and stock_data["units"] < prediction:

                cur.execute("""
                    SELECT * FROM alerts
                    WHERE blood_group=? AND status='Active'
                """, (blood_group,))
                existing_alert = cur.fetchone()

                if not existing_alert:

                    message = f"Emergency! {blood_group} blood shortage. Required: {prediction}, Available: {stock_data['units']}"

                    cur.execute("""
                        INSERT INTO alerts (blood_group, message, created_at, status)
                        VALUES (?, ?, ?, 'Active')
                    """, (blood_group, message, datetime.now().date()))

                    db.commit()

                    # Notify donors
                    cur.execute("""
                        SELECT d.donor_id, u.email, u.name
                        FROM donors d
                        JOIN users u ON d.user_id = u.id
                        WHERE d.blood_group=?
                    """, (blood_group,))
                    donors_list = cur.fetchall()

                    for donor in donors_list:
                        send_email(
                            donor["email"],
                            "🚨 Emergency Blood Requirement",
                            f"""
Dear {donor['name']},

Urgent requirement for {blood_group} blood.

Required Units: {prediction}
Available Units: {stock_data['units']}

Please login and donate if eligible.

AI Blood Supply System
"""
                        )
                    

                    # Save alert so donor dashboard can show it
                    cur.execute("""
                        INSERT INTO donor_notifications
                        (donor_id, hospital_request_id, status)
                        VALUES (?, ?, 'Pending')
                    """, (donor["donor_id"], None))


        # -------------------------------
        # BLOOD CAMP AI PREDICTION
        # -------------------------------
        if form_type == "predict_camp":

            season = request.form["season"]
            recommended_places = get_camp_recommendations(season)

        # -------------------------------
        # SCHEDULE BLOOD CAMP
        # -------------------------------
        if form_type == "schedule_camp":

            season = request.form["season"]
            camp_area = request.form["camp_area"]
            camp_date = request.form["camp_date"]
            camp_time = request.form["camp_time"]

            recommended_places = get_camp_recommendations(season)

            cur.execute("""
                INSERT INTO blood_camps
                (season, recommended_places, camp_area, camp_date, camp_time, status)
                VALUES (?, ?, ?, ?, ?, 'Scheduled')
            """, (
                season,
                ",".join(recommended_places),
                camp_area,
                camp_date,
                camp_time
            ))

            db.commit()

            # Notify donors in area
            cur.execute("""
                SELECT u.email, u.name
                FROM donors d
                JOIN users u ON d.user_id = u.id
                WHERE d.place=?
            """, (camp_area,))
            donors = cur.fetchall()

            for donor in donors:
                send_email(
                    donor["email"],
                    "Blood Donation Camp Scheduled",
                    f"""
Dear {donor['name']},

Blood Camp Scheduled:

Location: {camp_area}
Date: {camp_date}
Time: {camp_time}

Please participate if eligible.

AI Blood Supply System
"""
                )

            # Notify hospitals in area
            cur.execute("""
                SELECT u.email, u.name
                FROM hospitals h
                JOIN users u ON h.user_id = u.id
                WHERE h.location=?
            """, (camp_area,))
            hospitals = cur.fetchall()

            for hospital in hospitals:
                send_email(
                    hospital["email"],
                    "Blood Camp Scheduled In Your Area",
                    f"""
Dear {hospital['name']},

Blood Camp Scheduled:

Location: {camp_area}
Date: {camp_date}
Time: {camp_time}

AI Blood Supply System
"""
                )

            return redirect("/admin/dashboard")

    # =================================================
    # AUTO EXPIRE OLD CAMPS
    # =================================================
    cur.execute("""
        UPDATE blood_camps
        SET status='Completed'
        WHERE camp_date < DATE('now')
    """)
    db.commit()

    # Active Camps
    cur.execute("""
        SELECT * FROM blood_camps
        WHERE status='Scheduled'
        ORDER BY camp_date ASC
    """)
    active_camps = cur.fetchall()

    # Camp History
    cur.execute("""
        SELECT * FROM blood_camps
        WHERE status='Completed'
        ORDER BY camp_date DESC
    """)
    camp_history = cur.fetchall()

    # -------------------------------
    # BLOOD STOCK
    # -------------------------------
    cur.execute("SELECT blood_group, units FROM blood_stock")
    stock = cur.fetchall()

    # -------------------------------
    # PREDICTION HISTORY
    # -------------------------------
    cur.execute("""
        SELECT prediction_date, blood_group, predicted_units, season
        FROM predictions
        ORDER BY prediction_date DESC
    """)
    history = cur.fetchall()

    # -------------------------------
    # PENDING DONATION REQUESTS
    # -------------------------------
    cur.execute("""
        SELECT dr.request_id,
               u.name,
               d.blood_group,
               dr.request_date,
               dr.status
        FROM donation_requests dr
        JOIN donors d ON dr.donor_id = d.donor_id
        JOIN users u ON d.user_id = u.id
        WHERE dr.status='Pending'
        ORDER BY dr.request_id DESC
    """)
    pending_requests = cur.fetchall()

    # -------------------------------
    # PENDING HOSPITAL REQUESTS
    # -------------------------------
    cur.execute("""
        SELECT hr.request_id,
            COALESCE(h.hospital_name, 'Unknown Hospital') as hospital_name,
            hr.blood_group,
            hr.units,
            hr.request_date,
            hr.status
        FROM hospital_requests hr
        LEFT JOIN hospitals h ON hr.hospital_id = h.hospital_id
        WHERE hr.status='Pending'
        ORDER BY hr.request_id DESC
    """)
    hospital_requests = cur.fetchall()
    
    # ==========================================
    # AUTO LOW STOCK ALERT (Stock < 2)
    # ==========================================
    cur.execute("SELECT blood_group, units FROM blood_stock")
    all_stock = cur.fetchall()

    for item in all_stock:
        if item["units"] < 2:

            blood_group = item["blood_group"]

            # Check if alert already exists
            cur.execute("""
                SELECT * FROM alerts
                WHERE blood_group=? AND status='Active'
            """, (blood_group,))
            existing = cur.fetchone()

            if not existing:

                message = f"🚨 Critical Low Stock: {blood_group} blood is below 2 units!"

                cur.execute("""
                    INSERT INTO alerts (blood_group, message, created_at, status)
                    VALUES (?, ?, DATE('now'), 'Active')
                """, (blood_group, message))

                # Send email to eligible donors only
                cur.execute("""
                    SELECT d.donor_id, u.email, u.name, d.last_donation_date
                    FROM donors d
                    JOIN users u ON d.user_id = u.id
                    WHERE d.blood_group=?
                """, (blood_group,))
                donors = cur.fetchall()

                from datetime import timedelta

                for donor in donors:
                    eligible = True
                    if donor["last_donation_date"]:
                        last = datetime.strptime(donor["last_donation_date"], "%Y-%m-%d")
                        if datetime.today() < last + timedelta(days=90):
                            eligible = False

                    if eligible:
                        send_email(
                            donor["email"],
                            "🚨 Emergency Blood Needed",
                            f"""
    Dear {donor['name']},

    Your blood group {blood_group} is critically low.

    Please donate if eligible.

    AI Blood Supply System
    """
                        )

                db.commit()

    # ==========================================
    # DONOR LIST WITH ELIGIBILITY STATUS
    # ==========================================
    cur.execute("""
        SELECT d.donor_id, u.name, d.blood_group, d.place, d.last_donation_date
        FROM donors d
        JOIN users u ON d.user_id = u.id
    """)
    donor_list = cur.fetchall()

    donor_details = []

    from datetime import timedelta

    for donor in donor_list:
        status = "Eligible"

        if donor["last_donation_date"]:
            last = datetime.strptime(donor["last_donation_date"], "%Y-%m-%d")
            next_date = last + timedelta(days=90)

            if datetime.today() < next_date:
                days_left = (next_date - datetime.today()).days
                status = f"{days_left} days to go"

        donor_details.append({
            "name": donor["name"],
            "blood_group": donor["blood_group"],
            "place": donor["place"],
            "status": status
        })

    # ==========================================
    # HOSPITAL LIST WITH STOCK
    # ==========================================
    cur.execute("""
        SELECT h.hospital_id, h.hospital_name
        FROM hospitals h
    """)
    hospitals = cur.fetchall()

    hospital_data = []

    for hospital in hospitals:

        cur.execute("""
            SELECT blood_group, SUM(units) as total_units
            FROM hospital_stock
            WHERE hospital_id=?
            GROUP BY blood_group
        """, (hospital["hospital_id"],))

        stock_data = cur.fetchall()

        hospital_data.append({
            "hospital_name": hospital["hospital_name"],
            "stock": stock_data
        })



    db.close()


    return render_template(
        "bloodbank/admin_dashboard.html",
        stock=stock,
        prediction=prediction,
        history=history,
        hospital_data=hospital_data,
        donor_details=donor_details,
        hospital_requests=hospital_requests,
        pending_requests=pending_requests,
        recommended_places=recommended_places,
        active_camps=active_camps,
        camp_history=camp_history
    )


# =================================================
# APPROVE HOSPITAL BLOOD REQUEST
# =================================================
@admin_bp.route("/admin/approve_hospital/<int:request_id>")
def approve_hospital(request_id):

    if "user_id" not in session or session["role"] != "admin":
        return redirect("/login")

    db = get_db()
    cur = db.cursor()

    # Get request
    cur.execute("""
        SELECT * FROM hospital_requests
        WHERE request_id=?
    """, (request_id,))
    request_data = cur.fetchone()

    if not request_data:
        db.close()
        return redirect("/admin/dashboard")

    blood_group = request_data["blood_group"]
    units = request_data["units"]
    hospital_id = request_data["hospital_id"]

    # Check blood bank stock
    cur.execute("""
        SELECT units FROM blood_stock
        WHERE blood_group=?
    """, (blood_group,))
    stock = cur.fetchone()

    if stock and stock["units"] >= units:

        # 1️⃣ Reduce blood bank stock
        cur.execute("""
            UPDATE blood_stock
            SET units = units - ?
            WHERE blood_group=?
        """, (units, blood_group))

        # 2️⃣ Add to hospital stock
        cur.execute("""
            INSERT INTO hospital_stock
            (hospital_id, blood_group, units, received_date)
            VALUES (?, ?, ?, DATE('now'))
        """, (hospital_id, blood_group, units))

        # 3️⃣ Update status
        cur.execute("""
            UPDATE hospital_requests
            SET status='Approved'
            WHERE request_id=?
        """, (request_id,))

        db.commit()
    else:
        cur.execute("""
            UPDATE hospital_requests
            SET status='Rejected'
            WHERE request_id=?
        """, (request_id,))
        db.commit()
        print("❌ Not enough blood in blood bank")
    
    db.close()
    return redirect("/admin/dashboard")





# =================================================
# APPROVE DONATION REQUEST
# =================================================
@admin_bp.route("/admin/approve/<int:request_id>")
def approve_donation(request_id):

    if "user_id" not in session or session["role"] != "admin":
        return redirect("/login")

    db = get_db()
    cur = db.cursor()

    # Get request details
    cur.execute("""
        SELECT * FROM donation_requests
        WHERE request_id=?
    """, (request_id,))
    request_data = cur.fetchone()

    if request_data:

        donor_id = request_data["donor_id"]
        blood_group = request_data["blood_group"]

        today = datetime.now().date()

        # 1️⃣ Add to blood bank stock
        cur.execute("""
            UPDATE blood_stock
            SET units = units + 1
            WHERE blood_group=?
        """, (blood_group,))

        # 2️⃣ Add to donation history
        cur.execute("""
            INSERT INTO donations
            (donor_id, donation_date, blood_group, units)
            VALUES (?, ?, ?, 1)
        """, (donor_id, today, blood_group))

        # 3️⃣ Update donor last donation date
        cur.execute("""
            UPDATE donors
            SET last_donation_date=?
            WHERE donor_id=?
        """, (today, donor_id))

        # 4️⃣ Update request status
        cur.execute("""
            UPDATE donation_requests
            SET status='Approved'
            WHERE request_id=?
        """, (request_id,))

        db.commit()

    db.close()
    return redirect("/admin/dashboard")

# =================================================
# REJECT DONATION REQUEST
# =================================================
@admin_bp.route("/admin/reject/<int:request_id>")
def reject_donation(request_id):

    if "user_id" not in session or session["role"] != "admin":
        return redirect("/login")

    db = get_db()
    cur = db.cursor()

    cur.execute("""
        UPDATE donation_requests
        SET status='Rejected'
        WHERE request_id=?
    """, (request_id,))

    db.commit()
    db.close()

    return redirect("/admin/dashboard")


# =================================================
# ADD BLOOD STOCK MANUALLY
# =================================================
@admin_bp.route("/admin/add_stock", methods=["POST"])
def add_stock():

    if "user_id" not in session or session["role"] != "admin":
        return redirect("/login")

    db = get_db()
    cur = db.cursor()

    blood_group = request.form["blood_group"]
    units = int(request.form["units"])

    # Check if blood group already exists
    cur.execute("""
        SELECT * FROM blood_stock
        WHERE blood_group=?
    """, (blood_group,))
    existing = cur.fetchone()

    if existing:
        # Update existing row
        cur.execute("""
            UPDATE blood_stock
            SET units = units + ?
            WHERE blood_group=?
        """, (units, blood_group))
    else:
        # Insert new row
        cur.execute("""
            INSERT INTO blood_stock (blood_group, units)
            VALUES (?, ?)
        """, (blood_group, units))

    db.commit()
    db.close()

    return redirect("/admin/dashboard")


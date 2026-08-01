from flask import Blueprint, render_template, request, redirect, session
import sqlite3

auth_bp = Blueprint("auth", __name__)

DATABASE = "database/blood_supply.db"

def get_db():
    return sqlite3.connect(DATABASE)

# ---------------- REGISTER ----------------
@auth_bp.route("/register", methods=["GET","POST"])
def register():
    if request.method == "POST":
        name = request.form["name"]
        email = request.form["email"]
        password = request.form["password"]
        role = request.form["role"]

        db = get_db()
        cursor = db.cursor()
        cursor.execute(
            "INSERT INTO users (name,email,password,role) VALUES (?, ?, ?, ?)",
            (name, email, password, role)
        )
        db.commit()
        db.close()

        return redirect("/login")

    return render_template("auth/register.html", hide_navbar=True)


# ---------------- LOGIN ----------------
@auth_bp.route("/login", methods=["GET","POST"])
def login():
    if request.method == "POST":
        email = request.form["email"]
        password = request.form["password"]

        db = get_db()
        cursor = db.cursor()
        cursor.execute(
            "SELECT id,role FROM users WHERE email=? AND password=?",
            (email,password)
        )
        user = cursor.fetchone()
        db.close()

        if user:
            session["user_id"] = user[0]
            session["role"] = user[1]

            if user[1] == "donor":
                return redirect("/donor/dashboard")
            elif user[1] == "hospital":
                return redirect("/hospital/dashboard")
            else:
                return redirect("/admin/dashboard")

    return render_template("auth/login.html", hide_navbar=True)


# ---------------- LOGOUT ----------------
@auth_bp.route("/logout")
def logout():
    session.clear()
    return redirect("/login")

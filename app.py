from flask import Flask, g
import sqlite3
from flask import Flask, redirect


# ---------------- APP INIT ----------------
app = Flask(__name__)
app.secret_key = "blood_supply_chain_secret"

DATABASE = "database/blood_supply.db"

# ---------------- DATABASE CONNECTION ----------------
def get_db():
    if 'db' not in g:
        g.db = sqlite3.connect(DATABASE)
        g.db.row_factory = sqlite3.Row
    return g.db

@app.teardown_appcontext
def close_db(error):
    db = g.pop('db', None)
    if db is not None:
        db.close()

# ---------------- REGISTER BLUEPRINTS ----------------
from routes.auth_routes import auth_bp
app.register_blueprint(auth_bp)

# ---------------- HOME ROUTE ----------------
@app.route("/")
def home():
    return redirect("/login")


#-----------register hospital route
from routes.hospital_routes import hospital_bp
app.register_blueprint(hospital_bp)

#donor_route
from routes.donor_routes import donor_bp
app.register_blueprint(donor_bp)


#register admin route 
from routes.admin_routes import admin_bp
app.register_blueprint(admin_bp)



# ---------------- RUN APP ----------------
if __name__ == "__main__":
    app.run(debug=True)

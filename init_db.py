import sqlite3

conn = sqlite3.connect("database/blood_supply.db")

with open("database/schema.sql", "r") as f:
    conn.executescript(f.read())

conn.commit()
conn.close()


import sqlite3

conn = sqlite3.connect("database/blood_supply.db")
cur = conn.cursor()

# Check if admin already exists
cur.execute("SELECT * FROM users WHERE role='admin'")
admin = cur.fetchone()

if not admin:
    cur.execute("""
        INSERT INTO users (name, email, password, role)
        VALUES (?, ?, ?, ?)
    """, ("Admin", "admin@gmail.com", "admin123", "admin"))
    conn.commit()
    print("Admin created successfully!")

conn.close()


print("✅ Database created successfully!")

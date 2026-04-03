import sqlite3
db = r"C:\Users\Berto\Videos\tes\data.db"
conn = sqlite3.connect(db)
c = conn.cursor()

print("=== PEKERJA ===")
pekerja = c.execute("SELECT * FROM pekerja").fetchall()
for p in pekerja:
    print(p)

print("\n=== ABSENSI ===")
absensi = c.execute("SELECT * FROM absensi").fetchall()
for a in absensi:
    print(a)

print("\n=== PROJECTS ===")
projects = c.execute("SELECT * FROM projects").fetchall()
for pr in projects:
    print(pr)

conn.close()

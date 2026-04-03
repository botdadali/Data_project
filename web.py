from flask import Flask, render_template, request, redirect, session, Response
import sqlite3, os
from datetime import datetime
from openpyxl import Workbook
from apscheduler.schedulers.background import BackgroundScheduler
import atexit

app = Flask(__name__)
app.secret_key = "secret123"

DB_NAME = r"C:\Users\Berto\Videos\tes\data.db"

print("DB:", os.path.abspath(DB_NAME))

# ===== AUTO-SYNC SCHEDULER =====
def auto_sync_data():
    """Scheduled background task setiap 15 menit"""
    global last_refresh
    try:
        # Cek koneksi DB
        conn = sqlite3.connect(DB_NAME)
        c = conn.cursor()
        c.execute("SELECT COUNT(*) FROM absensi")
        c.close()
        conn.close()
        last_refresh = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        print(f"[AUTO-SYNC] Data sync success at {last_refresh}")
    except Exception as e:
        print(f"[AUTO-SYNC] Error: {e}")

scheduler = BackgroundScheduler()
scheduler.add_job(func=auto_sync_data, trigger="interval", minutes=15)
scheduler.start()

atexit.register(lambda: scheduler.shutdown())

# ===== DATABASE =====
def query(sql, param=()):
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute(sql, param)
    data = c.fetchall()
    conn.close()
    return data

def execute(sql, param=()):
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute(sql, param)
    conn.commit()
    conn.close()

def is_admin():
    return session.get("role") == "admin"

def require_admin(f):
    from functools import wraps
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not session.get("login"):
            return redirect("/login")
        if not is_admin():
            return redirect("/?error=Akses hanya untuk admin")
        return f(*args, **kwargs)
    return decorated_function

# ===== INIT DB =====
def init_db():
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()

    c.execute("""CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE,
        password TEXT,
        role TEXT DEFAULT 'operator'
    )""")

    c.execute("CREATE TABLE IF NOT EXISTS projects (id INTEGER PRIMARY KEY, nama TEXT)")
    c.execute("CREATE TABLE IF NOT EXISTS pekerja (id INTEGER PRIMARY KEY AUTOINCREMENT, nama TEXT, gaji INTEGER)")
    c.execute("""
    CREATE TABLE IF NOT EXISTS absensi (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        pekerja TEXT,
        project TEXT,
        tanggal TEXT,
        jam_masuk TEXT,
        jam_pulang TEXT,
        keterangan TEXT
    )
    """)
    c.execute("""
    CREATE TABLE IF NOT EXISTS keuangan (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nama TEXT,
        jenis TEXT,
        jumlah INTEGER,
        tanggal TEXT
    )
    """)

    conn.commit()
    
    # Insert default users
    try:
        c.execute("INSERT INTO users (username, password, role) VALUES (?, ?, ?)", ("admin", "admin123", "admin"))
        c.execute("INSERT INTO users (username, password, role) VALUES (?, ?, ?)", ("operator", "operator123", "operator"))
        conn.commit()
    except:
        pass
    
    conn.close()

init_db()  # Jalankan saat startup

# ===== LOGIN =====
@app.route("/login", methods=["GET","POST"])
def login():
    error = request.args.get("error")
    if request.method == "POST":
        username = request.form.get("user", "")
        password = request.form.get("pw", "")
        
        user = query("SELECT * FROM users WHERE username=? AND password=?", (username, password))
        if user:
            session["login"] = True
            session["username"] = username
            session["role"] = user[0][3]  # role column
            return redirect("/")
        else:
            return redirect("/login?error=Username atau password salah")
    return render_template("login.html", error=error)

# ===== LOGOUT =====
@app.route("/logout")
def logout():
    session.clear()
    return redirect("/login")

# ===== THEME TOGGLE =====
@app.route("/theme/<string:mode>")
def toggle_theme(mode):
    if mode in ["light", "dark"]:
        session["theme"] = mode
    return redirect(request.referrer or "/")

last_refresh = None

# ===== DASHBOARD =====
@app.route("/")
def dashboard():
    global last_refresh
    if not session.get("login"):
        return redirect("/login")

    absensi = query("SELECT * FROM absensi")
    pekerja = query("SELECT * FROM pekerja")
    keuangan = query("SELECT * FROM keuangan")
    keuangan_per_project = query("SELECT nama AS project, jenis, SUM(jumlah) AS total FROM keuangan GROUP BY nama, jenis")
    keuangan_total_per_project = query("SELECT nama, SUM(jumlah) FROM keuangan GROUP BY nama")
    gaji_per_pekerja = query("SELECT p.nama, p.gaji, COUNT(a.id) as hari FROM pekerja p LEFT JOIN absensi a ON a.pekerja=p.nama GROUP BY p.nama, p.gaji")

    # Detail per project: total keuangan dan pekerja yang kerja
    project_details = []
    projects = query("SELECT DISTINCT nama FROM projects")
    for proj in projects:
        total_keuangan = query("SELECT SUM(jumlah) FROM keuangan WHERE nama=?", (proj[0],))[0][0] or 0
        pekerja_list = query("SELECT DISTINCT pekerja FROM absensi WHERE project=?", (proj[0],))
        pekerja_str = ", ".join([p[0] for p in pekerja_list])
        project_details.append((proj[0], total_keuangan, pekerja_str))

    return render_template("dashboard.html",
        absensi=absensi,
        pekerja=pekerja,
        keuangan=keuangan,
        keuangan_per_project=keuangan_per_project,
        project_details=project_details,
        keuangan_total_per_project=keuangan_total_per_project,
        gaji_per_pekerja=gaji_per_pekerja,
        last_refresh=last_refresh,
        theme=session.get("theme", "light")
    )

@app.route("/refresh")
def refresh_data():
    global last_refresh
    last_refresh = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    return redirect("/")

@app.route("/export/scheduled")
@require_admin
def export_scheduled():

    os.makedirs("exports", exist_ok=True)
    for ty, query_sql in [("absensi", "SELECT pekerja, project, tanggal, jam_masuk, jam_pulang, keterangan FROM absensi"),
                          ("keuangan", "SELECT nama, jenis, jumlah, tanggal FROM keuangan")]:
        wb = Workbook()
        ws = wb.active
        if ty == "absensi":
            ws.title = "Absensi"
            ws.append(["Nama", "Project", "Tanggal", "Masuk", "Pulang", "Keterangan"])
        else:
            ws.title = "Keuangan"
            ws.append(["Project", "Jenis", "Jumlah", "Tanggal"])

        for row in query(query_sql):
            ws.append(list(row))

        filename = f"exports/{ty}_scheduled_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
        wb.save(filename)

    return redirect("/")


# ===== KEUANGAN =====
@app.route("/keuangan", methods=["GET", "POST"])
def keuangan():
    if not session.get("login"):
        return redirect("/login")

    projects = query("SELECT nama FROM projects")
    error = request.args.get("error")

    if request.method == "POST":
        project = request.form.get("project") or "UMUM"
        jenis = request.form.get("jenis")
        try:
            jumlah = int(request.form.get("jumlah", "0"))
        except ValueError:
            return redirect("/keuangan?error=Jumlah harus angka")

        if jumlah <= 0:
            return redirect("/keuangan?error=Jumlah harus lebih dari 0")

        execute("INSERT INTO keuangan (nama, jenis, jumlah, tanggal) VALUES (?, ?, ?, ?)",
                (project, jenis, jumlah, datetime.now().strftime('%Y-%m-%d')))
        return redirect("/keuangan")

    data = query("SELECT * FROM keuangan")
    rekap = query("SELECT nama AS project, jenis, SUM(jumlah) AS total FROM keuangan GROUP BY nama, jenis")

    return render_template("keuangan.html", data=data, projects=projects, rekap=rekap, error=error)

# ===== ABSENSI =====
@app.route("/absensi")
def absensi():
    if not session.get("login"):
        return redirect("/login")

    project_filter = request.args.get("project", "")
    if project_filter and project_filter != "ALL":
        data = query("SELECT * FROM absensi WHERE project=?", (project_filter,))
    else:
        data = query("SELECT * FROM absensi")

    projects = query("SELECT DISTINCT project FROM absensi")
    return render_template("absensi.html", data=data, projects=projects, project_filter=project_filter)

# ===== PEKERJA =====
@app.route("/pekerja")
def pekerja():
    if not session.get("login"):
        return redirect("/login")
    data = query("SELECT * FROM pekerja")
    return render_template("pekerja.html", data=data)

# ===== TAMBAH PEKERJA =====
@app.route("/tambah_pekerja", methods=["GET","POST"])
def tambah_pekerja():
    if not session.get("login"):
        return redirect("/login")

    error = request.args.get("error")

    if request.method == "POST":
        nama = request.form.get("nama", "").strip()
        try:
            gaji = int(request.form.get("gaji", "0"))
        except ValueError:
            return redirect("/tambah_pekerja?error=Gaji harus angka")

        if not nama:
            return redirect("/tambah_pekerja?error=Nama wajib diisi")
        if gaji <= 0:
            return redirect("/tambah_pekerja?error=Gaji harus lebih dari 0")

        execute("INSERT INTO pekerja (nama,gaji) VALUES (?,?)", (nama, gaji))
        return redirect("/pekerja")

    return render_template("tambah_pekerja.html", error=error)

# ===== HAPUS PEKERJA =====
@app.route("/hapus_pekerja/<int:id>")
def hapus_pekerja(id):
    execute("DELETE FROM pekerja WHERE id=?", (id,))
    return redirect("/pekerja")

# ===== HAPUS ABSEN =====
@app.route("/hapus_absen/<int:id>")
def hapus_absen(id):
    execute("DELETE FROM absensi WHERE id=?", (id,))
    return redirect("/")

# ===== EDIT ABSEN =====
@app.route("/edit_absen/<int:id>", methods=["GET","POST"])
def edit_absen(id):
    if request.method == "POST":
        execute("UPDATE absensi SET keterangan=? WHERE id=?",
                (request.form["ket"], id))
        return redirect("/")

    data = query("SELECT * FROM absensi WHERE id=?", (id,))
    return render_template("edit.html", d=data[0])

# ===== HAPUS KEUANGAN =====
@app.route("/hapus_keuangan/<int:id>")
def hapus_keuangan(id):
    execute("DELETE FROM keuangan WHERE id=?", (id,))
    return redirect("/keuangan")

# ===== EDIT KEUANGAN =====
@app.route("/edit_keuangan/<int:id>", methods=["GET","POST"])
def edit_keuangan(id):
    if request.method == "POST":
        project = request.form["project"]
        jenis = request.form["jenis"]
        jumlah = request.form["jumlah"]
        execute("UPDATE keuangan SET nama=?, jenis=?, jumlah=? WHERE id=?",
                (project, jenis, jumlah, id))
        return redirect("/keuangan")

    data = query("SELECT * FROM keuangan WHERE id=?", (id,))
    projects = query("SELECT nama FROM projects")
    return render_template("edit_keuangan.html", d=data[0], projects=projects)

# ===== SLIP GAJI =====
@app.route("/gaji")
def gaji():
    pekerja = query("SELECT nama, gaji FROM pekerja")

    hasil = []
    for nama, gaji in pekerja:
        hari = len(query("SELECT * FROM absensi WHERE pekerja=?", (nama,)))
        total = hari * gaji
        hasil.append((nama, hari, gaji, total))

    return render_template("gaji.html", data=hasil)

# ===== PROJECT CRUD =====
@app.route("/project")
@require_admin
def project():
    data = query("SELECT * FROM projects")
    return render_template("project.html", data=data)

@app.route("/project/tambah", methods=["GET", "POST"])
@require_admin
def project_tambah():
    if request.method == "POST":
        nama = request.form.get("nama", "").strip()
        if not nama:
            return redirect("/project/tambah")
        execute("INSERT INTO projects (nama) VALUES (?)", (nama,))
        return redirect("/project")

    return render_template("tambah_project.html")

@app.route("/project/edit/<int:id>", methods=["GET", "POST"])
@require_admin
def project_edit(id):
    if request.method == "POST":
        nama = request.form.get("nama", "").strip()
        if not nama:
            return redirect(f"/project/edit/{id}")
        execute("UPDATE projects SET nama=? WHERE id=?", (nama, id))
        return redirect("/project")

    data = query("SELECT * FROM projects WHERE id=?", (id,))
    if not data:
        return redirect("/project")
    return render_template("edit_project.html", data=data[0])

@app.route("/project/hapus/<int:id>")
@require_admin
def project_hapus(id):
    execute("DELETE FROM projects WHERE id=?", (id,))
    return redirect("/project")

# ===== EXPORT =====
@app.route("/export/<string:ty>")
def export_data(ty):
    if not session.get("login"):
        return redirect("/login")

    if ty == "absensi":
        rows = query("SELECT pekerja, project, tanggal, jam_masuk, jam_pulang, keterangan FROM absensi")
        header = "Nama,Project,Tanggal,Masuk,Pulang,Keterangan\n"
    elif ty == "keuangan":
        rows = query("SELECT nama, jenis, jumlah, tanggal FROM keuangan")
        header = "Project,Jenis,Jumlah,Tanggal\n"
    else:
        return redirect("/")

    csv_data = header
    for row in rows:
        csv_data += ",".join([str(x) for x in row]) + "\n"

    filename = f"{ty}_export_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
    return Response(csv_data, mimetype="text/csv", headers={"Content-Disposition": f"attachment; filename={filename}"})

@app.route("/export/excel/<string:ty>")
def export_excel(ty):
    if not session.get("login"):
        return redirect("/login")

    wb = Workbook()
    ws = wb.active

    if ty == "absensi":
        data = query("SELECT pekerja, project, tanggal, jam_masuk, jam_pulang, keterangan FROM absensi")
        ws.title = "Absensi"
        ws.append(["Nama", "Project", "Tanggal", "Masuk", "Pulang", "Keterangan"])
    elif ty == "keuangan":
        data = query("SELECT nama, jenis, jumlah, tanggal FROM keuangan")
        ws.title = "Keuangan"
        ws.append(["Project", "Jenis", "Jumlah", "Tanggal"])
    else:
        return redirect("/")

    for row in data:
        ws.append(list(row))

    filename = f"{ty}_export_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
    from io import BytesIO
    stream = BytesIO()
    wb.save(stream)
    stream.seek(0)

    return Response(
        stream.read(),
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        headers={
            'Content-Disposition': f'attachment; filename={filename}'
        }
    )

# ===== RUN =====
if __name__ == "__main__":
    app.run(debug=True, port=5005)
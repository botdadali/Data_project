import sqlite3
from datetime import datetime
from telegram import ReplyKeyboardMarkup, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, CallbackQueryHandler, filters
from openpyxl import Workbook

TOKEN = "8789318492:AAFZ0Yfo9r4HAnOTeohT2RQY4R1oITJ93Hs"
DB_NAME = "data.db"

# ===== DATABASE =====
def init_db():
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()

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
    conn.close()

# ===== DATA =====
def get_projects():
    return sqlite3.connect(DB_NAME).execute("SELECT nama FROM projects").fetchall()

def get_pekerja():
    return sqlite3.connect(DB_NAME).execute("SELECT nama FROM pekerja").fetchall()

def get_absensi():
    return sqlite3.connect(DB_NAME).execute("SELECT * FROM absensi").fetchall()

def get_projects():
    return sqlite3.connect(DB_NAME).execute("SELECT * FROM projects").fetchall()

def get_keuangan():
    return sqlite3.connect(DB_NAME).execute("SELECT * FROM keuangan").fetchall()

def rekap_absensi():
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    # SUM / count per pekerja saja (minimal 2 kolom sebagai nama dan total)
    data = c.execute("SELECT pekerja, COUNT(*) AS total FROM absensi GROUP BY pekerja").fetchall()
    conn.close()
    return data

def rekap_gaji():
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    data = c.execute("SELECT p.nama, p.gaji, IFNULL(a.total,0) AS hari, p.gaji*IFNULL(a.total,0) AS totals FROM pekerja p LEFT JOIN (SELECT pekerja, COUNT(*) AS total FROM absensi GROUP BY pekerja) a ON a.pekerja = p.nama").fetchall()
    conn.close()
    return data

def rekap_project():
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    data = c.execute("SELECT project, COUNT(*) AS total FROM absensi GROUP BY project").fetchall()
    conn.close()
    return data


def add_project(nama):
    conn = sqlite3.connect(DB_NAME)
    conn.execute("INSERT INTO projects (nama) VALUES (?)", (nama,))
    conn.commit()
    conn.close()

def add_pekerja(nama, gaji):
    conn = sqlite3.connect(DB_NAME)
    conn.execute("INSERT INTO pekerja (nama,gaji) VALUES (?,?)", (nama,gaji))
    conn.commit()
    conn.close()

# ===== ABSEN =====
def absen_masuk(pekerja, project, ket):
    try:
        conn = sqlite3.connect(DB_NAME)
        c = conn.cursor()
        tgl = datetime.now().strftime("%Y-%m-%d")
        jam = datetime.now().strftime("%H:%M:%S")

        print(f"[DEBUG] Absen masuk - pekerja: {pekerja}, project: {project}, tgl: {tgl}")

        c.execute("SELECT * FROM absensi WHERE pekerja=? AND tanggal=?",(pekerja,tgl))
        if c.fetchone():
            print(f"[DEBUG] Sudah absen hari ini")
            conn.close()
            return False

        c.execute("INSERT INTO absensi VALUES (NULL,?,?,?,?,?,?)",
                  (pekerja, project, tgl, jam, None, ket))
        conn.commit()
        print(f"[DEBUG] Insert berhasil")
        conn.close()
        return True
    except Exception as e:
        print(f"[ERROR] absen_masuk: {e}")
        return False

def absen_pulang(pekerja):
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    tgl = datetime.now().strftime("%Y-%m-%d")
    jam = datetime.now().strftime("%H:%M:%S")

    c.execute("SELECT id FROM absensi WHERE pekerja=? AND tanggal=?",(pekerja,tgl))
    data = c.fetchone()

    if not data:
        conn.close()
        return False

    c.execute("UPDATE absensi SET jam_pulang=? WHERE id=?", (jam, data[0]))
    conn.commit()
    conn.close()
    return True

# ===== KEUANGAN =====
def add_keuangan(nama, jenis, jumlah):
    conn = sqlite3.connect(DB_NAME)
    conn.execute("INSERT INTO keuangan VALUES (NULL,?,?,?,?)",
                 (nama, jenis, jumlah, datetime.now().strftime("%Y-%m-%d")))
    conn.commit()
    conn.close()

def get_keuangan():
    return sqlite3.connect(DB_NAME).execute("SELECT * FROM keuangan").fetchall()

# ===== GAJI OTOMATIS =====
def hitung_gaji():
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()

    c.execute("SELECT nama, gaji FROM pekerja")
    pekerja = c.fetchall()

    hasil = []

    for nama, gaji in pekerja:
        c.execute("SELECT COUNT(*) FROM absensi WHERE pekerja=?", (nama,))
        hari = c.fetchone()[0]

        total = hari * gaji
        hasil.append((nama, hari, gaji, total))

    conn.close()
    return hasil

# ===== START =====
def menu_keyboard():
    return ReplyKeyboardMarkup([
        ["📋 Absen", "🔴 Absen Pulang"],
        ["📊 Rekap", "💰 Keuangan"],
        ["💵 Slip Gaji"],
        ["➕ Tambah Project", "👷 Tambah Pekerja"],
        ["📋 List Pekerja", "📁 Lihat Project"],
        ["📁 Export Excel", "❌ Batal", "🔙 Menu"]
    ], resize_keyboard=True)

async def start(update, context):
    await update.message.reply_text("MENU:", reply_markup=menu_keyboard())

# ===== MESSAGE =====
async def message(update, context):
    text = update.message.text

    menu = ["📋 Absen","🔴 Absen Pulang","📊 Rekap","💰 Keuangan","💵 Slip Gaji",
            "➕ Tambah Project","👷 Tambah Pekerja",
            "📋 List Pekerja","📁 Lihat Project",
            "📁 Export Excel","❌ Batal", "🔙 Menu"]

    if text in menu:
        context.user_data.clear()

    # ===== KEMBALI =====
    if text in ["❌ Batal", "🔙 Menu"]:
        await start(update, context)
        return

    # ===== ABSEN =====
    if text == "📋 Absen":
        data = get_projects()
        keyboard = [[InlineKeyboardButton(p[1], callback_data=f"absen_{p[1]}")] for p in data]

        await update.message.reply_text("Pilih project:",
            reply_markup=InlineKeyboardMarkup(keyboard))

    elif text == "🔴 Absen Pulang":
        data = get_pekerja()
        keyboard = [[p[0]] for p in data]

        context.user_data["step"] = "pulang"
        await update.message.reply_text("Pilih pekerja:",
            reply_markup=ReplyKeyboardMarkup(keyboard, resize_keyboard=True))

    elif text == "📊 Rekap":
        proyek = rekap_project()
        pekerja_rekap = rekap_absensi()
        gaji_rekap = rekap_gaji()

        text_msg = "📊  Rekap Absensi\n"
        for p,k in proyek:
            text_msg += f"Project: {p} | Total Absen: {k}\n"

        text_msg += "\n👷 Rekap per Pekerja\n"
        for p,k in pekerja_rekap:
            text_msg += f"{p}: {k} absen\n"

        text_msg += "\n💵 Rekap Gaji\n"
        for nama,gaji,hari,total in gaji_rekap:
            text_msg += f"{nama} - Gaji: {gaji} | Hari: {hari} | Total: {total}\n"

        await update.message.reply_text(text_msg, reply_markup=menu_keyboard())
        return

    # ===== KEUANGAN =====
    elif text == "💰 Keuangan":
        data = get_projects()
        keyboard = [[p[1]] for p in data] + [["UMUM"]]
        await update.message.reply_text("Pilih project:",
            reply_markup=ReplyKeyboardMarkup(keyboard, resize_keyboard=True))

    elif context.user_data.get("step") is None and text in [p[1] for p in get_projects()] + ["UMUM"]:
        context.user_data["project_keuangan"] = text
        context.user_data["step"] = "keuangan_jenis"
        await update.message.reply_text("Jenis (Masuk/Keluar/Kasbon):", reply_markup=menu_keyboard())

    elif context.user_data.get("step") == "keuangan_jenis" and text.lower() in ["masuk","keluar","kasbon"]:
        context.user_data["jenis"] = text.lower()
        context.user_data["step"] = "keuangan_jumlah"
        await update.message.reply_text("Jumlah:", reply_markup=menu_keyboard())

    elif context.user_data.get("step") == "keuangan_jumlah":
        try:
            jumlah = int(text)
        except:
            await update.message.reply_text("Harus angka!", reply_markup=menu_keyboard())
            return

        add_keuangan(context.user_data.get("project_keuangan", "UMUM"), context.user_data["jenis"], jumlah)
        context.user_data.clear()
        await update.message.reply_text("✅ Keuangan disimpan", reply_markup=menu_keyboard())

    # ===== GAJI =====
    elif text == "💵 Slip Gaji":
        data = hitung_gaji()

        msg = "💵 Slip Gaji:\n\n"
        for nama, hari, gaji, total in data:
            msg += f"{nama}\nHari: {hari}\nGaji/Hari: {gaji}\nTotal: {total}\n\n"

        await update.message.reply_text(msg)

    # ===== EXPORT =====
    elif text == "📁 Export Excel":
        wb = Workbook()

        # KEUANGAN
        ws1 = wb.active
        ws1.title = "Keuangan"
        ws1.append(["Nama","Jenis","Jumlah","Tanggal"])
        for d in get_keuangan():
            ws1.append(d[1:])

        # ABSENSI
        conn = sqlite3.connect(DB_NAME)
        data = conn.execute("SELECT pekerja, project, tanggal, jam_masuk, jam_pulang, keterangan FROM absensi").fetchall()
        conn.close()

        ws2 = wb.create_sheet("Absensi")
        ws2.append(["Pekerja","Project","Tanggal","Masuk","Pulang","Ket"])
        for row in data:
            ws2.append(row)

        # GAJI
        ws3 = wb.create_sheet("Gaji")
        ws3.append(["Nama","Hari","Gaji/Hari","Total"])
        for row in hitung_gaji():
            ws3.append(row)

        file = "laporan.xlsx"
        wb.save(file)

        with open(file,"rb") as f:
            await update.message.reply_document(f)

    # ===== STEP =====
    elif context.user_data.get("step") == "project":
        add_project(text)
        context.user_data.clear()
        await update.message.reply_text("✅ Project ditambahkan")

    elif context.user_data.get("step") == "nama":
        context.user_data["nama"] = text
        context.user_data["step"] = "gaji"
        await update.message.reply_text("Gaji per hari:")

    elif context.user_data.get("step") == "gaji":
        add_pekerja(context.user_data["nama"], int(text))
        context.user_data.clear()
        await update.message.reply_text("✅ Pekerja ditambahkan")

    elif context.user_data.get("step") == "pilih_pekerja":
        context.user_data["pekerja"] = text
        context.user_data["step"] = "ket"
        await update.message.reply_text("Keterangan:")

    elif context.user_data.get("step") == "ket":
        sukses = absen_masuk(context.user_data["pekerja"], context.user_data["project"], text)
        await update.message.reply_text("✅ Masuk" if sukses else "⚠️ Sudah absen", reply_markup=menu_keyboard())
        context.user_data.clear()

    elif context.user_data.get("step") == "pulang":
        sukses = absen_pulang(text)
        await update.message.reply_text("✅ Pulang" if sukses else "⚠️ Belum masuk")
        context.user_data.clear()

    elif text == "➕ Tambah Project":
        context.user_data["step"] = "project"
        await update.message.reply_text("Nama project:")

    elif text == "👷 Tambah Pekerja":
        context.user_data["step"] = "nama"
        await update.message.reply_text("Nama pekerja:")

    elif text == "📋 List Pekerja":
        data = get_pekerja()
        if not data:
            msg = "Belum ada pekerja"
        else:
            msg = "👷 Daftar Pekerja:\n\n"
            for i, p in enumerate(data, 1):
                msg += f"{i}. {p[0]}\n"
        await update.message.reply_text(msg, reply_markup=menu_keyboard())

    elif text == "📁 Lihat Project":
        data = get_projects()
        if not data:
            msg = "Belum ada project"
        else:
            msg = "📁 Daftar Project:\n\n"
            for i, p in enumerate(data, 1):
                msg += f"{i}. {p[0]}\n"
        await update.message.reply_text(msg, reply_markup=menu_keyboard())

# ===== BUTTON =====
async def button(update, context):
    q = update.callback_query
    await q.answer()

    if q.data.startswith("absen_"):
        project = q.data.replace("absen_","")
        context.user_data["project"] = project
        context.user_data["step"] = "pilih_pekerja"

        data = get_pekerja()
        keyboard = [[d[0]] for d in data]

        await q.message.reply_text(
            f"Project: {project}\nPilih pekerja:",
            reply_markup=ReplyKeyboardMarkup(keyboard, resize_keyboard=True)
        )

# ===== MAIN =====
def main():
    init_db()
    app = ApplicationBuilder().token(TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CallbackQueryHandler(button))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, message))

    print("🔥 BOT FINAL + GAJI OTOMATIS SIAP")
    app.run_polling()

if __name__ == "__main__":
    main()
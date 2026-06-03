import json
import sqlite3
import os
import re
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs
from datetime import datetime, date

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pet_hospital.db")
STATIC_DIR = os.path.dirname(os.path.abspath(__file__))

STATUS_PENDING = "待就诊"
STATUS_IN_CONSULTATION = "就诊中"
STATUS_COMPLETED = "已完成"
STATUS_CANCELLED = "已取消"

VALID_SPECIES = ("狗", "猫", "兔", "鸟", "其他")
VALID_STATUSES = (STATUS_PENDING, STATUS_IN_CONSULTATION, STATUS_COMPLETED, STATUS_CANCELLED)
STATUS_ORDER = [STATUS_PENDING, STATUS_IN_CONSULTATION, STATUS_COMPLETED]
VALID_TRANSITIONS = {
    STATUS_PENDING: [STATUS_IN_CONSULTATION, STATUS_CANCELLED],
    STATUS_IN_CONSULTATION: [STATUS_COMPLETED],
    STATUS_COMPLETED: [],
    STATUS_CANCELLED: [],
}


def validate_species(species):
    if not species or species not in VALID_SPECIES:
        return "无效的宠物种类，必须是：狗、猫、兔、鸟、其他"
    return None


def validate_status(status):
    if not status or status not in VALID_STATUSES:
        return "无效的状态"
    return None


def validate_status_transition(current_status, new_status):
    valid_next = VALID_TRANSITIONS.get(current_status, [])
    if new_status not in valid_next:
        return f"状态流转不合法，当前「{current_status}」无法变更为「{new_status}」"
    return None


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    conn = get_db()
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS owners (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            phone TEXT NOT NULL
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS pets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            owner_id INTEGER NOT NULL,
            name TEXT NOT NULL,
            breed TEXT NOT NULL,
            species TEXT NOT NULL CHECK(species IN ('狗','猫','兔','鸟','其他')),
            birth_year INTEGER NOT NULL,
            FOREIGN KEY (owner_id) REFERENCES owners(id)
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS appointments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            owner_id INTEGER NOT NULL,
            pet_id INTEGER NOT NULL,
            appointment_time TEXT NOT NULL,
            symptoms TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT '待就诊' CHECK(status IN ('待就诊','就诊中','已完成','已取消')),
            FOREIGN KEY (owner_id) REFERENCES owners(id),
            FOREIGN KEY (pet_id) REFERENCES pets(id)
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS medical_records (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            appointment_id INTEGER NOT NULL UNIQUE,
            diagnosis TEXT NOT NULL DEFAULT '',
            medication TEXT NOT NULL DEFAULT '',
            advice TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            FOREIGN KEY (appointment_id) REFERENCES appointments(id)
        )
    """)
    conn.commit()
    conn.close()


def json_response(handler, data, status=200):
    body = json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(body)))
    handler.end_headers()
    handler.wfile.write(body)


def read_body(handler):
    length = int(handler.headers.get("Content-Length", 0))
    if length == 0:
        return {}
    raw = handler.rfile.read(length)
    return json.loads(raw.decode("utf-8"))


class RequestHandler(BaseHTTPRequestHandler):

    def log_message(self, format, *args):
        pass

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        query = parse_qs(parsed.query)

        if path == "/" or path == "/index.html":
            self._serve_file("index.html", "text/html; charset=utf-8")
        elif path == "/app.js":
            self._serve_file("app.js", "application/javascript; charset=utf-8")
        elif path == "/api/owners":
            self._api_get_owners(query)
        elif path == "/api/pets":
            self._api_get_pets(query)
        elif path == "/api/appointments":
            self._api_get_appointments(query)
        elif path == "/api/appointments/today":
            self._api_get_today_appointments()
        elif path == "/api/stats/monthly":
            self._api_get_monthly_stats(query)
        elif re.match(r"^/api/records/\d+$", path):
            appointment_id = int(path.split("/")[-1])
            self._api_get_record(appointment_id)
        else:
            json_response(self, {"error": "Not Found"}, 404)

    def do_POST(self):
        parsed = urlparse(self.path)
        path = parsed.path

        if path == "/api/owners":
            self._api_create_owner()
        elif path == "/api/pets":
            self._api_create_pet()
        elif path == "/api/appointments":
            self._api_create_appointment()
        elif re.match(r"^/api/appointments/\d+/record$", path):
            appointment_id = int(path.split("/")[-2])
            self._api_create_record(appointment_id)
        else:
            json_response(self, {"error": "Not Found"}, 404)

    def do_PUT(self):
        parsed = urlparse(self.path)
        path = parsed.path

        match = re.match(r"^/api/appointments/(\d+)/status$", path)
        if match:
            appointment_id = int(match.group(1))
            self._api_update_status(appointment_id)
        else:
            json_response(self, {"error": "Not Found"}, 404)

    def _serve_file(self, filename, content_type):
        filepath = os.path.join(STATIC_DIR, filename)
        try:
            with open(filepath, "rb") as f:
                data = f.read()
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        except FileNotFoundError:
            json_response(self, {"error": "File Not Found"}, 404)

    def _api_get_owners(self, query):
        conn = get_db()
        rows = conn.execute("SELECT * FROM owners ORDER BY id DESC").fetchall()
        conn.close()
        json_response(self, [dict(r) for r in rows])

    def _api_create_owner(self):
        data = read_body(self)
        name = data.get("name", "").strip()
        phone = data.get("phone", "").strip()
        if not name or not phone:
            return json_response(self, {"error": "姓名和手机号不能为空"}, 400)
        conn = get_db()
        cur = conn.execute("INSERT INTO owners (name, phone) VALUES (?, ?)", (name, phone))
        owner = conn.execute("SELECT * FROM owners WHERE id = ?", (cur.lastrowid,)).fetchone()
        conn.commit()
        conn.close()
        json_response(self, dict(owner), 201)

    def _api_get_pets(self, query):
        owner_id = query.get("owner_id", [None])[0]
        conn = get_db()
        if owner_id:
            rows = conn.execute(
                "SELECT p.*, o.name AS owner_name, o.phone AS owner_phone "
                "FROM pets p JOIN owners o ON p.owner_id = o.id "
                "WHERE p.owner_id = ? ORDER BY p.id DESC", (owner_id,)
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT p.*, o.name AS owner_name, o.phone AS owner_phone "
                "FROM pets p JOIN owners o ON p.owner_id = o.id "
                "ORDER BY p.id DESC"
            ).fetchall()
        conn.close()
        json_response(self, [dict(r) for r in rows])

    def _api_create_pet(self):
        data = read_body(self)
        owner_id = data.get("owner_id")
        name = data.get("name", "").strip()
        breed = data.get("breed", "").strip()
        species = data.get("species", "").strip()
        birth_year = data.get("birth_year")
        if not all([owner_id, name, breed, species, birth_year]):
            return json_response(self, {"error": "所有字段都不能为空"}, 400)
        species_err = validate_species(species)
        if species_err:
            return json_response(self, {"error": species_err}, 400)
        conn = get_db()
        cur = conn.execute(
            "INSERT INTO pets (owner_id, name, breed, species, birth_year) VALUES (?, ?, ?, ?, ?)",
            (owner_id, name, breed, species, birth_year),
        )
        pet = conn.execute("SELECT * FROM pets WHERE id = ?", (cur.lastrowid,)).fetchone()
        conn.commit()
        conn.close()
        json_response(self, dict(pet), 201)

    def _api_get_appointments(self, query):
        conn = get_db()
        rows = conn.execute(
            "SELECT a.*, o.name AS owner_name, o.phone AS owner_phone, "
            "p.name AS pet_name, p.species AS pet_species, p.breed AS pet_breed, "
            "p.birth_year AS pet_birth_year "
            "FROM appointments a "
            "JOIN owners o ON a.owner_id = o.id "
            "JOIN pets p ON a.pet_id = p.id "
            "ORDER BY a.appointment_time DESC"
        ).fetchall()
        conn.close()
        json_response(self, [dict(r) for r in rows])

    def _api_create_appointment(self):
        data = read_body(self)
        owner_id = data.get("owner_id")
        pet_id = data.get("pet_id")
        appointment_time = data.get("appointment_time", "").strip()
        symptoms = data.get("symptoms", "").strip()
        if not all([owner_id, pet_id, appointment_time]):
            return json_response(self, {"error": "主人、宠物和预约时间不能为空"}, 400)
        conn = get_db()
        cur = conn.execute(
            "INSERT INTO appointments (owner_id, pet_id, appointment_time, symptoms, status) "
            "VALUES (?, ?, ?, ?, ?)",
            (owner_id, pet_id, appointment_time, symptoms, STATUS_PENDING),
        )
        appt = conn.execute("SELECT * FROM appointments WHERE id = ?", (cur.lastrowid,)).fetchone()
        conn.commit()
        conn.close()
        json_response(self, dict(appt), 201)

    def _api_update_status(self, appointment_id):
        data = read_body(self)
        new_status = data.get("status", "").strip()
        status_err = validate_status(new_status)
        if status_err:
            return json_response(self, {"error": status_err}, 400)
        conn = get_db()
        appt = conn.execute("SELECT * FROM appointments WHERE id = ?", (appointment_id,)).fetchone()
        if not appt:
            conn.close()
            return json_response(self, {"error": "预约不存在"}, 404)
        current = appt["status"]
        transition_err = validate_status_transition(current, new_status)
        if transition_err:
            conn.close()
            return json_response(self, {"error": transition_err}, 400)
        conn.execute("UPDATE appointments SET status = ? WHERE id = ?", (new_status, appointment_id))
        conn.commit()
        appt = conn.execute("SELECT * FROM appointments WHERE id = ?", (appointment_id,)).fetchone()
        conn.close()
        json_response(self, dict(appt))

    def _api_create_record(self, appointment_id):
        conn = get_db()
        appt = conn.execute("SELECT * FROM appointments WHERE id = ?", (appointment_id,)).fetchone()
        if not appt:
            conn.close()
            return json_response(self, {"error": "预约不存在"}, 404)
        if appt["status"] != STATUS_IN_CONSULTATION:
            conn.close()
            return json_response(self, {"error": "只有就诊中状态的预约才能录入病历"}, 400)
        data = read_body(self)
        diagnosis = data.get("diagnosis", "").strip()
        medication = data.get("medication", "").strip()
        advice = data.get("advice", "").strip()
        if not diagnosis:
            conn.close()
            return json_response(self, {"error": "诊断结果不能为空"}, 400)
        existing = conn.execute(
            "SELECT id FROM medical_records WHERE appointment_id = ?", (appointment_id,)
        ).fetchone()
        if existing:
            conn.close()
            return json_response(self, {"error": "该预约已有病历记录"}, 400)
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        conn.execute(
            "INSERT INTO medical_records (appointment_id, diagnosis, medication, advice, created_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (appointment_id, diagnosis, medication, advice, now),
        )
        conn.execute("UPDATE appointments SET status = ? WHERE id = ?", (STATUS_COMPLETED, appointment_id))
        conn.commit()
        record = conn.execute(
            "SELECT * FROM medical_records WHERE appointment_id = ?", (appointment_id,)
        ).fetchone()
        conn.close()
        json_response(self, dict(record), 201)

    def _api_get_today_appointments(self):
        today = date.today().isoformat()
        conn = get_db()
        rows = conn.execute(
            "SELECT a.*, o.name AS owner_name, o.phone AS owner_phone, "
            "p.name AS pet_name, p.species AS pet_species, p.breed AS pet_breed, "
            "p.birth_year AS pet_birth_year "
            "FROM appointments a "
            "JOIN owners o ON a.owner_id = o.id "
            "JOIN pets p ON a.pet_id = p.id "
            "WHERE DATE(a.appointment_time) = ? "
            "ORDER BY a.appointment_time ASC",
            (today,),
        ).fetchall()
        conn.close()
        json_response(self, [dict(r) for r in rows])

    def _api_get_monthly_stats(self, query):
        month = query.get("month", [None])[0]
        if not month:
            month = datetime.now().strftime("%Y-%m")
        conn = get_db()
        rows = conn.execute(
            "SELECT p.species, COUNT(*) AS count "
            "FROM appointments a "
            "JOIN pets p ON a.pet_id = p.id "
            "WHERE a.status = ? AND STRFTIME('%Y-%m', a.appointment_time) = ? "
            "GROUP BY p.species "
            "ORDER BY count DESC",
            (STATUS_COMPLETED, month),
        ).fetchall()
        conn.close()
        json_response(self, {"month": month, "stats": [dict(r) for r in rows]})

    def _api_get_record(self, appointment_id):
        conn = get_db()
        record = conn.execute(
            "SELECT * FROM medical_records WHERE appointment_id = ?", (appointment_id,)
        ).fetchone()
        conn.close()
        if record:
            json_response(self, dict(record))
        else:
            json_response(self, {"error": "病历不存在"}, 404)


def main():
    init_db()
    server = HTTPServer(("127.0.0.1", 5847), RequestHandler)
    print("宠物医院门诊管理系统已启动 → http://localhost:5847")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n服务已停止")
        server.server_close()


if __name__ == "__main__":
    main()

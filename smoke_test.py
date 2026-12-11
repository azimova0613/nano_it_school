import json
import os
import sys
from datetime import date, datetime
from urllib.parse import urlencode

sys.path.insert(0, os.path.dirname(__file__))
os.environ["NANO_DB"] = "/tmp/test_school2.db"
if os.path.exists("/tmp/test_school2.db"):
    os.remove("/tmp/test_school2.db")

from jinja2 import Environment, FileSystemLoader
from markupsafe import Markup

import school.core as core
import school.qr as qr
import school.xlsx as xlsx

# ---------- fake url_for (mirrors nanoproject/jinja2_env.py + school/urls.py) ----------
PATTERNS = {
    "index": "/", "qabul": "/qabul", "oquvchilar": "/oquvchilar",
    "oquvchi": "/oquvchilar/{student_id}", "guvohnoma": "/oquvchilar/{student_id}/guvohnoma",
    "tahrir": "/oquvchilar/{student_id}/tahrir", "ochirish": "/oquvchilar/{student_id}/ochirish",
    "qarzlar": "/qarzlar", "kelmaganlar": "/kelmaganlar", "chek": "/chek/{payment_id}",
    "hisobotlar": "/hisobotlar", "tolovlar": "/tolovlar", "davomat": "/davomat",
    "kirish": "/kirish", "chiqish": "/chiqish", "s_xavfsizlik": "/sozlamalar/xavfsizlik",
    "sozlamalar": "/sozlamalar", "s_umumiy": "/sozlamalar/umumiy", "s_guruhlar": "/sozlamalar/guruhlar",
    "s_guruh_ochirish": "/sozlamalar/guruhlar/{gid}/ochirish",
    "s_vaqt_qosh": "/sozlamalar/vaqtlar/qosh", "s_vaqt_ochirish": "/sozlamalar/vaqtlar/{sid}/ochirish",
    "s_yonalishlar": "/sozlamalar/yonalishlar", "s_yonalish_qosh": "/sozlamalar/yonalishlar/qosh",
    "s_yonalish_saqla": "/sozlamalar/yonalishlar/{cid}",
    "s_yonalish_ochirish": "/sozlamalar/yonalishlar/{cid}/ochirish",
    "s_zaxira": "/sozlamalar/zaxira", "s_zaxira_yuklab": "/sozlamalar/zaxira/yuklab",
    "s_tiklash": "/sozlamalar/zaxira/tiklash", "eksport_oquvchilar": "/eksport/oquvchilar.xlsx",
    "eksport_hisobot": "/eksport/hisobot.xlsx", "bildirishnomalar": "/bildirishnomalar",
    "sms_bosh": "/sms", "sms_sozlamalar": "/sms/sozlamalar", "sms_tarix": "/sms/tarix",
    "sms_royxat": "/sms/{kind}",
}
PATH_KWARGS = {
    "tahrir": ("student_id",), "ochirish": ("student_id",), "chek": ("payment_id",),
    "guvohnoma": ("student_id",), "oquvchi": ("student_id",), "s_guruh": ("gid",),
    "s_guruh_ochirish": ("gid",), "s_vaqt_ochirish": ("sid",), "s_yonalish_saqla": ("cid",),
    "s_yonalish_ochirish": ("cid",), "sms_royxat": ("kind",),
}


def url_for(endpoint, **values):
    if endpoint == "static":
        return "/static/" + values.get("filename", "")
    path_names = PATH_KWARGS.get(endpoint, ())
    kwargs = {k: values.pop(k) for k in list(values) if k in path_names}
    if endpoint == "s_guruh":
        url = "/sozlamalar/guruhlar/{gid}" if "gid" in kwargs else "/sozlamalar/guruhlar/yangi"
    else:
        url = PATTERNS[endpoint]
    url = url.format(**kwargs) if kwargs else url
    if values:
        url += "?" + urlencode(values)
    return url


def _json_default(o):
    if isinstance(o, date):
        return o.isoformat()
    try:
        return dict(o)
    except (TypeError, ValueError):
        return str(o)


def tojson_filter(value):
    raw = json.dumps(value, default=_json_default)
    return Markup(raw.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026"))


env = Environment(loader=FileSystemLoader("templates"))
env.globals.update(url_for=url_for)
env.filters.update(som=core.fmt and (lambda v: f"{int(v or 0):,}".replace(",", " ")),
                   dmy=lambda v: (v if isinstance(v, date) else date.fromisoformat(v)).strftime("%d.%m.%Y"),
                   initials=lambda n: "".join(p[0] for p in (n or "").split()[:2]).upper() or "?",
                   name_parts=lambda n: ((n or "").split(None, 1) + [""])[:2],
                   tojson=tojson_filter)

# ---------- real data via core.py ----------
core.init_db()
db = core.connect_db()
student = db.execute("SELECT * FROM students LIMIT 1").fetchone()
student2 = db.execute("SELECT s.*, g.schedule AS schedule FROM students s LEFT JOIN groups g "
                      "ON g.id=s.group_id WHERE s.id=?", (student["id"],)).fetchone()
pay_id = db.execute("SELECT id FROM payments LIMIT 1").fetchone()[0]
payment = db.execute(
    """SELECT p.id, p.amount, p.month, p.paid_at, s.id AS sid, s.full_name, s.course, s.monthly_fee,
              s.phone1, s.phone2, s.created_at, g.schedule AS schedule, g.name AS group_name
       FROM payments p JOIN students s ON s.id=p.student_id LEFT JOIN groups g ON g.id=s.group_id
       WHERE p.id=?""", (pay_id,)).fetchone()
groups = db.execute("SELECT g.id, g.name, g.start_time, g.end_time, COUNT(s.id) AS students, "
                    "0 AS present, 0 AS absent FROM groups g LEFT JOIN students s ON s.group_id=g.id "
                    "GROUP BY g.id").fetchall()
students_list = db.execute(
    """SELECT s.id, s.full_name, s.phone1, s.course, g.name AS group_name,
              COALESCE(s.lesson_start, g.start_time) AS t_start,
              COALESCE(s.lesson_end, g.end_time) AS t_end
       FROM students s LEFT JOIN groups g ON g.id=s.group_id ORDER BY s.full_name""").fetchall()
month = core.month_key()
st = core.month_stats(db, month)
course = core.course_progress(db, student2, student2["schedule"])
months = core.student_months(db, student)

CONTEXTS = {
    "base.html": {"nav": "home"},
    "bildirishnomalar.html": {"nav": "home", "items": [
        {"kind": "late", "href": "/tolovlar", "title": "sarlavha", "text": "matn"}]},
    "chek.html": {
        "nav": "tolov",
        "receipt": {"title": "To'lov cheki #000001", "file": "chek-1.png",
                   "lines": [{"k": "c", "t": "TEST", "b": True}, {"k": "qr", "m": qr.make_qr("TEST")}]},
        "number": "000001", "msg": "salom", "contacts": [core.contact_links(student["phone1"], "salom")],
        "sid": student["id"],
    },
    "davomat.html": {"nav": "davomat", "groups": groups, "group_id": groups[0]["id"] if groups else None,
                     "students": students_list[:3], "marks": {}, "day": date.today()},
    "guvohnoma.html": {
        "nav": "home", "s": student2, "course": course,
        "cert": {"school": "NANO IT SCHOOL", "name": student["full_name"], "course": student["course"],
                 "number": "00001", "days": 96, "hours": "144", "start": "01.01.2026", "end": "01.07.2026",
                 "issued": "09.12.2026", "address": "", "phone": "",
                 "qr": qr.make_qr("TEST"), "file": "guvohnoma-1.png"},
    },
    "hisobotlar.html": {
        "nav": "home", "receipt": {"title": "Hisobot", "file": "x.png",
                                   "lines": [{"k": "c", "t": "X"}]},
        "month": month, "month_title": "Dekabr 2026", "prev_month": core.add_months(month, -1),
        "next_month": core.add_months(month, 1), "is_current": True,
    },
    "index.html": {"nav": "home", "total": 7, "present": 2, "absent": 1, "expected": 1500000,
                   "paid": 500000, "remaining": 1000000, "groups": groups, "today": date.today().isoformat()},
    "kirish.html": {"error": None, "next": ""},
    "oquvchi.html": {
        "nav": "home", "s": student2, "present": 5, "absent": 1, "percent": 83,
        "months": list(reversed(months)), "debt_total": 0,
        "history": db.execute("SELECT id, month, amount, paid_at FROM payments WHERE student_id=? LIMIT 5",
                              (student["id"],)).fetchall(),
        "age": 14, "streak": None, "msg": None, "contacts": None, "threshold": 3,
        "phones": [student["phone1"]], "month_title": core.month_title, "course": course,
        "fmt_hours": core.fmt_hours,
    },
    "oquvchilar.html": {"nav": "home", "students": students_list},
    "qabul.html": {"nav": "home", "form": {k: "" for k in
                   ("full_name", "birth_date", "phone1", "phone2", "course", "group_id", "slot", "fee")},
                   "errors": [], "editing": False,
                   "courses": [{"name": "Python dasturlash", "price": 250000}],
                   "groups": groups, "slots": [("09:00-10:30", "09:00–10:30")],
                   "today": date.today().isoformat()},
    "qarzlar.html": {"nav": "tolov", "debts": core.prior_debts(db), "total": 0, "month_title": core.month_title},
    "s_guruh.html": {"nav": "settings", "form": {"name": "", "start_time": "14:00", "end_time": "16:00",
                     "schedule": "toq"}, "errors": [], "schedules": core.SCHEDULES, "editing": False},
    "s_guruhlar.html": {"nav": "settings", "groups": db.execute(
        "SELECT g.*, COUNT(s.id) AS students FROM groups g LEFT JOIN students s ON s.group_id=g.id "
        "GROUP BY g.id").fetchall(), "slots": db.execute("SELECT * FROM slots").fetchall(),
        "schedules": core.SCHEDULES},
    "s_umumiy.html": {"nav": "settings", "form": {"school_name": "NANO IT SCHOOL", "school_phone": "",
                      "school_address": "", "due_day": "10", "absence_days": "3",
                      "absence_template": core.DEFAULT_ABSENCE_TEXT}, "errors": []},
    "s_xavfsizlik.html": {"nav": "settings", "has_pin": False, "errors": [], "require_pin": False},
    "s_yonalishlar.html": {"nav": "settings", "courses": db.execute(
        "SELECT c.*, 0 AS students FROM courses c").fetchall()},
    "s_zaxira.html": {"nav": "settings", "last_backup": "", "students": 7, "month": month},
    "sms.html": {"nav": "sms", "counts": {"absent": 0, "debt": 0, "remind": 2, "news": 7},
                 "titles": {"absent": ("A", "a"), "debt": ("D", "d"), "remind": ("R", "r"), "news": ("N", "n")},
                 "kinds": ("absent", "debt", "remind", "news"), "today_n": 0},
    "sms_list.html": {"nav": "sms", "kind": "news", "title": "T", "sub": "S",
                      "items": [], "sent": {}, "groups": db.execute("SELECT id, name FROM groups").fetchall(),
                      "group": None, "template": "matn"},
    "sms_sozlamalar.html": {"nav": "sms", "form": {"due_day": "10", "absence_days": "3",
                            "tpl": {k: core.sms_template(db, k) for k in core.SMS_KINDS}},
                            "errors": [], "kinds": core.SMS_KINDS},
    "sms_tarix.html": {"nav": "sms", "rows": [], "kind_names": {}, "channels": {}},
    "sozlamalar.html": {"nav": "settings", "has_pin": False, "school": "NANO IT SCHOOL",
                        "group_count": 3, "course_count": 6},
    "tolovlar.html": {"nav": "tolov", "students": st["rows"], "paid_count": st["paid_count"],
                      "unpaid_count": st["total"] - st["paid_count"], "paid_total": st["paid"],
                      "unpaid_total": st["expected"] - st["paid"], "all_total": st["expected"],
                      "any_late": False, "due": 10, "month": month, "month_name": "Dekabr 2026",
                      "is_current": True, "prev_month": core.add_months(month, -1),
                      "next_month": core.add_months(month, 1), "cur_month": month, "debt_count": 0},
}

def _gfm(with_categories=False):
    return [] if with_categories else []


ok, fail = 0, 0
for name, ctx in CONTEXTS.items():
    try:
        full_ctx = {"get_flashed_messages": _gfm, "notif_count": 2, **ctx}
        html = env.get_template(name).render(**full_ctx)
        assert len(html) > 0
        ok += 1
    except Exception as e:
        fail += 1
        print(f"XATO: {name}: {type(e).__name__}: {e}")

print(f"\nNatija: {ok} ta shablon muvaffaqiyatli render qilindi, {fail} ta xato.")
db.close()

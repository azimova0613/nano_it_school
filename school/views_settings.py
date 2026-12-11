"""Sozlamalar bo'limi: maktab ma'lumotlari, guruhlar, yo'nalishlar, parol (PIN), zaxira nusxa,
Excel eksport va bildirishnomalar. Asl settings_views.py bilan bir xil mantiq."""
import io
import os
import re
import sqlite3
import tempfile
import time
from datetime import date, datetime
from urllib.parse import quote

from django.http import Http404, HttpResponse, HttpResponseBadRequest, HttpResponseRedirect
from django.shortcuts import render
from werkzeug.security import check_password_hash, generate_password_hash

import secrets

from nanoproject.jinja2_env import url_for
from .core import (DB_PATH, SCHEDULE_DAYS, SCHEDULES, UZ_MONTHS, due_day, ensure_schema, get_setting,
                   month_key, month_stats, parse_month, payment_rows, set_setting, valid_time)
from .core import absence_streaks, absence_threshold, prior_debts, DEFAULT_ABSENCE_TEXT
from .dbutil import get_db, close_db
from .flash import flash
from .notifications import build_notifications
from .xlsx import make_xlsx

XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _redirect(endpoint, **kwargs):
    return HttpResponseRedirect(url_for(endpoint, **kwargs))


# ============================================================ PAROL (PIN) va kirish
FAILS = {}            # ip -> [urinishlar soni, birinchi urinish vaqti]
MAX_FAILS, LOCK_SECONDS = 5, 300


def _remote_addr(request):
    return request.META.get("REMOTE_ADDR") or "?"


def locked_for(request):
    ip = _remote_addr(request)
    rec = FAILS.get(ip)
    if not rec:
        return 0
    left = LOCK_SECONDS - (time.time() - rec[1])
    if left <= 0:
        FAILS.pop(ip, None)
        return 0
    return int(left) + 1 if rec[0] >= MAX_FAILS else 0


def register_fail(request):
    ip = _remote_addr(request)
    rec = FAILS.get(ip)
    if not rec or time.time() - rec[1] > LOCK_SECONDS:
        FAILS[ip] = [1, time.time()]
    else:
        rec[0] += 1


def clear_fails(request):
    FAILS.pop(_remote_addr(request), None)


def pin_ok(request, pin):
    h = get_setting(get_db(request), "pin_hash", "")
    return bool(h) and check_password_hash(h, pin or "")


def lock_message(request):
    wait = locked_for(request)
    return f"Juda ko‘p urinish. {wait} soniyadan keyin qayta urining" if wait else None


REQUIRE_PIN = os.environ.get("NANO_REQUIRE_PIN") == "1"


def kirish(request):
    db = get_db(request)
    if not get_setting(db, "pin_hash", ""):
        return _redirect("index")
    nxt = request.GET.get("next") or request.POST.get("next", "")
    if not nxt.startswith("/") or nxt.startswith("//"):
        nxt = ""
    error = None
    if request.method == "POST":
        error = lock_message(request)
        if not error:
            if pin_ok(request, request.POST.get("pin", "")):
                clear_fails(request)
                request.session.flush()
                request.session["auth"] = True
                request.session.set_expiry(60 * 24 * 60 * 60)  # permanent_session_lifetime = 60 kun
                return HttpResponseRedirect(nxt or url_for("index"))
            register_fail(request)
            error = lock_message(request) or "PIN noto‘g‘ri"
    return render(request, "kirish.html", {"error": error, "next": nxt})


def chiqish(request):
    request.session.flush()
    return _redirect("kirish")


def s_xavfsizlik(request):
    db = get_db(request)
    has_pin = bool(get_setting(db, "pin_hash", ""))
    errors = []
    if request.method == "POST":
        act = request.POST.get("action", "")
        cur = request.POST.get("current", "")
        new = request.POST.get("new", "")
        rep = request.POST.get("repeat", "")
        if act not in ("set", "remove"):
            return HttpResponseBadRequest()  # asl koddagi abort(400) bilan bir xil
        errors_lock = lock_message(request)
        if errors_lock:
            errors.append(errors_lock)
        elif has_pin and not pin_ok(request, cur):
            register_fail(request)
            errors.append("Joriy PIN noto‘g‘ri")
        elif act == "remove" and REQUIRE_PIN:
            errors.append("Serverda PINni o‘chirib bo‘lmaydi")
        elif act == "remove":
            set_setting(db, "pin_hash", "")
            db.commit()
            clear_fails(request)
            flash(request, "PIN o‘chirildi. Panel endi parolsiz ochiladi", "success")
            return _redirect("s_xavfsizlik")
        elif not re.fullmatch(r"\d{4,8}", new):
            errors.append("PIN 4 dan 8 gacha raqamdan iborat bo‘lsin")
        elif new != rep:
            errors.append("Ikkala PIN bir xil emas")
        else:
            set_setting(db, "pin_hash", generate_password_hash(new))
            db.commit()
            clear_fails(request)
            request.session["auth"] = True
            request.session.set_expiry(60 * 24 * 60 * 60)
            flash(request, "PIN saqlandi", "success")
            return _redirect("s_xavfsizlik")
    return render(request, "s_xavfsizlik.html", {
        "nav": "settings", "has_pin": has_pin, "errors": errors, "require_pin": REQUIRE_PIN,
    })


# ===================================================================== SOZLAMALAR
def sozlamalar(request):
    db = get_db(request)
    return render(request, "sozlamalar.html", {
        "nav": "settings",
        "has_pin": bool(get_setting(db, "pin_hash", "")),
        "school": (get_setting(db, "school_name", "") or "NANO IT SCHOOL"),
        "group_count": db.execute("SELECT COUNT(*) FROM groups").fetchone()[0],
        "course_count": db.execute("SELECT COUNT(*) FROM courses").fetchone()[0],
    })


def s_umumiy(request):
    db = get_db(request)
    errors = []
    if request.method == "POST":
        form = {k: request.POST.get(k, "").strip() for k in
                ("school_name", "school_phone", "school_address")}
        form["due_day"] = request.POST.get("due_day", "").strip() or str(due_day(db))
        form["absence_days"] = request.POST.get("absence_days", "").strip()
        form["absence_template"] = request.POST.get(
            "absence_template", get_setting(db, "absence_template", "")).strip()
        try:
            ad = int(form["absence_days"] or absence_threshold(db))
            if not 1 <= ad <= 10:
                raise ValueError
        except ValueError:
            errors.append("Ketma-ket kelmagan kunlar soni 1 dan 10 gacha bo‘lsin")
        if len(form["absence_template"]) > 400:
            errors.append("Xabar matni 400 belgidan oshmasin")
        if not form["school_name"]:
            errors.append("Maktab nomini kiriting")
        if len(form["school_name"]) > 40:
            errors.append("Nom 40 belgidan oshmasin")
        try:
            dd = int(form["due_day"])
            if not 1 <= dd <= 28:
                raise ValueError
        except ValueError:
            errors.append("To‘lov kuni 1 dan 28 gacha bo‘lsin")
        if not errors:
            for k in ("school_name", "school_phone", "school_address"):
                set_setting(db, k, form[k])
            set_setting(db, "due_day", str(dd))
            set_setting(db, "absence_days", str(ad))
            set_setting(db, "absence_template", form["absence_template"])
            db.commit()
            flash(request, "Sozlamalar saqlandi", "success")
            return _redirect("s_umumiy")
    else:
        form = {
            "school_name": get_setting(db, "school_name", "") or "NANO IT SCHOOL",
            "school_phone": get_setting(db, "school_phone", ""),
            "school_address": get_setting(db, "school_address", ""),
            "due_day": str(due_day(db)),
            "absence_days": str(absence_threshold(db)),
            "absence_template": get_setting(db, "absence_template", "") or DEFAULT_ABSENCE_TEXT,
        }
    return render(request, "s_umumiy.html", {"nav": "settings", "form": form, "errors": errors})


# ----------------------------------------------------------- guruhlar va dars vaqtlari
def s_guruhlar(request):
    db = get_db(request)
    groups = db.execute(
        """SELECT g.*, COUNT(s.id) AS students FROM groups g
           LEFT JOIN students s ON s.group_id = g.id GROUP BY g.id ORDER BY g.id""").fetchall()
    slots = db.execute("SELECT * FROM slots ORDER BY start_time, end_time").fetchall()
    return render(request, "s_guruhlar.html", {
        "nav": "settings", "groups": groups, "slots": slots, "schedules": SCHEDULES,
    })


def s_guruh(request, gid=None):
    db = get_db(request)
    row = None
    if gid is not None:
        row = db.execute("SELECT * FROM groups WHERE id = ?", (gid,)).fetchone()
        if row is None:
            raise Http404()
    errors = []
    if request.method == "POST":
        form = {k: request.POST.get(k, "").strip() for k in ("name", "start_time", "end_time", "schedule")}
        if not form["name"] or len(form["name"]) > 30:
            errors.append("Guruh nomini kiriting (30 belgigacha)")
        if not (valid_time(form["start_time"]) and valid_time(form["end_time"])):
            errors.append("Dars vaqtini to‘g‘ri kiriting")
        elif form["start_time"] >= form["end_time"]:
            errors.append("Tugash vaqti boshlanishidan keyin bo‘lsin")
        if form["schedule"] not in SCHEDULES:
            errors.append("Dars kunlarini tanlang")
        if not errors:
            vals = (form["name"], form["start_time"], form["end_time"], form["schedule"])
            if gid is None:
                db.execute("INSERT INTO groups (name, start_time, end_time, schedule) VALUES (?, ?, ?, ?)", vals)
                flash(request, "Guruh qo‘shildi", "success")
            else:
                db.execute("UPDATE groups SET name = ?, start_time = ?, end_time = ?, schedule = ? WHERE id = ?",
                           vals + (gid,))
                flash(request, "Guruh saqlandi", "success")
            db.commit()
            return _redirect("s_guruhlar")
    else:
        form = ({"name": row["name"], "start_time": row["start_time"], "end_time": row["end_time"],
                 "schedule": row["schedule"] or "har"} if row else
                {"name": "", "start_time": "14:00", "end_time": "16:00", "schedule": "toq"})
    return render(request, "s_guruh.html", {
        "nav": "settings", "form": form, "errors": errors, "schedules": SCHEDULES, "editing": row is not None,
    })


def s_guruh_ochirish(request, gid):
    db = get_db(request)
    row = db.execute(
        "SELECT g.name, COUNT(s.id) AS n FROM groups g LEFT JOIN students s ON s.group_id = g.id "
        "WHERE g.id = ? GROUP BY g.id", (gid,)).fetchone()
    if row is None:
        raise Http404()
    if row["n"]:
        flash(request, f"«{row['name']}» guruhida {row['n']} ta o‘quvchi bor. "
                        "Avval ularni boshqa guruhga o‘tkazing", "error")
    else:
        db.execute("DELETE FROM groups WHERE id = ?", (gid,))
        db.commit()
        flash(request, "Guruh o‘chirildi", "success")
    return _redirect("s_guruhlar")


def s_vaqt_qosh(request):
    db = get_db(request)
    a = request.POST.get("start_time", "").strip()
    b = request.POST.get("end_time", "").strip()
    if not (valid_time(a) and valid_time(b)) or a >= b:
        flash(request, "Dars vaqtini to‘g‘ri kiriting (tugash boshlanishidan keyin)", "error")
    else:
        try:
            db.execute("INSERT INTO slots (start_time, end_time) VALUES (?, ?)", (a, b))
            db.commit()
            flash(request, "Dars vaqti qo‘shildi", "success")
        except sqlite3.IntegrityError:
            flash(request, "Bu dars vaqti allaqachon bor", "error")
    return _redirect("s_guruhlar")


def s_vaqt_ochirish(request, sid):
    db = get_db(request)
    db.execute("DELETE FROM slots WHERE id = ?", (sid,))
    db.commit()
    flash(request, "Dars vaqti o‘chirildi (o‘quvchilarning vaqti o‘zgarmaydi)", "success")
    return _redirect("s_guruhlar")


# ------------------------------------------------------------ yo'nalishlar va narxlar
def parse_price(raw):
    return int(re.sub(r"\D", "", raw or "") or 0)


def s_yonalishlar(request):
    db = get_db(request)
    courses = db.execute(
        """SELECT c.*, (SELECT COUNT(*) FROM students s WHERE s.course = c.name) AS students
           FROM courses c ORDER BY c.name COLLATE NOCASE""").fetchall()
    return render(request, "s_yonalishlar.html", {"nav": "settings", "courses": courses})


def s_yonalish_qosh(request):
    db = get_db(request)
    name = request.POST.get("name", "").strip()
    price = parse_price(request.POST.get("price"))
    if not name or len(name) > 40:
        flash(request, "Yo‘nalish nomini kiriting (40 belgigacha)", "error")
    elif price <= 0:
        flash(request, "Oylik narxni kiriting", "error")
    else:
        try:
            db.execute("INSERT INTO courses (name, price) VALUES (?, ?)", (name, price))
            db.commit()
            flash(request, "Yo‘nalish qo‘shildi", "success")
        except sqlite3.IntegrityError:
            flash(request, "Bunday yo‘nalish allaqachon bor", "error")
    return _redirect("s_yonalishlar")


def s_yonalish_saqla(request, cid):
    db = get_db(request)
    row = db.execute("SELECT name FROM courses WHERE id = ?", (cid,)).fetchone()
    if row is None:
        raise Http404()
    name = request.POST.get("name", "").strip()
    price = parse_price(request.POST.get("price"))
    if not name or len(name) > 40 or price <= 0:
        flash(request, "Nom va narxni to‘g‘ri kiriting", "error")
        return _redirect("s_yonalishlar")
    try:
        db.execute("UPDATE courses SET name = ?, price = ? WHERE id = ?", (name, price, cid))
        if name != row["name"]:   # o'quvchilardagi yo'nalish nomi ham yangilansin
            db.execute("UPDATE students SET course = ? WHERE course = ?", (name, row["name"]))
        db.commit()
        flash(request, "Saqlandi. Yangi narx faqat yangi qabul qilinadigan o‘quvchilarga qo‘llanadi", "success")
    except sqlite3.IntegrityError:
        flash(request, "Bunday nomli yo‘nalish allaqachon bor", "error")
    return _redirect("s_yonalishlar")


def s_yonalish_ochirish(request, cid):
    db = get_db(request)
    db.execute("DELETE FROM courses WHERE id = ?", (cid,))
    db.commit()
    flash(request, "Yo‘nalish o‘chirildi (o‘quvchilarda nomi saqlanib qoladi)", "success")
    return _redirect("s_yonalishlar")


# ============================================================ ZAXIRA NUSXA va EXCEL
def snapshot_bytes():
    """Bazaning toza nusxasi (PIN va maxfiy kalitsiz)."""
    src = sqlite3.connect(DB_PATH)
    fd, tmp = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    try:
        dst = sqlite3.connect(tmp)
        src.backup(dst)
        src.close()
        dst.execute("DELETE FROM settings WHERE key IN ('pin_hash', 'secret_key', 'last_backup')")
        dst.commit()
        dst.execute("VACUUM")
        dst.close()
        with open(tmp, "rb") as f:
            return f.read()
    finally:
        os.remove(tmp)


def s_zaxira(request):
    db = get_db(request)
    last = get_setting(db, "last_backup", "")
    return render(request, "s_zaxira.html", {
        "nav": "settings", "last_backup": last,
        "students": db.execute("SELECT COUNT(*) FROM students").fetchone()[0],
        "month": month_key(),
    })


def s_zaxira_yuklab(request):
    db = get_db(request)
    data = snapshot_bytes()
    set_setting(db, "last_backup", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    db.commit()
    resp = HttpResponse(data, content_type="application/octet-stream")
    resp["Content-Disposition"] = f'attachment; filename="nano-zaxira-{date.today().isoformat()}.db"'
    return resp


def s_tiklash(request):
    f = request.FILES.get("file")
    if not f or not f.name:
        flash(request, "Zaxira faylini tanlang", "error")
        return _redirect("s_zaxira")

    fd, tmp = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    try:
        with open(tmp, "wb") as out:
            for chunk in f.chunks():
                out.write(chunk)
        src = sqlite3.connect(tmp)
        try:
            ok = src.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
            tables = {r[0] for r in src.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        except sqlite3.DatabaseError:
            ok, tables = False, set()
        if not ok or not {"students", "groups", "attendance", "payments"} <= tables:
            src.close()
            flash(request, "Bu to‘g‘ri zaxira fayli emas", "error")
            return _redirect("s_zaxira")

        # joriy xavfsizlik sozlamalarini saqlab qolamiz (zaxira ularni o'zgartirmasin)
        db = get_db(request)
        keep = {k: get_setting(db, k, "") for k in ("pin_hash", "secret_key")}
        close_db(request)

        cur = sqlite3.connect(DB_PATH)           # xavfsizlik uchun joriy bazaning nusxasi
        old = sqlite3.connect(DB_PATH + ".oldingi")
        cur.backup(old)
        old.close()
        cur.close()

        dst = sqlite3.connect(DB_PATH)
        src.backup(dst)
        src.close()
        ensure_schema(dst)
        set_setting(dst, "pin_hash", keep["pin_hash"])
        set_setting(dst, "secret_key", keep["secret_key"] or secrets.token_hex(32))
        dst.commit()
        dst.close()
    finally:
        os.remove(tmp)
    flash(request, "Ma‘lumotlar zaxiradan tiklandi", "success")
    return _redirect("s_zaxira")


def xlsx_response(sheets, name):
    resp = HttpResponse(make_xlsx(sheets), content_type=XLSX_MIME)
    resp["Content-Disposition"] = f'attachment; filename="{name}"'
    return resp


def eksport_oquvchilar(request):
    db = get_db(request)
    rows = [["№", "F.I.Sh.", "Tug‘ilgan sana", "Telefon 1", "Telefon 2", "Yo‘nalish", "Guruh",
             "Dars vaqti", "Oylik to‘lov (so‘m)"]]
    q = db.execute(
        """SELECT s.*, g.name AS gname, COALESCE(s.lesson_start, g.start_time) AS ts,
                  COALESCE(s.lesson_end, g.end_time) AS te
           FROM students s LEFT JOIN groups g ON g.id = s.group_id
           ORDER BY s.full_name COLLATE NOCASE""").fetchall()
    for i, s in enumerate(q, 1):
        bd = date.fromisoformat(s["birth_date"]).strftime("%d.%m.%Y") if s["birth_date"] else ""
        rows.append([i, s["full_name"], bd, s["phone1"], s["phone2"] or "", s["course"],
                     s["gname"] or "", f"{s['ts']}–{s['te']}" if s["ts"] else "", s["monthly_fee"]])
    return xlsx_response([("O‘quvchilar", rows)], f"oquvchilar-{date.today().isoformat()}.xlsx")


def eksport_hisobot(request):
    db = get_db(request)
    y, m = parse_month(request.GET.get("oy"))
    month = f"{y:04d}-{m:02d}"
    st = month_stats(db, month)

    summary = [["Ko‘rsatkich", "Qiymat"],
               ["Oy", f"{UZ_MONTHS[m - 1]} {y}"],
               ["Jami o‘quvchilar", st["total"]],
               ["To‘laganlar", st["paid_count"]],
               ["To‘lamaganlar", st["total"] - st["paid_count"]],
               ["Kutilgan summa (so‘m)", st["expected"]],
               ["To‘langan summa (so‘m)", st["paid"]],
               ["Qolgan summa (so‘m)", st["remaining"]],
               ["To‘lov bajarilishi (%)", st["percent_paid"]],
               ["Keldi (marta)", st["present"]],
               ["Kelmadi (marta)", st["absent"]],
               ["Kelish foizi (%)", st["percent_att"]]]

    pay = [["№", "F.I.Sh.", "Oylik to‘lov", "To‘langan", "Qolgan", "Holat"]]
    for i, r in enumerate(st["rows"], 1):
        status = "To‘ladi" if r["is_paid"] else ("Muddati o‘tgan" if r["overdue"] else "To‘lamadi")
        pay.append([i, r["full_name"], r["fee"], min(r["paid"], r["fee"]), r["remaining"], status])
    n = len(pay)
    pay.append(["", "JAMI", sum(r["fee"] for r in st["rows"]), st["paid"], st["remaining"], ""])

    att = [["№", "F.I.Sh.", "Guruh", "Keldi", "Kelmadi", "Kelish foizi (%)"]]
    q = db.execute(
        """SELECT s.full_name, g.name AS gname,
                  COALESCE(SUM(a.status = 'present'), 0) AS p, COALESCE(SUM(a.status = 'absent'), 0) AS a
           FROM students s LEFT JOIN groups g ON g.id = s.group_id
           LEFT JOIN attendance a ON a.student_id = s.id AND a.day LIKE ?
           GROUP BY s.id ORDER BY s.full_name COLLATE NOCASE""", (month + "-%",)).fetchall()
    for i, r in enumerate(q, 1):
        tot = r["p"] + r["a"]
        att.append([i, r["full_name"], r["gname"] or "", r["p"], r["a"],
                    round(r["p"] * 100 / tot) if tot else 0])

    return xlsx_response([("Xulosa", summary), ("To‘lovlar", pay, {0, n}), ("Davomat", att)],
                         f"hisobot-{month}.xlsx")


# ================================================================= BILDIRISHNOMALAR
def bildirishnomalar(request):
    return render(request, "bildirishnomalar.html", {"nav": "home", "items": build_notifications(get_db(request))})

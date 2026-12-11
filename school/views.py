"""Asosiy sahifalar: bosh, qabul, o'quvchilar, davomat, to'lov, chek, hisobot.
Asl app.py bilan bir xil — faqat Flask so'rov/javob API'si Django'nikiga almashtirildi."""
import json
import re
from datetime import date, datetime

from django.http import Http404, HttpResponseRedirect, JsonResponse
from django.shortcuts import render

from nanoproject.jinja2_env import url_for
from .core import (
    UZ_MONTHS, absence_message, absence_streaks, absence_threshold, add_months, contact_links,
    course_progress, due_day, fmt, fmt_hours, month_key, month_stats, month_title,
    normalize_phone, parse_day, parse_month, payment_rows, prior_debts, render_sms, school_header,
    shift_month, student_months,
)
from .dbutil import get_db
from .flash import flash
from .qr import make_qr

FORM_FIELDS = ("full_name", "birth_date", "phone1", "phone2", "course", "group_id", "slot", "fee")


def _int_arg(request, key):
    v = request.GET.get(key)
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def _redirect(endpoint, **kwargs):
    return HttpResponseRedirect(url_for(endpoint, **kwargs))


# ------------------------------------------------------------------------ pages
def index(request):
    db = get_db(request)
    today = date.today().isoformat()

    total = db.execute("SELECT COUNT(*) FROM students").fetchone()[0]
    present = db.execute(
        "SELECT COUNT(*) FROM attendance WHERE day = ? AND status = 'present'", (today,)
    ).fetchone()[0]
    absent = db.execute(
        "SELECT COUNT(*) FROM attendance WHERE day = ? AND status = 'absent'", (today,)
    ).fetchone()[0]

    rows = payment_rows(db, month_key())
    expected = sum(r["fee"] for r in rows)
    paid = sum(min(r["paid"], r["fee"]) for r in rows)

    groups = db.execute(
        """
        SELECT g.id, g.name, g.start_time, g.end_time,
               COUNT(DISTINCT s.id) AS students,
               COALESCE(SUM(a.status = 'present'), 0) AS present,
               COALESCE(SUM(a.status = 'absent'), 0) AS absent
        FROM groups g
        LEFT JOIN students s ON s.group_id = g.id
        LEFT JOIN attendance a ON a.student_id = s.id AND a.day = ?
        GROUP BY g.id
        ORDER BY g.id
        """,
        (today,),
    ).fetchall()

    return render(request, "index.html", {
        "nav": "home", "total": total, "present": present, "absent": absent,
        "expected": expected, "paid": paid, "remaining": max(expected - paid, 0),
        "groups": groups, "today": today,
    })


def group_list(db):
    return db.execute("SELECT id, name, start_time, end_time FROM groups ORDER BY id").fetchall()


def form_options(db, current_course="", current_slot=""):
    """Qabul/tahrirlash formasi uchun yo'nalish va vaqt ro'yxatlari (bazadan)."""
    courses = [dict(r) for r in db.execute("SELECT name, price FROM courses ORDER BY name COLLATE NOCASE")]
    if current_course and current_course not in {c["name"] for c in courses}:
        courses.append({"name": current_course, "price": 0})   # o'chirilgan yo'nalish ham ko'rinib tursin
    slots = [(f"{r['start_time']}-{r['end_time']}", f"{r['start_time']}–{r['end_time']}")
             for r in db.execute("SELECT start_time, end_time FROM slots ORDER BY start_time, end_time")]
    if current_slot and current_slot not in {v for v, _ in slots}:
        a, _, b = current_slot.partition("-")
        slots.append((current_slot, f"{a}–{b}"))
    return courses, slots


def read_student_form(request, valid_groups, valid_courses, valid_slots):
    """Qabul va tahrirlash formasini o'qiydi va tekshiradi -> (form, errors, data)."""
    form = {k: request.POST.get(k, "").strip() for k in FORM_FIELDS}
    errors = []

    if len(form["full_name"].split()) < 2:
        errors.append("Ism va familiyani to‘liq kiriting")

    birth = None
    if form["birth_date"]:
        try:
            birth = date.fromisoformat(form["birth_date"])
            if birth >= date.today():
                errors.append("Tug‘ilgan sana noto‘g‘ri")
        except ValueError:
            errors.append("Tug‘ilgan sana noto‘g‘ri")
    else:
        errors.append("Tug‘ilgan sanani tanlang")

    phone1 = normalize_phone(form["phone1"])
    if not phone1:
        errors.append("Telefon raqami 1 noto‘g‘ri")
    phone2 = None
    if form["phone2"]:
        phone2 = normalize_phone(form["phone2"])
        if not phone2:
            errors.append("Telefon raqami 2 noto‘g‘ri")

    if form["course"] not in valid_courses:
        errors.append("Yo‘nalishni tanlang")
    if form["group_id"] not in valid_groups:
        errors.append("Guruhni tanlang")
    if form["slot"] not in valid_slots:
        errors.append("Dars vaqtini tanlang")

    fee = int(re.sub(r"\D", "", form["fee"]) or 0)
    if fee <= 0:
        errors.append("To‘lov summasini kiriting")

    if errors:
        return form, errors, None

    start, end = form["slot"].split("-")
    data = {
        "full_name": " ".join(form["full_name"].split()),
        "birth_date": birth.isoformat(),
        "phone1": phone1,
        "phone2": phone2,
        "course": form["course"],
        "fee": fee,
        "group_id": int(form["group_id"]),
        "lesson_start": start,
        "lesson_end": end,
    }
    return form, errors, data


def qabul(request):
    db = get_db(request)
    groups = group_list(db)
    courses, slots = form_options(db)
    form, errors = {}, []
    if request.method == "POST":
        form, errors, data = read_student_form(
            request, {str(g_["id"]) for g_ in groups}, {c["name"] for c in courses}, {v for v, _ in slots})
        if not errors:
            db.execute(
                "INSERT INTO students (full_name, birth_date, phone1, phone2, course, monthly_fee, "
                "group_id, lesson_start, lesson_end) VALUES (:full_name, :birth_date, :phone1, :phone2, "
                ":course, :fee, :group_id, :lesson_start, :lesson_end)",
                data,
            )
            db.commit()
            flash(request, "O‘quvchi muvaffaqiyatli saqlandi", "success")
            return _redirect("qabul")

    return render(request, "qabul.html", {
        "nav": "home", "form": form, "errors": errors, "editing": False,
        "courses": courses, "groups": groups, "slots": slots, "today": date.today().isoformat(),
    })


def oquvchilar(request):
    db = get_db(request)
    students = db.execute(
        """
        SELECT s.id, s.full_name, s.phone1, s.course,
               g.name AS group_name,
               COALESCE(s.lesson_start, g.start_time) AS t_start,
               COALESCE(s.lesson_end, g.end_time) AS t_end
        FROM students s LEFT JOIN groups g ON g.id = s.group_id
        ORDER BY s.full_name COLLATE NOCASE
        """
    ).fetchall()
    return render(request, "oquvchilar.html", {"nav": "home", "students": students})


def oquvchi(request, student_id):
    db = get_db(request)
    s = db.execute(
        """SELECT s.*, g.name AS group_name, g.schedule AS schedule,
                  COALESCE(s.lesson_start, g.start_time) AS t_start,
                  COALESCE(s.lesson_end, g.end_time) AS t_end
           FROM students s LEFT JOIN groups g ON g.id = s.group_id WHERE s.id = ?""",
        (student_id,)).fetchone()
    if not s:
        raise Http404()
    present = db.execute("SELECT COUNT(*) FROM attendance WHERE student_id=? AND status='present'",
                         (student_id,)).fetchone()[0]
    absent = db.execute("SELECT COUNT(*) FROM attendance WHERE student_id=? AND status='absent'",
                        (student_id,)).fetchone()[0]
    marked = present + absent
    percent = round(present * 100 / marked) if marked else None
    months = student_months(db, s)
    debt_total = sum(m["remaining"] for m in months if m["debt"])
    history = db.execute("SELECT id, month, amount, paid_at FROM payments WHERE student_id=? "
                         "ORDER BY id DESC LIMIT 40", (student_id,)).fetchall()
    streak = absence_streaks(db).get(student_id)
    age = None
    try:
        b = datetime.strptime(s["birth_date"], "%Y-%m-%d").date()
        t = date.today()
        age = t.year - b.year - ((t.month, t.day) < (b.month, b.day))
    except (TypeError, ValueError):
        pass
    msg = contacts = None
    if streak:
        msg = absence_message(db, s["full_name"], streak["streak"])
        contacts = [c for c in (contact_links(s["phone1"], msg), contact_links(s["phone2"], msg)) if c]
    return render(request, "oquvchi.html", {
        "nav": "home", "s": s, "present": present, "absent": absent, "percent": percent,
        "months": list(reversed(months)), "debt_total": debt_total, "history": history, "age": age,
        "streak": streak, "msg": msg, "contacts": contacts, "threshold": absence_threshold(db),
        "phones": [p for p in (s["phone1"], s["phone2"]) if p],
        "month_title": month_title, "course": course_progress(db, s, s["schedule"]), "fmt_hours": fmt_hours,
    })


def guvohnoma(request, student_id):
    db = get_db(request)
    s = db.execute("SELECT s.*, g.schedule AS schedule FROM students s LEFT JOIN groups g ON g.id = s.group_id "
                   "WHERE s.id = ?", (student_id,)).fetchone()
    if not s:
        raise Http404()
    from .core import get_setting
    course = course_progress(db, s, s["schedule"])
    end = course["end"] or date.today()
    number = f"{s['id']:05d}"
    school = (get_setting(db, "school_name", "") or "").strip() or "NANO IT SCHOOL"
    cert = {
        "school": school, "name": s["full_name"], "course": s["course"], "number": number,
        "days": course["total"], "hours": fmt_hours(course["hours_total"]),
        "start": course["start"].strftime("%d.%m.%Y"), "end": end.strftime("%d.%m.%Y"),
        "issued": date.today().strftime("%d.%m.%Y"),
        "address": (get_setting(db, "school_address", "") or "").strip(),
        "phone": (get_setting(db, "school_phone", "") or "").strip(),
        "qr": make_qr(f"NANOIT|GUVOHNOMA|{number}|{s['full_name'][:34]}|{end:%Y-%m-%d}"),
        "file": f"guvohnoma-{number}.png",
    }
    return render(request, "guvohnoma.html", {"nav": "home", "s": s, "course": course, "cert": cert})


def qarzlar(request):
    db = get_db(request)
    debts = prior_debts(db)
    return render(request, "qarzlar.html", {
        "nav": "tolov", "debts": debts, "total": sum(d["total"] for d in debts), "month_title": month_title,
    })


def kelmaganlar(request):
    return _redirect("sms_royxat", kind="absent")


def tahrir(request, student_id):
    db = get_db(request)
    s = db.execute("SELECT * FROM students WHERE id = ?", (student_id,)).fetchone()
    if s is None:
        raise Http404()
    groups = group_list(db)
    cur_slot = f"{s['lesson_start']}-{s['lesson_end']}" if s["lesson_start"] and s["lesson_end"] else ""
    courses, slots = form_options(db, s["course"], cur_slot)
    errors = []

    if request.method == "POST":
        form, errors, data = read_student_form(
            request, {str(g_["id"]) for g_ in groups}, {c["name"] for c in courses}, {v for v, _ in slots})
        if not errors:
            data["id"] = student_id
            db.execute(
                "UPDATE students SET full_name = :full_name, birth_date = :birth_date, phone1 = :phone1, "
                "phone2 = :phone2, course = :course, monthly_fee = :fee, group_id = :group_id, "
                "lesson_start = :lesson_start, lesson_end = :lesson_end WHERE id = :id",
                data,
            )
            db.commit()
            flash(request, "O‘zgarishlar saqlandi", "success")
            return _redirect("oquvchilar")
    else:
        form = {
            "full_name": s["full_name"],
            "birth_date": s["birth_date"] or "",
            "phone1": s["phone1"] or "",
            "phone2": s["phone2"] or "",
            "course": s["course"],
            "group_id": str(s["group_id"] or ""),
            "slot": cur_slot,
            "fee": fmt(s["monthly_fee"]),
        }

    return render(request, "qabul.html", {
        "nav": "home", "form": form, "errors": errors, "editing": True,
        "courses": courses, "groups": groups, "slots": slots, "today": date.today().isoformat(),
    })


def ochirish(request, student_id):
    db = get_db(request)
    row = db.execute("SELECT full_name FROM students WHERE id = ?", (student_id,)).fetchone()
    if row is None:
        raise Http404()
    db.execute("DELETE FROM students WHERE id = ?", (student_id,))  # davomat va to'lovlar ham o'chadi (CASCADE)
    db.commit()
    flash(request, f"{row['full_name']} o‘chirildi", "success")
    return _redirect("oquvchilar")


def report_lines(header, *, month_title, total, paid_count, expected, paid, remaining, percent_paid,
                 present, absent, percent_att, groups, debtors, absentees):
    """Oylik hisobot cheki uchun qatorlar (receipt.js shuni chizadi)."""
    L = list(header) + [
        {"k": "c", "t": "HISOBOT", "b": True, "s": 22},
        {"k": "c", "t": month_title, "b": True},
        {"k": "c", "t": "Chop etildi: " + datetime.now().strftime("%d.%m.%Y %H:%M"), "soft": True, "s": 16},
        {"k": "hr"},
        {"k": "c", "t": "O'QUVCHILAR", "b": True},
        {"k": "row", "l": "Jami o'quvchilar", "r": str(total)},
        {"k": "row", "l": "To'laganlar", "r": str(paid_count)},
        {"k": "row", "l": "To'lamaganlar", "r": str(total - paid_count)},
        {"k": "hr"},
        {"k": "c", "t": "TO'LOVLAR", "b": True},
        {"k": "row", "l": "Kutilgan summa", "r": fmt(expected) + " so'm"},
        {"k": "row", "l": "To'langan summa", "r": fmt(paid) + " so'm"},
        {"k": "row", "l": "Qolgan summa", "r": fmt(remaining) + " so'm"},
        {"k": "row", "l": "Bajarilish", "r": f"{percent_paid}%", "b": True},
        {"k": "hr"},
        {"k": "c", "t": "DAVOMAT", "b": True},
        {"k": "row", "l": "Keldi", "r": str(present)},
        {"k": "row", "l": "Kelmadi", "r": str(absent)},
        {"k": "row", "l": "Kelish foizi", "r": f"{percent_att}%", "b": True},
        {"k": "hr"},
        {"k": "c", "t": "GURUHLAR", "b": True},
    ]
    for g_ in groups:
        tot = g_["present"] + g_["absent"]
        pct = round(g_["present"] * 100 / tot) if tot else 0
        L.append({"k": "row", "l": f"{g_['name']} ({g_['students']} ta)",
                  "r": f"{g_['present']}/{g_['absent']}  {pct}%"})
    L += [{"k": "left", "t": "(keldi/kelmadi, kelish foizi)", "soft": True, "s": 15},
          {"k": "hr"}, {"k": "c", "t": f"TO'LAMAGANLAR ({len(debtors)})", "b": True}]
    if debtors:
        for d in debtors[:20]:
            L.append({"k": "row", "l": d["full_name"], "r": fmt(d["remaining"])})
        if len(debtors) > 20:
            L.append({"k": "left", "t": f"... va yana {len(debtors) - 20} ta", "soft": True})
    else:
        L.append({"k": "c", "t": "Hamma to'lagan", "soft": True})
    L += [{"k": "hr"}, {"k": "c", "t": "ENG KO'P KELMAGANLAR", "b": True}]
    if absentees:
        for a in absentees:
            L.append({"k": "row", "l": a["full_name"], "r": f"{a['n']} marta"})
    else:
        L.append({"k": "c", "t": "Kelmaganlar yo'q", "soft": True})
    L += [{"k": "hr", "thick": True}, {"k": "c", "t": "Rahmat!", "b": True}]
    return L


def chek(request, payment_id):
    db = get_db(request)
    p = db.execute(
        """
        SELECT p.id, p.amount, p.month, p.paid_at, s.id AS sid, s.full_name, s.course, s.monthly_fee,
               s.phone1, s.phone2, s.created_at, g.schedule AS schedule,
               g.name AS group_name
        FROM payments p JOIN students s ON s.id = p.student_id
        LEFT JOIN groups g ON g.id = s.group_id
        WHERE p.id = ?
        """, (payment_id,)).fetchone()
    if p is None:
        raise Http404()
    paid_total = db.execute(
        "SELECT COALESCE(SUM(amount),0) FROM payments WHERE student_id = ? AND month = ? AND id <= ?",
        (p["sid"], p["month"], p["id"])).fetchone()[0]
    remaining = max(p["monthly_fee"] - paid_total, 0)
    try:
        when = datetime.strptime(p["paid_at"][:19], "%Y-%m-%d %H:%M:%S")
    except (TypeError, ValueError):
        when = datetime.now()
    y, m = int(p["month"][:4]), int(p["month"][5:7])
    number = f"{p['id']:06d}"
    qr_text = f"NANOIT|{number}|{p['full_name'][:34]}|{p['amount']}|{when:%Y-%m-%d %H:%M}"

    lines = school_header(db) + [
        {"k": "c", "t": "TO'LOV CHEKI", "b": True, "s": 22},
        {"k": "hr"},
        {"k": "row", "l": "Chek raqami", "r": "#" + number},
        {"k": "row", "l": "Sana", "r": when.strftime("%d.%m.%Y")},
        {"k": "row", "l": "Vaqt", "r": when.strftime("%H:%M")},
        {"k": "hr"},
        {"k": "row", "l": "O'quvchi", "r": p["full_name"]},
        {"k": "row", "l": "Yo'nalish", "r": p["course"]},
        {"k": "row", "l": "Guruh", "r": p["group_name"] or "-"},
        {"k": "row", "l": "Oy", "r": f"{UZ_MONTHS[m - 1]} {y}"},
        {"k": "hr"},
        {"k": "row", "l": "Oylik to'lov", "r": fmt(p["monthly_fee"]) + " so'm"},
        {"k": "row", "l": "Jami to'langan", "r": fmt(paid_total) + " so'm"},
        {"k": "row", "l": "Qolgan", "r": fmt(remaining) + " so'm"},
        {"k": "hr", "thick": True},
        {"k": "row", "l": "TO'LANDI", "r": fmt(p["amount"]) + " so'm", "b": True, "s": 24},
        {"k": "hr", "thick": True},
        {"k": "c", "t": "TO'LOV QABUL QILINDI" if remaining == 0 else "QISMAN TO'LOV QABUL QILINDI", "b": True},
        {"k": "gap", "h": 8},
        {"k": "qr", "m": make_qr(qr_text)},
        {"k": "c", "t": "Chekni tekshirish uchun QR kodni skanerlang", "s": 16},
        {"k": "gap", "h": 6},
        {"k": "c", "t": "Rahmat!", "b": True},
    ]
    receipt = {"title": f"To'lov cheki #{number}", "file": f"chek-{number}.png", "lines": lines}
    msg = render_sms(db, "paid", p["full_name"], summa=fmt(p["amount"]), oy=month_title(p["month"]))
    contacts = [c for c in (contact_links(p["phone1"], msg), contact_links(p["phone2"], msg)) if c]
    return render(request, "chek.html", {
        "nav": "tolov", "receipt": receipt, "number": number, "msg": msg, "contacts": contacts, "sid": p["sid"],
    })


def hisobotlar(request):
    db = get_db(request)
    y, m = parse_month(request.GET.get("oy"))
    month = f"{y:04d}-{m:02d}"
    py, pm = shift_month(y, m, -1)
    ny, nm = shift_month(y, m, 1)
    st = month_stats(db, month)
    title = f"{UZ_MONTHS[m - 1]} {y}"
    receipt = {
        "title": f"Hisobot {title}",
        "file": f"hisobot-{month}.png",
        "lines": report_lines(
            school_header(db), month_title=title, total=st["total"], paid_count=st["paid_count"],
            expected=st["expected"], paid=st["paid"], remaining=st["remaining"],
            percent_paid=st["percent_paid"], present=st["present"], absent=st["absent"],
            percent_att=st["percent_att"], groups=st["groups"], debtors=st["debtors"],
            absentees=st["absentees"]),
    }
    return render(request, "hisobotlar.html", {
        "nav": "home", "receipt": receipt, "month": month, "month_title": title,
        "prev_month": f"{py:04d}-{pm:02d}", "next_month": f"{ny:04d}-{nm:02d}",
        "is_current": (month == month_key()),
    })


def tolovlar(request):
    db = get_db(request)
    cur = month_key()
    month = request.GET.get("oy", "")
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", month) or not add_months(cur, -24) <= month <= add_months(cur, 3):
        month = cur
    students = payment_rows(db, month)
    if month != cur:  # boshqa oy: muddati o'tgan chizig'i faqat joriy oyda
        for s in students:
            s["overdue"] = False
    paid_count = sum(1 for s in students if s["is_paid"])
    paid_total = sum(min(s["paid"], s["fee"]) for s in students)
    all_total = sum(s["fee"] for s in students)
    return render(request, "tolovlar.html", {
        "nav": "tolov", "students": students, "paid_count": paid_count,
        "unpaid_count": len(students) - paid_count, "paid_total": paid_total,
        "unpaid_total": all_total - paid_total, "all_total": all_total,
        "any_late": any(s["overdue"] for s in students), "due": due_day(db),
        "month": month, "month_name": month_title(month), "is_current": month == cur,
        "prev_month": add_months(month, -1) if add_months(month, -1) >= add_months(cur, -24) else None,
        "next_month": add_months(month, 1) if add_months(month, 1) <= add_months(cur, 3) else None,
        "cur_month": cur, "debt_count": len(prior_debts(db)),
    })


def davomat(request):
    db = get_db(request)
    day = parse_day(request.GET.get("day"))
    groups = db.execute(
        """
        SELECT g.id, g.name, COUNT(s.id) AS students
        FROM groups g LEFT JOIN students s ON s.group_id = g.id
        GROUP BY g.id ORDER BY g.id
        """
    ).fetchall()

    ids = [g_["id"] for g_ in groups]
    group_id = _int_arg(request, "group")
    if group_id not in ids:
        group_id = ids[0] if ids else None

    students, marks = [], {}
    if group_id is not None:
        students = db.execute(
            "SELECT id, full_name FROM students WHERE group_id = ? ORDER BY full_name COLLATE NOCASE",
            (group_id,),
        ).fetchall()
        marks = {
            r["student_id"]: r["status"]
            for r in db.execute(
                "SELECT a.student_id, a.status FROM attendance a "
                "JOIN students s ON s.id = a.student_id WHERE s.group_id = ? AND a.day = ?",
                (group_id, day.isoformat()),
            )
        }
    return render(request, "davomat.html", {
        "nav": "davomat", "groups": groups, "group_id": group_id,
        "students": students, "marks": marks, "day": day,
    })


# --------------------------------------------------------------------------- API
def api_attendance(request):
    if request.method != "POST":
        return JsonResponse({"ok": False, "error": "Method not allowed"}, status=405)
    try:
        data = json.loads(request.body or b"{}")
    except ValueError:
        data = {}
    student_id = data.get("student_id")
    status = data.get("status")  # 'present' | 'absent' | None (belgini olib tashlash)
    try:
        day = date.fromisoformat(str(data.get("day", "")))
    except ValueError:
        return JsonResponse({"ok": False, "error": "Sana noto‘g‘ri"}, status=400)
    if status not in ("present", "absent", None):
        return JsonResponse({"ok": False, "error": "Holat noto‘g‘ri"}, status=400)

    db = get_db(request)
    if not db.execute("SELECT 1 FROM students WHERE id = ?", (student_id,)).fetchone():
        return JsonResponse({"ok": False, "error": "O‘quvchi topilmadi"}, status=404)

    if status is None:
        db.execute("DELETE FROM attendance WHERE student_id = ? AND day = ?", (student_id, day.isoformat()))
    else:
        db.execute(
            "INSERT INTO attendance (student_id, day, status) VALUES (?, ?, ?) "
            "ON CONFLICT(student_id, day) DO UPDATE SET status = excluded.status",
            (student_id, day.isoformat(), status),
        )
    db.commit()
    return JsonResponse({"ok": True})


def api_payments(request):
    if request.method != "POST":
        return JsonResponse({"ok": False, "error": "Method not allowed"}, status=405)
    try:
        data = json.loads(request.body or b"{}")
    except ValueError:
        data = {}
    student_id = data.get("student_id")
    try:
        amount = int(data.get("amount"))
    except (TypeError, ValueError):
        amount = 0
    if amount <= 0:
        return JsonResponse({"ok": False, "error": "Summa noto‘g‘ri"}, status=400)

    db = get_db(request)
    if not db.execute("SELECT 1 FROM students WHERE id = ?", (student_id,)).fetchone():
        return JsonResponse({"ok": False, "error": "O‘quvchi topilmadi"}, status=404)

    now_m = month_key()
    month = data.get("month") or now_m
    if not isinstance(month, str) or not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", month) \
            or not add_months(now_m, -24) <= month <= add_months(now_m, 3):
        return JsonResponse({"ok": False, "error": "Oy noto‘g‘ri"}, status=400)

    cur = db.execute(
        "INSERT INTO payments (student_id, month, amount, paid_at) VALUES (?, ?, ?, ?)",
        (student_id, month, amount, datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
    )
    db.commit()
    return JsonResponse({"ok": True, "id": cur.lastrowid})

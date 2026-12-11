from datetime import date, datetime

from django.urls import reverse

from .core import (SCHEDULE_DAYS, absence_streaks, absence_threshold, due_day, get_setting,
                   month_key, payment_rows, prior_debts)


def build_notifications(db):
    items, today, now = [], date.today(), datetime.now()

    # 1) to'lov muddati
    dd = due_day(db)
    unpaid = [r for r in payment_rows(db, month_key(today)) if not r["is_paid"]]
    if unpaid:
        names = ", ".join(r["full_name"] for r in unpaid[:4])
        if len(unpaid) > 4:
            names += f" va yana {len(unpaid) - 4} ta"
        if today.day > dd:
            items.append({"kind": "late", "href": reverse("tolovlar"), "text": names,
                          "title": f"{len(unpaid)} ta o‘quvchi to‘lov muddatini o‘tkazdi"})
        elif dd - today.day <= 3:
            left = dd - today.day
            items.append({"kind": "soon", "href": reverse("tolovlar"),
                          "title": "To‘lov muddati bugun" if left == 0 else f"To‘lov muddatiga {left} kun qoldi",
                          "text": f"{len(unpaid)} ta o‘quvchi hali to‘lamagan: {names}"})

    # 1b) oldingi oylardan qarzdorlar
    debts = prior_debts(db)
    if debts:
        names = ", ".join(d["full_name"] for d in debts[:3]) + (f" va yana {len(debts) - 3} ta" if len(debts) > 3 else "")
        items.append({"kind": "debt", "href": reverse("qarzlar"),
                      "title": f"{len(debts)} ta o‘quvchining oldingi oylardan qarzi bor", "text": names})

    # 1c) ketma-ket darsga kelmaganlar
    th = absence_threshold(db)
    ab = [(sid, st) for sid, st in absence_streaks(db).items() if st["streak"] >= th]
    if ab:
        rows = db.execute("SELECT id, full_name FROM students WHERE id IN (%s)" % ",".join("?" * len(ab)),
                          [a[0] for a in ab]).fetchall()
        names = ", ".join(r["full_name"] for r in rows[:3]) + (f" va yana {len(rows) - 3} ta" if len(rows) > 3 else "")
        items.append({"kind": "absent", "href": reverse("sms_royxat", kwargs={"kind": "absent"}),
                      "title": f"{len(rows)} ta o‘quvchi {th} kundan ortiq ketma-ket kelmadi",
                      "text": names + ". Ota-onaga xabar matni tayyor"})

    # 2) bugungi davomat belgilanmagan guruhlar (dars kuni va dars boshlangan bo'lsa)
    if today.weekday() != 6:
        rows = db.execute(
            """SELECT g.id, g.name, g.start_time, g.end_time, g.schedule,
                      COUNT(DISTINCT s.id) AS n,
                      COUNT(DISTINCT a.student_id) AS marked
               FROM groups g LEFT JOIN students s ON s.group_id = g.id
               LEFT JOIN attendance a ON a.student_id = s.id AND a.day = ?
               GROUP BY g.id ORDER BY g.id""", (today.isoformat(),)).fetchall()
        for g_ in rows:
            days = SCHEDULE_DAYS.get(g_["schedule"] or "har", SCHEDULE_DAYS["har"])
            if g_["n"] and not g_["marked"] and today.weekday() in days and now.strftime("%H:%M") >= g_["start_time"]:
                items.append({"kind": "att", "href": reverse("davomat") + f"?group={g_['id']}",
                              "title": f"{g_['name']}: bugungi davomat belgilanmagan",
                              "text": f"Dars {g_['start_time']}–{g_['end_time']}, {g_['n']} ta o‘quvchi"})

    # 3) zaxira nusxa
    last = get_setting(db, "last_backup", "")
    try:
        days = (now - datetime.strptime(last, "%Y-%m-%d %H:%M:%S")).days if last else None
    except ValueError:
        days = None
    if days is None or days >= 7:
        items.append({"kind": "backup", "href": reverse("s_zaxira"),
                      "title": "Zaxira nusxa olinmagan" if days is None else f"Zaxira nusxa {days} kun oldin olingan",
                      "text": "Ma‘lumotlar yo‘qolmasligi uchun nusxa oling"})
    return items

"""SMS bo'limi: ota-onalarga xabar matnlari tayyorlash va telefondagi SMS / Telegram / WhatsApp
orqali yuborish. Asl sms.py bilan bir xil."""
import json
from datetime import date, datetime

from django.http import HttpResponseRedirect, JsonResponse
from django.shortcuts import render

from nanoproject.jinja2_env import url_for
from .core import (
    SMS_KINDS, UZ_MONTHS, absence_streaks, absence_threshold, contact_links, due_day, get_setting,
    month_key, month_title, payment_rows, prior_debts, render_sms, set_setting, sms_template,
)
from .dbutil import get_db
from .flash import flash

LIST_KINDS = ("absent", "debt", "remind", "news")
TITLES = {
    "absent": ("Ketma-ket kelmaganlar", "Darsga ketma-ket kelmagan o‘quvchilarning ota-onalari"),
    "debt": ("Oldingi oylar qarzi", "Oldingi oylardan to‘lovi qolgan o‘quvchilar"),
    "remind": ("To‘lov eslatmasi", "Shu oy hali to‘lamaganlar"),
    "news": ("E‘lon (hammaga)", "Barcha ota-onalarga umumiy xabar"),
}
KIND_NAMES = {k: v[0] for k, v in SMS_KINDS.items()}
KIND_NAMES["call"] = "Qo‘ng‘iroq"
CHANNELS = {"sms": "SMS", "tg": "Telegram", "wa": "WhatsApp", "call": "Qo‘ng‘iroq"}


def _redirect(endpoint, **kwargs):
    return HttpResponseRedirect(url_for(endpoint, **kwargs))


def sent_today(db, kind):
    rows = db.execute(
        "SELECT student_id, channel FROM sms_log WHERE kind = ? AND substr(created_at,1,10) = ?",
        (kind, date.today().isoformat())).fetchall()
    out = {}
    for r in rows:
        out.setdefault(r["student_id"], []).append(CHANNELS.get(r["channel"], r["channel"]))
    return out


def _item(db, sid, name, p1, p2, kind, **v):
    msg = render_sms(db, kind, name, **v)
    contacts = [c for c in (contact_links(p1, msg), contact_links(p2, msg)) if c]
    return {"id": sid, "name": name, "msg": msg, "contacts": contacts, **{k: x for k, x in v.items()}}


def recipients(db, kind, group=None):
    items = []
    if kind == "absent":
        th = absence_threshold(db)
        for sid, st in absence_streaks(db).items():
            if st["streak"] < th:
                continue
            s = db.execute("SELECT id, full_name, phone1, phone2 FROM students WHERE id=?", (sid,)).fetchone()
            if s:
                it = _item(db, sid, s["full_name"], s["phone1"], s["phone2"], "absent", kun=st["streak"])
                it["note"] = f"{st['streak']} kun ketma-ket"
                it["_k"] = (-st["streak"], s["full_name"].lower())
                items.append(it)
        items.sort(key=lambda x: x["_k"])
    elif kind == "debt":
        for d in prior_debts(db):
            s = db.execute("SELECT phone1, phone2 FROM students WHERE id=?", (d["id"],)).fetchone()
            it = _item(db, d["id"], d["full_name"], s["phone1"], s["phone2"], "debt",
                       summa=f"{d['total']:,}".replace(",", " "), oy=", ".join(month_title(m) for m, _ in d["months"]))
            it["note"] = f"{d['total']:,}".replace(",", " ") + " so‘m"
            items.append(it)
    elif kind == "remind":
        cur = month_key()
        due = f"{due_day(db):02d}.{cur[5:7]}.{cur[:4]}"
        for r in payment_rows(db, cur):
            if r["is_paid"]:
                continue
            s = db.execute("SELECT phone1, phone2 FROM students WHERE id=?", (r["id"],)).fetchone()
            left = f"{r['remaining']:,}".replace(",", " ")
            it = _item(db, r["id"], r["full_name"], s["phone1"], s["phone2"], "remind",
                       summa=left, oy=UZ_MONTHS[int(cur[5:7]) - 1], sana=due)
            it["note"] = left + " so‘m"
            items.append(it)
    elif kind == "news":
        q = "SELECT id, full_name, phone1, phone2 FROM students"
        args = ()
        if group:
            q += " WHERE group_id = ?"
            args = (group,)
        for s in db.execute(q + " ORDER BY full_name COLLATE NOCASE", args):
            items.append(_item(db, s["id"], s["full_name"], s["phone1"], s["phone2"], "news"))
    return items


def sms_bosh(request):
    db = get_db(request)
    counts = {
        "absent": len([1 for st in absence_streaks(db).values() if st["streak"] >= absence_threshold(db)]),
        "debt": len(prior_debts(db)),
        "remind": len([1 for r in payment_rows(db, month_key()) if not r["is_paid"]]),
        "news": db.execute("SELECT COUNT(*) FROM students").fetchone()[0],
    }
    today_n = db.execute("SELECT COUNT(*) FROM sms_log WHERE substr(created_at,1,10)=? AND kind != 'call'",
                         (date.today().isoformat(),)).fetchone()[0]
    return render(request, "sms.html", {
        "nav": "sms", "counts": counts, "titles": TITLES, "kinds": LIST_KINDS, "today_n": today_n,
    })


def sms_sozlamalar(request):
    db = get_db(request)
    errors = []
    keys = {k: v[1] for k, v in SMS_KINDS.items()}
    if request.method == "POST":
        tpl = {k: request.POST.get("tpl_" + k, "").strip() for k in SMS_KINDS}
        try:
            dd = int(request.POST.get("due_day", ""))
            if not 1 <= dd <= 28:
                raise ValueError
        except ValueError:
            errors.append("To‘lov kuni 1 dan 28 gacha bo‘lsin")
        try:
            ad = int(request.POST.get("absence_days", ""))
            if not 1 <= ad <= 10:
                raise ValueError
        except ValueError:
            errors.append("Ketma-ket kelmagan kunlar soni 1 dan 10 gacha bo‘lsin")
        for k, t in tpl.items():
            if len(t) > 400:
                errors.append(f"«{KIND_NAMES[k]}» matni 400 belgidan oshmasin")
        if not errors:
            set_setting(db, "due_day", str(dd))
            set_setting(db, "absence_days", str(ad))
            for k, t in tpl.items():
                default = SMS_KINDS[k][2]
                set_setting(db, keys[k], "" if t == default else t)
            db.commit()
            flash(request, "SMS sozlamalari saqlandi", "success")
            return _redirect("sms_sozlamalar")
        form = {"due_day": request.POST.get("due_day", ""), "absence_days": request.POST.get("absence_days", ""),
                "tpl": tpl}
    else:
        form = {"due_day": str(due_day(db)), "absence_days": str(absence_threshold(db)),
                "tpl": {k: sms_template(db, k) for k in SMS_KINDS}}
    return render(request, "sms_sozlamalar.html", {"nav": "sms", "form": form, "errors": errors, "kinds": SMS_KINDS})


def sms_tarix(request):
    db = get_db(request)
    rows = db.execute("SELECT * FROM sms_log ORDER BY id DESC LIMIT 100").fetchall()
    return render(request, "sms_tarix.html", {
        "nav": "sms", "rows": rows, "kind_names": KIND_NAMES, "channels": CHANNELS,
    })


def api_sms_log(request):
    if request.method != "POST":
        return JsonResponse({"ok": False, "error": "Method not allowed"}, status=405)
    try:
        data = json.loads(request.body or b"{}")
    except ValueError:
        data = {}
    kind, channel = data.get("kind"), data.get("channel")
    if kind not in KIND_NAMES or channel not in CHANNELS:
        return JsonResponse({"ok": False, "error": "Noto‘g‘ri so‘rov"}, status=400)
    db = get_db(request)
    s = db.execute("SELECT id, full_name FROM students WHERE id = ?", (data.get("student_id"),)).fetchone()
    if not s:
        return JsonResponse({"ok": False, "error": "O‘quvchi topilmadi"}, status=404)
    db.execute("INSERT INTO sms_log (student_id, student_name, kind, channel, created_at) VALUES (?,?,?,?,?)",
               (s["id"], s["full_name"], kind, channel, datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
    db.commit()
    return JsonResponse({"ok": True})


def sms_royxat(request, kind):
    if kind not in LIST_KINDS:
        return _redirect("sms_bosh")
    db = get_db(request)
    group = None
    groups = []
    if kind == "news":
        try:
            group = int(request.GET.get("guruh"))
        except (TypeError, ValueError):
            group = None
        groups = db.execute("SELECT id, name FROM groups ORDER BY id").fetchall()
    return render(request, "sms_list.html", {
        "nav": "sms", "kind": kind, "title": TITLES[kind][0], "sub": TITLES[kind][1],
        "items": recipients(db, kind, group), "sent": sent_today(db, kind), "groups": groups, "group": group,
        "template": sms_template(db, kind),
    })

"""Shablonlar asl Flask/Jinja2 shablonlari bilan deyarli bir xil (macro'lar, loop.index,
set a, b = x|filter — hammasi Jinja2'ning o'zi, Django'ning shablon tiliga emas).
Shu fayl Flask'da bepul kelgan narsalarni (url_for, static, maxsus filtrlar) qo'lda qo'shadi."""
import json
from datetime import date
from urllib.parse import urlencode

from django.conf import settings
from django.urls import reverse
from jinja2 import Environment
from markupsafe import Markup

# Qaysi endpoint qanday path-parametr(lar) kutadi (qolgani so'rov satriga — query string — qo'shiladi),
# xuddi Flask'ning url_for'i ishlagani kabi.
PATH_KWARGS = {
    "tahrir": ("student_id",),
    "ochirish": ("student_id",),
    "chek": ("payment_id",),
    "guvohnoma": ("student_id",),
    "oquvchi": ("student_id",),
    "s_guruh": ("gid",),
    "s_guruh_ochirish": ("gid",),
    "s_vaqt_ochirish": ("sid",),
    "s_yonalish_saqla": ("cid",),
    "s_yonalish_ochirish": ("cid",),
    "sms_royxat": ("kind",),
}


def url_for(endpoint, **values):
    if endpoint == "static":
        return settings.STATIC_URL + values.get("filename", "")
    path_names = PATH_KWARGS.get(endpoint, ())
    kwargs = {k: values.pop(k) for k in list(values) if k in path_names}
    url = reverse(endpoint, kwargs=kwargs)
    if values:
        url += "?" + urlencode(values)
    return url


def som(value):
    """4800000 -> '4 800 000'."""
    return f"{int(value or 0):,}".replace(",", " ")


def dmy(value):
    d = value if isinstance(value, date) else date.fromisoformat(value)
    return d.strftime("%d.%m.%Y")


def initials(name):
    parts = (name or "").split()
    return "".join(p[0] for p in parts[:2]).upper() or "?"


def name_parts(name):
    parts = (name or "").split(None, 1)
    return (parts[0] if parts else "", parts[1] if len(parts) > 1 else "")


def _json_default(o):
    if isinstance(o, date):
        return o.isoformat()
    try:
        return dict(o)  # sqlite3.Row
    except (TypeError, ValueError):
        return str(o)


def tojson_filter(value):
    """Flaskning |tojson filtri bilan bir xil: <script> ichida xavfsiz JSON."""
    raw = json.dumps(value, default=_json_default)
    raw = raw.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    return Markup(raw)


def environment(**options):
    env = Environment(**options)
    env.globals.update(url_for=url_for)
    env.filters.update(som=som, dmy=dmy, initials=initials, name_parts=name_parts, tojson=tojson_filter)
    return env

"""Flask'da baza ulanishi `flask.g` ga bog'langan edi. Djangoda so'rov (request)
obyektining o'zida saqlaymiz — mantiq xuddi o'sha: bitta so'rov davomida bitta
ulanish ochiladi va oxirida yopiladi (middleware orqali)."""
from .core import connect_db


def get_db(request):
    """Shu so'rov uchun sqlite3 ulanishini qaytaradi (kerak bo'lsa ochadi)."""
    db = getattr(request, "_db", None)
    if db is None:
        db = connect_db()
        request._db = db
    return db


def close_db(request):
    db = getattr(request, "_db", None)
    if db is not None:
        db.close()
        request._db = None

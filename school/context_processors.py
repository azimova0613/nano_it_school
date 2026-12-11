from .core import get_setting
from .dbutil import get_db
from .flash import pop_flashes
from .notifications import build_notifications


def nano_context(request):
    """Har bir sahifada kerak bo'ladigan narsalar: flash xabarlar va bildirishnomalar soni.
    Asl Flaskdagi @app.context_processor inject_notifications() bilan bir xil mantiq."""
    flashes = pop_flashes(request)

    def get_flashed_messages(with_categories=False):
        if with_categories:
            return flashes
        return [m for _, m in flashes]

    try:
        db = get_db(request)
        if get_setting(db, "pin_hash", "") and not request.session.get("auth"):
            notif_count = 0
        else:
            notif_count = len(build_notifications(db))
    except Exception:  # bildirishnoma xatosi sahifani buzmasin
        notif_count = 0

    return {"get_flashed_messages": get_flashed_messages, "notif_count": notif_count}

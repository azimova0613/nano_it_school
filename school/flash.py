"""Flask'dagi flash(message, category) / get_flashed_messages() bilan bir xil ishlaydigan
juda kichik yordamchi — sessiyada saqlanadi, o'qilganda tozalanadi."""


def flash(request, message, category="message"):
    bucket = request.session.get("_flashes", [])
    bucket.append([category, message])
    request.session["_flashes"] = bucket
    request.session.modified = True


def pop_flashes(request):
    """Sessiyadagi barcha xabarlarni olib, tozalaydi (bir marta render uchun)."""
    return request.session.pop("_flashes", [])

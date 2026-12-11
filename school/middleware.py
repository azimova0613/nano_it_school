"""Flask'dagi ikkita narsani almashtiradi:
1) @app.teardown_appcontext close_db          -> DbTeardownMiddleware
2) @app.before_request auth_guard (PIN tekshiruvi) -> AuthGuardMiddleware
Mantiq (nima qachon yopilishi/kim kira olishi) asl koddagi bilan bir xil."""
import os
from urllib.parse import quote

from django.conf import settings
from django.http import HttpResponseRedirect, JsonResponse
from django.urls import Resolver404, resolve, reverse

from .core import get_setting
from .dbutil import close_db, get_db
from .flash import flash

REQUIRE_PIN = os.environ.get("NANO_REQUIRE_PIN") == "1"


class DbTeardownMiddleware:
    """Har bir so'rov tugagach ochilgan sqlite ulanishini yopadi."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        try:
            response = self.get_response(request)
        finally:
            close_db(request)
        return response


class AuthGuardMiddleware:
    """Asl auth_guard() bilan bir xil: PIN o'rnatilmagan bo'lsa (yoki server rejimida
    emas bo'lsa) hammaga ochiq; PIN bor bo'lsa, sessiyada auth bo'lmaguncha /kirish ga
    yo'naltiradi. /api/ so'rovlari uchun 401 JSON qaytaradi."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        resp = self._check(request)
        if resp is not None:
            return resp
        return self.get_response(request)

    def _check(self, request):
        if request.path.startswith(settings.STATIC_URL):
            return None
        try:
            match = resolve(request.path)
        except Resolver404:
            return None
        endpoint = match.url_name
        if endpoint in (None, "kirish"):
            return None

        db = get_db(request)
        if not get_setting(db, "pin_hash", ""):
            # serverda (NANO_REQUIRE_PIN=1) PIN o'rnatilmaguncha boshqa sahifalar yopiq
            if REQUIRE_PIN and endpoint != "s_xavfsizlik":
                if request.path.startswith("/api/"):
                    return JsonResponse({"ok": False, "error": "Avval PIN o‘rnating"}, status=401)
                flash(request, "Ma‘lumotlar himoyasi uchun avval PIN o‘rnating", "error")
                return HttpResponseRedirect(reverse("s_xavfsizlik"))
            return None
        if request.session.get("auth"):
            return None
        if request.path.startswith("/api/"):
            return JsonResponse({"ok": False, "error": "Avval PIN kiriting"}, status=401)
        nxt = request.path if request.method == "GET" else None
        url = reverse("kirish")
        if nxt:
            url += "?next=" + quote(nxt, safe="")
        return HttpResponseRedirect(url)

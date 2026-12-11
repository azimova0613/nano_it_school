"""URL yo'llari. Har bir yo'l asl Flask ilovasidagi xuddi shu manzil (path) va
xuddi shu endpoint nomi bilan ro'yxatdan o'tgan — shuning uchun shablonlardagi
url_for(...) chaqiruvlari o'zgarishsiz ishlayveradi."""
from django.urls import path

from . import views, views_settings, views_sms

urlpatterns = [
    path("", views.index, name="index"),
    path("qabul", views.qabul, name="qabul"),
    path("oquvchilar", views.oquvchilar, name="oquvchilar"),
    path("oquvchilar/<int:student_id>", views.oquvchi, name="oquvchi"),
    path("oquvchilar/<int:student_id>/guvohnoma", views.guvohnoma, name="guvohnoma"),
    path("oquvchilar/<int:student_id>/tahrir", views.tahrir, name="tahrir"),
    path("oquvchilar/<int:student_id>/ochirish", views.ochirish, name="ochirish"),
    path("qarzlar", views.qarzlar, name="qarzlar"),
    path("kelmaganlar", views.kelmaganlar, name="kelmaganlar"),
    path("chek/<int:payment_id>", views.chek, name="chek"),
    path("hisobotlar", views.hisobotlar, name="hisobotlar"),
    path("tolovlar", views.tolovlar, name="tolovlar"),
    path("davomat", views.davomat, name="davomat"),

    path("api/attendance", views.api_attendance, name="api_attendance"),
    path("api/payments", views.api_payments, name="api_payments"),
    path("api/sms/log", views_sms.api_sms_log, name="api_sms_log"),

    path("kirish", views_settings.kirish, name="kirish"),
    path("chiqish", views_settings.chiqish, name="chiqish"),
    path("sozlamalar/xavfsizlik", views_settings.s_xavfsizlik, name="s_xavfsizlik"),
    path("sozlamalar", views_settings.sozlamalar, name="sozlamalar"),
    path("sozlamalar/umumiy", views_settings.s_umumiy, name="s_umumiy"),
    path("sozlamalar/guruhlar", views_settings.s_guruhlar, name="s_guruhlar"),
    path("sozlamalar/guruhlar/yangi", views_settings.s_guruh, {"gid": None}, name="s_guruh"),
    path("sozlamalar/guruhlar/<int:gid>", views_settings.s_guruh, name="s_guruh"),
    path("sozlamalar/guruhlar/<int:gid>/ochirish", views_settings.s_guruh_ochirish, name="s_guruh_ochirish"),
    path("sozlamalar/vaqtlar/qosh", views_settings.s_vaqt_qosh, name="s_vaqt_qosh"),
    path("sozlamalar/vaqtlar/<int:sid>/ochirish", views_settings.s_vaqt_ochirish, name="s_vaqt_ochirish"),
    path("sozlamalar/yonalishlar", views_settings.s_yonalishlar, name="s_yonalishlar"),
    path("sozlamalar/yonalishlar/qosh", views_settings.s_yonalish_qosh, name="s_yonalish_qosh"),
    path("sozlamalar/yonalishlar/<int:cid>", views_settings.s_yonalish_saqla, name="s_yonalish_saqla"),
    path("sozlamalar/yonalishlar/<int:cid>/ochirish", views_settings.s_yonalish_ochirish,
         name="s_yonalish_ochirish"),
    path("sozlamalar/zaxira", views_settings.s_zaxira, name="s_zaxira"),
    path("sozlamalar/zaxira/yuklab", views_settings.s_zaxira_yuklab, name="s_zaxira_yuklab"),
    path("sozlamalar/zaxira/tiklash", views_settings.s_tiklash, name="s_tiklash"),
    path("eksport/oquvchilar.xlsx", views_settings.eksport_oquvchilar, name="eksport_oquvchilar"),
    path("eksport/hisobot.xlsx", views_settings.eksport_hisobot, name="eksport_hisobot"),
    path("bildirishnomalar", views_settings.bildirishnomalar, name="bildirishnomalar"),

    path("sms", views_sms.sms_bosh, name="sms_bosh"),
    path("sms/sozlamalar", views_sms.sms_sozlamalar, name="sms_sozlamalar"),
    path("sms/tarix", views_sms.sms_tarix, name="sms_tarix"),
    path("sms/<str:kind>", views_sms.sms_royxat, name="sms_royxat"),
]

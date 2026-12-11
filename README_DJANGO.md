# Nano IT School — Django versiyasi

Bu — sizning Flask ilovangizning **Django**'ga o'tkazilgan varianti. Talabingizga ko'ra,
loyihaning **hech bir bo'limi, dizayni va funksionalligi o'zgartirilmagan**:

- Barcha HTML shablonlar (`templates/`) va CSS/JS fayllar (`static/`) **so'zma-so'z** ko'chirildi.
  Bu Django'ning odatiy shablon tiliga emas, balki asl loyihada ishlatilgan **haqiqiy Jinja2**
  motoriga ulanish orqali amalga oshirildi (`TEMPLATES` sozlamasida Jinja2 backend), shuning
  uchun `{% from ... import icon %}` kabi makrolar, `loop.index`, `{% set a, b = ... %}` va
  boshqa Jinja2 xususiyatlari hech qanday o'zgarishsiz ishlayveradi.
- Barcha biznes-mantiq (`core.py` dagi SQL so'rovlar, hisob-kitoblar, SMS matni tayyorlash,
  kurs progressi, to'lov/qarz hisoblari) **harfma-harf bir xil** qoldirildi — faqat Flask'ning
  `g` obyekti o'rniga Django so'rovi (`request`) ishlatildi (bu shunchaki texnik zarurat, mantiq
  o'zgarmagan).
- `qr.py` (QR-kod yaratuvchi) va `xlsx.py` (Excel yaratuvchi) — Flask'ga bog'liq bo'lmagani
  uchun **hech qanday o'zgarishsiz** ko'chirildi.
- Barcha sahifa manzillari (`/qabul`, `/oquvchilar/<id>`, `/tolovlar`, `/api/attendance` va h.k.)
  **aynan bir xil** qoldirildi.
- PIN tizimi xuddi avvalgidek ishlaydi: bir xil `werkzeug.security` kutubxonasi orqali parol
  xeshlanadi (shu sababli eski `school.db` faylidagi PIN ham ishlayveradi).

O'zgargan narsa — faqat "qurilma" (Flask → Django): marshrutlash (`urls.py`), so'rov/javob
ishlov berish, sessiya va flash-xabarlar — bular Djangoning o'z usuliga moslashtirildi,
chunki boshqa yo'l yo'q (bu aynan sizning so'ragan narsangiz — Djangoga o'tkazish).

## O'rnatish

```bash
pip install -r requirements.txt
python manage.py migrate          # faqat Django sessiyasi uchun kichik bazani tayyorlaydi
python manage.py runserver
```

Brauzerda: <http://127.0.0.1:8000>

Birinchi marta ishga tushganda `school.db` (asl ma'lumotlar bazangiz — o'quvchilar, to'lovlar
va h.k.) avtomatik yaratiladi, xuddi asl Flask ilovasida bo'lgani kabi (7 ta demo o'quvchi bilan,
agar `NANO_DEMO=0` qilib qo'yilmasa).

**Eskidan `school.db` faylingiz bo'lsa** — uni shu loyiha ildiziga (`manage.py` bilan bir joyga)
qo'ying, hech narsa qilish shart emas, Django uni xuddi Flask kabi ishlatadi.

## Muhit o'zgaruvchilari (asl loyihadagilar bilan bir xil)

- `NANO_DB` — baza fayli yo'li (standart: `school.db`)
- `NANO_DEMO=0` — demo o'quvchilarsiz boshlash
- `NANO_REQUIRE_PIN=1` — serverda PIN o'rnatilmaguncha panel yopiq bo'lishi
- `NANO_HTTPS=1` — sessiya cookie faqat HTTPS orqali
- `NANO_DEBUG=0` — production rejimi (Django DEBUG=False)
- `SECRET_KEY` — agar o'rnatilmasa, avvalgidek bazaga avtomatik yoziladi

## Muhim eslatma — sinov haqida

Ushbu suhbat ichidagi muhitda internet yo'q, shu sababli **Django'ning o'zini o'rnatib,
serverni real ishga tushirib ko'rish imkoni bo'lmadi**. Buning o'rniga quyidagilarni alohida-
alohida sinab, muvaffaqiyatli ishlashini tasdiqladim (`smoke_test.py` shu sinovni o'z ichiga
oladi — Django shart emas, `python3 smoke_test.py` bilan ishga tushirsangiz bo'ladi):

- `core.py` dagi barcha funksiyalar haqiqiy SQLite bazasida ishga tushirildi (jadval yaratish,
  demo ma'lumot, to'lov/qarz/davomat hisoblari — hammasi to'g'ri natija berdi).
- Barcha 24 ta HTML shablon **haqiqiy Jinja2 motorida**, Django'da ishlatiladigan aynan shu
  `url_for`/filtr kodlari bilan, real ma'lumotlar bilan render qilindi — xatosiz o'tdi.
- `qr.py` va `xlsx.py` ishlayotgani tekshirildi.
- Barcha Python fayllar sintaktik xatosiz ekanligi tekshirildi.

Lekin Django'ning o'zi (marshrutlash, sessiya, middleware zanjiri) shu muhitda ishga tushirib
ko'rilmadi, chunki `pip install django` uchun internet kerak edi, bu yerda yo'q edi. Shuning
uchun **birinchi marta ishga tushirganingizda** (`python manage.py runserver`) sahifalarni
birma-bir ko'rib chiqishingizni so'rayman — mantiqiy xatolar bo'lmasligi kerak, lekin kichik
"ko'z-qarash" xatolari (masalan, bitta manzilda kichik tipografik xato) real brauzerda sinovdan
o'tmagani uchun 100% kafolat berolmayman.

## Fayl tuzilishi

```
manage.py                  # Django boshqaruv buyrug'i (asl: python app.py)
nanoproject/settings.py    # Django sozlamalari (asl: core.py dagi app.config)
nanoproject/urls.py        # bosh marshrut fayli
nanoproject/jinja2_env.py  # url_for, static, som/dmy/initials/name_parts/tojson filtrlari
school/core.py             # biznes-mantiq (asl core.py, Flask qismisiz)
school/views.py            # asosiy sahifalar (asl app.py)
school/views_settings.py   # sozlamalar/PIN/zaxira/Excel (asl settings_views.py)
school/views_sms.py        # SMS bo'limi (asl sms.py)
school/qr.py, xlsx.py      # o'zgarishsiz
school/middleware.py       # PIN tekshiruvi + baza ulanishini yopish
school/urls.py             # barcha sahifa manzillari
templates/, static/        # o'zgarishsiz
```

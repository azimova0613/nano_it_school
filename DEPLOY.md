# aHost serveriga joylash (Django versiyasi)

## 1. Fayllarni yuklash
1. aHost kabinetiga (cPanel) kiring → **File Manager**.
2. Loyiha zipini **public_html ichiga emas**, uy papkasiga (`/home/foydalanuvchi/`) yuklab,
   **Extract** qiling. Natijada `/home/foydalanuvchi/nano_django/` (yoki arxiv ichidagi papka nomi)
   bo'ladi. (Baza fayli saytdan ochilib ketmasligi uchun public_html ichida bo'lmasligi kerak.)

## 2. Python ilovasini yaratish
cPanel → **Setup Python App** → **Create Application**:
- Python version: 3.10 yoki yuqori
- Application root: loyiha papkasi (masalan `nano_django`)
- Application URL: kerakli domen yoki pastki domen (masalan `panel.sizningsayt.uz`)
- Application startup file: `passenger_wsgi.py`
- Application Entry point: `application`

Yaratgach, shu sahifadagi **Run Pip Install** (yoki `requirements.txt` ni qo'shish) orqali
Django/Jinja2/Werkzeug o'rnating. Terminal orqali (yoki cPanel "Run" tugmasi bilan) bir marta:

```bash
python manage.py migrate
```

buyrug'ini ishga tushiring (bu faqat Django'ning o'z sessiya jadvalini tayyorlaydi — o'quvchilar
ma'lumotlari `school.db` da, bunga tegmaydi). So'ng **Restart** bosing.

## 3. HTTPS (majburiy)
cPanel → **SSL/TLS Status** → domen uchun **AutoSSL / Let's Encrypt** ni yoqing. HTTPS bo'lmasa,
PIN sessiyasi va chop etish to'g'ri ishlamasligi mumkin.

## 4. Birinchi kirish
Saytni oching. Panel **avval PIN o'rnatishni so'raydi** (4–8 raqam). Buni darhol o'zingiz qiling,
aks holda ma'lumotlarga boshqa odam ham kirib qolishi mumkin. PIN o'rnatilmaguncha boshqa
sahifalar yopiq (`NANO_REQUIRE_PIN=1` — `passenger_wsgi.py` da standart qilib qo'yilgan).

## 5. Ma'lumotlarni eski (Flask) versiyadan ko'chirish
Agar avval Flask versiyasi ishlagan bo'lsa: undagi `school.db` faylini shu Django loyihasining
ildiz papkasiga (`manage.py` bilan bir joyga) nusxalang — boshqa hech narsa qilish shart emas,
jadval tuzilishi bir xil. Yoki: Sozlamalar → Zaxira nusxa → yuklab oling, so'ng yangi serverda
shu bo'limdan «Tiklash» bilan yuklang.

## Muhim
- Doimiy zaxira: Sozlamalar → Zaxira nusxa orqali haftada kamida bir marta yuklab oling.
- Ma'lumotlar `school.db` faylida (ilova papkasida). Ilovani yangilaganda shu faylni o'chirmang.
  Django'ning o'z `django_session.db` fayli alohida — u faqat kirish sessiyasini saqlaydi.
- Yangilash: yangi zipni shu papkaga **Extract (ustiga yozish)** qiling, `school.db` va
  `django_session.db` fayllarini saqlab qoling, so'ng Setup Python App'da **Restart** bosing.
- Agar tarifingizda «Setup Python App» yo'q bo'lsa, Python qo'llab-quvvatlanmaydi. Bu holda
  aHost qo'llab-quvvatlashidan Python yoki VPS tarifini so'rang.

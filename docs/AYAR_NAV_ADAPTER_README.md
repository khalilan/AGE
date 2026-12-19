# آداپتور فقط‌خواندنی NAV عیار

## وضعیت و محدودیت
این آداپتور فقط یک مرز دریافت محافظه‌کارانه است. در مخزن، endpoint رسمی NAV عیار و قرارداد پاسخ خامِ مستندشده پیدا نشد؛ بنابراین هیچ URL ارائه‌دهنده یا مسیر API حدس زده نشده است. تا زمان معرفی منبع مستند، اجرا بدون تنظیمات خروجی `not_checked` و مقادیر `null` می‌دهد.

آداپتور:
- فقط درخواست HTTP `GET` به URL صریح HTTPS انجام می‌دهد؛ redirect را رد می‌کند.
- هیچ کلید، cookie یا اعتبارنامه‌ای را در URL نمی‌پذیرد.
- endpoint و نگاشت فیلدهای اختصاصی هیچ ارائه‌دهنده‌ای را حدس نمی‌زند.
- NAV و قیمت بازار را از دو منبع مستقل می‌گیرد.
- فقط داده مثبت با واحد قراردادی IRR per unit را می‌پذیرد.
- تازگی و اختلاف timestamp را کنترل می‌کند؛ در صورت رد، premium/discount برابر null است.
- خروجی را با `schemas/ayar-nav.schema.json` اعتبارسنجی می‌کند.
- به پرتفوی، Supabase، UI یا feed تولید دسترسی نوشتن ندارد.

## قرارداد پاسخ منبع
هر دو endpoint باید JSON با این ساختار نرمال‌شده برگردانند:

```json
{
  "value": 125000,
  "asOf": "2026-12-19T09:59:00Z",
  "source": {
    "id": "provider-documented-source-id",
    "name": "Provider/source name",
    "recordId": "optional-source-record-id"
  }
}
```

این نمونه صرفاً توضیح ساختار است و داده واقعی یا NAV فعلی نیست. `value` ریال به‌ازای هر واحد است؛ `asOf` باید timezone داشته باشد. اگر منبع پاسخ متفاوتی دارد، باید پس از مستندشدن آن provider، یک mapper مستقل و آزموده اضافه شود؛ پاسخ خام نباید بی‌صدا به این قرارداد تعبیر شود.

## اجرا
متغیرهای محیطی:
- `AYAR_NAV_SOURCE_URL`: endpoint مستند NAV ابطال عیار.
- `AYAR_MARKET_PRICE_SOURCE_URL`: endpoint مستقل قیمت بازار عیار.

```bash
python scripts/fetch_ayar_nav.py
```

یا با پارامتر صریح:
```bash
python scripts/fetch_ayar_nav.py --nav-url https://provider.example/nav --market-price-url https://market.example/price --max-skew-seconds 120 --max-age-seconds 900
```

به‌صورت پیش‌فرض فقط JSON روی stdout چاپ می‌شود. نوشتن فایل فقط با تعیین صریح `--out` انجام می‌شود. هرگونه خطای دریافت، JSON نامعتبر، redirect، پاسخ غیر JSON، timestamp نامعتبر یا داده stale به مقدار ساختگی تبدیل نمی‌شود.

## آزمون
```bash
python -m unittest discover -s tests -p "test_ayar_nav_adapter.py" -v
```
تمام آزمون‌ها با fixture مصنوعی و fetcher تزریقی اجرا می‌شوند؛ آزمون‌ها هیچ درخواست شبکه‌ای واقعی ندارند.

## عدم فعال‌سازی
این adapter در داشبورد تولید، Supabase، زمان‌بندی خودکار یا pipeline قیمت بازار متصل نشده است. فعال‌سازی بعدی نیازمند URL رسمی مستند، نمونه پاسخ مجاز، تأیید واحد و provenance و بررسی مجزای انتشار است.

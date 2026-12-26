# PETINO Backend

بک‌اند سامانه **PETINO**؛ پلتفرمی برای معرفی مراکز خدمات حیوانات خانگی و مدیریت خدمات، ظرفیت، زمان‌بندی، رزرو و پرداخت آزمایشی.

- Repository: https://github.com/moeinlab/petino-backend
- Frontend: https://github.com/moeinlab/petino-front
- Production API: https://petino-backend.onrender.com
- API prefix: `/api/v1`
- Interactive API docs: `/docs` (در صورت فعال بودن در محیط اجرا)

## قابلیت‌ها

- احراز هویت و مدیریت حساب با JWT و نقش‌های `pet_owner`، `center_admin` و `system_admin`.
- ثبت و مدیریت پروفایل حیوانات خانگی.
- فهرست عمومی مراکز، جست‌وجو/فیلتر بر اساس نوع و شهر، جزئیات مرکز و خدمات فعال.
- ثبت مرکز توسط مدیر مرکز و فرایند ارسال برای بررسی و تأیید مدیر سیستم.
- مدیریت خدمات، ساعات کاری، مدارک مرکز و بازه‌های زمانی مسدود.
- پشتیبانی از مدل‌های رزرو متناسب با نوع مرکز:
  - **Vet / Grooming:** رزرو زمان‌محور و ظرفیت هر نوبت.
  - **Daycare:** نوبت‌های زمان‌محور با ظرفیت هر بازه.
  - **Boarding:** رزرو بازه تاریخ با ظرفیت روزانه و شمارنده رزروهای هر روز.
- ایجاد رزرو، نگه‌داشت موقت ظرفیت، پرداخت آزمایشی، تأیید پرداخت و لغو رزرو.
- محاسبه مبلغ پرداخت کامل یا پیش‌پرداخت و محاسبه بازپرداخت بر اساس قواعد لغو.
- پنل مدیر مرکز و پنل مدیریت سیستم.
- اعلان‌ها، آپلود مدارک و تصاویر/فایل‌های عمومی از مسیر `/uploads`.
- اجرای حلقه پس‌زمینه برای منقضی‌کردن نگه‌داشت‌های پرداختِ منقضی‌شده.

## فناوری‌ها

- Python
- FastAPI و Uvicorn
- SQLAlchemy 2 (Async ORM)
- PostgreSQL و asyncpg
- Alembic برای Migrationهای دیتابیس
- Pydantic v2 و pydantic-settings
- JWT با python-jose
- Passlib و bcrypt

## ساختار پروژه

```text
app/
  api/                 # ثبت و تجمیع API routerها
  core/                # تنظیمات، وابستگی‌ها و امنیت
  db/                  # Base و اتصال async دیتابیس
  jobs/                # کارهای پس‌زمینه مانند انقضای holdها
  models/               # مدل‌های SQLAlchemy
  schemas/               # ورودی/خروجی و اعتبارسنجی Pydantic
  services/              # منطق کسب‌وکار و عملیات دیتابیس
  utils/                 # ابزارهای مشترک
  main.py                # ساخت FastAPI app و middlewareها
alembic/
  versions/              # تاریخچه تغییرات schema
scripts/                 # اسکریپت‌های کمکی و داده نمونه
tests/                   # تست‌های قواعد رزرو و اعتبارسنجی
requirements.txt
docker-compose.yml
alembic.ini
```

## پیش‌نیازها

- Python 3.11 یا نسخه سازگار با وابستگی‌های پروژه
- PostgreSQL 16 (یا Docker برای اجرای PostgreSQL)
- Git

## راه‌اندازی محلی

### 1. دریافت پروژه و ساخت محیط مجازی

```bash
git clone https://github.com/moeinlab/petino-backend.git
cd petino-backend

python -m venv .venv
```

فعال‌سازی محیط مجازی:

```bash
# Linux / macOS
source .venv/bin/activate

# Windows PowerShell
.venv\\Scripts\\Activate.ps1
```

### 2. نصب وابستگی‌ها

```bash
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### 3. اجرای PostgreSQL با Docker

فایل Compose فقط دیتابیس را اجرا می‌کند؛ خود API را در مرحله بعد به‌صورت محلی اجرا می‌کنیم.

```bash
docker compose up -d db
docker compose ps
```

تنظیمات پیش‌فرض دیتابیس محلی:

| مورد | مقدار |
|---|---|
| Host | `localhost` |
| Port | `5432` |
| Database | `petino` |
| Username | `petino` |
| Password | `petino_pass` |

برای محیط واقعی یا سرور، رمز پیش‌فرض را تغییر دهید.

### 4. تنظیم متغیرهای محیطی

در ریشه پروژه یک فایل `.env` بسازید:

```env
DATABASE_URL=postgresql+asyncpg://petino:petino_pass@localhost:5432/petino
JWT_SECRET=replace-this-with-a-long-random-secret
JWT_ALGORITHM=HS256
ACCESS_TOKEN_MINUTES=30
REFRESH_TOKEN_DAYS=7
HOLD_MINUTES=15
PREPAYMENT_PERCENT=20
CORS_ORIGINS=["http://localhost:5173"]
UPLOAD_DIR=uploads
MAX_UPLOAD_SIZE=5242880
```

نکته‌ها:
- `DATABASE_URL` باید از درایور async یعنی `asyncpg` استفاده کند.
- `JWT_SECRET` را در محیط واقعی با یک مقدار تصادفی و محرمانه جایگزین کنید.
- `CORS_ORIGINS` یک لیست از originهای مجاز فرانت‌اند است؛ آدرس محیط Deploy را نیز در آن قرار دهید.
- فایل `.env` را commit نکنید.

### 5. اجرای Migrationها

پس از آماده‌شدن دیتابیس و تنظیم `.env`:

```bash
alembic upgrade head
```

برای مشاهده نسخه فعلی دیتابیس:

```bash
alembic current
```

برای مشاهده تاریخچه Migrationها:

```bash
alembic history
```

برای ساخت Migration جدید پس از تغییر مدل‌ها:

```bash
alembic revision --autogenerate -m "describe_the_change"
```

فایل Migration تولیدشده را پیش از اجرای `alembic upgrade head` بازبینی کنید. در محیط Deploy نیز Migrationها باید روی همان دیتابیسی اجرا شوند که برنامه از آن استفاده می‌کند.

### 6. اجرای API

```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

آدرس‌های محلی:

- Health check: http://localhost:8000/health
- Swagger UI: http://localhost:8000/docs
- ReDoc: http://localhost:8000/redoc
- API base: http://localhost:8000/api/v1

## اجرای تست‌ها

تست‌های موجود با کتابخانه استاندارد `unittest` نوشته شده‌اند:

```bash
python -m unittest discover -s tests -v
```

بعضی تست‌ها صرفاً قواعد و Schemaها را بررسی می‌کنند؛ برای تست‌های وابسته به دیتابیس باید PostgreSQL تست در دسترس باشد و متغیرهای محیطی تست به آن اشاره کنند. از دیتابیس داده واقعی برای اجرای تست استفاده نکنید.

## گروه‌های اصلی API

تمام مسیرهای API زیر پیشوند `/api/v1` قرار دارند.

| گروه | مسیر پایه | کاربرد |
|---|---|---|
| احراز هویت | `/auth` | ثبت‌نام، ورود، refresh، پروفایل و تغییر رمز |
| مراکز عمومی | `/centers` | فهرست، شهرها، جزئیات، خدمات و availability |
| حیوانات | `/pets` | CRUD حیوانات متعلق به کاربر |
| رزروها | `/reservations` | ایجاد، فهرست، جزئیات، پرداخت، تأیید پرداخت و لغو |
| پنل مرکز | `/center-admin` | اطلاعات مرکز، ساعات کاری، خدمات، ظرفیت روزانه و زمان‌های مسدود |
| مدیریت سیستم | `/admin` | مدیریت کاربران، مراکز، خدمات، حیوانات و رزروها |
| اعلان‌ها | `/notifications` | فهرست اعلان‌ها و وضعیت خوانده‌شدن |

برای مشاهده Schema دقیق درخواست‌ها، پاسخ‌ها و کدهای وضعیت، از Swagger در مسیر `/docs` استفاده کنید.

## قواعد مهم دامنه

- کاربران با نقش مدیر مرکز، نوع مرکز خود را هنگام ثبت‌نام مشخص می‌کنند؛ این نوع باید با نوع مرکز ثبت‌شده سازگار بماند.
- مرکز تا زمان طی‌شدن فرایند بررسی/تأیید، در فهرست عمومی قابل نمایش نیست.
- برای سرویس‌های زمان‌محور، رزرو باید با ساعات کاری، مدت سرویس، ظرفیت نوبت و بازه‌های مسدود سازگار باشد.
- برای Boarding، ظرفیت بر اساس تاریخ نگهداری می‌شود و ظرفیت هر روز نباید از تعداد رزروهای ثبت‌شده آن روز کمتر شود.
- پرداخت در این نسخه **درگاه واقعی بانکی نیست**؛ جریان پرداخت شبیه‌سازی شده و نتیجه موفق/ناموفق از طریق endpoint تأیید پرداخت ثبت می‌شود.
- نگه‌داشت موقت رزروهای پرداخت‌نشده پس از پایان مهلت، توسط job پس‌زمینه آزاد می‌شود.

## اجرای دیتابیس در Docker و تفاوت آدرس‌ها

در اجرای محلی API روی سیستم میزبان، آدرس دیتابیس معمولاً `localhost:5432` است. اگر API را هم داخل Docker و در همان شبکه Compose اجرا کردید، Host باید نام سرویس دیتابیس یعنی `db` باشد؛ برای مثال:

```env
DATABASE_URL=postgresql+asyncpg://petino:petino_pass@db:5432/petino
```

از `localhost` داخل کانتینر API برای دسترسی به کانتینر دیتابیس استفاده نکنید؛ در آن حالت localhost به خود کانتینر API اشاره می‌کند.

## استقرار (Deployment)

برای استقرار API روی سرویس‌هایی مانند Render:

1. مخزن بک‌اند را به‌عنوان Web Service متصل کنید.
2. یک PostgreSQL managed بسازید و آدرس اتصال داخلی/مناسب همان سرویس را در `DATABASE_URL` قرار دهید.
3. متغیرهای محیطی موردنیاز، به‌خصوص `JWT_SECRET` و `CORS_ORIGINS` را تنظیم کنید.
4. دستور Start را روی نمونه زیر قرار دهید:

   ```bash
   uvicorn app.main:app --host 0.0.0.0 --port $PORT
   ```

5. قبل از استفاده از نسخه جدید، Migrationهای جدید را روی دیتابیس مقصد اجرا کنید:

   ```bash
   alembic upgrade head
   ```

6. مسیر `/health` را برای بررسی سلامت سرویس استفاده کنید.

فایل‌های آپلودی در مسیر `UPLOAD_DIR` ذخیره می‌شوند. در محیط‌های دارای filesystem موقت، برای ماندگاری فایل‌ها باید Persistent Disk یا فضای ذخیره‌سازی دائمی مناسب تنظیم شود.

## داده نمونه

در صورت نیاز به داده نمایشی، اسکریپت seed موجود در پروژه را بررسی کنید. دستور اجرای آن:

```bash
python -m scripts.seed
```

این اسکریپت را فقط روی دیتابیس توسعه/آزمایش اجرا کنید و پیش از اجرا محتوای آن را بررسی کنید.

## مجوز

مجوز استفاده و توزیع در این مخزن مشخص نشده است. برای استفاده خارج از محدوده پروژه، با مالک مخزن هماهنگ کنید.

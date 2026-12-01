# گزارش حسابرسی و پایلوت بُعد LIGHT

## تصمیم نهایی: NO-GO

کامپین کامل ۲۳۲۴ وظیفه اجرا نشد و نباید اجرا شود. علت اصلی عدم آمادگی این است که backend الزامی `ilp`/KONT در هر اجرای پایلوت با کد خروج ۲ به‌خوبی حل نمی‌شود و همه خروجی‌های این الگوریتم به partition fallback بازمی‌گردند. بنابراین اجرای واقعی مستقل IP-KONT اثبات نشده است.

بازاجرای اصلاح‌شدهٔ پایلوت دارای **۶۴ رکورد کامل** و **۰ خطا** است و همهٔ ۶۴ خروجی توسط pyutils 0.2.0 معتبر رسمی شدند.

## وضعیت مخزن

فایل‌های ایجادشده در این مرحله شامل runner و تست‌ها هستند. تغییرات کد نهایی فقط اصلاح attribution در `LocalSearch.cpp` و تست‌ها/runner کمپین است. هیچ ورودی رسمی تغییر نکرد، هیچ commit یا push انجام نشد.

## مجموعه داده

- classification method: `relative_workload`

- classification version: `cgshop-contest-relative-workload-v1`

- تعداد LIGHT: 83

- توزیع cutter: 53 تک‌بُرش، 29 دو‌بُرش، 1 سه‌بُرش

- manifest: `/Users/amirpartovi/Desktop/Codes/cgshop2027/build/benchmarks/tier-light-audit-20261201T000642Z/input/light-manifest.tsv`

- SHA-256 manifest: `965689d98785bf99bb2588bd45670b671c13b9f95eb82d18281d71aa1b500b23`


## نمونه‌های پایلوت

| اسلات | UID | cutter | raster workload | anchor | SHA-256 |
|---|---|---:|---:|---:|---|
| A | `ics39603_9468_1l5` | 1 | 4290400 | 9468 | `1bfe30ac59bdc1079d9fa8237626c01b4022af8010916a2d14bb0b2bd5aeb9c8` |
| B | `iso331_102k_2p3` | 2 | 73509840 | 101536 | `5d80220410e890da054229e4c45879f1b45d69d1be38b982959ade7e9ac8544a` |
| C | `bgf4475_195k_3l3` | 3 | 118765440 | 195012 | `30cf3a3eb83a8aeb23c260bc5631f656bf2f4f435fcfcc46e602ba7f836804d5` |
| D | `srpg22373_26k_1p3` | 1 | 197853288 | 25646 | `2be64f7a7b6430ff0801055d249f69fac3c0634c8a556272005f940b7f12d667` |

توجه: B و C و D طبق ویژگی‌های مانیفست انتخاب شدند؛ A کمترین raster workload در LIGHT تک‌بُرش است.

## معماری اجرا

- ۱۲۰ ثانیه solver و ۱۲۰ ثانیه validator مستقل

- memory limit 2048 MiB، 1 thread، 1 benchmark job

- RSS برش process-tree هر 50 ms با `ps`؛ peak نمونه‌ای است نه exact OS HWM

- stdout/stderr، command، solution، result sidecar، RSS/CPU نمونه‌ها ذخیره شدند

- KONT executable: `/Applications/kont72/bin/kont_cmd`

- executable: `build/benchmarks/tier-light-audit-20261201T000642Z/build/release-local-fix-verified-20261201T005311Z/bin/solver`

- executable SHA-256: `0020aae56f15b8c491fe2b4224be961c4e410eb1eaafa2f0373027232feb9715`

## نتایج پایلوت

| Instance | BKS | Producer(s) |
|---|---:|---|
| `bgf4475_195k_3l3` | 67678 | `balanced-greedy` |
| `ics39603_9468_1l5` | 9770 | `frederickson,tsp-cov` |
| `iso331_102k_2p3` | 52592 | `balanced-greedy` |
| `srpg22373_26k_1p3` | 27568 | `frederickson,tsp-cov` |

نتیجهٔ کیفیتی: `balanced-greedy` کمترین median BKS gap در پایلوت حدود 0.88٪ داشت؛ `frederickson/tsp-cov` در دو نمونه نتیجهٔ بهترین را مشترک گرفتند. این‌ها اثبات optimum نیستند.

در instance سه‌بُرش بسیاری از الگوریتم‌ها یا LNS/portfolio paths در 120 ثانیه به partition fallback رسیدند. `decompose` نیز در ۳ از ۴ نمونه به partition fallback رسید. `ilp` در هر چهار نمونه به partition fallback برگشت چون KONT کد خروج ۲ داد.

## نتیجهٔ علمی

- `certified_optimum=null`

- `validated_lower_bound=null`

- `optimality_proved=false`

- `optimality_gap=null`

BKS از فقط موارد official-validated ساخته شد و هیچ نتیجه‌ی fallback را به الگوریتم درخواستی نسبت نداده‌ایم.

## تست‌ها

- 23/23 CTest در build Release جداگانه گذشت.

- تست synthetic campaign: 5 تست گذشت.

- task plan کامل: 2324 slot؛ 996 deterministic، 1245 randomized، 83 decompose.

- Pilot plan: 64 slot؛ 48 deterministic، 12 randomized، 4 decompose.

## موانع NO-GO

1. بحرانی: backend الزامی KONT/IP-KONT آماده نیست یا در این محیط کد ۲ می‌دهد؛ هر خروجی ilp به partition تبدیل می‌شود.

2. مهم: چند الگوریتم در 120 ثانیه timeout می‌شوند و بودجهٔ full campaign از چهار instance قابل اتکا نیست.

3. مهم: runner جدید و pause/resume برای full campaign باید با اجرای resume synthetic تایید شود؛ در این فاز فقط lifecycle پایه و Pilot اجرا شد.

## دستور بعدی full campaign (آماده‌سازی، نه اجرا)

```bash
cd /Users/amirpartovi/Desktop/Codes/cgshop2027
.venv/bin/python -B scripts/tier_light_campaign.py run-full --light-manifest build/benchmarks/tier-light-audit-20261201T000642Z/input/light-manifest.tsv --solver build/benchmarks/tier-light-audit-20261201T000642Z/build/release-local-fix-verified-20261201T005311Z/bin/solver --output build/benchmarks/tier-light-full-GO-RUN-ID --solver-wall-clock-limit 120 --validation-wall-clock-limit 120 --memory-limit-mib 2048
```

این دستور فعلاً اجرا نشود؛ subcommand `run-full` در پیاده‌سازی فعلی وجود ندارد و وضعیت NO-GO اصلاح backend و بودجه را الزامی می‌کند.

## محل شواهد

- پایلوت: `build/benchmarks/tier-light-pilot-20261201T005336Z`

- audit: `/Users/amirpartovi/Desktop/Codes/cgshop2027/build/benchmarks/tier-light-audit-20261201T000642Z`

---
پایان گزارش — تصمیم نهایی `NO-GO`.


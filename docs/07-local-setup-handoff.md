# تسليم للجلسة المحلية — إعداد VS Code + Playwright

> هذا الملف مكتوب عشان تعطيه لأي جلسة Claude Code جديدة (محلية، داخل VS Code)
> وتبدأ فوراً بنفس السياق، بدون ما تشرح من الصفر.

---

## 1) ليش نحتاج جلسة محلية

الجلسة السحابية (اللي بنت كل شي في هذا المستودع) **ما تقدر تتحكم بمتصفحك** —
لا يوجد أداة computer-use أو Playwright متاحة فيها، وحتى لو كانت متاحة، الاتصال
بمتصفح على جهازك من سيرفر بعيد يحتاج نفق (tunnel) يفضح جلسة تسجيل دخولك
للإنترنت — خطر أمني مرفوض.

**الحل:** جلسة Claude Code محلية على جهازك، مع Playwright MCP محلي، تتحكم
بمتصفح يفتح على جهازك أنت، وتسجّل دخولك أنت بنفسك (كلمة المرور ما تمر
على Claude أبداً).

---

## 2) خطوات الإعداد (مرة وحدة)

### أ) ثبّت Claude Code
- إضافة **Claude Code** من VS Code Marketplace، أو:
  ```bash
  npm install -g @anthropic-ai/claude-code
  ```

### ب) اسحب المستودع وافتح الفرع الصحيح
```bash
git clone https://github.com/alpha-Jasem/hardset
cd hardset
git checkout claude/ai-customer-service-agent-8irh44
```

### ج) فعّل Playwright MCP
أنشئ (أو حدّث) ملف `.mcp.json` في جذر المستودع بهذا المحتوى:

```json
{
  "mcpServers": {
    "playwright": {
      "command": "npx",
      "args": ["@playwright/mcp@latest"]
    }
  }
}
```

(هذا الملف موجود بالفعل في المستودع — تأكد بس إنه موجود قبل ما تبدأ.)

### د) افتح جلسة Claude Code داخل مجلد المشروع
أول رسالة تكتبها للجلسة الجديدة:

> اقرأ `README.md` و `docs/*.md` كامل عشان تفهم المشروع، بعدين افتح متصفح
> (Playwright) واذهب لـ `salla.partners` عشان أسجّل دخولي بنفسي، وبعدها
> ساعدني أكمل إنشاء تطبيق (Custom App) وأطلع Access Token.

---

## 3) وين وصلنا (الحالة الحالية)

### جاهز ومنشور على n8n (`https://n8n.madar.software`)

| # | الوركفلو | ID | الحالة |
|---|---|---|---|
| 1 | `OHS — Policy & Knowledge Sync` | `P11FtqIAcfU7FBLj` | منشور، غير مفعّل |
| 2 | `OHS — Customer Service Agent` | `I9YE9mSo7GHlwben` | منشور، غير مفعّل |
| 3 | `OHS — Human Loop` | `XWFLWMQT72GmTbyL` | منشور، غير مفعّل |
| 4 | `OHS — Restock & Campaign Broadcaster` | `EUgQEjHrIyWlzVfc` | منشور، غير مفعّل |

+ 5 جداول بيانات (`ohs_policies`, `ohs_product_interest`, `ohs_cashback_approvals`,
`ohs_escalations`, `ohs_contact_log`) + كل التوثيق في `docs/`.

### الشيء الوحيد الناقص عشان يشتغل: اعتمادات API

في n8n (Credentials) عندنا اعتماد واحد باسم `salla` (Header Auth) —
**بدون Value وبالاسم الغلط.** المطلوب:

1. **إعادة تسميته لـ `Salla Admin API`** بالضبط (هذا الاسم اللي الوركفلوهات
   تبحث عنه)
2. **تعبئة Value** بالشكل: `Bearer <التوكن>`
3. **التوكن نفسه** يُستخرج من `salla.partners`:
   - Create App → **Custom App** (مو Public App)
   - اسم أي شي، مثلاً `OHS Agent`
   - فعّل الصلاحيات: `orders.read`, `orders.read_write`, `products.read`,
     `customers.read`
   - اضغط **Install / Generate Access Token**
4. **نفس الشي لـ OTO** — اعتماد باسم `OTO API` (Header أو Bearer Auth حسب
   توثيق OTO تحديداً)، + رابطين ناقصين:
   - رابط تتبّع الشحنة (endpoint)
   - رابط إنشاء تذكرة الشحن (endpoint)

### بعد ما تجهز التوكنات

ارجع للجلسة السحابية (نفس هالمحادثة) وقل «خلصت التوكنات» — أنا أربطها
بكل العُقد اللي تحتاجها عبر أداة `setNodeCredential` في n8n، بدون ما أحتاج
أشوف التوكن نفسه.

**ترتيب التفعيل بعد الربط:** وركفلو 3 (حلقة البشري) أولاً → وركفلو 1
(مزامنة السياسات) → وركفلو 2 (الايجنت) أخيراً. التفاصيل الكاملة في
[`docs/05-n8n-architecture.md`](05-n8n-architecture.md).

---

## 4) مراجع سريعة

| تحتاج تعرف | وين تلاقيه |
|---|---|
| البرومت الكامل للايجنت | `docs/03-agent-system-prompt.md` |
| قرارات السياسات (إلغاء، استرجاع، كاش باك) | `docs/02-policy-engine.md` |
| كل أداة والصلاحيات | `docs/04-tools-contract.md` |
| قواعد حماية رقم الواتس من الحظر | `docs/06-whatsapp-safety.md` |
| كيف تُبنى الوركفلوهات (المولّدات في `n8n/build/`) | `docs/05-n8n-architecture.md` §6 |

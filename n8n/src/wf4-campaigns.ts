import {
  workflow,
  node,
  trigger,
  sticky,
  splitInBatches,
  nextBatch,
  expr,
  newCredential,
} from '@n8n/workflow-sdk';

const dailyTrigger = trigger({
  type: 'n8n-nodes-base.scheduleTrigger',
  version: 1.3,
  config: {
    name: 'Daily Restock Check',
    position: [-820, 300],
    parameters: {
      rule: { interval: [{ field: 'days', daysInterval: 1, triggerAtHour: 8, triggerAtMinute: 0 }] },
    },
  },
  output: [{}],
});

const loadPendingInterests = node({
  type: 'n8n-nodes-base.dataTable',
  version: 1.1,
  config: {
    name: 'Load Pending Interests',
    position: [-600, 300],
    parameters: {
      resource: 'row',
      operation: 'get',
      dataTableId: { __rl: true, mode: 'name', value: 'ohs_product_interest' },
      matchType: 'allConditions',
      filters: {
        conditions: [{ keyName: 'notified', condition: 'isFalse' }],
      },
      returnAll: true,
    },
  },
  output: [
    {
      id: 3,
      phone: '966501234567',
      customer_name: 'خالد',
      product_id: '189275890',
      product_name: 'قارورة موية بحامل مغناطيسي',
      variant: 'كحلي',
      notified: false,
    },
  ],
});

const loadContactLog = node({
  type: 'n8n-nodes-base.dataTable',
  version: 1.1,
  config: {
    name: 'Load Contact Log',
    position: [-380, 300],
    executeOnce: true,
    parameters: {
      resource: 'row',
      operation: 'get',
      dataTableId: { __rl: true, mode: 'name', value: 'ohs_contact_log' },
      returnAll: true,
    },
  },
  output: [
    {
      phone: '966501234567',
      source: 'agent',
      message_type: 'reply',
      sent_at: '2026-08-01T09:00:00.000Z',
      opted_out: false,
    },
  ],
});

const loadLiveCatalog = node({
  type: 'n8n-nodes-base.httpRequest',
  version: 4.4,
  config: {
    name: 'Load Live Catalog',
    position: [-160, 300],
    executeOnce: true,
    parameters: {
      method: 'GET',
      url: 'https://api.salla.dev/admin/v2/products',
      authentication: 'genericCredentialType',
      genericAuthType: 'httpHeaderAuth',
      sendQuery: true,
      specifyQuery: 'keypair',
      queryParameters: {
        parameters: [
          { name: 'status', value: 'sale' },
          { name: 'per_page', value: '50' },
          { name: 'format', value: 'light' },
        ],
      },
      options: { timeout: 30000 },
    },
    credentials: { httpHeaderAuth: newCredential('Salla Admin API') },
  },
  output: [
    {
      data: [
        {
          id: '189275890',
          name: 'قارورة موية بحامل مغناطيسي',
          status: 'sale',
          quantity: null,
          urls: { url: 'https://onehardset.com/water-bottle-with-magnetic-holder/p189275890' },
        },
      ],
    },
  ],
});

const pickRecipients = node({
  type: 'n8n-nodes-base.code',
  version: 2,
  config: {
    name: 'Pick Eligible Recipients',
    position: [60, 300],
    parameters: { mode: 'runOnceForAllItems', jsCode: 'const MARKETING_COOLDOWN_DAYS = 7;\nconst KARZOUN_QUIET_HOURS = 24;\nconst SEND_WINDOW_START = 10;\nconst SEND_WINDOW_END = 21;\n\nconst nowUtc = new Date();\nconst ksaHour = (nowUtc.getUTCHours() + 3) % 24;\nif (ksaHour < SEND_WINDOW_START || ksaHour >= SEND_WINDOW_END) {\n  return [];\n}\n\nconst interests = $("Load Pending Interests").all();\nconst contacts = $("Load Contact Log").all();\n\nconst catalogItems = $input.all();\nconst products = [];\nfor (const item of catalogItems) {\n  const payload = (item.json && item.json.data) || [];\n  for (const p of payload) { products.push(p); }\n}\n\nconst lastMarketingByPhone = {};\nconst lastAnyByPhone = {};\nconst optedOut = {};\nfor (const row of contacts) {\n  const c = row.json || {};\n  const phone = String(c.phone || "");\n  if (!phone) { continue; }\n  if (c.opted_out === true) { optedOut[phone] = true; }\n  const sentAt = Date.parse(c.sent_at || "");\n  if (isNaN(sentAt)) { continue; }\n  if (!lastAnyByPhone[phone] || sentAt > lastAnyByPhone[phone]) {\n    lastAnyByPhone[phone] = sentAt;\n  }\n  const marketing = c.message_type === "campaign" || c.message_type === "restock";\n  if (marketing && (!lastMarketingByPhone[phone] || sentAt > lastMarketingByPhone[phone])) {\n    lastMarketingByPhone[phone] = sentAt;\n  }\n}\n\nconst TEMPLATES = [\n  "هلا {name}\\nطلبك وصل: {product} رجع متوفر{variant}.\\nسجلناك من زمان عشان تكون اول من يعرف.\\n{url}\\n\\nاكتب (ايقاف) وما يوصلك شي بعدها.",\n  "هلا {name}\\nخبر يفرح: {product} صار متوفر{variant} من جديد.\\nحجزنا لك التنبيه من يوم سألت.\\n{url}\\n\\nاكتب (ايقاف) وما يوصلك شي بعدها.",\n  "{name}، {product} رجع للمخزون{variant}.\\nانت سألت عنه قبل، فحبينا نخبرك اول واحد.\\n{url}\\n\\nاكتب (ايقاف) وما يوصلك شي بعدها."\n];\n\nconst normalize = function (s) {\n  return String(s || "").toLowerCase().replace(/\\s+/g, " ").trim();\n};\n\nconst out = [];\nconst claimedThisRun = {};\n\nfor (let i = 0; i < interests.length; i++) {\n  const row = interests[i].json || {};\n  const phone = String(row.phone || "");\n  if (!phone) { continue; }\n  if (optedOut[phone]) { continue; }\n  if (claimedThisRun[phone]) { continue; }\n\n  const lastMarketing = lastMarketingByPhone[phone];\n  if (lastMarketing && nowUtc.getTime() - lastMarketing < MARKETING_COOLDOWN_DAYS * 86400000) {\n    continue;\n  }\n  const lastAny = lastAnyByPhone[phone];\n  if (lastAny && nowUtc.getTime() - lastAny < KARZOUN_QUIET_HOURS * 3600000) {\n    continue;\n  }\n\n  const wantedId = String(row.product_id || "");\n  const wantedName = normalize(row.product_name);\n  let match = null;\n  for (const p of products) {\n    if (String(p.status || "") !== "sale") { continue; }\n    if (wantedId && String(p.id) === wantedId) { match = p; break; }\n    const pName = normalize(p.name);\n    if (wantedName && pName && (pName.indexOf(wantedName) !== -1 || wantedName.indexOf(pName) !== -1)) {\n      match = p;\n      break;\n    }\n  }\n  if (!match) { continue; }\n  if (match.quantity !== null && match.quantity !== undefined && Number(match.quantity) <= 0) { continue; }\n\n  const variant = row.variant ? " (" + row.variant + ")" : "";\n  const url = (match.urls && match.urls.url) || "https://onehardset.com";\n  const message = TEMPLATES[i % TEMPLATES.length]\n    .replace("{name}", row.customer_name || "بطل")\n    .replace("{product}", match.name || row.product_name || "المنتج")\n    .replace("{variant}", variant)\n    .replace("{url}", url);\n\n  claimedThisRun[phone] = true;\n  out.push({ json: {\n    interest_id: row.id,\n    phone: phone,\n    chat_id: phone + "@c.us",\n    customer_name: row.customer_name || "",\n    product_name: match.name || row.product_name || "",\n    variant: row.variant || "",\n    message: message\n  } });\n}\n\nreturn out;' },
  },
  output: [
    {
      interest_id: 3,
      phone: '966501234567',
      chat_id: '966501234567@c.us',
      customer_name: 'خالد',
      product_name: 'قارورة موية بحامل مغناطيسي',
      variant: 'كحلي',
      message: 'هلا خالد ...',
    },
  ],
});

const capDailyVolume = node({
  type: 'n8n-nodes-base.limit',
  version: 1,
  config: {
    name: 'Cap Daily Volume',
    position: [280, 300],
    parameters: { maxItems: 80, keep: 'firstItems' },
  },
  output: [
    {
      interest_id: 3,
      phone: '966501234567',
      chat_id: '966501234567@c.us',
      customer_name: 'خالد',
      product_name: 'قارورة موية بحامل مغناطيسي',
      variant: 'كحلي',
      message: 'هلا خالد ...',
    },
  ],
});

const sendLoop = splitInBatches({
  version: 3,
  config: { name: 'One At A Time', position: [500, 300], parameters: { batchSize: 1 } },
});

const pacingDelay = node({
  type: 'n8n-nodes-base.wait',
  version: 1.1,
  config: {
    name: 'Random Pacing Delay',
    position: [720, 420],
    parameters: {
      resume: 'timeInterval',
      amount: expr('{{ 20 + Math.floor(Math.random() * 21) }}'),
      unit: 'seconds',
    },
  },
  output: [
    {
      interest_id: 3,
      phone: '966501234567',
      chat_id: '966501234567@c.us',
      customer_name: 'خالد',
      product_name: 'قارورة موية بحامل مغناطيسي',
      variant: 'كحلي',
      message: 'هلا خالد ...',
    },
  ],
});

const sendRestockMessage = node({
  type: '@green-api/n8n-nodes-whatsapp-greenapi.greenapiForWhatsApp',
  version: 1,
  config: {
    name: 'Send Restock Message',
    position: [940, 420],
    onError: 'continueRegularOutput',
    parameters: {
      resource: 'sending',
      operation: 'sendMessage',
      chatId: expr('{{ $json.chat_id }}'),
      message: expr('{{ $json.message }}'),
    },
    credentials: { greenApiAuthApi: newCredential('Green-API account') },
  },
  output: [{ idMessage: 'ABC' }],
});

const markNotified = node({
  type: 'n8n-nodes-base.dataTable',
  version: 1.1,
  config: {
    name: 'Mark Interest Notified',
    position: [1160, 420],
    parameters: {
      resource: 'row',
      operation: 'update',
      dataTableId: { __rl: true, mode: 'name', value: 'ohs_product_interest' },
      matchType: 'allConditions',
      filters: {
        conditions: [
          {
            keyName: 'id',
            condition: 'eq',
            keyValue: expr('{{ $("Random Pacing Delay").item.json.interest_id }}'),
          },
        ],
      },
      columns: {
        mappingMode: 'defineBelow',
        value: {
          notified: true,
          notified_at: expr('{{ $now.toISO() }}'),
        },
        schema: [
          { id: 'notified', displayName: 'notified', required: false, defaultMatch: false, display: true, type: 'boolean', canBeUsedToMatch: true },
          { id: 'notified_at', displayName: 'notified_at', required: false, defaultMatch: false, display: true, type: 'string', canBeUsedToMatch: true },
        ],
      },
    },
  },
  output: [{ id: 3, notified: true }],
});

const logCampaignContact = node({
  type: 'n8n-nodes-base.dataTable',
  version: 1.1,
  config: {
    name: 'Log Campaign Contact',
    position: [1380, 420],
    parameters: {
      resource: 'row',
      operation: 'upsert',
      dataTableId: { __rl: true, mode: 'name', value: 'ohs_contact_log' },
      matchType: 'allConditions',
      filters: {
        conditions: [
          {
            keyName: 'phone',
            condition: 'eq',
            keyValue: expr('{{ $("Random Pacing Delay").item.json.phone }}'),
          },
        ],
      },
      columns: {
        mappingMode: 'defineBelow',
        matchingColumns: ['phone'],
        value: {
          phone: expr('{{ $("Random Pacing Delay").item.json.phone }}'),
          source: 'campaign',
          message_type: 'restock',
          campaign_key: expr('{{ $("Random Pacing Delay").item.json.product_name }}'),
          sent_at: expr('{{ $now.toISO() }}'),
          opted_out: false,
        },
        schema: [
          { id: 'phone', displayName: 'phone', required: false, defaultMatch: false, display: true, type: 'string', canBeUsedToMatch: true },
          { id: 'source', displayName: 'source', required: false, defaultMatch: false, display: true, type: 'string', canBeUsedToMatch: true },
          { id: 'message_type', displayName: 'message_type', required: false, defaultMatch: false, display: true, type: 'string', canBeUsedToMatch: true },
          { id: 'campaign_key', displayName: 'campaign_key', required: false, defaultMatch: false, display: true, type: 'string', canBeUsedToMatch: true },
          { id: 'sent_at', displayName: 'sent_at', required: false, defaultMatch: false, display: true, type: 'string', canBeUsedToMatch: true },
          { id: 'opted_out', displayName: 'opted_out', required: false, defaultMatch: false, display: true, type: 'boolean', canBeUsedToMatch: true },
        ],
      },
    },
  },
  output: [{ id: 11, phone: '966501234567' }],
});

const summariseRun = node({
  type: '@green-api/n8n-nodes-whatsapp-greenapi.greenapiForWhatsApp',
  version: 1,
  config: {
    name: 'Summarise Run To Admin',
    position: [720, 180],
    executeOnce: true,
    onError: 'continueRegularOutput',
    parameters: {
      resource: 'sending',
      operation: 'sendMessage',
      chatId: '966552471540@c.us',
      message: expr(
        'حملة التوفر اليومية\n\n' +
          'عدد الرسائل المرسلة: {{ $("Cap Daily Volume").all().length }}\n' +
          'مرشحون قبل السقف اليومي: {{ $("Pick Eligible Recipients").all().length }}\n' +
          'الباقي بينرسل في التشغيل الجاي.',
      ),
    },
    credentials: { greenApiAuthApi: newCredential('Green-API account') },
  },
  output: [{ idMessage: 'ABC' }],
});

const campaignNote = sticky(
  '## حملات التوفر\n\n' +
    'يرسل فقط لمن سجل اهتمامه بمنتج بعينه ورجع المنتج متوفر فعليا في سلة.\n\n' +
    'كل قواعد منع السبام مطبقة في عقدة Pick Eligible Recipients:\n' +
    'نافذة ارسال 10 صباحا الى 9 مساء بتوقيت السعودية، سقف 80 رسالة يوميا،\n' +
    'رسالة تسويقية واحدة كل 7 ايام للرقم، صمت 24 ساعة بعد اي رسالة صادرة\n' +
    '(تشمل كرزون)، استثناء المنسحبين، وثلاث صيغ نص متناوبة.\n\n' +
    'المرجع: docs/06-whatsapp-safety.md',
  [dailyTrigger, loadPendingInterests, loadContactLog, loadLiveCatalog],
  { color: 6 },
);

export default workflow('ohs-campaigns', 'OHS — Restock & Campaign Broadcaster')
  .add(dailyTrigger)
  .to(loadPendingInterests)
  .to(loadContactLog)
  .to(loadLiveCatalog)
  .to(pickRecipients)
  .to(capDailyVolume)
  .to(
    sendLoop
      .onDone(summariseRun)
      .onEachBatch(
        pacingDelay
          .to(sendRestockMessage)
          .to(markNotified)
          .to(logCampaignContact)
          .to(nextBatch(sendLoop)),
      ),
  )
  .add(campaignNote);

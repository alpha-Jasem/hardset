import {
  workflow,
  node,
  trigger,
  sticky,
  ifElse,
  expr,
  newCredential,
} from '@n8n/workflow-sdk';

const everySixHours = trigger({
  type: 'n8n-nodes-base.scheduleTrigger',
  version: 1.3,
  config: {
    name: 'Every 6 Hours',
    position: [-560, 300],
    parameters: {
      rule: { interval: [{ field: 'hours', hoursInterval: 6, triggerAtMinute: 0 }] },
    },
  },
  output: [{}],
});

const loadExistingPolicies = node({
  type: 'n8n-nodes-base.dataTable',
  version: 1.1,
  config: {
    name: 'Load Existing Policies',
    position: [-340, 300],
    parameters: {
      resource: 'row',
      operation: 'get',
      dataTableId: { __rl: true, mode: 'name', value: 'ohs_policies' },
      returnAll: true,
    },
  },
  output: [{ policy_key: 'returns', content_hash: 'abc123', content: 'old text' }],
});

const fetchStoreFront = node({
  type: 'n8n-nodes-base.httpRequest',
  version: 4.4,
  config: {
    name: 'Fetch Storefront HTML',
    position: [-120, 300],
    executeOnce: true,
    parameters: {
      method: 'GET',
      url: 'https://onehardset.com/',
      options: {
        response: { response: { responseFormat: 'text', outputPropertyName: 'html' } },
        timeout: 30000,
        redirect: { redirect: { followRedirects: true } },
      },
    },
  },
  output: [{ html: '<html>storefront</html>' }],
});

const extractPolicyLinks = node({
  type: 'n8n-nodes-base.code',
  version: 2,
  config: {
    name: 'Extract Policy Links',
    position: [100, 300],
    parameters: {
      mode: 'runOnceForAllItems',
      jsCode: 'const html = $input.first().json.html || "";\nconst base = "https://onehardset.com";\nconst Q = "[\\\\x22\\\\x27]";\nconst KEYS = [\n  { key: "returns", match: ["الاستبدال", "الاسترجاع", "return", "refund"] },\n  { key: "privacy", match: ["الخصوصية", "الاستخدام", "privacy", "terms"] },\n  { key: "about", match: ["عن المتجر", "من نحن", "about"] },\n  { key: "team", match: ["فريق العمل", "team"] },\n  { key: "contact", match: ["تواصل معنا", "اتصل بنا", "contact"] }\n];\nconst anchorRe = new RegExp("<a\\\\b[^>]*href=" + Q + "([^\\\\x22\\\\x27]+)" + Q + "[^>]*>([\\\\s\\\\S]*?)</a>", "gi");\nconst seen = new Set();\nconst found = [];\nlet m;\nwhile ((m = anchorRe.exec(html)) !== null) {\n  const href = m[1];\n  const text = m[2].replace(/<[^>]*>/g, " ").replace(/&[a-z]+;/gi, " ").replace(/\\s+/g, " ").trim();\n  if (!href || !text) { continue; }\n  const hay = (text + " " + href).toLowerCase();\n  for (const k of KEYS) {\n    if (seen.has(k.key)) { continue; }\n    if (!k.match.some(function (n) { return hay.indexOf(n.toLowerCase()) !== -1; })) { continue; }\n    const url = href.indexOf("http") === 0 ? href : base + (href.charAt(0) === "/" ? href : "/" + href);\n    seen.add(k.key);\n    found.push({ json: { policy_key: k.key, title: text, url: url } });\n    break;\n  }\n}\nif (found.length === 0) {\n  throw new Error("POLICY_LINKS_NOT_FOUND: no policy link located in storefront footer");\n}\nreturn found;',
    },
  },
  output: [
    {
      policy_key: 'returns',
      title: 'سياسة الاستبدال والاسترجاع',
      url: 'https://onehardset.com/page/returns',
    },
  ],
});

const fetchPolicyPage = node({
  type: 'n8n-nodes-base.httpRequest',
  version: 4.4,
  config: {
    name: 'Fetch Policy Page',
    position: [320, 300],
    onError: 'continueRegularOutput',
    parameters: {
      method: 'GET',
      url: expr('{{ $json.url }}'),
      options: {
        response: { response: { responseFormat: 'text', outputPropertyName: 'html' } },
        timeout: 30000,
        redirect: { redirect: { followRedirects: true } },
      },
    },
  },
  output: [{ html: '<html>policy body</html>' }],
});

const normalizeAndHash = node({
  type: 'n8n-nodes-base.code',
  version: 2,
  config: {
    name: 'Normalize And Hash',
    position: [540, 300],
    parameters: {
      mode: 'runOnceForAllItems',
      jsCode: 'const crypto = require("crypto");\nconst links = $("Extract Policy Links").all();\nconst existing = $("Load Existing Policies").all();\nconst prevByKey = {};\nfor (const row of existing) {\n  if (row.json && row.json.policy_key) { prevByKey[row.json.policy_key] = row.json; }\n}\nconst out = [];\nconst items = $input.all();\nfor (let i = 0; i < items.length; i++) {\n  const meta = (links[i] && links[i].json) || {};\n  const key = meta.policy_key || "unknown";\n  const html = (items[i].json && items[i].json.html) || "";\n  const prev = prevByKey[key] || {};\n  const text = String(html)\n    .replace(/<script[\\s\\S]*?<\\/script>/gi, " ")\n    .replace(/<style[\\s\\S]*?<\\/style>/gi, " ")\n    .replace(/<noscript[\\s\\S]*?<\\/noscript>/gi, " ")\n    .replace(/<br\\s*\\/?>/gi, "\\n")\n    .replace(/<\\/(p|div|li|h[1-6]|tr)>/gi, "\\n")\n    .replace(/<li[^>]*>/gi, "- ")\n    .replace(/<[^>]+>/g, " ")\n    .replace(/&nbsp;/gi, " ")\n    .replace(/&amp;/gi, "&")\n    .replace(/[ \\t]+/g, " ")\n    .replace(/\\n{3,}/g, "\\n\\n")\n    .trim();\n  if (text.length < 200) {\n    out.push({ json: {\n      policy_key: key,\n      title: meta.title || prev.title || "",\n      url: meta.url || prev.url || "",\n      content: prev.content || "",\n      content_hash: prev.content_hash || "",\n      fetched_at: prev.fetched_at || "",\n      changed: false,\n      fetch_failed: true\n    } });\n    continue;\n  }\n  const hash = crypto.createHash("sha256").update(text).digest("hex");\n  out.push({ json: {\n    policy_key: key,\n    title: meta.title || "",\n    url: meta.url || "",\n    content: text,\n    content_hash: hash,\n    fetched_at: new Date().toISOString(),\n    changed: prev.content_hash ? prev.content_hash !== hash : true,\n    fetch_failed: false\n  } });\n}\nreturn out;',
    },
  },
  output: [
    {
      policy_key: 'returns',
      title: 'سياسة الاستبدال والاسترجاع',
      url: 'https://onehardset.com/page/returns',
      content: 'نص السياسة الكامل',
      content_hash: 'f1e2d3',
      fetched_at: '2026-08-19T21:00:00.000Z',
      changed: true,
      fetch_failed: false,
    },
  ],
});

const dropFailedFetches = node({
  type: 'n8n-nodes-base.filter',
  version: 2.3,
  config: {
    name: 'Drop Failed Fetches',
    position: [760, 300],
    parameters: {
      conditions: {
        options: { caseSensitive: true, leftValue: '', typeValidation: 'loose' },
        conditions: [
          {
            leftValue: expr('{{ $json.fetch_failed }}'),
            operator: { type: 'boolean', operation: 'false', singleValue: true },
          },
        ],
        combinator: 'and',
      },
    },
  },
  output: [
    {
      policy_key: 'returns',
      title: 'سياسة الاستبدال والاسترجاع',
      url: 'https://onehardset.com/page/returns',
      content: 'نص السياسة الكامل',
      content_hash: 'f1e2d3',
      fetched_at: '2026-08-19T21:00:00.000Z',
      changed: true,
      fetch_failed: false,
    },
  ],
});

const savePolicy = node({
  type: 'n8n-nodes-base.dataTable',
  version: 1.1,
  config: {
    name: 'Save Policy',
    position: [980, 300],
    parameters: {
      resource: 'row',
      operation: 'upsert',
      dataTableId: { __rl: true, mode: 'name', value: 'ohs_policies' },
      matchType: 'allConditions',
      filters: {
        conditions: [
          { keyName: 'policy_key', condition: 'eq', keyValue: expr('{{ $json.policy_key }}') },
        ],
      },
      columns: {
        mappingMode: 'defineBelow',
        matchingColumns: ['policy_key'],
        value: {
          policy_key: expr('{{ $json.policy_key }}'),
          title: expr('{{ $json.title }}'),
          url: expr('{{ $json.url }}'),
          content: expr('{{ $json.content }}'),
          content_hash: expr('{{ $json.content_hash }}'),
          fetched_at: expr('{{ $json.fetched_at }}'),
        },
        schema: [
          { id: 'policy_key', displayName: 'policy_key', required: false, defaultMatch: false, display: true, type: 'string', canBeUsedToMatch: true },
          { id: 'title', displayName: 'title', required: false, defaultMatch: false, display: true, type: 'string', canBeUsedToMatch: true },
          { id: 'url', displayName: 'url', required: false, defaultMatch: false, display: true, type: 'string', canBeUsedToMatch: true },
          { id: 'content', displayName: 'content', required: false, defaultMatch: false, display: true, type: 'string', canBeUsedToMatch: true },
          { id: 'content_hash', displayName: 'content_hash', required: false, defaultMatch: false, display: true, type: 'string', canBeUsedToMatch: true },
          { id: 'fetched_at', displayName: 'fetched_at', required: false, defaultMatch: false, display: true, type: 'string', canBeUsedToMatch: true },
        ],
      },
    },
  },
  output: [{ policy_key: 'returns' }],
});

const policyChanged = ifElse({
  version: 2.3,
  config: {
    name: 'Policy Changed',
    position: [1200, 300],
    parameters: {
      conditions: {
        options: { caseSensitive: true, leftValue: '', typeValidation: 'loose' },
        conditions: [
          {
            leftValue: expr('{{ $("Drop Failed Fetches").item.json.changed }}'),
            operator: { type: 'boolean', operation: 'true', singleValue: true },
          },
        ],
        combinator: 'and',
      },
    },
  },
});

const notifyAdminOfChange = node({
  type: '@green-api/n8n-nodes-whatsapp-greenapi.greenapiForWhatsApp',
  version: 1,
  config: {
    name: 'Notify Admin Of Policy Change',
    position: [1420, 200],
    onError: 'continueRegularOutput',
    parameters: {
      resource: 'sending',
      operation: 'sendMessage',
      chatId: '966552471540@c.us',
      message: expr(
        'تحديث سياسة\n\n' +
          'تم رصد تغيير في: {{ $("Drop Failed Fetches").item.json.title }}\n' +
          'الرابط: {{ $("Drop Failed Fetches").item.json.url }}\n\n' +
          'الايجنت يعتمد النسخة الجديدة من الحين.',
      ),
    },
    credentials: { greenApiAuthApi: newCredential('Green-API account') },
  },
  output: [{ idMessage: 'ABC' }],
});

const syncNote = sticky(
  '## مزامنة السياسات — مصدر الحقيقة\n\n' +
    'يسحب روابط السياسات من تذييل الموقع، يجلب كل صفحة، يحولها نص، ويثبتها في\n' +
    'جدول ohs_policies الذي تقرأ منه اداة get_policy.\n\n' +
    'عند فشل السحب تبقى النسخة الناجحة السابقة كما هي.\n' +
    'عند تغير البصمة يصل اشعار واتساب للادارة.',
  [everySixHours, loadExistingPolicies, fetchStoreFront, extractPolicyLinks],
  { color: 4 },
);

export default workflow('ohs-policy-sync', 'OHS — Policy & Knowledge Sync')
  .add(everySixHours)
  .to(loadExistingPolicies)
  .to(fetchStoreFront)
  .to(extractPolicyLinks)
  .to(fetchPolicyPage)
  .to(normalizeAndHash)
  .to(dropFailedFetches)
  .to(savePolicy)
  .to(policyChanged.onTrue(notifyAdminOfChange))
  .add(syncNote);

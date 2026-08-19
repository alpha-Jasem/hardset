"""Generates n8n/src/wf1-policy-sync.ts.

The n8n Workflow SDK forbids native methods like Array.join in workflow code, so
every Code-node body has to be a single TS string literal. Hand-escaping those is
where the bugs live, hence this generator.
"""
import pathlib

EXTRACT_LINKS_JS = r'''
const html = $input.first().json.html || "";
const base = "https://onehardset.com";
const Q = "[\\x22\\x27]";
const KEYS = [
  { key: "returns", match: ["الاستبدال", "الاسترجاع", "return", "refund"] },
  { key: "privacy", match: ["الخصوصية", "الاستخدام", "privacy", "terms"] },
  { key: "about", match: ["عن المتجر", "من نحن", "about"] },
  { key: "team", match: ["فريق العمل", "team"] },
  { key: "contact", match: ["تواصل معنا", "اتصل بنا", "contact"] }
];
const anchorRe = new RegExp("<a\\b[^>]*href=" + Q + "([^\\x22\\x27]+)" + Q + "[^>]*>([\\s\\S]*?)</a>", "gi");
const seen = new Set();
const found = [];
let m;
while ((m = anchorRe.exec(html)) !== null) {
  const href = m[1];
  const text = m[2].replace(/<[^>]*>/g, " ").replace(/&[a-z]+;/gi, " ").replace(/\s+/g, " ").trim();
  if (!href || !text) { continue; }
  const hay = (text + " " + href).toLowerCase();
  for (const k of KEYS) {
    if (seen.has(k.key)) { continue; }
    if (!k.match.some(function (n) { return hay.indexOf(n.toLowerCase()) !== -1; })) { continue; }
    const url = href.indexOf("http") === 0 ? href : base + (href.charAt(0) === "/" ? href : "/" + href);
    seen.add(k.key);
    found.push({ json: { policy_key: k.key, title: text, url: url } });
    break;
  }
}
if (found.length === 0) {
  throw new Error("POLICY_LINKS_NOT_FOUND: no policy link located in storefront footer");
}
return found;
'''.strip()

NORMALIZE_JS = r'''
const crypto = require("crypto");
const links = $("Extract Policy Links").all();
const existing = $("Load Existing Policies").all();
const prevByKey = {};
for (const row of existing) {
  if (row.json && row.json.policy_key) { prevByKey[row.json.policy_key] = row.json; }
}
const out = [];
const items = $input.all();
for (let i = 0; i < items.length; i++) {
  const meta = (links[i] && links[i].json) || {};
  const key = meta.policy_key || "unknown";
  const html = (items[i].json && items[i].json.html) || "";
  const prev = prevByKey[key] || {};
  const text = String(html)
    .replace(/<script[\s\S]*?<\/script>/gi, " ")
    .replace(/<style[\s\S]*?<\/style>/gi, " ")
    .replace(/<noscript[\s\S]*?<\/noscript>/gi, " ")
    .replace(/<br\s*\/?>/gi, "\n")
    .replace(/<\/(p|div|li|h[1-6]|tr)>/gi, "\n")
    .replace(/<li[^>]*>/gi, "- ")
    .replace(/<[^>]+>/g, " ")
    .replace(/&nbsp;/gi, " ")
    .replace(/&amp;/gi, "&")
    .replace(/[ \t]+/g, " ")
    .replace(/\n{3,}/g, "\n\n")
    .trim();
  if (text.length < 200) {
    out.push({ json: {
      policy_key: key,
      title: meta.title || prev.title || "",
      url: meta.url || prev.url || "",
      content: prev.content || "",
      content_hash: prev.content_hash || "",
      fetched_at: prev.fetched_at || "",
      changed: false,
      fetch_failed: true
    } });
    continue;
  }
  const hash = crypto.createHash("sha256").update(text).digest("hex");
  out.push({ json: {
    policy_key: key,
    title: meta.title || "",
    url: meta.url || "",
    content: text,
    content_hash: hash,
    fetched_at: new Date().toISOString(),
    changed: prev.content_hash ? prev.content_hash !== hash : true,
    fetch_failed: false
  } });
}
return out;
'''.strip()


def ts_literal(js: str) -> str:
    """Escape a JS source body into a single-quoted TypeScript string literal."""
    escaped = (
        js.replace('\\', '\\\\')
        .replace("'", "\\'")
        .replace('\n', '\\n')
    )
    return "'" + escaped + "'"


TEMPLATE = """import {{
  workflow,
  node,
  trigger,
  sticky,
  ifElse,
  expr,
  newCredential,
}} from '@n8n/workflow-sdk';

const everySixHours = trigger({{
  type: 'n8n-nodes-base.scheduleTrigger',
  version: 1.3,
  config: {{
    name: 'Every 6 Hours',
    position: [-560, 300],
    parameters: {{
      rule: {{ interval: [{{ field: 'hours', hoursInterval: 6, triggerAtMinute: 0 }}] }},
    }},
  }},
  output: [{{}}],
}});

const loadExistingPolicies = node({{
  type: 'n8n-nodes-base.dataTable',
  version: 1.1,
  config: {{
    name: 'Load Existing Policies',
    position: [-340, 300],
    parameters: {{
      resource: 'row',
      operation: 'get',
      dataTableId: {{ __rl: true, mode: 'name', value: 'ohs_policies' }},
      returnAll: true,
    }},
  }},
  output: [{{ policy_key: 'returns', content_hash: 'abc123', content: 'old text' }}],
}});

const fetchStoreFront = node({{
  type: 'n8n-nodes-base.httpRequest',
  version: 4.4,
  config: {{
    name: 'Fetch Storefront HTML',
    position: [-120, 300],
    executeOnce: true,
    parameters: {{
      method: 'GET',
      url: 'https://onehardset.com/',
      options: {{
        response: {{ response: {{ responseFormat: 'text', outputPropertyName: 'html' }} }},
        timeout: 30000,
        redirect: {{ redirect: {{ followRedirects: true }} }},
      }},
    }},
  }},
  output: [{{ html: '<html>storefront</html>' }}],
}});

const extractPolicyLinks = node({{
  type: 'n8n-nodes-base.code',
  version: 2,
  config: {{
    name: 'Extract Policy Links',
    position: [100, 300],
    parameters: {{
      mode: 'runOnceForAllItems',
      jsCode: {extract_js},
    }},
  }},
  output: [
    {{
      policy_key: 'returns',
      title: 'سياسة الاستبدال والاسترجاع',
      url: 'https://onehardset.com/page/returns',
    }},
  ],
}});

const fetchPolicyPage = node({{
  type: 'n8n-nodes-base.httpRequest',
  version: 4.4,
  config: {{
    name: 'Fetch Policy Page',
    position: [320, 300],
    onError: 'continueRegularOutput',
    parameters: {{
      method: 'GET',
      url: expr('{{{{ $json.url }}}}'),
      options: {{
        response: {{ response: {{ responseFormat: 'text', outputPropertyName: 'html' }} }},
        timeout: 30000,
        redirect: {{ redirect: {{ followRedirects: true }} }},
      }},
    }},
  }},
  output: [{{ html: '<html>policy body</html>' }}],
}});

const normalizeAndHash = node({{
  type: 'n8n-nodes-base.code',
  version: 2,
  config: {{
    name: 'Normalize And Hash',
    position: [540, 300],
    parameters: {{
      mode: 'runOnceForAllItems',
      jsCode: {normalize_js},
    }},
  }},
  output: [
    {{
      policy_key: 'returns',
      title: 'سياسة الاستبدال والاسترجاع',
      url: 'https://onehardset.com/page/returns',
      content: 'نص السياسة الكامل',
      content_hash: 'f1e2d3',
      fetched_at: '2026-08-19T21:00:00.000Z',
      changed: true,
      fetch_failed: false,
    }},
  ],
}});

const dropFailedFetches = node({{
  type: 'n8n-nodes-base.filter',
  version: 2.3,
  config: {{
    name: 'Drop Failed Fetches',
    position: [760, 300],
    parameters: {{
      conditions: {{
        options: {{ caseSensitive: true, leftValue: '', typeValidation: 'loose' }},
        conditions: [
          {{
            leftValue: expr('{{{{ $json.fetch_failed }}}}'),
            operator: {{ type: 'boolean', operation: 'false', singleValue: true }},
          }},
        ],
        combinator: 'and',
      }},
    }},
  }},
  output: [
    {{
      policy_key: 'returns',
      title: 'سياسة الاستبدال والاسترجاع',
      url: 'https://onehardset.com/page/returns',
      content: 'نص السياسة الكامل',
      content_hash: 'f1e2d3',
      fetched_at: '2026-08-19T21:00:00.000Z',
      changed: true,
      fetch_failed: false,
    }},
  ],
}});

const savePolicy = node({{
  type: 'n8n-nodes-base.dataTable',
  version: 1.1,
  config: {{
    name: 'Save Policy',
    position: [980, 300],
    parameters: {{
      resource: 'row',
      operation: 'upsert',
      dataTableId: {{ __rl: true, mode: 'name', value: 'ohs_policies' }},
      matchType: 'allConditions',
      filters: {{
        conditions: [
          {{ keyName: 'policy_key', condition: 'eq', keyValue: expr('{{{{ $json.policy_key }}}}') }},
        ],
      }},
      columns: {{
        mappingMode: 'defineBelow',
        matchingColumns: ['policy_key'],
        value: {{
          policy_key: expr('{{{{ $json.policy_key }}}}'),
          title: expr('{{{{ $json.title }}}}'),
          url: expr('{{{{ $json.url }}}}'),
          content: expr('{{{{ $json.content }}}}'),
          content_hash: expr('{{{{ $json.content_hash }}}}'),
          fetched_at: expr('{{{{ $json.fetched_at }}}}'),
        }},
        schema: [
{schema_rows}
        ],
      }},
    }},
  }},
  output: [{{ policy_key: 'returns' }}],
}});

const policyChanged = ifElse({{
  version: 2.3,
  config: {{
    name: 'Policy Changed',
    position: [1200, 300],
    parameters: {{
      conditions: {{
        options: {{ caseSensitive: true, leftValue: '', typeValidation: 'loose' }},
        conditions: [
          {{
            leftValue: expr('{{{{ $("Drop Failed Fetches").item.json.changed }}}}'),
            operator: {{ type: 'boolean', operation: 'true', singleValue: true }},
          }},
        ],
        combinator: 'and',
      }},
    }},
  }},
}});

const notifyAdminOfChange = node({{
  type: '@green-api/n8n-nodes-whatsapp-greenapi.greenapiForWhatsApp',
  version: 1,
  config: {{
    name: 'Notify Admin Of Policy Change',
    position: [1420, 200],
    onError: 'continueRegularOutput',
    parameters: {{
      resource: 'sending',
      operation: 'sendMessage',
      chatId: '966552471540@c.us',
      message: expr(
        'تحديث سياسة\\n\\n' +
          'تم رصد تغيير في: {{{{ $("Drop Failed Fetches").item.json.title }}}}\\n' +
          'الرابط: {{{{ $("Drop Failed Fetches").item.json.url }}}}\\n\\n' +
          'الايجنت يعتمد النسخة الجديدة من الحين.',
      ),
    }},
    credentials: {{ greenApiAuthApi: newCredential('Green-API account') }},
  }},
  output: [{{ idMessage: 'ABC' }}],
}});

const syncNote = sticky(
  '## مزامنة السياسات — مصدر الحقيقة\\n\\n' +
    'يسحب روابط السياسات من تذييل الموقع، يجلب كل صفحة، يحولها نص، ويثبتها في\\n' +
    'جدول ohs_policies الذي تقرأ منه اداة get_policy.\\n\\n' +
    'عند فشل السحب تبقى النسخة الناجحة السابقة كما هي.\\n' +
    'عند تغير البصمة يصل اشعار واتساب للادارة.',
  [everySixHours, loadExistingPolicies, fetchStoreFront, extractPolicyLinks],
  {{ color: 4 }},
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
"""

SCHEMA_COLUMNS = ['policy_key', 'title', 'url', 'content', 'content_hash', 'fetched_at']
schema_rows = '\n'.join(
    "          { id: '%s', displayName: '%s', required: false, defaultMatch: false, "
    "display: true, type: 'string', canBeUsedToMatch: true }," % (c, c)
    for c in SCHEMA_COLUMNS
)

out = TEMPLATE.format(
    extract_js=ts_literal(EXTRACT_LINKS_JS),
    normalize_js=ts_literal(NORMALIZE_JS),
    schema_rows=schema_rows,
)

target = pathlib.Path(__file__).resolve().parents[1] / 'src' / 'wf1-policy-sync.ts'
target.write_text(out, encoding='utf-8')
print('wrote', target, len(out), 'bytes')

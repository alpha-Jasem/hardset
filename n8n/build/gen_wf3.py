"""Generates n8n/src/wf3-human-loop.ts — the human-in-the-loop workflow.

Two inbound webhooks (cashback request, escalation) that the agent calls as
tools, plus a Green-API trigger restricted to the admin number that turns the
admin's WhatsApp reply into a wallet credit.
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from jsq import ts_literal  # noqa: E402

ADMIN_CHAT = '966552471540@c.us'

BUILD_CASHBACK_JS = r'''
const b = $json.body || $json || {};
const clean = function (v, fallback) {
  if (v === undefined || v === null || v === "") { return fallback; }
  return String(v);
};
return [{ json: {
  phone: clean(b.phone, ""),
  customer_name: clean(b.customer_name, "عميل"),
  order_id: clean(b.order_id, ""),
  summary: clean(b.summary, ""),
  fault_on_us: b.fault_on_us === true || b.fault_on_us === "true",
  oto_ticket: clean(b.oto_ticket, "لا يوجد"),
  recommendation: clean(b.recommendation, ""),
  status: "pending",
  amount: 0,
  created_at: new Date().toISOString(),
  decided_at: ""
} }];
'''

BUILD_ESCALATION_JS = r'''
const b = $json.body || $json || {};
const clean = function (v, fallback) {
  if (v === undefined || v === null || v === "") { return fallback; }
  return String(v);
};
const urgency = clean(b.urgency, "normal");
return [{ json: {
  phone: clean(b.phone, ""),
  customer_name: clean(b.customer_name, "عميل"),
  order_id: clean(b.order_id, ""),
  reason: clean(b.reason, ""),
  transcript_summary: clean(b.transcript_summary, ""),
  urgency: urgency === "high" ? "high" : "normal",
  status: "open",
  created_at: new Date().toISOString()
} }];
'''

PARSE_ADMIN_REPLY_JS = r'''
const data = $json.messageData || {};
const td = data.textMessageData || data.extendedTextMessageData || {};
const raw = String(td.textMessage || td.text || "").trim();
const normalized = raw.replace(/[٠-٩]/g, function (d) {
  return String("٠١٢٣٤٥٦٧٨٩".indexOf(d));
});
const approveRe = /^(موافق|اوافق|أوافق|approve|ok)\s+(\d+)(?:\s+(\d+(?:\.\d+)?))?/i;
const rejectRe = /^(رفض|مرفوض|reject|no)\s+(\d+)/i;
const a = normalized.match(approveRe);
if (a) {
  return [{ json: {
    action: "approve",
    approval_id: Number(a[2]),
    amount: a[3] === undefined ? 0 : Number(a[3]),
    raw: raw
  } }];
}
const r = normalized.match(rejectRe);
if (r) {
  return [{ json: { action: "reject", approval_id: Number(r[2]), amount: 0, raw: raw } }];
}
return [{ json: { action: "unknown", approval_id: 0, amount: 0, raw: raw } }];
'''

TEMPLATE = """import {{
  workflow,
  node,
  trigger,
  sticky,
  switchCase,
  expr,
  placeholder,
  newCredential,
}} from '@n8n/workflow-sdk';

const cashbackWebhook = trigger({{
  type: 'n8n-nodes-base.webhook',
  version: 2.1,
  config: {{
    name: 'Cashback Request In',
    position: [-600, -200],
    parameters: {{
      httpMethod: 'POST',
      path: 'ohs-cashback-request',
      responseMode: 'responseNode',
    }},
  }},
  output: [
    {{
      body: {{
        phone: '9665xxxxxxx',
        customer_name: 'خالد',
        order_id: '12345',
        summary: 'تأخر الطلب 6 أيام بعد الشحن',
        fault_on_us: true,
        oto_ticket: 'TK-991',
        recommendation: 'كاش باك',
      }},
    }},
  ],
}});

const buildCashbackRow = node({{
  type: 'n8n-nodes-base.code',
  version: 2,
  config: {{
    name: 'Build Cashback Row',
    position: [-380, -200],
    parameters: {{ mode: 'runOnceForAllItems', jsCode: {build_cashback_js} }},
  }},
  output: [
    {{
      phone: '9665xxxxxxx',
      customer_name: 'خالد',
      order_id: '12345',
      summary: 'تأخر الطلب 6 أيام بعد الشحن',
      fault_on_us: true,
      oto_ticket: 'TK-991',
      recommendation: 'كاش باك',
      status: 'pending',
      amount: 0,
      created_at: '2026-08-19T21:00:00.000Z',
      decided_at: '',
    }},
  ],
}});

const insertCashbackRow = node({{
  type: 'n8n-nodes-base.dataTable',
  version: 1.1,
  config: {{
    name: 'Store Pending Approval',
    position: [-160, -200],
    parameters: {{
      resource: 'row',
      operation: 'insert',
      dataTableId: {{ __rl: true, mode: 'name', value: 'ohs_cashback_approvals' }},
      columns: {{
        mappingMode: 'defineBelow',
        value: {{
          phone: expr('{{{{ $json.phone }}}}'),
          customer_name: expr('{{{{ $json.customer_name }}}}'),
          order_id: expr('{{{{ $json.order_id }}}}'),
          summary: expr('{{{{ $json.summary }}}}'),
          fault_on_us: expr('{{{{ $json.fault_on_us }}}}'),
          oto_ticket: expr('{{{{ $json.oto_ticket }}}}'),
          recommendation: expr('{{{{ $json.recommendation }}}}'),
          status: expr('{{{{ $json.status }}}}'),
          amount: expr('{{{{ $json.amount }}}}'),
          created_at: expr('{{{{ $json.created_at }}}}'),
          decided_at: expr('{{{{ $json.decided_at }}}}'),
        }},
        schema: [
          {{ id: 'phone', displayName: 'phone', required: false, defaultMatch: false, display: true, type: 'string', canBeUsedToMatch: true }},
          {{ id: 'customer_name', displayName: 'customer_name', required: false, defaultMatch: false, display: true, type: 'string', canBeUsedToMatch: true }},
          {{ id: 'order_id', displayName: 'order_id', required: false, defaultMatch: false, display: true, type: 'string', canBeUsedToMatch: true }},
          {{ id: 'summary', displayName: 'summary', required: false, defaultMatch: false, display: true, type: 'string', canBeUsedToMatch: true }},
          {{ id: 'fault_on_us', displayName: 'fault_on_us', required: false, defaultMatch: false, display: true, type: 'boolean', canBeUsedToMatch: true }},
          {{ id: 'oto_ticket', displayName: 'oto_ticket', required: false, defaultMatch: false, display: true, type: 'string', canBeUsedToMatch: true }},
          {{ id: 'recommendation', displayName: 'recommendation', required: false, defaultMatch: false, display: true, type: 'string', canBeUsedToMatch: true }},
          {{ id: 'status', displayName: 'status', required: false, defaultMatch: false, display: true, type: 'string', canBeUsedToMatch: true }},
          {{ id: 'amount', displayName: 'amount', required: false, defaultMatch: false, display: true, type: 'number', canBeUsedToMatch: true }},
          {{ id: 'created_at', displayName: 'created_at', required: false, defaultMatch: false, display: true, type: 'string', canBeUsedToMatch: true }},
          {{ id: 'decided_at', displayName: 'decided_at', required: false, defaultMatch: false, display: true, type: 'string', canBeUsedToMatch: true }},
        ],
      }},
    }},
  }},
  output: [{{ id: 41, createdAt: '2026-08-19T21:00:00.000Z', updatedAt: '2026-08-19T21:00:00.000Z' }}],
}});

const askAdminForCashback = node({{
  type: '@green-api/n8n-nodes-whatsapp-greenapi.greenapiForWhatsApp',
  version: 1,
  config: {{
    name: 'Ask Admin For Cashback',
    position: [60, -200],
    parameters: {{
      resource: 'sending',
      operation: 'sendMessage',
      chatId: '{admin_chat}',
      message: expr(
        'طلب موافقة كاش باك\\n\\n' +
          'رقم الطلب الداخلي: {{{{ $json.id }}}}\\n' +
          'العميل: {{{{ $("Build Cashback Row").item.json.customer_name }}}} - {{{{ $("Build Cashback Row").item.json.phone }}}}\\n' +
          'رقم الطلب: {{{{ $("Build Cashback Row").item.json.order_id }}}}\\n' +
          'تذكرة الشحن: {{{{ $("Build Cashback Row").item.json.oto_ticket }}}}\\n' +
          'تقصير من طرفنا: {{{{ $("Build Cashback Row").item.json.fault_on_us ? "نعم" : "لا" }}}}\\n\\n' +
          'وش صار:\\n{{{{ $("Build Cashback Row").item.json.summary }}}}\\n\\n' +
          'توصية الايجنت: {{{{ $("Build Cashback Row").item.json.recommendation }}}}\\n\\n' +
          'للموافقة ارسل: موافق {{{{ $json.id }}}} <المبلغ>\\n' +
          'للرفض ارسل: رفض {{{{ $json.id }}}}',
      ),
    }},
    credentials: {{ greenApiAuthApi: newCredential('Green-API account') }},
  }},
  output: [{{ idMessage: 'ABC' }}],
}});

const respondCashback = node({{
  type: 'n8n-nodes-base.respondToWebhook',
  version: 1.5,
  config: {{
    name: 'Respond Pending',
    position: [280, -200],
    parameters: {{
      respondWith: 'json',
      responseBody: expr('{{{{ JSON.stringify({{ status: "pending", approval_id: $("Store Pending Approval").item.json.id }}) }}}}'),
    }},
  }},
}});

const escalationWebhook = trigger({{
  type: 'n8n-nodes-base.webhook',
  version: 2.1,
  config: {{
    name: 'Escalation In',
    position: [-600, 120],
    parameters: {{
      httpMethod: 'POST',
      path: 'ohs-escalation',
      responseMode: 'responseNode',
    }},
  }},
  output: [
    {{
      body: {{
        phone: '9665xxxxxxx',
        customer_name: 'خالد',
        order_id: '12345',
        reason: 'عيب مصنعي يحتاج تقييم صور',
        transcript_summary: 'العميل أرسل صور لخياطة مفتوحة',
        urgency: 'high',
      }},
    }},
  ],
}});

const buildEscalationRow = node({{
  type: 'n8n-nodes-base.code',
  version: 2,
  config: {{
    name: 'Build Escalation Row',
    position: [-380, 120],
    parameters: {{ mode: 'runOnceForAllItems', jsCode: {build_escalation_js} }},
  }},
  output: [
    {{
      phone: '9665xxxxxxx',
      customer_name: 'خالد',
      order_id: '12345',
      reason: 'عيب مصنعي يحتاج تقييم صور',
      transcript_summary: 'العميل أرسل صور لخياطة مفتوحة',
      urgency: 'high',
      status: 'open',
      created_at: '2026-08-19T21:00:00.000Z',
    }},
  ],
}});

const insertEscalationRow = node({{
  type: 'n8n-nodes-base.dataTable',
  version: 1.1,
  config: {{
    name: 'Store Escalation',
    position: [-160, 120],
    parameters: {{
      resource: 'row',
      operation: 'insert',
      dataTableId: {{ __rl: true, mode: 'name', value: 'ohs_escalations' }},
      columns: {{
        mappingMode: 'defineBelow',
        value: {{
          phone: expr('{{{{ $json.phone }}}}'),
          customer_name: expr('{{{{ $json.customer_name }}}}'),
          order_id: expr('{{{{ $json.order_id }}}}'),
          reason: expr('{{{{ $json.reason }}}}'),
          transcript_summary: expr('{{{{ $json.transcript_summary }}}}'),
          urgency: expr('{{{{ $json.urgency }}}}'),
          status: expr('{{{{ $json.status }}}}'),
          created_at: expr('{{{{ $json.created_at }}}}'),
        }},
        schema: [
          {{ id: 'phone', displayName: 'phone', required: false, defaultMatch: false, display: true, type: 'string', canBeUsedToMatch: true }},
          {{ id: 'customer_name', displayName: 'customer_name', required: false, defaultMatch: false, display: true, type: 'string', canBeUsedToMatch: true }},
          {{ id: 'order_id', displayName: 'order_id', required: false, defaultMatch: false, display: true, type: 'string', canBeUsedToMatch: true }},
          {{ id: 'reason', displayName: 'reason', required: false, defaultMatch: false, display: true, type: 'string', canBeUsedToMatch: true }},
          {{ id: 'transcript_summary', displayName: 'transcript_summary', required: false, defaultMatch: false, display: true, type: 'string', canBeUsedToMatch: true }},
          {{ id: 'urgency', displayName: 'urgency', required: false, defaultMatch: false, display: true, type: 'string', canBeUsedToMatch: true }},
          {{ id: 'status', displayName: 'status', required: false, defaultMatch: false, display: true, type: 'string', canBeUsedToMatch: true }},
          {{ id: 'created_at', displayName: 'created_at', required: false, defaultMatch: false, display: true, type: 'string', canBeUsedToMatch: true }},
        ],
      }},
    }},
  }},
  output: [{{ id: 12, createdAt: '2026-08-19T21:00:00.000Z', updatedAt: '2026-08-19T21:00:00.000Z' }}],
}});

const alertAdminEscalation = node({{
  type: '@green-api/n8n-nodes-whatsapp-greenapi.greenapiForWhatsApp',
  version: 1,
  config: {{
    name: 'Alert Admin Escalation',
    position: [60, 120],
    parameters: {{
      resource: 'sending',
      operation: 'sendMessage',
      chatId: '{admin_chat}',
      message: expr(
        'تصعيد {{{{ $("Build Escalation Row").item.json.urgency === "high" ? "عاجل" : "" }}}}\\n\\n' +
          'العميل: {{{{ $("Build Escalation Row").item.json.customer_name }}}} - {{{{ $("Build Escalation Row").item.json.phone }}}}\\n' +
          'رقم الطلب: {{{{ $("Build Escalation Row").item.json.order_id }}}}\\n' +
          'السبب: {{{{ $("Build Escalation Row").item.json.reason }}}}\\n\\n' +
          'ملخص المحادثة:\\n{{{{ $("Build Escalation Row").item.json.transcript_summary }}}}\\n\\n' +
          'الايجنت وقف عن التفاوض في هذي الحالة.',
      ),
    }},
    credentials: {{ greenApiAuthApi: newCredential('Green-API account') }},
  }},
  output: [{{ idMessage: 'ABC' }}],
}});

const respondEscalation = node({{
  type: 'n8n-nodes-base.respondToWebhook',
  version: 1.5,
  config: {{
    name: 'Respond Escalated',
    position: [280, 120],
    parameters: {{
      respondWith: 'json',
      responseBody: expr('{{{{ JSON.stringify({{ status: "escalated", escalation_id: $("Store Escalation").item.json.id }}) }}}}'),
    }},
  }},
}});

const adminReplyTrigger = trigger({{
  type: '@green-api/n8n-nodes-whatsapp-greenapi.greenapiForWhatsAppTrigger',
  version: 1,
  config: {{
    name: 'Admin Reply',
    position: [-600, 460],
    parameters: {{
      webhookType: ['incomingMessageReceived'],
      chatType: 'chatReceiveRestriction',
      chatIds: {{ chatId: [{{ chatId: '{admin_chat}' }}] }},
    }},
    credentials: {{ greenApiAuthApi: newCredential('Green-API account') }},
  }},
  output: [
    {{
      senderData: {{ chatId: '{admin_chat}' }},
      messageData: {{ textMessageData: {{ textMessage: 'موافق 41 50' }} }},
    }},
  ],
}});

const parseAdminReply = node({{
  type: 'n8n-nodes-base.code',
  version: 2,
  config: {{
    name: 'Parse Admin Reply',
    position: [-380, 460],
    parameters: {{ mode: 'runOnceForAllItems', jsCode: {parse_admin_reply_js} }},
  }},
  output: [{{ action: 'approve', approval_id: 41, amount: 50, raw: 'موافق 41 50' }}],
}});

const routeDecision = switchCase({{
  version: 3.4,
  config: {{
    name: 'Route Decision',
    position: [-160, 460],
    parameters: {{
      mode: 'rules',
      rules: {{
        values: [
          {{
            outputKey: 'approve',
            conditions: {{
              options: {{ caseSensitive: true, leftValue: '', typeValidation: 'strict' }},
              conditions: [
                {{
                  leftValue: expr('{{{{ $json.action }}}}'),
                  operator: {{ type: 'string', operation: 'equals' }},
                  rightValue: 'approve',
                }},
              ],
              combinator: 'and',
            }},
          }},
          {{
            outputKey: 'reject',
            conditions: {{
              options: {{ caseSensitive: true, leftValue: '', typeValidation: 'strict' }},
              conditions: [
                {{
                  leftValue: expr('{{{{ $json.action }}}}'),
                  operator: {{ type: 'string', operation: 'equals' }},
                  rightValue: 'reject',
                }},
              ],
              combinator: 'and',
            }},
          }},
        ],
      }},
      options: {{ fallbackOutput: 'extra', renameFallbackOutput: 'unknown' }},
    }},
  }},
}});

const loadApproval = node({{
  type: 'n8n-nodes-base.dataTable',
  version: 1.1,
  config: {{
    name: 'Load Approval',
    position: [80, 340],
    parameters: {{
      resource: 'row',
      operation: 'get',
      dataTableId: {{ __rl: true, mode: 'name', value: 'ohs_cashback_approvals' }},
      matchType: 'allConditions',
      filters: {{
        conditions: [
          {{ keyName: 'id', condition: 'eq', keyValue: expr('{{{{ $json.approval_id }}}}') }},
        ],
      }},
      limit: 1,
    }},
  }},
  output: [
    {{ id: 41, phone: '9665xxxxxxx', customer_name: 'خالد', order_id: '12345', status: 'pending' }},
  ],
}});

const markApproved = node({{
  type: 'n8n-nodes-base.dataTable',
  version: 1.1,
  config: {{
    name: 'Mark Approved',
    position: [300, 340],
    parameters: {{
      resource: 'row',
      operation: 'update',
      dataTableId: {{ __rl: true, mode: 'name', value: 'ohs_cashback_approvals' }},
      matchType: 'allConditions',
      filters: {{
        conditions: [
          {{ keyName: 'id', condition: 'eq', keyValue: expr('{{{{ $json.id }}}}') }},
        ],
      }},
      columns: {{
        mappingMode: 'defineBelow',
        value: {{
          status: 'approved',
          amount: expr('{{{{ $("Parse Admin Reply").item.json.amount }}}}'),
          decided_at: expr('{{{{ $now.toISO() }}}}'),
        }},
        schema: [
          {{ id: 'status', displayName: 'status', required: false, defaultMatch: false, display: true, type: 'string', canBeUsedToMatch: true }},
          {{ id: 'amount', displayName: 'amount', required: false, defaultMatch: false, display: true, type: 'number', canBeUsedToMatch: true }},
          {{ id: 'decided_at', displayName: 'decided_at', required: false, defaultMatch: false, display: true, type: 'string', canBeUsedToMatch: true }},
        ],
      }},
    }},
  }},
  output: [{{ id: 41, status: 'approved', amount: 50 }}],
}});

const fetchOrderForCustomer = node({{
  type: 'n8n-nodes-base.httpRequest',
  version: 4.4,
  config: {{
    name: 'Fetch Order For Customer Id',
    position: [520, 340],
    onError: 'continueErrorOutput',
    parameters: {{
      method: 'GET',
      url: expr('https://api.salla.dev/admin/v2/orders/{{{{ $("Load Approval").item.json.order_id }}}}'),
      authentication: 'genericCredentialType',
      genericAuthType: 'httpHeaderAuth',
      options: {{ timeout: 20000 }},
    }},
    credentials: {{ httpHeaderAuth: newCredential('Salla Admin API') }},
  }},
  output: [{{ data: {{ id: 12345, customer: {{ id: 987654, first_name: 'خالد' }} }} }}],
}});

const creditWallet = node({{
  type: 'n8n-nodes-base.httpRequest',
  version: 4.4,
  config: {{
    name: 'Credit Customer Wallet',
    position: [740, 340],
    onError: 'continueErrorOutput',
    parameters: {{
      method: 'POST',
      url: placeholder('Salla wallet-credit endpoint, e.g. https://api.salla.dev/admin/v2/customers/{{customer_id}}/wallet — confirm in your Salla API docs'),
      authentication: 'genericCredentialType',
      genericAuthType: 'httpHeaderAuth',
      sendBody: true,
      contentType: 'json',
      specifyBody: 'json',
      jsonBody: expr('{{{{ JSON.stringify({{ customer_id: $json.data.customer.id, amount: $("Parse Admin Reply").item.json.amount, type: "credit", notes: "تعويض خدمة عملاء - طلب " + $("Load Approval").item.json.order_id }}) }}}}'),
      options: {{ timeout: 20000 }},
    }},
    credentials: {{ httpHeaderAuth: newCredential('Salla Admin API') }},
  }},
  output: [{{ success: true }}],
}});

const tellCustomerAboutCredit = node({{
  type: '@green-api/n8n-nodes-whatsapp-greenapi.greenapiForWhatsApp',
  version: 1,
  config: {{
    name: 'Tell Customer About Credit',
    position: [960, 340],
    onError: 'continueRegularOutput',
    parameters: {{
      resource: 'sending',
      operation: 'sendMessage',
      chatId: expr('{{{{ $("Load Approval").item.json.phone }}}}@c.us'),
      message: expr(
        'اضفنا لك {{{{ $("Parse Admin Reply").item.json.amount }}}} ر.س رصيد في محفظتك تقدر تستخدمه في اي طلب جاي.\\n' +
          'اعتذار منا عن التجربة، ونشوفك على خير.',
      ),
    }},
    credentials: {{ greenApiAuthApi: newCredential('Green-API account') }},
  }},
  output: [{{ idMessage: 'ABC' }}],
}});

const walletFailedAlert = node({{
  type: '@green-api/n8n-nodes-whatsapp-greenapi.greenapiForWhatsApp',
  version: 1,
  config: {{
    name: 'Alert Wallet Credit Failed',
    position: [960, 520],
    parameters: {{
      resource: 'sending',
      operation: 'sendMessage',
      chatId: '{admin_chat}',
      message: expr(
        'فشل اضافة الرصيد للعميل {{{{ $("Load Approval").item.json.customer_name }}}} ({{{{ $("Load Approval").item.json.phone }}}}).\\n' +
          'الموافقة رقم {{{{ $("Load Approval").item.json.id }}}} مسجلة كمعتمدة، لكن التنفيذ في سلة ما تم. يحتاج تدخل يدوي.',
      ),
    }},
    credentials: {{ greenApiAuthApi: newCredential('Green-API account') }},
  }},
  output: [{{ idMessage: 'ABC' }}],
}});

const markRejected = node({{
  type: 'n8n-nodes-base.dataTable',
  version: 1.1,
  config: {{
    name: 'Mark Rejected',
    position: [80, 620],
    parameters: {{
      resource: 'row',
      operation: 'update',
      dataTableId: {{ __rl: true, mode: 'name', value: 'ohs_cashback_approvals' }},
      matchType: 'allConditions',
      filters: {{
        conditions: [
          {{ keyName: 'id', condition: 'eq', keyValue: expr('{{{{ $json.approval_id }}}}') }},
        ],
      }},
      columns: {{
        mappingMode: 'defineBelow',
        value: {{
          status: 'rejected',
          decided_at: expr('{{{{ $now.toISO() }}}}'),
        }},
        schema: [
          {{ id: 'status', displayName: 'status', required: false, defaultMatch: false, display: true, type: 'string', canBeUsedToMatch: true }},
          {{ id: 'decided_at', displayName: 'decided_at', required: false, defaultMatch: false, display: true, type: 'string', canBeUsedToMatch: true }},
        ],
      }},
    }},
  }},
  output: [{{ id: 41, status: 'rejected' }}],
}});

const confirmRejection = node({{
  type: '@green-api/n8n-nodes-whatsapp-greenapi.greenapiForWhatsApp',
  version: 1,
  config: {{
    name: 'Confirm Rejection',
    position: [300, 620],
    parameters: {{
      resource: 'sending',
      operation: 'sendMessage',
      chatId: '{admin_chat}',
      message: 'تم تسجيل الرفض. ما راح يوصل العميل اي ذكر للتعويض.',
    }},
    credentials: {{ greenApiAuthApi: newCredential('Green-API account') }},
  }},
  output: [{{ idMessage: 'ABC' }}],
}});

const explainFormat = node({{
  type: '@green-api/n8n-nodes-whatsapp-greenapi.greenapiForWhatsApp',
  version: 1,
  config: {{
    name: 'Explain Reply Format',
    position: [80, 800],
    parameters: {{
      resource: 'sending',
      operation: 'sendMessage',
      chatId: '{admin_chat}',
      message: 'ما فهمت الرد. للموافقة: موافق <الرقم> <المبلغ>. للرفض: رفض <الرقم>.',
    }},
    credentials: {{ greenApiAuthApi: newCredential('Green-API account') }},
  }},
  output: [{{ idMessage: 'ABC' }}],
}});

const loopNote = sticky(
  '## حلقة البشري\\n\\n' +
    'الايجنت ما يصرف كاش باك ابدا. يرسل طلب موافقة هنا، ورسالة واتساب توصل\\n' +
    'للادارة تحتوي رقم الطلب الداخلي. رد الادارة (موافق / رفض) هو اللي ينفذ.\\n\\n' +
    'عقدة Credit Customer Wallet تحتاج تعبئة رابط نقطة المحفظة في سلة.',
  [cashbackWebhook, buildCashbackRow, insertCashbackRow, askAdminForCashback],
  {{ color: 3 }},
);

export default workflow('ohs-human-loop', 'OHS — Human Loop')
  .add(cashbackWebhook)
  .to(buildCashbackRow)
  .to(insertCashbackRow)
  .to(askAdminForCashback)
  .to(respondCashback)
  .add(escalationWebhook)
  .to(buildEscalationRow)
  .to(insertEscalationRow)
  .to(alertAdminEscalation)
  .to(respondEscalation)
  .add(adminReplyTrigger)
  .to(parseAdminReply)
  .to(
    routeDecision
      .onCase(
        0,
        loadApproval
          .to(markApproved)
          .to(
            fetchOrderForCustomer
              .to(creditWallet.to(tellCustomerAboutCredit).onError(walletFailedAlert))
              .onError(walletFailedAlert),
          ),
      )
      .onCase(1, markRejected.to(confirmRejection))
      .onCase(2, explainFormat),
  )
  .add(loopNote);
"""

out = TEMPLATE.format(
    build_cashback_js=ts_literal(BUILD_CASHBACK_JS),
    build_escalation_js=ts_literal(BUILD_ESCALATION_JS),
    parse_admin_reply_js=ts_literal(PARSE_ADMIN_REPLY_JS),
    admin_chat=ADMIN_CHAT,
)

target = pathlib.Path(__file__).resolve().parents[1] / 'src' / 'wf3-human-loop.ts'
target.write_text(out, encoding='utf-8')
print('wrote', target, len(out), 'bytes')

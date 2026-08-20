"""Generates n8n/src/wf2-agent.ts — the customer service agent.

The system message is read straight out of docs/03-agent-system-prompt.md so the
doc stays the single source of truth: edit the doc, re-run this, redeploy.
"""
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from jsq import ts_literal  # noqa: E402

ADMIN_CHAT = '966552471540@c.us'
ADMIN_PHONE = '966552471540'
N8N_BASE = 'https://n8n.madar.software'
SALLA = 'https://api.salla.dev/admin/v2'
CANCELLED_STATUS_ID = '1150399830'

prompt_doc = (ROOT / 'docs' / '03-agent-system-prompt.md').read_text(encoding='utf-8')
# Anchor to line starts so the backticked mentions of the markers in the doc's
# own "how to read this file" section do not match.
match = re.search(
    r'^<<<PROMPT_START>>>$(.*?)^<<<PROMPT_END>>>$', prompt_doc, re.S | re.M
)
if not match:
    raise SystemExit('prompt markers not found in docs/03-agent-system-prompt.md')
SYSTEM_MESSAGE = match.group(1).strip()

NORMALIZE_JS = r'''
const sender = $json.senderData || {};
const data = $json.messageData || {};
const td = data.textMessageData || data.extendedTextMessageData || {};
const chatId = String(sender.chatId || "");
const phone = chatId.replace(/@c\.us$/, "").replace(/@g\.us$/, "");
const text = String(td.textMessage || td.text || "").trim();
const name = String(sender.senderName || sender.chatName || "").trim();
const stopWords = ["ايقاف", "إيقاف", "stop", "unsubscribe", "الغاء الاشتراك", "إلغاء الاشتراك"];
const isOptOut = stopWords.indexOf(text.toLowerCase()) !== -1;
const isGroup = chatId.indexOf("@g.us") !== -1;
return [{ json: {
  chat_id: chatId,
  phone: phone,
  customer_name: name || "عميل",
  text: text,
  is_opt_out: isOptOut,
  is_group: isGroup,
  is_admin: phone === "ADMIN_PHONE_PLACEHOLDER",
  received_at: new Date().toISOString()
} }];
'''.replace('ADMIN_PHONE_PLACEHOLDER', ADMIN_PHONE)

TEMPLATE = """import {{
  workflow,
  node,
  trigger,
  sticky,
  ifElse,
  expr,
  fromAi,
  placeholder,
  languageModel,
  memory,
  tool,
  newCredential,
  nodeJson,
}} from '@n8n/workflow-sdk';

const whatsappIn = trigger({{
  type: '@green-api/n8n-nodes-whatsapp-greenapi.greenapiForWhatsAppTrigger',
  version: 1,
  config: {{
    name: 'Customer Message In',
    position: [-820, 300],
    parameters: {{
      webhookType: ['incomingMessageReceived'],
      chatType: 'chatReceiveRestriction',
    }},
    credentials: {{ greenApiAuthApi: newCredential('Green-API account') }},
  }},
  output: [
    {{
      senderData: {{ chatId: '966501234567@c.us', senderName: 'خالد' }},
      messageData: {{ textMessageData: {{ textMessage: 'ابغى اغير عنوان التوصيل' }} }},
    }},
  ],
}});

const normalizeMessage = node({{
  type: 'n8n-nodes-base.code',
  version: 2,
  config: {{
    name: 'Normalize Message',
    position: [-600, 300],
    parameters: {{ mode: 'runOnceForAllItems', jsCode: {normalize_js} }},
  }},
  output: [
    {{
      chat_id: '966501234567@c.us',
      phone: '966501234567',
      customer_name: 'خالد',
      text: 'ابغى اغير عنوان التوصيل',
      is_opt_out: false,
      is_group: false,
      is_admin: false,
      received_at: '2026-08-19T21:00:00.000Z',
    }},
  ],
}});

const handleable = node({{
  type: 'n8n-nodes-base.filter',
  version: 2.3,
  config: {{
    name: 'Skip Admin Groups And Empty',
    position: [-380, 300],
    parameters: {{
      conditions: {{
        options: {{ caseSensitive: true, leftValue: '', typeValidation: 'loose' }},
        conditions: [
          {{
            leftValue: expr('{{{{ $json.is_admin }}}}'),
            operator: {{ type: 'boolean', operation: 'false', singleValue: true }},
          }},
          {{
            leftValue: expr('{{{{ $json.is_group }}}}'),
            operator: {{ type: 'boolean', operation: 'false', singleValue: true }},
          }},
          {{
            leftValue: expr('{{{{ $json.text }}}}'),
            operator: {{ type: 'string', operation: 'notEmpty', singleValue: true }},
          }},
        ],
        combinator: 'and',
      }},
    }},
  }},
  output: [
    {{
      chat_id: '966501234567@c.us',
      phone: '966501234567',
      customer_name: 'خالد',
      text: 'ابغى اغير عنوان التوصيل',
      is_opt_out: false,
      is_group: false,
      is_admin: false,
      received_at: '2026-08-19T21:00:00.000Z',
    }},
  ],
}});

const isOptOut = ifElse({{
  version: 2.3,
  config: {{
    name: 'Opt Out Request',
    position: [-160, 300],
    parameters: {{
      conditions: {{
        options: {{ caseSensitive: true, leftValue: '', typeValidation: 'loose' }},
        conditions: [
          {{
            leftValue: expr('{{{{ $json.is_opt_out }}}}'),
            operator: {{ type: 'boolean', operation: 'true', singleValue: true }},
          }},
        ],
        combinator: 'and',
      }},
    }},
  }},
}});

const recordOptOut = node({{
  type: 'n8n-nodes-base.dataTable',
  version: 1.1,
  config: {{
    name: 'Record Opt Out',
    position: [60, 120],
    parameters: {{
      resource: 'row',
      operation: 'upsert',
      dataTableId: {{ __rl: true, mode: 'name', value: 'ohs_contact_log' }},
      matchType: 'allConditions',
      filters: {{
        conditions: [
          {{ keyName: 'phone', condition: 'eq', keyValue: expr('{{{{ $json.phone }}}}') }},
        ],
      }},
      columns: {{
        mappingMode: 'defineBelow',
        matchingColumns: ['phone'],
        value: {{
          phone: expr('{{{{ $json.phone }}}}'),
          source: 'agent',
          message_type: 'opt_out',
          campaign_key: '',
          sent_at: expr('{{{{ $now.toISO() }}}}'),
          opted_out: true,
        }},
        schema: [
          {{ id: 'phone', displayName: 'phone', required: false, defaultMatch: false, display: true, type: 'string', canBeUsedToMatch: true }},
          {{ id: 'source', displayName: 'source', required: false, defaultMatch: false, display: true, type: 'string', canBeUsedToMatch: true }},
          {{ id: 'message_type', displayName: 'message_type', required: false, defaultMatch: false, display: true, type: 'string', canBeUsedToMatch: true }},
          {{ id: 'campaign_key', displayName: 'campaign_key', required: false, defaultMatch: false, display: true, type: 'string', canBeUsedToMatch: true }},
          {{ id: 'sent_at', displayName: 'sent_at', required: false, defaultMatch: false, display: true, type: 'string', canBeUsedToMatch: true }},
          {{ id: 'opted_out', displayName: 'opted_out', required: false, defaultMatch: false, display: true, type: 'boolean', canBeUsedToMatch: true }},
        ],
      }},
    }},
  }},
  output: [{{ id: 5, phone: '966501234567', opted_out: true }}],
}});

const confirmOptOut = node({{
  type: '@green-api/n8n-nodes-whatsapp-greenapi.greenapiForWhatsApp',
  version: 1,
  config: {{
    name: 'Confirm Opt Out',
    position: [280, 120],
    parameters: {{
      resource: 'sending',
      operation: 'sendMessage',
      chatId: expr('{{{{ $("Normalize Message").item.json.chat_id }}}}'),
      message: 'تم ✅ ما راح توصلك رسائل تسويقية بعد الحين. لو احتجت شي بخصوص طلبك اكتب لنا في اي وقت.',
    }},
    credentials: {{ greenApiAuthApi: newCredential('Green-API account') }},
  }},
  output: [{{ idMessage: 'ABC' }}],
}});

const brain = languageModel({{
  type: '@n8n/n8n-nodes-langchain.lmChatOpenAi',
  version: 1.3,
  config: {{
    name: 'Agent Brain',
    position: [60, 720],
    parameters: {{
      model: {{ __rl: true, mode: 'list', value: 'gpt-4.1', cachedResultName: 'gpt-4.1' }},
      options: {{ temperature: 0.4, maxRetries: 2, timeout: 60000 }},
    }},
    credentials: {{ openAiApi: newCredential('OpenAI account') }},
  }},
}});

const conversationMemory = memory({{
  type: '@n8n/n8n-nodes-langchain.memoryBufferWindow',
  version: 1.4,
  config: {{
    name: 'Conversation Memory',
    position: [220, 720],
    parameters: {{
      sessionIdType: 'customKey',
      sessionKey: nodeJson(normalizeMessage, 'chat_id'),
      contextWindowLength: 20,
    }},
  }},
}});

const getPolicyTool = tool({{
  type: 'n8n-nodes-base.dataTableTool',
  version: 1.1,
  config: {{
    name: 'get_policy',
    position: [380, 720],
    parameters: {{
      descriptionType: 'manual',
      toolDescription:
        'اقرأ نص سياسة المتجر الرسمي الحي. استخدمها قبل اي رد فيه مدة او رسوم او نسبة او شرط. ' +
        'القيم المسموحة لـ policy_key: returns (الاستبدال والاسترجاع) و privacy و about و team و contact.',
      resource: 'row',
      operation: 'get',
      dataTableId: {{ __rl: true, mode: 'name', value: 'ohs_policies' }},
      matchType: 'allConditions',
      filters: {{
        conditions: [
          {{
            keyName: 'policy_key',
            condition: 'eq',
            keyValue: fromAi('policy_key', 'مفتاح السياسة: returns او privacy او about او team او contact'),
          }},
        ],
      }},
      limit: 1,
    }},
  }},
}});

const getProductsTool = tool({{
  type: 'n8n-nodes-base.httpRequestTool',
  version: 4.4,
  config: {{
    name: 'get_products',
    position: [540, 720],
    parameters: {{
      toolDescription:
        'ابحث في كتالوج سلة عن منتج للحصول على السعر والتوفر والمواصفات. ' +
        'استخدمها في اي سؤال عن سعر او توفر او لون او مقاس. لا تعطي سعر من ذاكرتك ابدا.',
      method: 'GET',
      url: '{salla}/products',
      authentication: 'genericCredentialType',
      genericAuthType: 'httpHeaderAuth',
      sendQuery: true,
      specifyQuery: 'keypair',
      queryParameters: {{
        parameters: [
          {{ name: 'keyword', value: fromAi('keyword', 'اسم المنتج او جزء منه بالعربي') }},
          {{ name: 'status', value: 'sale' }},
          {{ name: 'per_page', value: '10' }},
          {{ name: 'format', value: 'light' }},
        ],
      }},
      options: {{ timeout: 20000 }},
    }},
    credentials: {{ httpHeaderAuth: newCredential('Salla Admin API') }},
  }},
}});

const getOrderTool = tool({{
  type: 'n8n-nodes-base.httpRequestTool',
  version: 4.4,
  config: {{
    name: 'get_order',
    position: [700, 720],
    parameters: {{
      toolDescription:
        'ابحث عن طلب في سلة برقم الطلب او بجوال العميل، وارجع حالته ومنتجاته وعنوانه. ' +
        'استخدمها قبل اي قرار يخص طلب. تحقق ان جوال الطلب يطابق رقم واتساب المرسل قبل عرض التفاصيل.',
      method: 'GET',
      url: '{salla}/orders',
      authentication: 'genericCredentialType',
      genericAuthType: 'httpHeaderAuth',
      sendQuery: true,
      specifyQuery: 'keypair',
      queryParameters: {{
        parameters: [
          {{ name: 'search', value: fromAi('search', 'رقم الطلب او جوال العميل') }},
          {{ name: 'per_page', value: '5' }},
        ],
      }},
      options: {{ timeout: 20000 }},
    }},
    credentials: {{ httpHeaderAuth: newCredential('Salla Admin API') }},
  }},
}});

const getShipmentTool = tool({{
  type: 'n8n-nodes-base.httpRequestTool',
  version: 4.4,
  config: {{
    name: 'get_shipment',
    position: [860, 720],
    parameters: {{
      toolDescription:
        'اقرأ حالة الشحنة من اوتو. الحقل الحاسم هو وجود رقم بوليصة من عدمه: ' +
        'بدون بوليصة يمكن تعديل العنوان مباشرة، ومع بوليصة لازم تذكرة. ' +
        'لا تستخدمها للمنتجات الرقمية.',
      method: 'GET',
      url: placeholder('OTO shipment-tracking endpoint (e.g. https://api.tryoto.com/rest/v2/shipmentTracking) — fill in when OTO keys are added'),
      authentication: 'genericCredentialType',
      genericAuthType: 'httpBearerAuth',
      sendQuery: true,
      specifyQuery: 'keypair',
      queryParameters: {{
        parameters: [
          {{ name: 'orderId', value: fromAi('order_id', 'رقم الطلب في سلة') }},
        ],
      }},
      options: {{ timeout: 20000 }},
    }},
    credentials: {{ httpBearerAuth: newCredential('OTO API') }},
  }},
}});

const updateAddressTool = tool({{
  type: 'n8n-nodes-base.httpRequestTool',
  version: 4.4,
  config: {{
    name: 'update_order_address',
    position: [1020, 720],
    parameters: {{
      toolDescription:
        'عدل عنوان التوصيل في سلة. ممنوع استخدامها اذا كانت البوليصة صدرت — تحقق بـ get_shipment اولا. ' +
        'بعد صدور البوليصة استخدم create_oto_ticket بدلا منها.',
      method: 'PUT',
      url: expr("{salla}/orders/{{{{ $fromAI('order_id', 'رقم الطلب في سلة', 'string') }}}}/address"),
      authentication: 'genericCredentialType',
      genericAuthType: 'httpHeaderAuth',
      sendBody: true,
      contentType: 'json',
      specifyBody: 'keypair',
      bodyParameters: {{
        parameters: [
          {{ name: 'type', value: 'shipping' }},
          {{ name: 'country', value: 'السعودية' }},
          {{ name: 'city', value: fromAi('city', 'المدينة') }},
          {{ name: 'street', value: fromAi('street', 'اسم الشارع') }},
          {{ name: 'block', value: fromAi('district', 'الحي') }},
          {{ name: 'postal_code', value: fromAi('postal_code', 'الرمز البريدي، اتركه فارغ اذا ما توفر') }},
          {{ name: 'description', value: fromAi('notes', 'وصف اضافي للعنوان') }},
        ],
      }},
      options: {{ timeout: 20000 }},
    }},
    credentials: {{ httpHeaderAuth: newCredential('Salla Admin API') }},
  }},
}});

const cancelOrderTool = tool({{
  type: 'n8n-nodes-base.httpRequestTool',
  version: 4.4,
  config: {{
    name: 'cancel_order',
    position: [1180, 720],
    parameters: {{
      toolDescription:
        'الغِ الطلب في سلة (يحوله لحالة ملغي فقط، ما يقدر يحوله لاي حالة ثانية). ' +
        'لا تستخدمها الا بعد محاولة انقاذ واحدة جادة واصرار العميل. ' +
        'بعدها ارسل للعميل رابط سياسة الاستبدال والاسترجاع وخله ينزل اخر الصفحة يعبي نموذج يم.',
      method: 'POST',
      url: expr("{salla}/orders/{{{{ $fromAI('order_id', 'رقم الطلب في سلة', 'string') }}}}/status"),
      authentication: 'genericCredentialType',
      genericAuthType: 'httpHeaderAuth',
      sendBody: true,
      contentType: 'json',
      specifyBody: 'keypair',
      bodyParameters: {{
        parameters: [
          {{ name: 'status_id', value: '{cancelled_status}' }},
          {{ name: 'note', value: fromAi('note', 'سبب الالغاء كما ذكره العميل') }},
        ],
      }},
      options: {{ timeout: 20000 }},
    }},
    credentials: {{ httpHeaderAuth: newCredential('Salla Admin API') }},
  }},
}});

const createOtoTicketTool = tool({{
  type: 'n8n-nodes-base.httpRequestTool',
  version: 4.4,
  config: {{
    name: 'create_oto_ticket',
    position: [1340, 720],
    parameters: {{
      toolDescription:
        'ارفع تذكرة لشركة الشحن عبر اوتو. استخدمها فورا لاي مشكلة شحن او تاخير او تغيير عنوان بعد صدور البوليصة. ' +
        'ما تحتاج اذن من احد. لا ترفعها للمنتجات الرقمية. ' +
        'انواع التذكرة: address_change او delay او damaged او lost او wrong_item.',
      method: 'POST',
      url: placeholder('OTO ticket-creation endpoint — fill in when OTO keys are added'),
      authentication: 'genericCredentialType',
      genericAuthType: 'httpBearerAuth',
      sendBody: true,
      contentType: 'json',
      specifyBody: 'keypair',
      bodyParameters: {{
        parameters: [
          {{ name: 'orderId', value: fromAi('order_id', 'رقم الطلب في سلة') }},
          {{ name: 'trackingNumber', value: fromAi('tracking_number', 'رقم البوليصة، اتركه فارغ اذا ما صدرت') }},
          {{ name: 'type', value: fromAi('ticket_type', 'address_change او delay او damaged او lost او wrong_item') }},
          {{ name: 'description', value: fromAi('description', 'وصف دقيق يشمل رقم الطلب ورقم الشحنة والمشكلة والمطلوب') }},
        ],
      }},
      options: {{ timeout: 20000 }},
    }},
    credentials: {{ httpBearerAuth: newCredential('OTO API') }},
  }},
}});

const logInterestTool = tool({{
  type: 'n8n-nodes-base.dataTableTool',
  version: 1.1,
  config: {{
    name: 'log_product_interest',
    position: [1500, 720],
    parameters: {{
      descriptionType: 'manual',
      toolDescription:
        'سجل اهتمام العميل بمنتج او لون او مقاس غير متوفر حاليا. ' +
        'استخدمها في كل مرة يسأل فيها عميل عن توفر شي ناقص، ثم بشره انه بيوصله اشعار اول ما يتوفر.',
      resource: 'row',
      operation: 'insert',
      dataTableId: {{ __rl: true, mode: 'name', value: 'ohs_product_interest' }},
      columns: {{
        mappingMode: 'defineBelow',
        value: {{
          phone: nodeJson(normalizeMessage, 'phone'),
          customer_name: nodeJson(normalizeMessage, 'customer_name'),
          product_id: fromAi('product_id', 'رقم المنتج في سلة اذا عرفته'),
          product_name: fromAi('product_name', 'اسم المنتج'),
          variant: fromAi('variant', 'اللون او المقاس المطلوب'),
          note: fromAi('note', 'ملاحظة قصيرة'),
          notified: false,
          notified_at: '',
          created_at: expr('{{{{ $now.toISO() }}}}'),
        }},
        schema: [
          {{ id: 'phone', displayName: 'phone', required: false, defaultMatch: false, display: true, type: 'string', canBeUsedToMatch: true }},
          {{ id: 'customer_name', displayName: 'customer_name', required: false, defaultMatch: false, display: true, type: 'string', canBeUsedToMatch: true }},
          {{ id: 'product_id', displayName: 'product_id', required: false, defaultMatch: false, display: true, type: 'string', canBeUsedToMatch: true }},
          {{ id: 'product_name', displayName: 'product_name', required: false, defaultMatch: false, display: true, type: 'string', canBeUsedToMatch: true }},
          {{ id: 'variant', displayName: 'variant', required: false, defaultMatch: false, display: true, type: 'string', canBeUsedToMatch: true }},
          {{ id: 'note', displayName: 'note', required: false, defaultMatch: false, display: true, type: 'string', canBeUsedToMatch: true }},
          {{ id: 'notified', displayName: 'notified', required: false, defaultMatch: false, display: true, type: 'boolean', canBeUsedToMatch: true }},
          {{ id: 'notified_at', displayName: 'notified_at', required: false, defaultMatch: false, display: true, type: 'string', canBeUsedToMatch: true }},
          {{ id: 'created_at', displayName: 'created_at', required: false, defaultMatch: false, display: true, type: 'string', canBeUsedToMatch: true }},
        ],
      }},
    }},
  }},
}});

const cashbackApprovalTool = tool({{
  type: 'n8n-nodes-base.httpRequestTool',
  version: 4.4,
  config: {{
    name: 'request_cashback_approval',
    position: [1660, 720],
    parameters: {{
      toolDescription:
        'اطلب موافقة الادارة على تعويض العميل برصيد محفظة. ' +
        'ممنوع منعا باتا تذكر للعميل اي شي عن تعويض او رصيد قبل ما توصل الموافقة. ' +
        'ممنوع تقترح مبلغ للعميل — الادارة هي اللي تحدد المبلغ. ' +
        'بعد الاستدعاء طمن العميل بدون وعد وقل انك رافع حالته للمسؤول.',
      method: 'POST',
      url: '{n8n_base}/webhook/ohs-cashback-request',
      sendBody: true,
      contentType: 'json',
      specifyBody: 'keypair',
      bodyParameters: {{
        parameters: [
          {{ name: 'phone', value: nodeJson(normalizeMessage, 'phone') }},
          {{ name: 'customer_name', value: nodeJson(normalizeMessage, 'customer_name') }},
          {{ name: 'order_id', value: fromAi('order_id', 'رقم الطلب') }},
          {{ name: 'summary', value: fromAi('summary', 'ملخص صادق للقصة من اول رسالة، بدون تجميل، سطرين او ثلاثة') }},
          {{ name: 'fault_on_us', value: fromAi('fault_on_us', 'true اذا التقصير من طرفنا، false غير كذا') }},
          {{ name: 'oto_ticket', value: fromAi('oto_ticket', 'رقم تذكرة اوتو ان وجدت') }},
          {{ name: 'recommendation', value: fromAi('recommendation', 'توصيتك: كاش باك او اعتذار فقط او لا شي، مع سبب مختصر') }},
        ],
      }},
      options: {{ timeout: 20000 }},
    }},
  }},
}});

const escalateTool = tool({{
  type: 'n8n-nodes-base.httpRequestTool',
  version: 4.4,
  config: {{
    name: 'escalate_to_human',
    position: [1820, 720],
    parameters: {{
      toolDescription:
        'صعد الحالة لمسؤول بشري. استخدمها فورا عند: تهديد بشكوى رسمية او وزارة التجارة او السوشيال، ' +
        'نزاع مالي، عيب مصنعي يحتاج تقييم صور، غضب شديد او اساءة، ثلاث ردود بدون تقدم، ' +
        'طلب استثناء خارج السياسات، او اي شك عندك. بعد التصعيد توقف عن التفاوض في نفس الموضوع.',
      method: 'POST',
      url: '{n8n_base}/webhook/ohs-escalation',
      sendBody: true,
      contentType: 'json',
      specifyBody: 'keypair',
      bodyParameters: {{
        parameters: [
          {{ name: 'phone', value: nodeJson(normalizeMessage, 'phone') }},
          {{ name: 'customer_name', value: nodeJson(normalizeMessage, 'customer_name') }},
          {{ name: 'order_id', value: fromAi('order_id', 'رقم الطلب ان وجد') }},
          {{ name: 'reason', value: fromAi('reason', 'سبب التصعيد في سطر') }},
          {{ name: 'transcript_summary', value: fromAi('transcript_summary', 'ملخص المحادثة والنقاط المهمة') }},
          {{ name: 'urgency', value: fromAi('urgency', 'high او normal') }},
        ],
      }},
      options: {{ timeout: 20000 }},
    }},
  }},
}});

const agent = node({{
  type: '@n8n/n8n-nodes-langchain.agent',
  version: 3.1,
  config: {{
    name: 'OHS Agent',
    position: [60, 460],
    onError: 'continueErrorOutput',
    parameters: {{
      promptType: 'define',
      text: expr('{{{{ $json.text }}}}'),
      options: {{
        systemMessage: {system_message},
        maxIterations: 12,
        enableStreaming: false,
      }},
    }},
    subnodes: {{
      model: brain,
      memory: conversationMemory,
      tools: [
        getPolicyTool,
        getProductsTool,
        getOrderTool,
        getShipmentTool,
        updateAddressTool,
        cancelOrderTool,
        createOtoTicketTool,
        logInterestTool,
        cashbackApprovalTool,
        escalateTool,
      ],
    }},
  }},
  output: [{{ output: 'هلا خالد، عطني رقم طلبك وأشوف لك وضعه.' }}],
}});

const replyToCustomer = node({{
  type: '@green-api/n8n-nodes-whatsapp-greenapi.greenapiForWhatsApp',
  version: 1,
  config: {{
    name: 'Reply To Customer',
    position: [380, 460],
    parameters: {{
      resource: 'sending',
      operation: 'sendMessage',
      chatId: expr('{{{{ $("Normalize Message").item.json.chat_id }}}}'),
      message: expr('{{{{ $json.output }}}}'),
    }},
    credentials: {{ greenApiAuthApi: newCredential('Green-API account') }},
  }},
  output: [{{ idMessage: 'ABC' }}],
}});

const logOutbound = node({{
  type: 'n8n-nodes-base.dataTable',
  version: 1.1,
  config: {{
    name: 'Log Outbound Reply',
    position: [600, 460],
    onError: 'continueRegularOutput',
    parameters: {{
      resource: 'row',
      operation: 'upsert',
      dataTableId: {{ __rl: true, mode: 'name', value: 'ohs_contact_log' }},
      matchType: 'allConditions',
      filters: {{
        conditions: [
          {{
            keyName: 'phone',
            condition: 'eq',
            keyValue: expr('{{{{ $("Normalize Message").item.json.phone }}}}'),
          }},
        ],
      }},
      columns: {{
        mappingMode: 'defineBelow',
        matchingColumns: ['phone'],
        value: {{
          phone: expr('{{{{ $("Normalize Message").item.json.phone }}}}'),
          source: 'agent',
          message_type: 'reply',
          campaign_key: '',
          sent_at: expr('{{{{ $now.toISO() }}}}'),
          opted_out: false,
        }},
        schema: [
          {{ id: 'phone', displayName: 'phone', required: false, defaultMatch: false, display: true, type: 'string', canBeUsedToMatch: true }},
          {{ id: 'source', displayName: 'source', required: false, defaultMatch: false, display: true, type: 'string', canBeUsedToMatch: true }},
          {{ id: 'message_type', displayName: 'message_type', required: false, defaultMatch: false, display: true, type: 'string', canBeUsedToMatch: true }},
          {{ id: 'campaign_key', displayName: 'campaign_key', required: false, defaultMatch: false, display: true, type: 'string', canBeUsedToMatch: true }},
          {{ id: 'sent_at', displayName: 'sent_at', required: false, defaultMatch: false, display: true, type: 'string', canBeUsedToMatch: true }},
          {{ id: 'opted_out', displayName: 'opted_out', required: false, defaultMatch: false, display: true, type: 'boolean', canBeUsedToMatch: true }},
        ],
      }},
    }},
  }},
  output: [{{ id: 9, phone: '966501234567' }}],
}});

const agentFailedFallback = node({{
  type: '@green-api/n8n-nodes-whatsapp-greenapi.greenapiForWhatsApp',
  version: 1,
  config: {{
    name: 'Agent Failure Fallback',
    position: [380, 640],
    parameters: {{
      resource: 'sending',
      operation: 'sendMessage',
      chatId: expr('{{{{ $("Normalize Message").item.json.chat_id }}}}'),
      message: 'عذرا صار عندنا خلل تقني بسيط. حولت رسالتك للمسؤول عندنا وبيتواصل معك قريب 🙏',
    }},
    credentials: {{ greenApiAuthApi: newCredential('Green-API account') }},
  }},
  output: [{{ idMessage: 'ABC' }}],
}});

const alertAgentFailure = node({{
  type: '@green-api/n8n-nodes-whatsapp-greenapi.greenapiForWhatsApp',
  version: 1,
  config: {{
    name: 'Alert Agent Failure',
    position: [600, 640],
    parameters: {{
      resource: 'sending',
      operation: 'sendMessage',
      chatId: '{admin_chat}',
      message: expr(
        'الايجنت فشل في الرد على {{{{ $("Normalize Message").item.json.customer_name }}}} ' +
          '({{{{ $("Normalize Message").item.json.phone }}}}).\\n' +
          'رسالة العميل: {{{{ $("Normalize Message").item.json.text }}}}\\n' +
          'يحتاج رد يدوي.',
      ),
    }},
    credentials: {{ greenApiAuthApi: newCredential('Green-API account') }},
  }},
  output: [{{ idMessage: 'ABC' }}],
}});

const agentNote = sticky(
  '## الايجنت — النودات الاربعة\\n\\n' +
    'استفسارات / شكاوى / الغاء وتعديل / استرجاع واستبدال.\\n' +
    'التصنيف والمسارات كلها داخل البرومت، والبرومت مصدره\\n' +
    'docs/03-agent-system-prompt.md في المستودع.\\n\\n' +
    'حارس حقيقي: cancel_order يثبت حالة ملغي فقط، والايجنت ما يقدر\\n' +
    'يحول الطلب لاي حالة ثانية.',
  [whatsappIn, normalizeMessage, handleable],
  {{ color: 5 }},
);

export default workflow('ohs-agent', 'OHS — Customer Service Agent')
  .add(whatsappIn)
  .to(normalizeMessage)
  .to(handleable)
  .to(
    isOptOut
      .onTrue(recordOptOut.to(confirmOptOut))
      .onFalse(
        agent
          .to(replyToCustomer.to(logOutbound))
          .onError(agentFailedFallback.to(alertAgentFailure)),
      ),
  )
  .add(agentNote);
"""

out = TEMPLATE.format(
    normalize_js=ts_literal(NORMALIZE_JS),
    system_message=ts_literal(SYSTEM_MESSAGE),
    salla=SALLA,
    n8n_base=N8N_BASE,
    admin_chat=ADMIN_CHAT,
    cancelled_status=CANCELLED_STATUS_ID,
)

target = ROOT / 'n8n' / 'src' / 'wf2-agent.ts'
target.write_text(out, encoding='utf-8')
print('wrote', target, len(out), 'bytes')

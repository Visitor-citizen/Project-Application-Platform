// GitHub Pages 静态演示模式：
// 浏览器内用 data.json（由后端 fixtures 转换）实现一套与 FastAPI 接口形状一致的 Mock API。
// 数据保存在 localStorage，可随时重置；不依赖任何后端服务。
import seedData from './data.json';

const STORAGE_KEY = 'innovation-github-pages-demo-v1';
const PACKAGES = { 申报书预评审: 2000, 申报策略咨询: 3600, 全流程辅导: 6800 };
const CHAPTERS = ['立项依据', '研究内容', '研究目标', '技术路线', '研究基础', '经费'];
const CONTENT_KEYS = { projects: 'projects', policies: 'policies', announcements: 'announcements', assets: 'assets' };
let state = null;

const clone = (v) => JSON.parse(JSON.stringify(v));
const nowIso = () => new Date().toISOString().slice(0, 19);
const toDate = (v) => (v ? new Date(/[zZ]$/.test(v) ? v : v + 'Z') : null);
const pad = (n) => String(n).padStart(2, '0');
const localDate = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
const rnd = (n = 24) =>
  Array.from({ length: n }, () => '0123456789abcdef'[Math.floor(Math.random() * 16)]).join('');
const nextId = (list) => list.reduce((m, x) => Math.max(m, Number(x.id) || 0), 0) + 1;
const sortDesc = (list) => [...list].sort((a, b) => Number(b.id) - Number(a.id));
const fail = (status, detail) => {
  const err = new Error(detail);
  err.status = status;
  throw err;
};

const ISO_RE = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}/;

function shiftDates(value, delta) {
  if (typeof value === 'string') {
    if (ISO_RE.test(value)) {
      const date = new Date(/[zZ]$/.test(value) ? value : value + 'Z');
      return new Date(date.getTime() + delta).toISOString().slice(0, 19);
    }
    return value;
  }
  if (Array.isArray(value)) {
    value.forEach((item, i) => {
      value[i] = shiftDates(item, delta);
    });
    return value;
  }
  if (value && typeof value === 'object') {
    for (const key of Object.keys(value)) value[key] = shiftDates(value[key], delta);
    return value;
  }
  return value;
}

function seedEvents(s) {
  const events = (s.auditLogs || []).map((a) => ({
    id: a.eventId || rnd(),
    topic: 'innovation.activity',
    occurredAt: a.createdAt,
    recordedAt: a.createdAt,
  }));
  events.unshift({ id: rnd(), topic: 'account.login', occurredAt: nowIso(), recordedAt: nowIso() });
  return events;
}

function load() {
  if (state) return state;
  try {
    const saved = localStorage.getItem(STORAGE_KEY);
    if (saved) {
      const parsed = JSON.parse(saved);
      if (parsed && parsed.meta && Array.isArray(parsed.users)) {
        state = parsed;
        return state;
      }
    }
  } catch (e) {
    /* 本地缓存异常时重建 */
  }
  state = clone(seedData);
  shiftDates(state, Date.now() - Number(state.meta.generatedAt || Date.now()));
  state.sessionId = null;
  state.favorites = state.favorites || [];
  state.files = state.files || [];
  state.events = seedEvents(state);
  save();
  return state;
}

function save() {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(state));
  } catch (e) {
    /* 超出存储配额时忽略，内存态仍然可用 */
  }
}

export function resetDemo() {
  state = null;
  try {
    localStorage.removeItem(STORAGE_KEY);
  } catch (e) {
    /* ignore */
  }
}

function addEvent(topic) {
  const s = load();
  const t = nowIso();
  s.events.unshift({ id: rnd(), topic, occurredAt: t, recordedAt: t });
}

function currentUser() {
  const s = load();
  return s.sessionId ? s.users.find((u) => u.id === s.sessionId) || null : null;
}

function requireUser() {
  const user = currentUser();
  if (!user) fail(401, '请先登录');
  if (String(user.status).toLowerCase() !== 'active') fail(403, '账号已停用或锁定，请联系管理员');
  return user;
}

function requireRole(...roles) {
  const user = requireUser();
  if (!roles.includes(user.role)) fail(403, '当前角色没有此操作权限');
  return user;
}

function publicUser(u) {
  return { id: u.id, username: u.username, name: u.name, role: u.role, status: u.status, profile: u.profile || {} };
}

function safeUser(u, privateView = false) {
  const fields = ['organization', 'title', 'researchFields', 'bio', 'serviceOnline', 'certStatus', 'authStatus', 'packages', 'profileCompleteness'];
  const attrs = {};
  for (const key of fields) if (u.profile && key in u.profile) attrs[key] = u.profile[key];
  if (privateView) {
    attrs.username = u.username;
    const phone = (u.profile && u.profile.phone) || '';
    attrs.phone = phone.length >= 7 ? phone.slice(0, 3) + '****' + phone.slice(-4) : '';
  }
  return { id: u.id, name: u.name, role: u.role, status: u.status, ...attrs };
}

function audit(user, action, resource, obj) {
  const s = load();
  const uid = rnd(32);
  const t = nowIso();
  s.auditLogs.push({
    id: nextId(s.auditLogs),
    eventId: uid,
    eventType: action,
    actorId: user ? user.id : null,
    action,
    resource,
    resourceId: obj ? String(obj.id ?? '') : null,
    traceId: uid,
    beforeValue: null,
    afterValue: null,
    createdAt: t,
  });
  s.events.unshift({ id: uid, topic: 'innovation.activity', occurredAt: t, recordedAt: t });
}

function notify(userId, title, content, relatedUrl, type = 'SYSTEM') {
  const s = load();
  s.notifications.push({
    id: nextId(s.notifications),
    userId,
    title,
    content,
    type,
    isRead: false,
    relatedUrl,
    createdAt: nowIso(),
  });
}

function parseBody(options) {
  const raw = options.body;
  if (raw == null) return {};
  if (typeof raw === 'string') {
    try {
      return JSON.parse(raw);
    } catch (e) {
      return {};
    }
  }
  return raw;
}

function openConversation(researcherId, consultantId) {
  const s = load();
  let thread = s.conversations.find((c) => c.researcherId === researcherId && c.consultantId === consultantId);
  if (!thread) {
    thread = {
      id: nextId(s.conversations),
      researcherId,
      consultantId,
      source: 'DIRECT',
      lastMessageAt: nowIso(),
      createdAt: nowIso(),
    };
    s.conversations.push(thread);
  }
  return thread;
}

function createOrderFor(researcherId, consultantId, serviceType, req) {
  const s = load();
  const order = {
    id: nextId(s.orders),
    orderNo: 'ORD-' + rnd(20),
    requirementId: req.id,
    researcherId,
    consultantId,
    serviceType,
    amount: req.budget,
    status: 'PENDING_PAYMENT',
    deliverable: null,
    rating: null,
    review: null,
    paidAt: null,
    deliveredAt: null,
    acceptedAt: null,
    createdAt: nowIso(),
  };
  s.orders.push(order);
  req.status = 'ORDERED';
  const thread = openConversation(researcherId, consultantId);
  s.messages.push({
    id: nextId(s.messages),
    conversationId: thread.id,
    senderId: researcherId,
    content: `咨询需求：${req.title}\n${req.description}`,
    type: 'ORDER',
    status: 'SENT',
    attachmentKey: null,
    createdAt: nowIso(),
  });
  thread.lastMessageAt = nowIso();
  return order;
}

function mustApproved(consultantId) {
  const s = load();
  const c = s.users.find(
    (u) => u.id === Number(consultantId) && u.role === 'CONSULTANT' && String(u.status).toLowerCase() === 'active',
  );
  if (!c) fail(404, '记录不存在或无权访问');
  if ((c.profile || {}).certStatus !== 'APPROVED') fail(403, '咨询师尚未通过资质审核');
  return c;
}

function projectOpen(project) {
  return project.status === 'PUBLISHED' && toDate(project.deadline) > new Date();
}

function normalizeInputDate(value) {
  if (!value) return null;
  const text = String(value);
  return /^\d{4}-\d{2}-\d{2}$/.test(text) ? text + 'T00:00:00' : text;
}

function portal() {
  const s = load();
  const approved = s.users.filter(
    (u) =>
      u.role === 'CONSULTANT' &&
      String(u.status).toLowerCase() === 'active' &&
      (u.profile || {}).certStatus === 'APPROVED' &&
      (u.profile || {}).serviceOnline !== false,
  );
  const ratings = s.orders.map((o) => o.rating).filter((r) => r != null);
  const calls = s.configs.find((c) => c.configKey === 'qa.callCount');
  return {
    qaCalls: calls && String(calls.configValue).match(/^\d+$/) ? Number(calls.configValue) : 0,
    projects: sortDesc(s.projects.filter(projectOpen)),
    policies: sortDesc(s.policies),
    announcements: sortDesc(s.announcements.filter((a) => a.status === 'PUBLISHED')),
    consultants: approved.length,
    satisfaction: ratings.length ? Math.round((ratings.reduce((a, b) => a + Number(b), 0) * 20) / ratings.length * 10) / 10 : 0,
  };
}

function signIn(user) {
  const s = load();
  s.sessionId = user.id;
  addEvent('account.login');
  save();
  return publicUser(user);
}

function validateRegistration(body) {
  const name = String(body.name || '').trim();
  const username = String(body.username || '').trim();
  const password = String(body.password || '');
  if (!['RESEARCHER', 'CONSULTANT'].includes(body.role)) fail(403, '该角色由管理员分配');
  if (name.length < 2 || username.length < 3 || username.startsWith('oauth_')) fail(422, '姓名至少两字，账号至少三位且不能使用保留前缀');
  if (password.length < 8) fail(422, '密码至少八位');
  if (!/[A-Za-z]/.test(password) || !/[0-9]/.test(password)) fail(422, '密码需包含字母和数字');
  const profile = {};
  for (const key of ['phone', 'email', 'organization']) {
    const value = String((body.profile || {})[key] || '').trim();
    if (value) profile[key] = value;
  }
  if (!profile.phone) fail(422, '请填写手机号');
  if (!/^1[0-9]{10}$/.test(profile.phone)) fail(422, '请输入十一位手机号');
  if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(profile.email || '')) {
    if (profile.email) fail(422, '邮箱格式有误');
  }
  return { name, username, password, profile };
}

function saveContent(user, kind, body, id) {
  const s = load();
  const key = CONTENT_KEYS[kind];
  const list = s[key];
  const values = { ...body };
  if (kind === 'projects') {
    values.deadline = normalizeInputDate(values.deadline);
    values.funding = Number(values.funding) || 0;
    values.status = values.status || 'PUBLISHED';
    if (values.status === 'PUBLISHED' && (!values.deadline || toDate(values.deadline) <= new Date())) {
      fail(409, '请先延长截止日期再发布');
    }
    if (list.some((p) => p.code === values.code && p.id !== id)) fail(409, '项目编号已存在');
    for (const field of ['code', 'name', 'source', 'discipline', 'level', 'description', 'requirements']) {
      if (!values[field] || String(values[field]).length < 2) fail(422, `${field} · 请填写有效内容`);
    }
  }
  if (kind === 'assets') {
    const owner = s.users.find(
      (u) => u.id === Number(values.ownerId) && ['CONSULTANT', 'RESEARCHER'].includes(u.role) && String(u.status).toLowerCase() === 'active',
    );
    if (!owner) fail(422, '所有者无效');
    values.authorizedConsultantId = values.authorizedConsultantId ? Number(values.authorizedConsultantId) : null;
    if (values.authorizedConsultantId) mustApproved(values.authorizedConsultantId);
    values.ownerId = Number(values.ownerId);
    values.tags = values.tags || '';
  }
  if (kind === 'policies') {
    values.tags = values.tags || '';
    values.expired = Boolean(values.expired);
  }
  if (kind === 'announcements') values.status = values.status || 'DRAFT';
  let item = id ? list.find((x) => x.id === id) : null;
  if (id && !item) fail(404, '记录不存在或无权访问');
  if (id && kind === 'assets' && item.status !== 'ACTIVE') fail(409, '冻结或已删除的资产不可编辑');
  if (!item) {
    item = { id: nextId(list) };
    if (kind === 'projects') item.createdAt = nowIso();
    if (kind === 'assets') {
      item.createdAt = nowIso();
      item.referenceCount = 0;
      item.status = 'ACTIVE';
    }
    if (kind === 'policies') item.publishedAt = nowIso();
    if (kind === 'announcements') item.publishedAt = nowIso();
    list.push(item);
  }
  Object.assign(item, values);
  if (kind === 'projects' && item.status === 'PUBLISHED') {
    for (const researcher of s.users.filter((u) => u.role === 'RESEARCHER' && String(u.status).toLowerCase() === 'active')) {
      if (!s.recommendations.some((r) => r.userId === researcher.id && r.projectId === item.id)) {
        const match = (researcher.profile || {}).researchFields || '';
        s.recommendations.push({
          id: nextId(s.recommendations),
          userId: researcher.id,
          projectId: item.id,
          matchScore: match.includes(item.discipline) ? 90 : 55,
          reason: match.includes(item.discipline) ? `研究方向包含${item.discipline}` : '已发布项目，可结合研究条件核对适配性',
          feedback: 'NONE',
          collected: false,
          applied: false,
          subscribed: false,
          createdAt: nowIso(),
        });
      }
    }
  }
  audit(user, '保存' + { projects: '项目', assets: '数据资产', policies: '政策', announcements: '公告' }[kind], key, item);
  return item;
}

function parseCsv(text) {
  const rows = [];
  let row = [];
  let cell = '';
  let quoted = false;
  for (let i = 0; i < text.length; i++) {
    const ch = text[i];
    if (quoted) {
      if (ch === '"' && text[i + 1] === '"') {
        cell += '"';
        i++;
      } else if (ch === '"') quoted = false;
      else cell += ch;
    } else if (ch === '"') quoted = true;
    else if (ch === ',') {
      row.push(cell);
      cell = '';
    } else if (ch === '\n' || ch === '\r') {
      if (ch === '\r' && text[i + 1] === '\n') i++;
      row.push(cell);
      cell = '';
      if (row.some((c) => c !== '')) rows.push(row);
      row = [];
    } else cell += ch;
  }
  if (cell !== '' || row.length) {
    row.push(cell);
    if (row.some((c) => c !== '')) rows.push(row);
  }
  return rows;
}

function overview(days) {
  const s = load();
  if (![7, 30].includes(days)) fail(422, '可选择最近 7 天或 30 天');
  const orders = s.orders;
  const today = new Date();
  const start = new Date(today.getFullYear(), today.getMonth(), today.getDate() - (days - 1));
  const trends = {};
  for (let i = 0; i < days; i++) {
    const d = new Date(start.getFullYear(), start.getMonth(), start.getDate() + i);
    trends[localDate(d)] = 0;
  }
  for (const event of s.auditLogs) {
    const key = String(event.createdAt || '').slice(0, 10);
    if (key in trends) trends[key] += 1;
  }
  return {
    users: s.users.length,
    projects: s.projects.length,
    orders: orders.length,
    paid: orders.filter((o) => !['CANCELLED', 'PENDING_PAYMENT'].includes(o.status)).reduce((sum, o) => sum + Number(o.amount || 0), 0),
    events: s.auditLogs.length,
    trends,
    alerts: sortDesc(s.alerts),
    configs: sortDesc(s.configs).filter((c) => !c.configKey.startsWith('fixtures.')),
    flow: {
      咨询需求: s.requirements.length,
      已支付: orders.filter((o) => !['CANCELLED', 'PENDING_PAYMENT'].includes(o.status)).length,
      已交付: orders.filter((o) => ['DELIVERED', 'COMPLETED'].includes(o.status)).length,
      已验收: orders.filter((o) => o.status === 'COMPLETED').length,
    },
  };
}

const GOVERNANCE = [
  ['用户', '注册、资料维护、管理审核', '三端画像与权限', '禁用、锁定', 'users'],
  ['项目主数据', '管理员新增、导入、编辑', '项目库、推荐、申报', '下架、截止、安全删除', 'projects'],
  ['项目推荐', '项目发布匹配、主动收藏', '科研端推荐与收藏', '不感兴趣、已申报', 'recommendations'],
  ['待办任务', '用户新建、业务流程生成', '双方待办工作台', '完成、忽略、软删除', 'tasks'],
  ['科技成果', '科研端归集、编辑、合并', '画像、数据资产、申报基础', '归档', 'achievements'],
  ['数据资产', '用户或管理员新增、成果同步', '本人库、授权咨询师、申报引用', '冻结、软删除、恢复', 'assets'],
  ['咨询需求', '科研端发布', '咨询师线索、订单来源', '已下单、关闭', 'requirements'],
  ['咨询订单', '科研端下单、咨询师接线索', '双方订单与支付验收', '完成、取消、评价', 'orders'],
  ['服务项目', '支付或接单自动生成', '双方进度与交付', '交付、完成', 'services'],
  ['协同活动', '进度、资料请求、交付生成', '双方时间线', '资料请求已解决', 'activities'],
  ['沟通会话', '转人工、订单协同自动创建', '双方消息中心', '随订单完成留档', 'conversations'],
  ['沟通消息', '会话双方发送、撤回', '会话双方按权限读取', '已读、撤回、留档', 'messages'],
  ['文件元数据', '会话成员上传附件并登记', '会话成员鉴权下载', '撤回消息阻止下载、留档', 'files'],
  ['问答会话', '科研或咨询师发起', '本人历史会话', '归档、删除', 'qaSessions'],
  ['问答消息', '提问、政策检索与反馈', '本人会话与引用', '随会话删除', 'qaMessages'],
  ['申报草稿', '科研端保存、预评审、润色', '本人申报工作台', '提交锁定、编辑稿删除', 'drafts'],
  ['站内通知', '业务流程与管理操作生成', '对应账号通知中心', '全部已读、清理已读', 'notifications'],
  ['平台公告', '管理员新增、编辑、发布', '综合门户', '下线、删除', 'announcements'],
  ['政策资讯', '管理员新增、编辑', '门户与科研政策库、问答引用', '过期、安全删除', 'policies'],
  ['政策收藏', '科研端收藏或取消', '政策收藏状态', '取消收藏', 'favorites'],
  ['平台配置', '配置初始化及管理员修改', '参数管理及运营统计', '管理员更新、计数重置', 'configs'],
  ['运行告警', '敏感消息拦截及运行事件', '管理看板与安全管理', '处置完成', 'alerts'],
  ['审计日志', '关键业务写操作自动记录', '管理员检索与导出', '按权限检索与导出', 'auditLogs'],
];

function advanceOrder(user, order, action, body) {
  const s = load();
  const START = {
    pay: 'PENDING_PAYMENT', cancel: 'PENDING_PAYMENT', start: 'PAID', progress: 'IN_SERVICE',
    material: 'IN_SERVICE', provide: 'IN_SERVICE', deliver: 'IN_SERVICE', revise: 'DELIVERED',
    accept: 'DELIVERED', evaluate: 'COMPLETED',
  };
  const TITLES = {
    pay: '订单已支付', cancel: '取消订单', start: '咨询师已接单', progress: '更新服务进度',
    material: '请求补充资料', provide: '已补充资料', deliver: '交付服务成果', revise: '申请修改交付',
    accept: '验收通过', evaluate: '评价服务',
  };
  const KINDS = {
    pay: 'ORDER_PAID', start: 'STARTED', progress: 'PROGRESS', material: 'MATERIAL_REQUEST',
    provide: 'MATERIAL_PROVIDED', deliver: 'DELIVERED', revise: 'CHANGE_REQUEST', accept: 'ACCEPTED', evaluate: 'EVALUATED',
  };
  const byConsultant = ['start', 'progress', 'material', 'deliver'].includes(action);
  if ((user.role === 'CONSULTANT') !== byConsultant) fail(403, '此操作仅限订单双方的对应角色');
  if (action === 'pay' && ['PAID', 'IN_SERVICE', 'DELIVERED', 'COMPLETED'].includes(order.status)) return order;
  if (order.status !== START[action]) fail(409, '订单状态已变化，请刷新');
  if (['material', 'provide', 'deliver', 'revise', 'evaluate'].includes(action)) {
    const min = action === 'evaluate' ? 2 : 5;
    if (String(body.content || '').trim().length < min) fail(422, '请填写完整说明');
  }
  let service = s.services.find((x) => x.orderId === order.id) || null;
  const content = String(body.content || '').trim();
  let activity = null;
  if (action === 'pay') {
    if (!service) {
      service = {
        id: nextId(s.services), orderId: order.id, projectName: order.serviceType + '｜' + order.orderNo,
        researcherId: order.researcherId, consultantId: order.consultantId, status: 'PENDING_ACCEPT',
        progress: 0, deadline: new Date(Date.now() + 14 * 86400000).toISOString().slice(0, 19),
        deliverable: null, createdAt: nowIso(), updatedAt: nowIso(),
      };
      s.services.push(service);
    }
    order.status = 'PAID';
    order.paidAt = nowIso();
  } else if (action === 'cancel') {
    order.status = 'CANCELLED';
    if (order.requirementId) {
      const req = s.requirements.find((r) => r.id === order.requirementId);
      if (req) req.status = 'CLOSED';
    }
  } else if (action === 'start') {
    mustApproved(user.id);
    if (service) service.status = 'IN_PROGRESS';
    order.status = 'IN_SERVICE';
  } else if (action === 'progress') {
    if (service) {
      service.progress = Math.max(0, Math.min(100, Number(body.progress) || 0));
      service.updatedAt = nowIso();
    }
  } else if (action === 'provide') {
    const pending = s.activities.find(
      (a) => a.projectId === service?.id && a.id === Number(body.activityId) && a.status === 'OPEN' && a.kind === 'MATERIAL_REQUEST',
    );
    if (!pending) fail(404, '记录不存在或无权访问');
    pending.status = 'RESOLVED';
    pending.resolvedAt = nowIso();
  } else if (action === 'deliver') {
    if (!service || service.progress !== 100) fail(409, '请先更新项目进度至 100%');
    if (s.activities.some((a) => a.projectId === service.id && a.kind === 'MATERIAL_REQUEST' && a.status === 'OPEN')) {
      fail(409, '仍有未补充的资料');
    }
    order.status = 'DELIVERED';
    order.deliverable = content;
    order.deliveredAt = nowIso();
    service.status = 'DELIVERED';
    service.deliverable = content;
    service.updatedAt = nowIso();
    for (const a of s.activities) {
      if (a.projectId === service.id && a.kind === 'CHANGE_REQUEST' && a.status === 'OPEN') {
        a.status = 'RESOLVED';
        a.resolvedAt = nowIso();
      }
    }
  } else if (action === 'revise') {
    order.status = 'IN_SERVICE';
    if (service) {
      service.status = 'IN_PROGRESS';
      service.progress = 90;
      service.updatedAt = nowIso();
    }
  } else if (action === 'accept') {
    order.status = 'COMPLETED';
    order.acceptedAt = nowIso();
    if (service) {
      service.status = 'COMPLETED';
      service.updatedAt = nowIso();
    }
  } else if (action === 'evaluate') {
    if (order.rating != null) fail(409, '该订单已评价');
    order.review = content;
    order.rating = Math.max(1, Math.min(5, Number(body.rating) || 5));
  }
  if (service && KINDS[action]) {
    activity = {
      id: nextId(s.activities), projectId: service.id, actorId: user.id, kind: KINDS[action],
      title: TITLES[action], content: content || `${order.orderNo} · ${TITLES[action]}`,
      status: ['material', 'revise'].includes(action) ? 'OPEN' : 'INFO', createdAt: nowIso(), resolvedAt: null,
    };
    s.activities.push(activity);
  }
  const destination = byConsultant ? order.researcherId : order.consultantId;
  const researcherUrl = `/researcher/orders?order=${order.id}`;
  const consultantUrl = service ? `/consultant/console?project=${service.id}` : '/consultant/dashboard';
  const url = byConsultant ? researcherUrl : consultantUrl;
  notify(destination, TITLES[action], content || order.orderNo, url);
  const taskTypes = { pay: '项目类', material: '协同类', deliver: '验收类', revise: '协同类' };
  if (action in taskTypes) {
    s.tasks.push({
      id: nextId(s.tasks), userId: destination, title: `${TITLES[action]} · ${order.orderNo}` + (action === 'material' && activity ? ` · 材料 ${activity.id}` : ''),
      type: taskTypes[action], priority: 'HIGH', deadline: null, relatedUrl: url, status: 'PENDING',
      systemGenerated: true, createdAt: nowIso(), deletedAt: null,
    });
  }
  const closeTypes = { start: '项目类', provide: '协同类', accept: '验收类', revise: '验收类', deliver: '协同类' };
  if (action in closeTypes) {
    const ownUrl = byConsultant ? consultantUrl : researcherUrl;
    for (const task of s.tasks) {
      if (task.userId === user.id && task.type === closeTypes[action] && task.relatedUrl === ownUrl && task.status !== 'COMPLETED' && task.status !== 'IGNORED') {
        if (action !== 'provide' || (activity && task.title.endsWith(`材料 ${activity.id}`)) || !task.title.includes(' · 材料 ')) {
          task.status = action === 'revise' ? 'IGNORED' : 'COMPLETED';
        }
      }
    }
  }
  audit(user, TITLES[action], 'orders', order);
  return order;
}

// ---------------------------------------------------------------------------
// 主入口：与真实 FastAPI 相同路径的本地路由
// ---------------------------------------------------------------------------
export async function mockApi(path, options = {}) {
  await new Promise((resolve) => setTimeout(resolve, 40));
  const s = load();
  const method = String(options.method || 'GET').toUpperCase();
  const url = new URL('http://demo.local' + path);
  const route = url.pathname;
  const q = url.searchParams;
  const body = parseBody(options);
  let m;

  // ---------------- 门户 / 认证 ----------------
  if (method === 'GET' && route === '/portal') return portal();
  if (method === 'GET' && route === '/auth/options') return { oauth: false, code: true, demoCodes: true };
  if (method === 'GET' && route === '/auth/me') return publicUser(requireUser());
  if (method === 'POST' && route === '/auth/login') {
    const identifier = String(body.username || '').trim();
    const user = s.users.find((u) => u.username === identifier || (u.profile || {}).phone === identifier);
    if (!user) fail(401, '账号或密码错误');
    if (String(user.status).toLowerCase() !== 'active') fail(403, '账号已停用或锁定，请联系管理员');
    return signIn(user);
  }
  if (method === 'POST' && route === '/auth/register') {
    const { name, username, password, profile } = validateRegistration(body);
    if (s.users.some((u) => u.username === username)) fail(409, '账号或联系信息已注册');
    if (s.users.some((u) => (u.profile || {}).phone === profile.phone)) fail(409, '账号或联系信息已注册');
    const user = {
      id: nextId(s.users), username, name, role: body.role, status: 'active',
      profile: { ...profile, passwordHint: password.length },
    };
    s.users.push(user);
    save();
    return signIn(user);
  }
  if (method === 'POST' && route === '/auth/code/request') {
    const phone = String(body.phone || '');
    if (!/^1[0-9]{10}$/.test(phone)) fail(422, '请输入十一位手机号');
    return { ok: true, expiresIn: 300, demoCode: '123456' };
  }
  if (method === 'POST' && route === '/auth/code/login') {
    const phone = String(body.phone || '');
    if (String(body.code || '') !== '123456') fail(401, '验证码无效或已过期，请重新获取');
    const user = s.users.find((u) => (u.profile || {}).phone === phone);
    if (!user) fail(401, '账号不可用');
    return signIn(user);
  }
  if (method === 'POST' && route === '/auth/logout') {
    s.sessionId = null;
    save();
    return { ok: true };
  }

  // ---------------- 通用：待办 / 通知 / 项目 / 科研数据 ----------------
  if (method === 'GET' && route === '/tasks') {
    const user = requireUser();
    return sortDesc(s.tasks.filter((t) => t.userId === user.id && !t.deletedAt));
  }
  if (method === 'POST' && route === '/tasks') {
    const user = requireRole('RESEARCHER');
    const task = {
      id: nextId(s.tasks), userId: user.id, title: String(body.title || '').trim(), type: body.type || '自定义',
      priority: body.priority || 'MEDIUM', deadline: normalizeInputDate(body.deadline), status: 'PENDING',
      relatedUrl: null, systemGenerated: false, createdAt: nowIso(), deletedAt: null,
    };
    if (task.title.length < 2) fail(422, '任务标题至少 2 个字');
    s.tasks.push(task);
    audit(user, '创建待办', 'tasks', task);
    return task;
  }
  if (method === 'PATCH' && route === '/tasks') {
    const user = requireUser();
    const ids = (body.ids || []).map(Number);
    const items = s.tasks.filter((t) => ids.includes(t.id) && t.userId === user.id && !t.deletedAt);
    if (items.length !== new Set(ids).size || !ids.length) fail(404, '部分任务不存在');
    if (!body.status && !body.priority) fail(422, '请提供状态或优先级');
    for (const task of items) {
      if (body.status) task.status = body.status;
      if (body.priority) task.priority = body.priority;
      audit(user, '变更待办', 'tasks', task);
    }
    return { count: items.length };
  }
  if (method === 'DELETE' && (m = route.match(/^\/tasks\/(\d+)$/))) {
    const user = requireRole('RESEARCHER');
    const task = s.tasks.find((t) => t.id === Number(m[1]) && t.userId === user.id && !t.deletedAt);
    if (!task) fail(404, '记录不存在或无权访问');
    if (task.systemGenerated) fail(409, '系统任务不可删除');
    task.deletedAt = nowIso();
    audit(user, '删除待办', 'tasks', task);
    return { ok: true };
  }
  if (method === 'GET' && route === '/projects') {
    const user = requireRole('RESEARCHER');
    return {
      projects: sortDesc(s.projects),
      recommendations: sortDesc(s.recommendations.filter((r) => r.userId === user.id)),
      drafts: sortDesc(s.drafts.filter((d) => d.userId === user.id)),
    };
  }
  if (method === 'POST' && (m = route.match(/^\/projects\/(\d+)\/(collect|subscribe|interested|ignore)$/))) {
    const user = requireRole('RESEARCHER');
    const project = s.projects.find((p) => p.id === Number(m[1]));
    if (!project) fail(404, '记录不存在或无权访问');
    if (!projectOpen(project)) fail(409, '项目已下架或申报已截止');
    let rec = s.recommendations.find((r) => r.userId === user.id && r.projectId === project.id);
    if (!rec) {
      rec = {
        id: nextId(s.recommendations), userId: user.id, projectId: project.id, matchScore: 50,
        reason: '主动关注的项目', feedback: 'NONE', collected: false, applied: false, subscribed: false, createdAt: nowIso(),
      };
      s.recommendations.push(rec);
    }
    const action = m[2];
    if (action === 'collect') rec.collected = !rec.collected;
    else if (action === 'subscribe') {
      rec.subscribed = !rec.subscribed;
      if (rec.subscribed) notify(user.id, '已订阅项目', project.name, '/researcher/projects');
    } else rec.feedback = action === 'interested' ? 'INTERESTED' : 'NOT_INTERESTED';
    audit(user, '更新项目偏好', 'recommendations', rec);
    return rec;
  }
  if (method === 'GET' && route === '/consultants') {
    requireRole('RESEARCHER');
    return sortDesc(s.users)
      .filter((u) => u.role === 'CONSULTANT' && String(u.status).toLowerCase() === 'active' && (u.profile || {}).certStatus === 'APPROVED')
      .map((u) => ({ ...safeUser(u), packages: (u.profile || {}).packages || PACKAGES }));
  }
  if (method === 'GET' && route === '/assets') {
    const user = requireUser();
    const visible = s.assets.filter((a) => {
      if (a.status === 'DELETED') return false;
      if (a.ownerId === user.id) return true;
      return user.role === 'CONSULTANT' && a.authorizedConsultantId === user.id && a.status === 'ACTIVE';
    });
    return sortDesc(visible);
  }
  if ((method === 'POST' && route === '/assets') || (method === 'PUT' && (m = route.match(/^\/assets\/(\d+)$/)))) {
    const user = requireUser();
    const id = m ? Number(m[1]) : null;
    const item = id ? s.assets.find((a) => a.id === id && a.ownerId === user.id && a.status === 'ACTIVE') : null;
    if (id && !item) fail(404, '记录不存在或无权访问');
    if (!body.title || String(body.title).length < 2) fail(422, '资料标题至少 2 个字');
    if (!body.content || String(body.content).length < 2) fail(422, '资料内容至少 2 个字');
    const target = item || { id: nextId(s.assets), ownerId: user.id, referenceCount: 0, status: 'ACTIVE', authorizedConsultantId: null, createdAt: nowIso() };
    Object.assign(target, { title: String(body.title), type: String(body.type || '资料'), tags: String(body.tags || ''), content: String(body.content) });
    if (!item) s.assets.push(target);
    audit(user, '保存数据资产', 'assets', target);
    return target;
  }
  if (method === 'POST' && (m = route.match(/^\/assets\/(\d+)\/(grant|reference|remove)$/))) {
    const user = requireUser();
    const item = s.assets.find((a) => a.id === Number(m[1]) && a.status === 'ACTIVE');
    if (!item) fail(404, '记录不存在或无权访问');
    const action = m[2];
    const authorized = user.role === 'CONSULTANT' && item.authorizedConsultantId === user.id;
    if (!(item.ownerId === user.id || (authorized && action === 'reference'))) fail(403, '无权操作数据');
    if (action === 'reference') item.referenceCount = (item.referenceCount || 0) + 1;
    else if (action === 'remove') {
      if (item.referenceCount) fail(409, '已引用数据不可删除');
      item.status = 'DELETED';
    } else {
      const consultantId = q.get('consultantId');
      if (consultantId) {
        const c = mustApproved(Number(consultantId));
        item.authorizedConsultantId = c.id;
      } else item.authorizedConsultantId = null;
    }
    audit(user, '更新数据资产', 'assets', item);
    return item;
  }
  if (method === 'GET' && route === '/achievements') {
    const user = requireRole('RESEARCHER');
    return sortDesc(s.achievements.filter((a) => a.userId === user.id));
  }
  if ((method === 'POST' && route === '/achievements') || (method === 'PUT' && (m = route.match(/^\/achievements\/(\d+)$/)))) {
    const user = requireRole('RESEARCHER');
    const id = m ? Number(m[1]) : null;
    const item = id ? s.achievements.find((a) => a.id === id && a.userId === user.id) : null;
    if (id && !item) fail(404, '记录不存在或无权访问');
    if (!body.title || String(body.title).length < 2) fail(422, '成果标题至少 2 个字');
    if (!body.type) fail(422, '请选择成果类型');
    const year = Number(body.year);
    if (!(year >= 1900 && year <= 2100)) fail(422, '请输入有效年份');
    if (body.doi && s.achievements.some((a) => a.userId === user.id && a.doi === body.doi && a.id !== (id || 0) && a.status === 'ACTIVE')) {
      fail(409, 'DOI 与已有成果重复');
    }
    const values = { title: String(body.title), type: String(body.type), year, doi: body.doi || null, description: body.description || '' };
    if (!item) {
      const created = { id: nextId(s.achievements), userId: user.id, ...values, status: 'ACTIVE', referenceCount: 0, createdAt: nowIso() };
      s.achievements.push(created);
      s.assets.push({
        id: nextId(s.assets), ownerId: user.id, title: created.title, type: '成果', tags: `${created.type},${created.year}`,
        content: created.description || '新归集科研成果', authorizedConsultantId: null, referenceCount: 0, status: 'ACTIVE', createdAt: nowIso(),
      });
      audit(user, '保存科研成果', 'achievements', created);
      return created;
    }
    Object.assign(item, values);
    audit(user, '保存科研成果', 'achievements', item);
    return item;
  }
  if (method === 'POST' && (m = route.match(/^\/achievements\/(\d+)\/(remove|archive|merge)$/))) {
    const user = requireRole('RESEARCHER');
    const item = s.achievements.find((a) => a.id === Number(m[1]) && a.userId === user.id);
    if (!item) fail(404, '记录不存在或无权访问');
    const action = m[2];
    if (action === 'remove') {
      if (item.referenceCount) fail(409, '已引用成果只能归档');
      item.status = 'ARCHIVED';
    } else if (action === 'archive') item.status = 'ARCHIVED';
    else {
      if (!item.doi) fail(409, '合并需要 DOI');
      for (const other of s.achievements) {
        if (other.userId === user.id && other.id !== item.id && other.doi === item.doi) other.status = 'ARCHIVED';
      }
    }
    audit(user, '更新成果记录', 'achievements', item);
    return { ok: true };
  }
  if (method === 'GET' && route === '/news') {
    const user = requireRole('RESEARCHER');
    return { policies: sortDesc(s.policies), favorites: s.favorites.filter((f) => f.userId === user.id).map((f) => f.policyId) };
  }
  if (method === 'POST' && (m = route.match(/^\/news\/(\d+)\/favorite$/))) {
    const user = requireRole('RESEARCHER');
    const policy = s.policies.find((p) => p.id === Number(m[1]));
    if (!policy) fail(404, '记录不存在或无权访问');
    const index = s.favorites.findIndex((f) => f.userId === user.id && f.policyId === policy.id);
    if (index >= 0) s.favorites.splice(index, 1);
    else s.favorites.push({ id: nextId(s.favorites), userId: user.id, policyId: policy.id, createdAt: nowIso() });
    save();
    return { favorite: index < 0 };
  }
  if (method === 'GET' && route === '/notices') {
    const user = requireUser();
    return sortDesc(s.notifications.filter((n) => n.userId === user.id));
  }
  if (method === 'POST' && (m = route.match(/^\/notices\/(read|clear)$/))) {
    const user = requireUser();
    const id = q.get('id') ? Number(q.get('id')) : null;
    const items = s.notifications.filter((n) => n.userId === user.id && (!id || n.id === id));
    if (m[1] === 'clear') {
      for (const item of items.filter((n) => n.isRead)) {
        const index = s.notifications.indexOf(item);
        if (index >= 0) s.notifications.splice(index, 1);
      }
    } else for (const item of items) item.isRead = true;
    save();
    return { ok: true };
  }

  // ---------------- 个人档案 ----------------
  if (method === 'PUT' && route === '/profile') {
    const user = requireUser();
    if (!user) fail(401, '请先登录');
    if (String(body.name || '').trim().length < 2) fail(422, '姓名至少 2 个字');
    user.name = String(body.name).trim();
    const profile = { ...(user.profile || {}) };
    for (const key of ['organization', 'title', 'researchFields', 'bio']) profile[key] = String(body[key] ?? '');
    profile.serviceOnline = body.serviceOnline !== false;
    profile.profileCompleteness = 20 * [user.name, profile.organization, profile.title, profile.researchFields, profile.bio].filter(Boolean).length;
    user.profile = profile;
    audit(user, '更新个人档案', 'users', user);
    return safeUser(user);
  }
  if (method === 'POST' && route === '/profile/verify') {
    const user = requireUser();
    if (!(user.profile || {}).organization) fail(409, '请先填写任职单位');
    const field = user.role === 'CONSULTANT' ? 'certStatus' : 'authStatus';
    if ((user.profile || {})[field] === 'PENDING') fail(409, '审核中');
    user.profile = { ...user.profile, [field]: 'PENDING' };
    audit(user, '提交认证审核', 'users', user);
    return safeUser(user);
  }
  if (method === 'PUT' && route === '/profile/packages') {
    const user = requireUser();
    if (user.role !== 'CONSULTANT') fail(403, '仅限咨询师');
    const keys = Object.keys(PACKAGES);
    if (Object.keys(body).sort().join() !== keys.sort().join() || !keys.every((k) => Number(body[k]) > 0 && Number(body[k]) <= 1000000)) {
      fail(422, '套餐价格无效');
    }
    user.profile = { ...user.profile, packages: Object.fromEntries(keys.map((k) => [k, Number(body[k])])) };
    audit(user, '更新咨询报价', 'users', user);
    return user.profile.packages;
  }

  // ---------------- 申报辅助 ----------------
  if (method === 'GET' && (m = route.match(/^\/assist\/(\d+)$/))) {
    const user = requireRole('RESEARCHER');
    const project = s.projects.find((p) => p.id === Number(m[1]));
    if (!project) fail(404, '记录不存在或无权访问');
    return {
      project,
      draft: s.drafts.find((d) => d.userId === user.id && d.projectId === project.id) || null,
      assets: sortDesc(s.assets.filter((a) => a.ownerId === user.id && a.status === 'ACTIVE')),
    };
  }
  if (method === 'PUT' && (m = route.match(/^\/assist\/(\d+)$/))) {
    const user = requireRole('RESEARCHER');
    const project = s.projects.find((p) => p.id === Number(m[1]));
    if (!project) fail(404, '记录不存在或无权访问');
    const section = Number(body.step || 2);
    if (!body.title || String(body.title).length < 2) fail(422, '申报书标题至少 2 个字');
    if (!body.content || String(body.content).length < 2) fail(422, '正文至少 2 个字');
    if (!(section >= 1 && section <= 4)) fail(422, '步骤超出范围');
    let draft = s.drafts.find((d) => d.userId === user.id && d.projectId === project.id);
    if (!draft) {
      if (!projectOpen(project)) fail(409, '项目已下架或申报已截止');
      draft = {
        id: nextId(s.drafts), userId: user.id, projectId: project.id, title: String(body.title), content: String(body.content),
        step: section, status: 'EDITING', preReview: null, polishedContent: null, comments: null, updatedAt: nowIso(),
      };
      s.drafts.push(draft);
    } else {
      if (draft.status === 'SUBMITTED') fail(409, '已提交申报书已锁定');
      if (draft.title !== body.title || draft.content !== body.content) draft.preReview = draft.polishedContent = null;
      Object.assign(draft, { title: String(body.title), content: String(body.content), step: section, updatedAt: nowIso() });
    }
    const rec = s.recommendations.find((r) => r.userId === user.id && r.projectId === project.id);
    if (rec) rec.applied = true;
    audit(user, '保存申报草稿', 'drafts', draft);
    return draft;
  }
  if (method === 'POST' && (m = route.match(/^\/assist\/(\d+)\/(review|polish|submit|remove)$/))) {
    const user = requireRole('RESEARCHER');
    const project = s.projects.find((p) => p.id === Number(m[1]));
    if (!project) fail(404, '记录不存在或无权访问');
    const draft = s.drafts.find((d) => d.userId === user.id && d.projectId === project.id);
    if (!draft) fail(404, '记录不存在或无权访问');
    const action = m[2];
    if (action === 'submit' && draft.status === 'SUBMITTED') return draft;
    if (draft.status === 'SUBMITTED') fail(409, '已提交申报书已锁定');
    const url = `/researcher/assist/${project.id}`;
    const tasks = s.tasks.filter((t) => t.userId === user.id && t.type === '申报类' && t.relatedUrl === url);
    if (action === 'review') {
      if (!draft.preReview) {
        const missing = CHAPTERS.filter((c) => !draft.content.includes(c));
        draft.preReview =
          '结构检查 · ' + `识别到 ${6 - missing.length}/6 项要素。\n` +
          (missing.length ? '建议检查或补充：' + missing.join('、') : '六项要素均已出现，请继续核验论证和经费依据。');
        draft.step = Math.max(draft.step || 1, 3);
        if (!tasks.some((t) => t.status === 'PENDING')) {
          s.tasks.push({
            id: nextId(s.tasks), userId: user.id, title: '查看预评审报告并完善申报书', type: '申报类',
            priority: 'MEDIUM', deadline: null, relatedUrl: url, status: 'PENDING', systemGenerated: true, createdAt: nowIso(), deletedAt: null,
          });
        }
      }
    } else if (action === 'polish') {
      draft.polishedContent =
        draft.content +
        `\n\n摘要建议稿\n本项目围绕“${draft.title}”，拟针对${project.discipline}领域的核心问题开展研究。请结合前期基础补充可核验的研究目标、技术路线与评价指标。`;
      draft.step = Math.max(draft.step || 1, 4);
    } else if (action === 'submit') {
      if (!projectOpen(project)) fail(409, '项目已下架或申报已截止');
      if (!draft.preReview) fail(409, '请先完成当前版本的预评审');
      draft.status = 'SUBMITTED';
      draft.step = 5;
      for (const task of tasks) task.status = 'COMPLETED';
    } else {
      for (const task of tasks) task.status = 'IGNORED';
      const rec = s.recommendations.find((r) => r.userId === user.id && r.projectId === project.id);
      if (rec) rec.applied = false;
      s.drafts.splice(s.drafts.indexOf(draft), 1);
      audit(user, '删除草稿', 'drafts', draft);
      return { ok: true };
    }
    audit(user, { review: '生成预评审报告', polish: '生成润色版本', submit: '提交申报书' }[action], 'drafts', draft);
    return draft;
  }

  // ---------------- 订单与协同 ----------------
  if (method === 'GET' && route === '/orders') {
    const user = requireUser();
    const mine = s.orders.filter((o) => (user.role === 'CONSULTANT' ? o.consultantId : o.researcherId) === user.id);
    const ids = mine.map((o) => o.id);
    const reqIds = mine.map((o) => o.requirementId).filter((x) => x != null);
    const result = {
      orders: sortDesc(mine),
      services: sortDesc(s.services.filter((x) => ids.includes(x.orderId))),
      requirements: sortDesc(s.requirements.filter((r) => reqIds.includes(r.id))),
    };
    if (user.role === 'CONSULTANT') {
      result.leads = sortDesc(s.requirements.filter((r) => r.consultantId === user.id && r.status === 'OPEN'));
    }
    return result;
  }
  if (method === 'POST' && route === '/orders') {
    const user = requireRole('RESEARCHER');
    const consultant = mustApproved(body.consultantId);
    const prices = (consultant.profile || {}).packages || PACKAGES;
    if (!(body.serviceType in prices)) fail(422, '请选择有效服务套餐');
    if (!body.title || String(body.title).length < 2) fail(422, '需求标题至少 2 个字');
    if (!body.description || String(body.description).length < 5) fail(422, '需求说明至少 5 个字');
    if (body.projectId && !s.projects.some((p) => p.id === Number(body.projectId))) fail(404, '记录不存在或无权访问');
    const req = {
      id: nextId(s.requirements), researcherId: user.id, consultantId: consultant.id,
      projectId: body.projectId ? Number(body.projectId) : null, title: String(body.title), description: String(body.description),
      budget: prices[body.serviceType], status: 'OPEN', createdAt: nowIso(),
    };
    s.requirements.push(req);
    const order = createOrderFor(user.id, consultant.id, body.serviceType, req);
    notify(consultant.id, '收到新的咨询需求', req.title, '/consultant/dashboard');
    audit(user, '创建咨询订单', 'orders', order);
    return order;
  }
  if (method === 'POST' && (m = route.match(/^\/leads\/(\d+)\/(accept|ignore)$/))) {
    const user = requireRole('CONSULTANT');
    const req = s.requirements.find((r) => r.id === Number(m[1]) && r.consultantId === user.id);
    if (!req) fail(404, '记录不存在或无权访问');
    if (req.status !== 'OPEN') fail(409, '线索已处理');
    if (m[2] === 'accept') {
      mustApproved(user.id);
      const order = createOrderFor(req.researcherId, user.id, req.title.slice(0, 80), req);
      notify(req.researcherId, '咨询师已接受需求', req.title, '/researcher/orders');
      audit(user, '接受线索', 'orders', order);
      return order;
    }
    req.status = 'CLOSED';
    audit(user, '关闭线索', 'requirements', req);
    return req;
  }
  if (method === 'GET' && (m = route.match(/^\/orders\/(\d+)$/))) {
    const user = requireUser();
    const order = s.orders.find(
      (o) => o.id === Number(m[1]) && (user.role === 'CONSULTANT' ? o.consultantId : o.researcherId) === user.id,
    );
    if (!order) fail(404, '记录不存在或无权访问');
    const service = s.services.find((x) => x.orderId === order.id) || null;
    const req = s.requirements.find((r) => r.id === order.requirementId) || null;
    const thread = s.conversations.find((c) => c.researcherId === order.researcherId && c.consultantId === order.consultantId);
    return {
      order, service, requirement: req, conversationId: thread ? thread.id : null,
      activities: service ? s.activities.filter((a) => a.projectId === service.id).sort((a, b) => a.id - b.id) : [],
    };
  }
  if (method === 'POST' && (m = route.match(/^\/orders\/(\d+)\/(pay|cancel|start|progress|material|provide|deliver|revise|accept|evaluate)$/))) {
    const user = requireUser();
    const order = s.orders.find(
      (o) => o.id === Number(m[1]) && (user.role === 'CONSULTANT' ? o.consultantId : o.researcherId) === user.id,
    );
    if (!order) fail(404, '记录不存在或无权访问');
    return advanceOrder(user, order, m[2], body);
  }

  // ---------------- 沟通消息 ----------------
  if (method === 'GET' && route === '/chat') {
    const user = requireUser();
    const threads = s.conversations.filter((c) => c.researcherId === user.id || c.consultantId === user.id);
    return sortDesc(threads).map((t) => {
      const otherId = user.role === 'RESEARCHER' ? t.consultantId : t.researcherId;
      const other = s.users.find((u) => u.id === otherId);
      return { id: t.id, title: other ? other.name : '会话', lastMessageAt: t.lastMessageAt };
    });
  }
  if (method === 'GET' && (m = route.match(/^\/chat\/(\d+)$/))) {
    const user = requireUser();
    const thread = s.conversations.find((c) => c.id === Number(m[1]) && (c.researcherId === user.id || c.consultantId === user.id));
    if (!thread) fail(404, '记录不存在或无权访问');
    return s.messages.filter((x) => x.conversationId === thread.id).sort((a, b) => a.id - b.id);
  }
  if (method === 'POST' && (m = route.match(/^\/chat\/(\d+)\/read$/))) {
    const user = requireUser();
    const thread = s.conversations.find((c) => c.id === Number(m[1]) && (c.researcherId === user.id || c.consultantId === user.id));
    if (!thread) fail(404, '记录不存在或无权访问');
    for (const msg of s.messages) {
      if (msg.conversationId === thread.id && msg.senderId !== user.id && msg.status === 'SENT') msg.status = 'READ';
    }
    save();
    return { ok: true };
  }
  if (method === 'POST' && (m = route.match(/^\/chat\/(\d+)$/))) {
    const user = requireUser();
    const thread = s.conversations.find((c) => c.id === Number(m[1]) && (c.researcherId === user.id || c.consultantId === user.id));
    if (!thread) fail(404, '记录不存在或无权访问');
    const content = String(body.content || '');
    const attachment = body.attachment || null;
    if (!content.trim() && !attachment) fail(422, '请填写消息或选择附件');
    if (['代写', '包过', '伪造数据'].some((w) => content.includes(w))) {
      s.alerts.push({ id: nextId(s.alerts), level: 'MEDIUM', title: '敏感沟通内容已拦截', source: `会话 ${thread.id}`, status: 'PENDING', createdAt: nowIso() });
      audit(user, '敏感消息拦截', 'conversations', thread);
      return { blocked: true, detail: '消息含有禁止的服务内容' };
    }
    const msg = {
      id: nextId(s.messages), conversationId: thread.id, senderId: user.id,
      content: content.trim() || attachment.name, type: attachment ? 'FILE' : 'TEXT', status: 'SENT', attachmentKey: null, createdAt: nowIso(),
    };
    s.messages.push(msg);
    thread.lastMessageAt = nowIso();
    const otherId = user.role === 'RESEARCHER' ? thread.consultantId : thread.researcherId;
    const otherPage = user.role === 'RESEARCHER' ? 'consultant' : 'researcher';
    notify(otherId, '收到新消息', user.name, `/${otherPage}/chat/${thread.id}`, 'CHAT');
    audit(user, '发送消息', 'conversations', thread);
    return msg;
  }
  if (method === 'POST' && (m = route.match(/^\/messages\/(\d+)\/recall$/))) {
    const user = requireUser();
    const msg = s.messages.find((x) => x.id === Number(m[1]) && x.senderId === user.id);
    if (!msg) fail(404, '记录不存在或无权访问');
    if (Date.now() - toDate(msg.createdAt).getTime() > 120000) fail(409, '仅能撤回两分钟内的消息');
    msg.content = '消息已撤回';
    msg.status = 'RECALLED';
    msg.attachmentKey = null;
    save();
    return msg;
  }

  // ---------------- 政策问答 ----------------
  if (method === 'GET' && route === '/qa') {
    const user = requireUser();
    const archived = q.get('archived') === 'true';
    return sortDesc(s.qaSessions.filter((x) => x.userId === user.id && Boolean(x.archived) === archived));
  }
  if (method === 'POST' && route === '/qa') {
    const user = requireUser();
    const session = { id: nextId(s.qaSessions), userId: user.id, title: '新问答会话', archived: false, createdAt: nowIso() };
    s.qaSessions.push(session);
    save();
    return session;
  }
  if (method === 'GET' && (m = route.match(/^\/qa\/(\d+)$/))) {
    const user = requireUser();
    const session = s.qaSessions.find((x) => x.id === Number(m[1]) && x.userId === user.id);
    if (!session) fail(404, '记录不存在或无权访问');
    return s.qaMessages.filter((x) => x.sessionId === session.id).sort((a, b) => a.id - b.id);
  }
  if (method === 'POST' && (m = route.match(/^\/qa\/(\d+)\/ask$/))) {
    const user = requireUser();
    const session = s.qaSessions.find((x) => x.id === Number(m[1]) && x.userId === user.id);
    if (!session) fail(404, '记录不存在或无权访问');
    if (session.archived) fail(409, '已归档会话只读');
    const content = String(body.content || '').trim();
    if (content.length < 2 || content.length > 2000) fail(422, '问题需 2 至 2000 字');
    const attachment = body.attachment || null;
    s.qaMessages.push({
      id: nextId(s.qaMessages), sessionId: session.id, senderRole: 'USER', content,
      citations: null, attachmentKey: null, attachmentName: attachment ? attachment.name : null,
      attachmentSize: attachment ? Math.floor((String(attachment.data || '').length * 3) / 4) : null, feedback: null, createdAt: nowIso(),
    });
    const text = content.toLowerCase() + (attachment ? String(attachment.name || '') : '');
    const tokens = new Set((text.match(/[a-z0-9]+/g) || []));
    const chinese = text.match(/[\u4e00-\u9fff]/g) || [];
    for (let i = 0; i < chinese.length - 1; i++) tokens.add(chinese[i] + chinese[i + 1]);
    const score = (p) => {
      const corpus = p.title + p.category + (p.tags || '') + p.summary;
      let total = 0;
      for (const token of tokens) if (token && corpus.includes(token)) total += 1;
      return total;
    };
    const active = s.policies.filter((p) => !p.expired);
    let best = null;
    let bestScore = 0;
    for (const p of active) {
      const value = score(p);
      if (value > bestScore) {
        best = p;
        bestScore = value;
      }
    }
    const matched = best != null && bestScore > 0;
    const reply = matched
      ? '政策库摘录\n' + best.content + '\n\n请按当年度正式指南核验申报条件、截止日期和材料清单。'
      : '未匹配到本库政策。请补充主管单位、项目类别或研究领域，或将会话转交咨询师。';
    if (session.title === '新问答会话') session.title = content.slice(0, 28);
    const answer = {
      id: nextId(s.qaMessages), sessionId: session.id, senderRole: 'ASSISTANT', content: reply,
      citations: matched ? `${best.title}｜${best.source}` : null, attachmentKey: null, attachmentName: null,
      attachmentSize: null, feedback: null, createdAt: nowIso(),
    };
    s.qaMessages.push(answer);
    const calls = s.configs.find((c) => c.configKey === 'qa.callCount');
    if (calls && /^\d+$/.test(String(calls.configValue))) calls.configValue = String(Number(calls.configValue) + 1);
    audit(user, '检索政策问答', 'qa_sessions', session);
    return answer;
  }
  if (method === 'POST' && (m = route.match(/^\/qa\/(\d+)\/(archive|restore|remove|handoff)$/))) {
    const user = requireUser();
    const session = s.qaSessions.find((x) => x.id === Number(m[1]) && x.userId === user.id);
    if (!session) fail(404, '记录不存在或无权访问');
    const action = m[2];
    if (['archive', 'restore'].includes(action)) session.archived = action === 'archive';
    else if (action === 'remove') {
      s.qaMessages = s.qaMessages.filter((x) => x.sessionId !== session.id);
      s.qaSessions.splice(s.qaSessions.indexOf(session), 1);
      audit(user, '管理问答会话', 'qa_sessions', session);
      return { ok: true };
    } else {
      if (user.role !== 'RESEARCHER') fail(403, '仅科研人员可转人工');
      const qualified = s.users.find((u) => u.role === 'CONSULTANT' && String(u.status).toLowerCase() === 'active' && (u.profile || {}).certStatus === 'APPROVED');
      if (!qualified) fail(409, '暂无认证咨询师');
      const thread = openConversation(user.id, qualified.id);
      const recent = s.qaMessages.filter((x) => x.sessionId === session.id).sort((a, b) => b.id - a.id).slice(0, 6).reverse();
      s.messages.push({
        id: nextId(s.messages), conversationId: thread.id, senderId: user.id, type: 'QA_CONTEXT',
        content: '问答转人工\n' + recent.map((x) => x.content).join('\n').slice(0, 1500), status: 'SENT', attachmentKey: null, createdAt: nowIso(),
      });
      thread.lastMessageAt = nowIso();
      audit(user, '问答转人工', 'conversations', thread);
      return { conversationId: thread.id };
    }
    audit(user, '管理问答会话', 'qa_sessions', session);
    return { ok: true };
  }
  if (method === 'POST' && (m = route.match(/^\/answers\/(\d+)\/(UP|DOWN)$/))) {
    const user = requireUser();
    const answer = s.qaMessages.find((x) => x.id === Number(m[1]) && x.senderRole === 'ASSISTANT');
    if (!answer) fail(404, '记录不存在或无权访问');
    const session = s.qaSessions.find((x) => x.id === answer.sessionId && x.userId === user.id);
    if (!session) fail(404, '记录不存在或无权访问');
    answer.feedback = m[2];
    save();
    return answer;
  }

  // ---------------- 管理端 ----------------
  if (method === 'GET' && route === '/system/activity') {
    requireRole('ADMIN');
    const limit = Math.min(200, Math.max(1, Number(q.get('limit') || 50)));
    return [...s.events]
      .sort((a, b) => String(b.occurredAt).localeCompare(String(a.occurredAt)))
      .slice(0, limit)
      .map((e) => ({ id: e.id, topic: e.topic, occurredAt: e.occurredAt, recordedAt: e.recordedAt }));
  }
  if (method === 'GET' && route === '/manage/users') {
    requireRole('ADMIN');
    return sortDesc(s.users).map((u) => safeUser(u, true));
  }
  if (method === 'POST' && (m = route.match(/^\/manage\/users\/(\d+)\/(approve|reject|enable|disable|lock|reset)$/))) {
    const admin = requireRole('ADMIN');
    const target = s.users.find((u) => u.id === Number(m[1]));
    if (!target) fail(404, '记录不存在或无权访问');
    const action = m[2];
    if (action === 'approve' || action === 'reject') {
      const field = target.role === 'CONSULTANT' ? 'certStatus' : 'authStatus';
      const value = action === 'approve' ? (target.role === 'CONSULTANT' ? 'APPROVED' : 'VERIFIED') : 'REJECTED';
      target.profile = { ...(target.profile || {}), [field]: value };
      notify(target.id, '认证审核有更新', action === 'approve' ? '审核通过' : '请修改档案后重新提交', `/${target.role.toLowerCase()}/profile`);
    } else if (action === 'reset') {
      const password = 'Demo-' + rnd(10);
      target.status = 'active';
      audit(admin, '重置账号密码', 'users', target);
      return { temporaryPassword: password };
    } else {
      if (target.id === admin.id && action !== 'enable') fail(409, '不能停用当前管理员');
      target.status = { enable: 'active', disable: 'disabled', lock: 'locked' }[action];
    }
    audit(admin, '管理员变更账号', 'users', target);
    return safeUser(target, true);
  }
  if (method === 'GET' && (m = route.match(/^\/manage\/content\/(projects|policies|announcements|assets)$/))) {
    requireRole('ADMIN');
    return sortDesc(s[CONTENT_KEYS[m[1]]]);
  }
  if ((method === 'POST' && (m = route.match(/^\/manage\/content\/(projects|policies|announcements|assets)$/))) ||
      (method === 'PUT' && (m = route.match(/^\/manage\/content\/(projects|policies|announcements|assets)\/(\d+)$/)))) {
    const admin = requireRole('ADMIN');
    return saveContent(admin, m[1], body, m[2] ? Number(m[2]) : null);
  }
  if (method === 'POST' && (m = route.match(/^\/manage\/content\/(projects|policies|announcements|assets)\/(\d+)\/(remove|freeze|restore|unfreeze|publish|offline|expire)$/))) {
    const admin = requireRole('ADMIN');
    const kind = m[1];
    const list = s[CONTENT_KEYS[kind]];
    const item = list.find((x) => x.id === Number(m[2]));
    if (!item) fail(404, '记录不存在或无权访问');
    const action = m[3];
    if (kind === 'assets') {
      const allowed = { remove: ['ACTIVE', 'DELETED'], freeze: ['ACTIVE', 'FROZEN'], restore: ['DELETED', 'ACTIVE'], unfreeze: ['FROZEN', 'ACTIVE'] };
      if (!allowed[action] || item.status !== allowed[action][0]) fail(409, '当前资产状态不支持此操作');
      item.status = allowed[action][1];
    } else if (action === 'remove') {
      if (kind === 'projects' && (s.drafts.some((d) => d.projectId === item.id) || s.recommendations.some((r) => r.projectId === item.id) || s.requirements.some((r) => r.projectId === item.id))) {
        fail(409, '项目有关联记录，请下架保留历史');
      }
      if (kind === 'announcements' && item.status === 'PUBLISHED') fail(409, '请先下线公告');
      if (kind === 'policies' && s.favorites.some((f) => f.policyId === item.id)) fail(409, '已被收藏的政策请标记过期');
      list.splice(list.indexOf(item), 1);
    } else if (kind === 'policies' && action === 'expire') {
      item.expired = !item.expired;
    } else if (['projects', 'announcements'].includes(kind) && ['offline', 'publish'].includes(action)) {
      if (kind === 'projects' && action === 'publish' && !(projectOpen({ ...item, status: 'PUBLISHED' }))) fail(409, '已截止项目不可发布');
      item.status = action === 'publish' ? 'PUBLISHED' : kind === 'projects' ? 'CLOSED' : 'OFFLINE';
    } else fail(422, '不支持的操作');
    audit(admin, '更新内容状态', CONTENT_KEYS[kind], item);
    return { ok: true };
  }
  if (method === 'POST' && route === '/manage/projects/import') {
    const admin = requireRole('ADMIN');
    const HEADERS = ['项目编号', '项目名称', '级别', '发布单位', '学科', '截止日期', '资助额度', '项目简介', '申报条件', '状态'];
    const rows = parseCsv(String(body.csv || '').replace(/^\ufeff/, ''));
    if (!rows.length || rows[0].join(',') !== HEADERS.join(',')) fail(422, 'CSV 表头与模板不符');
    let count = 0;
    for (const row of rows.slice(1)) {
      if (!row.length || !row.some((x) => x !== '')) continue;
      if (row.length !== HEADERS.length) fail(422, '列数错误');
      const values = Object.fromEntries(HEADERS.map((h, i) => [h, row[i]]));
      const statusMap = { 已发布: 'PUBLISHED', 已下架: 'CLOSED', 发布: 'PUBLISHED', 关闭: 'CLOSED' };
      try {
        saveContent(admin, 'projects', {
          code: values.项目编号, name: values.项目名称, level: values.级别, source: values.发布单位, discipline: values.学科,
          deadline: values.截止日期, funding: values.资助额度, description: values.项目简介, requirements: values.申报条件,
          status: statusMap[values.状态] || values.状态,
        }, null);
      } catch (e) {
        fail(422, '第 ' + (count + 2) + ' 行：' + e.message);
      }
      count++;
    }
    if (!count) fail(422, '至少需要一条项目记录');
    return { count };
  }
  if (method === 'GET' && route === '/manage/overview') {
    requireRole('ADMIN');
    return overview(Number(q.get('days') || 7));
  }
  if (method === 'GET' && route === '/manage/logs') {
    requireRole('ADMIN');
    return [...s.auditLogs].sort((a, b) => Number(b.id) - Number(a.id)).slice(0, 1000);
  }
  if (method === 'GET' && route === '/manage/governance') {
    requireRole('ADMIN');
    return GOVERNANCE.map(([name, input, output, closure, key]) => ({ name, input, output, closure, count: Array.isArray(s[key]) ? s[key].length : 0 }));
  }
  if (method === 'PUT' && (m = route.match(/^\/manage\/configs\/(\d+)$/))) {
    const admin = requireRole('ADMIN');
    const item = s.configs.find((c) => c.id === Number(m[1]));
    if (!item) fail(404, '记录不存在或无权访问');
    if (item.configKey.startsWith('fixtures.')) fail(403, '系统保留配置');
    if (!body.value || String(body.value).length < 1) fail(422, '请输入参数值');
    item.configValue = String(body.value);
    audit(admin, '更新系统配置', 'configs', item);
    return item;
  }
  if (method === 'POST' && (m = route.match(/^\/manage\/alerts\/(\d+)\/resolve$/))) {
    const admin = requireRole('ADMIN');
    const item = s.alerts.find((a) => a.id === Number(m[1]));
    if (!item) fail(404, '记录不存在或无权访问');
    item.status = 'RESOLVED';
    audit(admin, '处置安全告警', 'alerts', item);
    return item;
  }

  fail(404, '演示环境未实现该接口：' + method + ' ' + route);
}

export default mockApi;

// 生成 GitHub Pages 静态演示数据（frontend/src/demo/data.json）。
// 数据来源：backend/app/domain/fixtures.json，转换规则与 backend/app/domain/seed.py 保持一致：
//   - 用户 id、账号、姓名、角色写入用户字段，其余字段进入 profile；
//   - "days(N)" / "hours(N)" 转为以生成时间为基准的 ISO 时间；
//   - 补齐模型默认值（status、createdAt 等）。
// 运行：node scripts/build-demo-data.mjs  （在 frontend 目录下）

import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
const fixturesPath = path.resolve(here, '../../backend/app/domain/fixtures.json');
const outPath = path.resolve(here, '../src/demo/data.json');

const raw = JSON.parse(fs.readFileSync(fixturesPath, 'utf8'));
const baseMs = Date.now();
const iso = (date) => new Date(date).toISOString().slice(0, 19);
const now = iso(baseMs);
const later = (days) => iso(baseMs + days * 86400000);

function resolveValue(value) {
  if (typeof value !== 'string') return value;
  const match = value.match(/^(days|hours)\((-?\d+)\)$/);
  if (!match) return value;
  const unit = match[1] === 'days' ? 86400000 : 3600000;
  return iso(baseMs + Number(match[2]) * unit);
}

function withDefaults(rows, defaults) {
  return rows.map((row) => {
    const out = {};
    for (const key of Object.keys(defaults)) out[key] = defaults[key];
    for (const [key, value] of Object.entries(row)) out[key] = resolveValue(value);
    return out;
  });
}

// ---------- 用户 ----------
const users = raw.users.map((u) => {
  const profile = { ...u };
  const id = profile.id;
  const username = profile.account;
  const name = profile.name;
  const role = profile.businessRole;
  const status = String(profile.status || 'ACTIVE').toLowerCase();
  delete profile.id;
  delete profile.account;
  delete profile.name;
  delete profile.businessRole;
  delete profile.status;
  return { id, username, name, role, status, profile };
});

let auditId = 0;

const data = {
  meta: { generatedAt: baseMs, version: 1, source: 'backend/app/domain/fixtures.json' },
  users,
  projects: withDefaults(raw.grantProjects, {
    id: 0, status: 'PUBLISHED', createdAt: now,
  }),
  recommendations: withDefaults(raw.recommendations, {
    id: 0, feedback: 'NONE', collected: false, applied: false, subscribed: false, createdAt: now,
  }),
  tasks: withDefaults(raw.tasks, {
    id: 0, priority: 'MEDIUM', status: 'PENDING', systemGenerated: false, createdAt: now, deletedAt: null,
  }),
  achievements: withDefaults(raw.achievements, {
    id: 0, referenceCount: 0, status: 'ACTIVE', createdAt: now,
  }),
  assets: withDefaults(raw.dataAssets, {
    id: 0, referenceCount: 0, status: 'ACTIVE', createdAt: now,
  }),
  announcements: withDefaults(raw.announcements, {
    id: 0, status: 'PUBLISHED', publishedAt: now,
  }),
  policies: withDefaults(raw.policies, {
    id: 0, expired: false, publishedAt: now,
  }),
  qaSessions: withDefaults(raw.qaSessions, {
    id: 0, archived: false, createdAt: now,
  }),
  qaMessages: withDefaults(raw.qaMessages, {
    id: 0, citations: null, attachmentKey: null, attachmentName: null, attachmentSize: null,
    feedback: null, createdAt: now,
  }),
  conversations: withDefaults(raw.conversations, {
    id: 0, source: 'DIRECT', lastMessageAt: now, createdAt: now,
  }),
  messages: withDefaults(raw.messages, {
    id: 0, type: 'TEXT', status: 'SENT', attachmentKey: null, createdAt: now,
  }),
  drafts: withDefaults(raw.drafts, {
    id: 0, step: 1, status: 'EDITING', preReview: null, polishedContent: null, comments: null, updatedAt: now,
  }),
  configs: withDefaults(raw.configs, {
    id: 0, updatedAt: now,
  }),
  alerts: withDefaults(raw.alerts, {
    id: 0, status: 'PENDING', createdAt: now,
  }),
  notifications: withDefaults(raw.notifications, {
    id: 0, type: 'SYSTEM', isRead: false, createdAt: now,
  }),
  auditLogs: withDefaults(raw.auditLogs, {
    eventId: '', eventType: '', actorId: null, action: '', resource: '', resourceId: null,
    traceId: '', beforeValue: null, afterValue: null, createdAt: now, id: 0,
  }).map((row) => ({ ...row, id: row.id || ++auditId })),
  requirements: withDefaults(raw.requirements, {
    id: 0, status: 'OPEN', createdAt: now,
  }),
  orders: withDefaults(raw.orders, {
    id: 0, status: 'PENDING_PAYMENT', paidAt: null, deliverable: null, deliveredAt: null,
    rating: null, review: null, acceptedAt: null, createdAt: now,
  }),
  services: withDefaults(raw.serviceProjects, {
    id: 0, status: 'PENDING_ACCEPT', progress: 0, deliverable: null, createdAt: now, updatedAt: now,
  }),
  activities: withDefaults(raw.serviceActivities, {
    id: 0, status: 'INFO', resolvedAt: null, createdAt: now,
  }),
  favorites: [],
  files: [],
  events: [],
};

// 演示数据版本标记（与 seed.py 的 fixtures.innovation.v1 对应）
const maxConfigId = data.configs.reduce((m, c) => Math.max(m, Number(c.id) || 0), 0);
data.configs.push({
  id: maxConfigId + 1,
  configKey: 'fixtures.innovation.v1',
  configValue: '1',
  description: '演示数据版本',
  updatedAt: now,
});

fs.mkdirSync(path.dirname(outPath), { recursive: true });
fs.writeFileSync(outPath, JSON.stringify(data), 'utf8');
const count = (list) => list.length;
console.log(
  `demo data written: ${outPath}\n` +
    `users=${count(data.users)} projects=${count(data.projects)} drafts=${count(data.drafts)} ` +
    `orders=${count(data.orders)} policies=${count(data.policies)} tasks=${count(data.tasks)}`,
);

<script setup>
import { ref, computed } from 'vue';
import { useRoute } from 'vue-router';
import { api } from './api';
import { resource, mutate, say, textStatus, money, date } from './ui';
import { IS_DEMO } from './demo/flag';
import Editor from './Editor.vue';
const demo = IS_DEMO;
const route = useRoute(),
  key = route.meta.key,
  search = ref(''),
  show = ref('全部'),
  days = ref(7),
  edit = ref(null),
  csv = ref(null),
  temporary = ref('');
const kind = {
  projects: 'projects',
  data: 'assets',
  policies: 'policies',
  system: 'announcements',
}[key];
const { data, error, refresh } = resource(async () => {
  if (kind) {
    const [items, other, matrix] = await Promise.all([
      api('/manage/content/' + kind),
      key === 'data'
        ? api('/manage/users')
        : key === 'system'
          ? api('/manage/overview')
          : Promise.resolve(null),
      key === 'data' ? api('/manage/governance') : Promise.resolve(null),
    ]);
    return { items, other, matrix };
  }
  if (['users', 'admins'].includes(key))
    return {
      items: (await api('/manage/users')).filter((u) => key !== 'admins' || u.role === 'ADMIN'),
    };
  if (key === 'logs') return { items: await api('/manage/logs') };
  if (key === 'tech') {
    const [events, overview] = await Promise.all([api('/system/activity'), api('/manage/overview')]);
    return { events, ...overview };
  }
  return api('/manage/overview?days=' + days.value);
});
const list = computed(() =>
  (data.value?.items || []).filter(
    (i) =>
      Object.values(i).some((v) =>
        String(v ?? '')
          .toLowerCase()
          .includes(search.value.toLowerCase()),
      ) &&
      (show.value === '全部' || i.status === show.value || i.role === show.value),
  ),
);
const f = (key, label, type = 'text', extra = {}) => ({
  key,
  label,
  type,
  ...extra,
});
const fields = {
  projects: [
    f('code', '项目编号'),
    f('name', '项目名称'),
    f('level', '级别'),
    f('source', '发布单位'),
    f('discipline', '学科'),
    f('deadline', '截止日期', 'date'),
    f('funding', '资助金额（元）', 'number'),
    f('description', '项目简介（至少10字）', 'textarea', { min: 10 }),
    f('requirements', '申报条件', 'textarea', { min: 4 }),
    f('status', '发布状态', 'select', {
      options: [
        { value: 'PUBLISHED', label: '已发布' },
        { value: 'CLOSED', label: '已下架' },
      ],
    }),
  ],
  policies: [
    f('title', '政策标题'),
    f('category', '分类'),
    f('source', '来源'),
    f('tags', '标签', 'text', { required: false }),
    f('summary', '政策摘要', 'textarea', { min: 6 }),
    f('content', '政策正文', 'textarea', { min: 10 }),
  ],
  announcements: [
    f('title', '公告标题'),
    f('content', '公告正文', 'textarea', { min: 6 }),
    f('status', '发布状态', 'select', {
      options: ['DRAFT', 'PUBLISHED', 'OFFLINE'].map((value) => ({
        value,
        label: textStatus(value),
      })),
    }),
  ],
  assets: [
    f('title', '资产标题'),
    f('type', '分类'),
    f('tags', '标签', 'text', { required: false }),
    f('content', '内容', 'textarea'),
  ],
};
function editor(i) {
  let fs = [...fields[kind]];
  if (kind === 'assets') {
    const users = data.value.other.filter((u) => u.status === 'active' && u.role !== 'ADMIN');
    fs.push(
      f('ownerId', '所有者', 'select', {
        options: users.map((u) => ({ value: u.id, label: u.name })),
      }),
      f('authorizedConsultantId', '授权咨询师', 'select', {
        options: [
          { value: 0, label: '无' },
          ...users
            .filter((u) => u.certStatus === 'APPROVED')
            .map((u) => ({ value: u.id, label: u.name })),
        ],
      }),
    );
  }
  edit.value = {
    title:
      (i ? '编辑' : '新增') +
      {
        projects: '申报项目',
        assets: '资产',
        policies: '政策',
        announcements: '公告',
      }[kind],
    fields: fs,
    values: i ? { ...i, deadline: date(i.deadline) } : {},
    save: (v) => {
      if (kind === 'assets') v.authorizedConsultantId = v.authorizedConsultantId || null;
      if (kind === 'policies' && i) v.expired = i.expired;
      return mutate('/manage/content/' + kind + (i ? '/' + i.id : ''), v, i ? 'PUT' : 'POST');
    },
  };
}
const labels = {
  remove: '删除',
  freeze: '冻结',
  unfreeze: '解冻',
  restore: '恢复',
  publish: '发布',
  offline: '下架',
  expire: '切换有效状态',
  approve: '审核通过',
  reject: '驳回审核',
  enable: '启用 / 解锁',
  disable: '停用',
  lock: '锁定',
  reset: '重置密码',
};
function actions(i) {
  if (kind === 'assets')
    return i.status === 'ACTIVE'
      ? ['freeze', 'remove']
      : i.status === 'DELETED'
        ? ['restore']
        : ['unfreeze'];
  if (kind === 'policies') return ['expire', 'remove'];
  if (kind) return [i.status === 'PUBLISHED' ? 'offline' : 'publish', 'remove'];
  return ['approve', 'reject', i.status === 'active' ? 'disable' : 'enable', 'lock', 'reset'];
}
async function action(i, a) {
  if (!window.confirm('确认' + labels[a] + '？')) return;
  try {
    const p = kind ? '/manage/content/' + kind : '/manage/users';
    const r = await mutate(p + '/' + i.id + '/' + a);
    if (r.temporaryPassword) temporary.value = r.temporaryPassword;
    refresh();
  } catch (e) {
    say(e.message);
  }
}
async function uploadCsv(event) {
  const file = event.target.files[0];
  if (!file) return;
  try {
    const r = await mutate('/manage/projects/import', {
      csv: await file.text(),
    });
    say('已导入 ' + r.count + ' 个项目');
    refresh();
  } catch (e) {
    say(e.message);
  } finally {
    csv.value.value = '';
  }
}
function setting(c) {
  edit.value = {
    title: c.description,
    fields: [f('value', '参数值')],
    values: { value: c.configValue },
    save: (v) => mutate('/manage/configs/' + c.id, v, 'PUT'),
  };
}
async function resolve(id) {
  try {
    await mutate('/manage/alerts/' + id + '/resolve');
    refresh();
  } catch (e) {
    say(e.message);
  }
}
</script>
<template>
  <h1 class="heading">{{ route.meta.label }}</h1>
  <p v-if="error" class="error">
    {{ error }}
    <button @click="refresh">重试</button>
  </p>
  <template v-if="data">
    <template v-if="key === 'dashboard'">
      <div class="gridbox">
        <div
          v-for="[t, v] in [
            ['注册账号', data.users],
            ['项目库', data.projects],
            ['咨询订单', data.orders],
            ['已支付金额（元）', money(data.paid)],
          ]"
          :key="t"
          class="metric"
        >
          <b>{{ v }}</b>
          <span>{{ t }}</span>
        </div>
      </div>
      <section class="panel">
        <h2>业务转化</h2>
        <div class="gridbox">
          <div v-for="(n, k) in data.flow" :key="k">
            <small>{{ k }}</small>
            <b class="block text-xl">{{ n }}</b>
          </div>
        </div>
      </section>
      <section class="panel">
        <div class="row between">
          <h2>操作趋势</h2>
          <select v-model.number="days" class="input">
            <option :value="7">近 7 日</option>
            <option :value="30">近 30 日</option>
          </select>
        </div>
        <div class="flex h-32 items-end gap-1" role="img" aria-label="按日审计事件数">
          <div
            v-for="(n, k) in data.trends"
            :key="k"
            class="flex-1 bg-blue-500"
            :style="{
              height: Math.max(3, (n / Math.max(1, ...Object.values(data.trends))) * 92) + '%',
            }"
            :title="k + ' · ' + n + ' 条'"
          ></div>
        </div>
        <small>{{ Object.keys(data.trends)[0] }} — {{ Object.keys(data.trends).at(-1) }}</small>
      </section>
    </template>
    <template v-if="['system', 'tech'].includes(key)">
      <section class="panel mb-4">
        <h2>系统参数</h2>
        <div
          v-for="c in data.configs || data.other?.configs || []"
          :key="c.id"
          class="listitem row between"
        >
          <div>
            <strong>{{ c.description }}</strong>
            <p>{{ c.configKey }} · {{ c.configValue }}</p>
          </div>
          <button class="btn" @click="setting(c)">编辑</button>
        </div>
      </section>
    </template>
    <section v-if="key === 'security'" class="panel">
      <h2>安全告警</h2>
      <article v-for="a in data.alerts" class="listitem" :key="a.id">
        <span class="tag">{{ textStatus(a.level) }}</span>
        {{ a.title }}
        <p>{{ a.source }} · {{ textStatus(a.status) }}</p>
        <button v-if="a.status !== 'RESOLVED'" class="linkbtn" @click="resolve(a.id)">标记已处理</button>
      </article>
    </section>
    <section v-if="key === 'tech'" class="panel">
      <h2>消息队列处理记录</h2>
      <article v-for="e in data.events" :key="e.id" class="listitem">
        {{ e.topic }} · {{ e.recordedAt }}
      </article>
      <p v-if="!data.events.length" class="empty">暂无已消费的事件</p>
    </section>
    <details v-if="data.matrix" class="panel mb-4">
      <summary>业务实体与数据流（{{ data.matrix.length }} 类）</summary>
      <article v-for="m in data.matrix" class="listitem" :key="m.name">
        <h3>{{ m.name }} · {{ m.count }} 条</h3>
        <p>{{ m.input }} → {{ m.output }}</p>
        <small>{{ m.closure }}</small>
      </article>
    </details>
    <template v-if="data.items">
      <div class="toolbar">
        <input v-model="search" class="search" placeholder="搜索名称、内容、编号或追踪号" />
        <select
          v-model="show"
          class="input"
          v-if="['users', 'admins', 'projects', 'data', 'system'].includes(key)"
        >
          <option>全部</option>
          <option
            v-for="s in [...new Set(data.items.map((i) => i.status).filter(Boolean))]"
            :value="s"
            :key="s"
          >
            {{ textStatus(s) }}
          </option>
        </select>
        <button v-if="kind" class="primary" @click="editor(null)">新增</button>
        <template v-if="key === 'projects' && !demo">
          <a class="btn" href="/api/manage/projects/template" download>CSV 模板</a>
          <label class="btn">
            导入 CSV
            <input ref="csv" class="sr-only" type="file" accept=".csv" @change="uploadCsv" />
          </label>
        </template>
        <a v-if="key === 'logs' && !demo" class="btn" href="/api/manage/logs/export" download>导出审计 CSV</a>
      </div>
      <p v-if="temporary" class="panel mb-4">
        新临时密码
        <strong>{{ temporary }}</strong>
        <button class="btn" @click="temporary = ''">关闭</button>
      </p>
      <section class="panel">
        <article v-for="i in list" class="listitem" :key="i.id">
          <template v-if="key === 'logs'">
            <small>{{ i.createdAt }}</small>
            <h3>{{ i.action }}</h3>
            <p>
              {{ i.resource }} #{{ i.resourceId }} · 操作人 #{{ i.actorId }} ·
              {{ i.traceId }}
            </p>
          </template>
          <template v-else>
            <small>
              {{ i.code || i.source || i.username || i.type }} {{ i.role ? textStatus(i.role) : '' }}
            </small>
            <h3>
              {{ i.name || i.title }}
              <span v-if="i.status" class="tag">{{ textStatus(i.status) }}</span>
            </h3>
            <p>
              {{ i.description || i.summary || i.content || i.organization }}
            </p>
            <small v-if="i.role">
              {{ i.phone }} · {{ textStatus(i.certStatus || i.authStatus || 'UNVERIFIED') }}
            </small>
            <small v-if="i.expired">已过期</small>
            <div class="actions">
              <button v-if="kind" class="linkbtn" @click="editor(i)">编辑</button>
              <button v-for="a in actions(i)" :key="a" class="btn" @click="action(i, a)">
                {{ labels[a] }}
              </button>
            </div>
          </template>
        </article>
        <p v-if="!list.length" class="empty">暂无匹配记录</p>
      </section>
    </template>
  </template>
  <Editor v-if="edit" v-bind="edit" @close="edit = null" @saved="refresh" />
</template>

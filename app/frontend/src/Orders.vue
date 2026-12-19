<script setup>
import { ref, computed, watch } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { api } from './api';
import { user, resource, mutate, say, money, date, textStatus } from './ui';
import Editor from './Editor.vue';
const route = useRoute(),
  router = useRouter(),
  key = route.meta.key,
  researcher = user.value.role === 'RESEARCHER',
  edit = ref(null),
  selected = ref(null),
  filter = ref('全部'),
  search = ref('');
const { data, error, refresh } = resource(async () => {
  if (key === 'consultants') return api('/consultants');
  if (key === 'dashboard') {
    const [orders, tasks, notices] = await Promise.all(
      ['/orders', '/tasks', '/notices'].map((p) => api(p)),
    );
    return { ...orders, tasks, notices };
  }
  return api('/orders');
});
watch(data, (d) => {
  if (!d?.orders) return;
  const id =
    Number(route.query.order) || d.services.find((s) => s.id === Number(route.query.project))?.orderId;
  if (id && d.orders.some((o) => o.id === id)) selected.value = id;
});
const detail = resource(() =>
  selected.value ? api('/orders/' + selected.value) : Promise.resolve(null),
);
const list = computed(() =>
  (data.value?.orders || []).filter(
    (o) =>
      (filter.value === '全部' || o.status === filter.value) &&
      (o.orderNo + o.serviceType).includes(search.value),
  ),
);
const fields = (key, label, type = 'textarea', extra = {}) => ({
  key,
  label,
  type,
  ...extra,
});
function order(u) {
  edit.value = {
    title: '向' + u.name + '发起咨询',
    fields: [
      fields('serviceType', '服务套餐', 'select', {
        options: Object.entries(u.packages).map(([k, v]) => ({
          value: k,
          label: k + ' · ¥' + money(v),
        })),
      }),
      fields('title', '需求标题', 'text', { min: 2 }),
      fields('description', '需求说明', 'textarea', { min: 5 }),
    ],
    save: async (v) => {
      const o = await mutate('/orders', { ...v, consultantId: u.id });
      await router.push('/researcher/orders?order=' + o.id);
    },
  };
}
function complete() {
  edit.value = null;
  refresh();
  detail.refresh();
}
async function go(id, act, body = {}) {
  await mutate('/orders/' + id + '/' + act, body);
  complete();
}
const labels = {
  pay: '确认模拟支付',
  cancel: '取消订单',
  start: '接受订单',
  progress: '更新进度',
  material: '请求补充资料',
  provide: '补充资料',
  deliver: '提交交付成果',
  revise: '请求修改',
  accept: '验收通过',
  evaluate: '评价服务',
};
function available(o) {
  return (
    (researcher
      ? {
          PENDING_PAYMENT: ['pay', 'cancel'],
          DELIVERED: ['accept', 'revise'],
          COMPLETED: o.rating ? [] : ['evaluate'],
        }
      : { PAID: ['start'], IN_SERVICE: ['progress', 'material', 'deliver'] })[o.status] || []
  );
}
async function act(o, action, activityId) {
  const fs = [];
  if (['material', 'provide', 'deliver', 'revise', 'evaluate', 'progress'].includes(action)) {
    if (action === 'progress')
      fs.push(
        fields('progress', '项目完成度（%）', 'number', {
          min: 0,
          max: 100,
          default: detail.data.value?.service?.progress || 0,
        }),
      );
    if (action === 'evaluate')
      fs.push(
        fields('rating', '评分（1–5）', 'number', {
          min: 1,
          max: 5,
          default: 5,
        }),
      );
    fs.push(
      fields('content', action === 'progress' ? '进度备注' : '详细说明', 'textarea', {
        required: action !== 'progress',
      }),
    );
    edit.value = {
      title: labels[action],
      fields: fs,
      save: (v) => go(o.id, action, { ...v, activityId }),
    };
  } else if (window.confirm('确认执行“' + labels[action] + '”？')) {
    try {
      await go(o.id, action);
    } catch (e) {
      say(e.message);
    }
  }
}
async function task(id) {
  try {
    await mutate('/tasks', { ids: [id], status: 'COMPLETED' }, 'PATCH');
    refresh();
  } catch (e) {
    say(e.message);
  }
}
async function readNotice(id) {
  try {
    await mutate('/notices/read?id=' + id);
    refresh();
  } catch (e) {
    say(e.message);
  }
}
async function lead(id, action) {
  try {
    await mutate('/leads/' + id + '/' + action);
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
  <template v-if="key === 'consultants'">
    <div class="gridbox">
      <article v-for="u in data" :key="u.id" class="tile">
        <span class="tag">认证咨询师</span>
        <h3 class="mt-2">{{ u.name }} · {{ u.title }}</h3>
        <p>{{ u.organization }}</p>
        <p>{{ u.researchFields }}</p>
        <p>{{ u.bio }}</p>
        <div class="actions">
          <button class="primary" @click="order(u)">选择服务包</button>
        </div>
      </article>
    </div>
    <p v-if="data && !data.length" class="empty">暂无认证咨询师</p>
  </template>
  <template v-else-if="data">
    <div v-if="key === 'dashboard'" class="gridbox">
      <div
        v-for="[label, value] in [
          ['待接单', data.orders.filter((x) => x.status === 'PAID').length],
          ['服务中', data.orders.filter((x) => x.status === 'IN_SERVICE').length],
          ['已完成', data.orders.filter((x) => x.status === 'COMPLETED').length],
          [
            '已完成服务金额（元）',
            money(
              data.orders
                .filter((o) => o.status === 'COMPLETED')
                .reduce((total, o) => total + Number(o.amount), 0),
            ),
          ],
        ]"
        :key="label"
        class="metric"
      >
        <b>{{ value }}</b>
        <span>{{ label }}</span>
      </div>
    </div>
    <section v-if="key === 'dashboard'" class="panel mb-4">
      <h2>咨询待办与通知</h2>
      <article
        v-for="t in data.tasks.filter((t) => ['PENDING', 'PROCESSING'].includes(t.status))"
        class="listitem row between"
        :key="t.id"
      >
        <div>
          {{ t.title }}
          <small>{{ date(t.deadline) }}</small>
        </div>
        <button class="linkbtn" @click="task(t.id)">标记完成</button>
      </article>
      <details>
        <summary>消息通知（{{ data.notices.filter((n) => !n.isRead).length }} 条未读）</summary>
        <article v-for="n in data.notices" :key="n.id" class="listitem">
          <RouterLink :to="n.relatedUrl || '/consultant/dashboard'" @click="readNotice(n.id)">
            {{ n.title }}
          </RouterLink>
          <p>{{ n.content }}</p>
        </article>
      </details>
    </section>
    <section v-if="data.leads?.length" class="panel mb-4">
      <h2>待响应咨询线索</h2>
      <article v-for="l in data.leads" class="listitem" :key="l.id">
        <h3>{{ l.title }}</h3>
        <p>{{ l.description }}</p>
        <div class="actions">
          <button class="linkbtn" @click="lead(l.id, 'accept')">接受</button>
          <button class="btn" @click="lead(l.id, 'ignore')">忽略</button>
        </div>
      </article>
    </section>
    <div class="toolbar">
      <input class="search" v-model="search" placeholder="搜索订单号或套餐" />
      <select class="input" v-model="filter">
        <option>全部</option>
        <option
          v-for="s in ['PENDING_PAYMENT', 'PAID', 'IN_SERVICE', 'DELIVERED', 'COMPLETED', 'CANCELLED']"
          :key="s"
          :value="s"
        >
          {{ textStatus(s) }}
        </option>
      </select>
    </div>
    <section v-if="selected" class="panel mb-4">
      <div class="row between">
        <h2>订单协同记录</h2>
        <button class="btn" @click="selected = null">收起</button>
      </div>
      <p v-if="detail.error.value" class="error">{{ detail.error.value }}</p>
      <template v-if="detail.data.value?.order.id === selected">
        <p>{{ detail.data.value.requirement?.description }}</p>
        <p>交付进度 {{ detail.data.value.service?.progress || 0 }}%</p>
        <div class="meter mb-3">
          <span :style="{ width: (detail.data.value.service?.progress || 0) + '%' }"></span>
        </div>
        <RouterLink
          v-if="detail.data.value.conversationId"
          class="linkbtn"
          :to="'/' + route.meta.group + '/chat/' + detail.data.value.conversationId"
        >
          进入沟通会话
        </RouterLink>
        <article v-for="a in detail.data.value.activities" :key="a.id" class="listitem">
          <small>{{ date(a.createdAt) }} · {{ textStatus(a.status) }}</small>
          <h3>{{ a.title }}</h3>
          <p class="pre">{{ a.content }}</p>
          <button
            v-if="researcher && a.kind === 'MATERIAL_REQUEST' && a.status === 'OPEN'"
            class="linkbtn"
            @click="act(detail.data.value.order, 'provide', a.id)"
          >
            补充资料
          </button>
        </article>
      </template>
    </section>
    <section class="panel">
      <article v-for="o in list" :key="o.id" class="listitem">
        <small>{{ o.orderNo }} · {{ date(o.createdAt) }}</small>
        <h3>
          {{ o.serviceType }}
          <span class="tag">{{ textStatus(o.status) }}</span>
        </h3>
        <p>
          服务金额 ¥{{ money(o.amount) }}
          <span v-if="o.rating">· 评价 {{ o.rating }} 星 · {{ o.review }}</span>
        </p>
        <p v-if="o.deliverable" class="pre">{{ o.deliverable }}</p>
        <div class="actions">
          <button class="linkbtn" @click="selected = o.id">协同时间线</button>
          <button v-for="a in available(o)" :key="a" class="btn" @click="act(o, a)">
            {{ labels[a] }}
          </button>
        </div>
      </article>
      <p v-if="!list.length" class="empty">暂无相关订单</p>
    </section>
  </template>
  <Editor v-if="edit" v-bind="edit" @close="edit = null" @saved="complete" />
</template>

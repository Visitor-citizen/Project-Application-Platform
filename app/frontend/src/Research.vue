<script setup>
import { ref, computed } from 'vue';
import { useRoute } from 'vue-router';
import { api } from './api';
import { user, resource, mutate, say, textStatus, date, money } from './ui';
import Editor from './Editor.vue';
const route = useRoute(),
  key = route.meta.key,
  role = route.meta.group,
  search = ref(''),
  filter = ref('全部'),
  checked = ref([]),
  edit = ref(null);
const { data, error, refresh } = resource(async () => {
  if (key === 'home') {
    const [tasks, project, orders, notices] = await Promise.all(
      ['/tasks', '/projects', '/orders', '/notices'].map((p) => api(p)),
    );
    return { tasks, project, orders, notices };
  }
  if (key === 'database') {
    const [assets, consultants] = await Promise.all([
      api('/assets'),
      role === 'researcher' ? api('/consultants') : Promise.resolve([]),
    ]);
    return { assets, consultants };
  }
  return api(
    {
      projects: '/projects',
      recommendations: '/projects',
      achievements: '/achievements',
      tasks: '/tasks',
      news: '/news',
    }[key],
  );
});
const isOpen = (p) =>
  p.status === 'PUBLISHED' && Date.parse(String(p.deadline).replace(/Z?$/, 'Z')) > Date.now();
const draftFor = (id) => data.value?.drafts?.find((d) => d.projectId === id);
const matches = (item, fields) =>
  fields.some((k) =>
    String(item[k] || '')
      .toLowerCase()
      .includes(search.value.toLowerCase()),
  );
const list = computed(() => {
  const d = data.value;
  if (!d) return [];
  if (key === 'projects' || key === 'recommendations')
    return d.projects
      .map((p) => ({
        ...p,
        rec: d.recommendations.find((r) => r.projectId === p.id),
      }))
      .filter(
        (p) =>
          matches(p, ['name', 'discipline', 'source', 'level']) &&
          (key !== 'recommendations' ||
            (p.rec &&
              (filter.value === '已忽略'
                ? p.rec.feedback === 'NOT_INTERESTED'
                : p.rec.feedback !== 'NOT_INTERESTED'))) &&
          (filter.value !== '已收藏' || p.rec?.collected) &&
          (filter.value !== '可申报' || (p.status === 'PUBLISHED' && new Date(p.deadline) > new Date())),
      )
      .sort((a, b) =>
        key === 'recommendations'
          ? Number(b.rec.matchScore) - Number(a.rec.matchScore)
          : a.deadline.localeCompare(b.deadline),
      );
  if (key === 'home') return [];
  const raw = key === 'database' ? d.assets : key === 'news' ? d.policies : d;
  return raw.filter(
    (x) =>
      matches(x, ['title', 'type', 'tags', 'category', 'doi']) &&
      (filter.value === '全部' ||
        (key === 'news' ? d.favorites.includes(x.id) : textStatus(x.status) === filter.value)),
  );
});
const f = (key, label, type = 'text', extra = {}) => ({
  key,
  label,
  type,
  ...extra,
});
const assetFields = [
  f('title', '资料标题'),
  f('type', '类型'),
  f('tags', '标签', 'text', { required: false }),
  f('content', '资料内容', 'textarea'),
];
const achFields = [
  f('title', '成果标题'),
  f('type', '类型', 'select', { options: ['论文', '专利', '项目', '其他'] }),
  f('year', '年份', 'number', {
    min: 1900,
    max: 2100,
    default: new Date().getFullYear(),
  }),
  f('doi', 'DOI / 编号', 'text', { required: false }),
  f('description', '成果说明', 'textarea', { required: false }),
];
function editor(title, fields, values, save) {
  edit.value = { title, fields, values, save };
}
function editRecord(item) {
  const asset = key === 'database';
  editor(
    (item ? '编辑' : '新增') + (asset ? '数据资产' : '科研成果'),
    asset ? assetFields : achFields,
    item,
    (v) =>
      mutate(
        (asset ? '/assets' : '/achievements') + (item ? '/' + item.id : ''),
        v,
        item ? 'PUT' : 'POST',
      ),
  );
}
function newTask() {
  editor(
    '创建待办',
    [
      f('title', '任务标题'),
      f('priority', '优先级', 'select', {
        options: [
          { value: 'MEDIUM', label: '中' },
          { value: 'HIGH', label: '高' },
          { value: 'LOW', label: '低' },
        ],
      }),
      f('deadline', '截止日期', 'date', { required: false }),
    ],
    {},
    (v) => mutate('/tasks', { ...v, deadline: v.deadline || null }),
  );
}
function grant(item) {
  editor(
    '授权咨询师',
    [
      f('uid', '咨询师', 'select', {
        options: [
          { value: 0, label: '撤销授权' },
          ...data.value.consultants.map((u) => ({
            value: u.id,
            label: u.name,
          })),
        ],
      }),
    ],
    { uid: item.authorizedConsultantId || 0 },
    (v) => mutate('/assets/' + item.id + '/grant' + (v.uid ? '?consultantId=' + v.uid : '')),
  );
}
async function run(path, body = {}, method = 'POST', confirmText = '') {
  if (confirmText && !window.confirm(confirmText)) return;
  try {
    await mutate(path, body, method);
    checked.value = [];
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
  <p v-if="!data && !error" class="empty">正在读取…</p>
  <template v-if="data">
    <template v-if="key === 'home'">
      <div class="gridbox">
        <RouterLink
          v-for="[label, path, n] in [
            [
              '待处理任务',
              'tasks',
              data.tasks.filter((t) => ['PENDING', 'PROCESSING'].includes(t.status)).length,
            ],
            ['推荐项目', 'recommendations', data.project.recommendations.length],
            ['申报草稿', 'assist', data.project.drafts.length],
            ['我的订单', 'orders', data.orders.orders.length],
          ]"
          class="metric"
          :to="'/researcher/' + path"
          :key="path"
        >
          <b>{{ n }}</b>
          <span>{{ label }} →</span>
        </RouterLink>
      </div>
      <section class="panel">
        <div class="row between">
          <h2>消息通知</h2>
          <div class="actions">
            <button class="linkbtn" @click="run('/notices/read')">全部已读</button>
            <button class="linkbtn" @click="run('/notices/clear')">清除已读</button>
          </div>
        </div>
        <article v-for="n in data.notices" :key="n.id" class="listitem">
          <span class="tag">{{ n.isRead ? '已读' : '未读' }}</span>
          <RouterLink :to="n.relatedUrl || '/researcher/home'" @click="run('/notices/read?id=' + n.id)">
            {{ n.title }}
          </RouterLink>
          <p>{{ n.content }}</p>
        </article>
        <p v-if="!data.notices.length" class="empty">暂无通知</p>
      </section>
    </template>
    <template v-else>
      <div class="toolbar">
        <input v-model="search" class="search" placeholder="搜索名称、分类或关键词" aria-label="搜索" />
        <select v-model="filter" class="input" aria-label="筛选列表">
          <option
            v-for="v in {
              projects: ['全部', '可申报', '已收藏'],
              recommendations: ['全部', '已收藏', '已忽略'],
              news: ['全部', '已收藏'],
              tasks: ['全部', '待处理', '进行中', '已完成', '已忽略'],
              achievements: ['全部', '正常', '已归档'],
              database: ['全部', '正常', '已冻结'],
            }[key]"
            :key="v"
          >
            {{ v }}
          </option>
        </select>
        <button
          v-if="['achievements', 'database'].includes(key)"
          class="primary"
          @click="editRecord(null)"
        >
          新增{{ key === 'database' ? '资料' : '成果' }}
        </button>
        <button v-if="key === 'tasks'" class="primary" @click="newTask">创建待办</button>
        <button
          v-if="checked.length"
          class="btn"
          @click="run('/tasks', { ids: checked, status: 'COMPLETED' }, 'PATCH')"
        >
          完成所选 {{ checked.length }} 项
        </button>
        <button
          v-if="checked.length"
          class="btn"
          @click="run('/tasks', { ids: checked, status: 'IGNORED' }, 'PATCH')"
        >
          忽略所选
        </button>
      </div>
      <section class="panel">
        <article v-for="item in list" :key="item.id" class="listitem">
          <template v-if="['projects', 'recommendations'].includes(key)">
            <small>{{ item.level }} · {{ item.source }} · {{ item.discipline }}</small>
            <h3>{{ item.name }}</h3>
            <p>{{ item.description }}</p>
            <p>
              {{ date(item.deadline) }} 截止 · 经费 {{ money(item.funding) }} 元
              <span v-if="!isOpen(item)" class="tag">申报已关闭</span>
            </p>
            <details>
              <summary>申报条件{{ item.rec ? '与匹配原因' : '' }}</summary>
              <p>{{ item.requirements }}</p>
              <p v-if="item.rec">匹配度 {{ item.rec.matchScore }}% · {{ item.rec.reason }}</p>
            </details>
            <div class="actions">
              <RouterLink
                v-if="isOpen(item) || draftFor(item.id)"
                class="linkbtn"
                :to="'/researcher/assist/' + item.id"
              >
                {{ draftFor(item.id) ? '查看申报书' : '辅助申报' }}
              </RouterLink>
              <button v-if="isOpen(item)" class="btn" @click="run('/projects/' + item.id + '/collect')">
                {{ item.rec?.collected ? '取消收藏' : '收藏' }}
              </button>
              <button
                v-if="isOpen(item)"
                class="btn"
                @click="run('/projects/' + item.id + '/subscribe')"
              >
                {{ item.rec?.subscribed ? '取消订阅' : '订阅' }}
              </button>
              <button
                v-if="key === 'recommendations' && isOpen(item)"
                class="btn"
                @click="
                  run(
                    '/projects/' +
                      item.id +
                      '/' +
                      (item.rec.feedback === 'NOT_INTERESTED' ? 'interested' : 'ignore'),
                  )
                "
              >
                {{ item.rec.feedback === 'NOT_INTERESTED' ? '恢复推荐' : '不感兴趣' }}
              </button>
            </div>
          </template>
          <template v-else-if="key === 'tasks'">
            <h3>
              <input
                type="checkbox"
                v-model="checked"
                :value="item.id"
                :aria-label="'选择' + item.title"
              />
              {{ item.title }}
            </h3>
            <span class="tag">{{ textStatus(item.status) }}</span>
            <small>
              {{ item.type }} · {{ textStatus(item.priority) }}优先 · {{ date(item.deadline) }}
            </small>
            <div class="actions">
              <RouterLink v-if="item.relatedUrl" class="linkbtn" :to="item.relatedUrl">
                前往办理
              </RouterLink>
              <select
                class="input"
                :value="item.status"
                aria-label="更新任务状态"
                @change="run('/tasks', { ids: [item.id], status: $event.target.value }, 'PATCH')"
              >
                <option
                  v-for="s in ['PENDING', 'PROCESSING', 'COMPLETED', 'IGNORED']"
                  :value="s"
                  :key="s"
                >
                  {{ textStatus(s) }}
                </option>
              </select>
              <select
                class="input"
                :value="item.priority"
                aria-label="调整优先级"
                @change="run('/tasks', { ids: [item.id], priority: $event.target.value }, 'PATCH')"
              >
                <option v-for="p in ['HIGH', 'MEDIUM', 'LOW']" :value="p" :key="p">
                  {{ textStatus(p) }}优先级
                </option>
              </select>
              <button
                v-if="!item.systemGenerated"
                class="btn"
                @click="run('/tasks/' + item.id, undefined, 'DELETE', '删除此任务？')"
              >
                删除
              </button>
            </div>
          </template>
          <template v-else-if="key === 'news'">
            <span class="tag">{{ item.category }}</span>
            <small>{{ item.source }} · {{ date(item.publishedAt) }}</small>
            <h3>{{ item.title }}</h3>
            <p>{{ item.summary }}</p>
            <details>
              <summary>政策正文</summary>
              <p class="pre">{{ item.content }}</p>
            </details>
            <button class="linkbtn" @click="run('/news/' + item.id + '/favorite')">
              {{ data.favorites.includes(item.id) ? '取消收藏' : '收藏政策' }}
            </button>
          </template>
          <template v-else>
            <small>
              {{ item.type }} · {{ textStatus(item.status) }} · 已引用 {{ item.referenceCount }} 次
            </small>
            <h3>{{ item.title }}</h3>
            <p class="pre">{{ item.description || item.content }}</p>
            <p>{{ item.doi || item.tags }}</p>
            <div class="actions">
              <button
                v-if="key === 'database'"
                class="linkbtn"
                @click="run('/assets/' + item.id + '/reference')"
              >
                引用
              </button>
              <template v-if="key === 'achievements' || item.ownerId === user.id">
                <button class="btn" @click="editRecord(item)">编辑</button>
                <button
                  v-if="key === 'database' && role === 'researcher'"
                  class="btn"
                  @click="grant(item)"
                >
                  {{ item.authorizedConsultantId ? '变更授权' : '授权咨询师' }}
                </button>
                <button
                  v-if="key === 'achievements'"
                  class="btn"
                  @click="run('/achievements/' + item.id + '/archive')"
                >
                  归档
                </button>
                <button
                  v-if="key === 'achievements' && item.doi"
                  class="btn"
                  @click="run('/achievements/' + item.id + '/merge')"
                >
                  合并同 DOI 成果
                </button>
                <button
                  class="btn"
                  @click="
                    run(
                      (key === 'database' ? '/assets/' : '/achievements/') + item.id + '/remove',
                      {},
                      'POST',
                      '确认删除此项？',
                    )
                  "
                >
                  删除
                </button>
              </template>
            </div>
          </template>
        </article>
        <p v-if="!list.length" class="empty">没有符合条件的记录</p>
      </section>
    </template>
  </template>
  <Editor v-if="edit" v-bind="edit" @close="edit = null" @saved="refresh" />
</template>

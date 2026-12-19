<script setup>
import { computed, ref } from 'vue';
import { useRoute } from 'vue-router';
import { api } from './api';
import { resource, date, roleHome, user } from './ui';
const route = useRoute(),
  key = computed(() => route.meta.key);
const { data, error, refresh } = resource(() => api('/portal'));
const search = ref('');
const policies = computed(() =>
  (data.value?.policies || []).filter((x) =>
    (x.title + x.summary + (x.tags || '')).includes(search.value),
  ),
);
const capabilities = [
  ['智能匹配', '按研究方向、成果和指南条件查看匹配原因。'],
  ['辅助撰写', '围绕六章结构起草，引用本人科研资产。'],
  ['预评审', '检查研究计划的结构、研究基础与科目完整性。'],
  ['文本润色', '保存建议版本，逐段核对并保留原稿。'],
  ['咨询协同', '与认证咨询师沟通资料、跟踪交付并完成验收。'],
  ['政策问答', '从政策库检索依据，保存对话或转交人工咨询。'],
];
const steps = [
  '完善研究档案和成果清单',
  '检索项目、核验申请条件',
  '撰写、预评审并提交申报书',
  '选择咨询师与服务包',
  '协作交付、验收与评价',
];
</script>
<template>
  <p v-if="error" class="error">
    {{ error }}
    <button @click="refresh">重试</button>
  </p>
  <template v-if="key === ''">
    <section class="hero">
      <h1>科创项目申报辅助平台</h1>
      <p>从政策与项目匹配，到申报书撰写、预评审和专家咨询，在一个工作台跟进申报进度。</p>
      <div class="actions">
        <RouterLink :to="roleHome[user?.role] || '/login'" class="primary">进入工作台 →</RouterLink>
        <RouterLink to="/portal/process">了解服务流程</RouterLink>
      </div>
    </section>
    <div v-if="data" class="gridbox">
      <div
        v-for="[label, val] in [
          ['开放申报项目', data.projects.length],
          ['在线认证咨询师', data.consultants],
          ['累计政策问答', data.qaCalls],
          ['服务满意度', data.satisfaction + '%'],
        ]"
        :key="label"
        class="metric"
      >
        <b>{{ val }}</b>
        <span>{{ label }}</span>
      </div>
    </div>
    <section class="panel">
      <h2>平台公告</h2>
      <article v-for="a in data?.announcements" :key="a.id" class="listitem">
        <small>{{ date(a.publishedAt) }}</small>
        <h3>{{ a.title }}</h3>
        <p>{{ a.content }}</p>
      </article>
    </section>
  </template>
  <template v-else-if="key === 'capabilities'">
    <h1 class="heading">平台能力</h1>
    <div class="gridbox">
      <article v-for="[name, desc] in capabilities" :key="name" class="tile">
        <h3>{{ name }}</h3>
        <p>{{ desc }}</p>
      </article>
    </div>
  </template>
  <template v-else-if="key === 'process'">
    <h1 class="heading">服务流程</h1>
    <ol class="panel">
      <li v-for="(step, i) in steps" :key="step" class="listitem">
        <span class="tag">{{ i + 1 }}</span>
        {{ step }}
      </li>
    </ol>
  </template>
  <template v-else-if="key === 'policies'">
    <h1 class="heading">政策资讯</h1>
    <input
      v-model="search"
      class="search mb-3"
      placeholder="搜索标题、摘要或标签"
      aria-label="搜索政策"
    />
    <section class="panel">
      <details v-for="p in policies" :key="p.id" class="listitem">
        <summary>
          <span class="tag">{{ p.category }}</span>
          {{ p.title }}
        </summary>
        <small>{{ p.source }} · {{ date(p.publishedAt) }}</small>
        <p class="pre">{{ p.content }}</p>
      </details>
      <p v-if="!policies.length" class="empty">暂无匹配政策</p>
    </section>
  </template>
  <section v-else-if="key === 'help'" class="panel reading">
    <h1 class="heading">帮助与合规</h1>
    <details
      v-for="[q, a] in [
        ['如何开始申报？', '注册科研人员账号，完善档案，在可申请项目中查看指南并进入辅助申报。'],
        ['如何邀请咨询师？', '在认证咨询师页面选择服务包并提交需求，支付确认后由咨询师接单。'],
        ['如何保护科研资料？', '数据资产仅对本人和获授权的咨询师可见。可在个人数据库撤销授权。'],
        [
          '如何使用预评审和问答？',
          '报告提供结构检查和来源摘录。申请人应核对数据、引用和正式指南，并遵守科研诚信要求。',
        ],
      ]"
      :key="q"
      class="listitem"
    >
      <summary>{{ q }}</summary>
      <p>{{ a }}</p>
    </details>
  </section>
  <section v-else class="panel">
    <h1 class="heading">未找到页面</h1>
    <RouterLink to="/portal" class="linkbtn">返回门户</RouterLink>
  </section>
</template>

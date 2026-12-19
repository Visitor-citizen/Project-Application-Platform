<script setup>
import { ref, computed, watch } from 'vue';
import { useRoute, onBeforeRouteLeave } from 'vue-router';
import { api } from './api';
import { resource, mutate, say, date, textStatus } from './ui';
const route = useRoute(),
  id = route.params.id,
  filter = ref('全部'),
  title = ref(''),
  content = ref(''),
  section = ref(1),
  dirty = ref(false),
  busy = ref(false);
const { data, error, refresh } = resource(() => api(id ? '/assist/' + id : '/projects'));
const steps = ['适配性分析', '撰写 / 协同', '预评审', '文本润色', '提交'];
const chapters = ['立项依据', '研究内容', '研究目标', '技术路线', '研究基础', '经费说明'];
watch(data, (d) => {
  if (!id || !d) return;
  title.value = d.draft?.title || d.project.name + '申报书';
  content.value =
    d.draft?.content ||
    chapters
      .map(
        (c, i) =>
          c +
          '\n' +
          [
            d.project.description,
            '说明研究对象、边界和核心问题。',
            '列出可验证的量化目标。',
            '说明实验、对照和替代方案。',
            d.project.requirements,
            '逐项说明预算和测算依据。',
          ][i],
      )
      .join('\n\n');
  section.value = d.draft?.step || 1;
  dirty.value = false;
});
const drafts = computed(() =>
  (data.value?.drafts || []).filter(
    (x) => filter.value === '全部' || textStatus(x.status) === filter.value,
  ),
);
const locked = computed(() => data.value?.draft?.status === 'SUBMITTED');
onBeforeRouteLeave(() => !dirty.value || window.confirm('草稿有未保存修改，确认离开？'));
async function action(act) {
  if (busy.value) return;
  if (act === 'submit' && !window.confirm('确认提交本版本并锁定申报书？')) return;
  if (act === 'remove' && !window.confirm('确认删除草稿？')) return;
  busy.value = true;
  try {
    if (act === 'save' || dirty.value || !data.value.draft) {
      await mutate(
        '/assist/' + id,
        {
          title: title.value,
          content: content.value,
          step: Math.min(4, section.value),
        },
        'PUT',
      );
      dirty.value = false;
    }
    if (act !== 'save') await mutate('/assist/' + id + '/' + act);
    say('操作成功');
    refresh();
  } catch (e) {
    say(e.message);
  } finally {
    busy.value = false;
  }
}
async function cite(a) {
  try {
    await mutate('/assets/' + a.id + '/reference');
    content.value += '\n\n引用：' + a.title + '\n' + a.content;
    dirty.value = true;
    say('资料已插入，请保存草稿');
  } catch (e) {
    say(e.message);
  }
}
</script>
<template>
  <h1 class="heading">{{ id ? '项目申报书' : '辅助申报工作台' }}</h1>
  <p v-if="error" class="error">
    {{ error }}
    <button @click="refresh">重试</button>
  </p>
  <template v-if="data">
    <template v-if="!id">
      <div class="toolbar">
        <select class="input" v-model="filter">
          <option>全部</option>
          <option>编辑中</option>
          <option>已提交</option>
        </select>
        <RouterLink to="/researcher/projects" class="primary">从项目库新建</RouterLink>
      </div>
      <section class="panel">
        <h2>我的申报书</h2>
        <article v-for="item in drafts" class="listitem" :key="item.id">
          <small>
            {{ textStatus(item.status) }} · {{ steps[item.step - 1] }} · {{ date(item.updatedAt) }}
          </small>
          <h3>
            <RouterLink :to="'/researcher/assist/' + item.projectId">{{ item.title }} →</RouterLink>
          </h3>
        </article>
        <p v-if="!drafts.length" class="empty">暂无申报书</p>
      </section>
    </template>
    <template v-else>
      <section class="panel">
        <small>
          {{ data.project.level }} · {{ data.project.discipline }} ·
          {{ date(data.project.deadline) }} 截止
        </small>
        <h2>{{ data.project.name }}</h2>
        <p>{{ data.project.requirements }}</p>
        <div class="toolbar mt-4">
          <button
            v-for="(s, i) in steps"
            :key="s"
            :class="section === i + 1 ? 'primary' : 'btn'"
            @click="section = i + 1"
          >
            {{ i + 1 }} {{ s }}
          </button>
        </div>
        <template v-if="section === 1">
          <h3>适配性自查</h3>
          <p>{{ data.project.description }}</p>
          <p class="muted">请核对申请人资格、依托单位、学科和截止日期。</p>
          <button class="linkbtn mt-3" @click="section = 2">进入撰写</button>
        </template>
        <template v-if="section === 2">
          <label class="field">
            申报书标题
            <input v-model="title" :readonly="locked" @input="dirty = true" />
          </label>
          <label class="field">
            正文
            <textarea v-model="content" rows="15" :readonly="locked" @input="dirty = true"></textarea>
          </label>
          <details v-if="!locked">
            <summary>引用个人资料</summary>
            <button v-for="a in data.assets" class="linkbtn m-1" @click="cite(a)" :key="a.id">
              {{ a.title }}
            </button>
          </details>
          <p v-if="data.draft?.comments">{{ data.draft.comments }}</p>
        </template>
        <template v-if="section === 3">
          <p class="pre">
            {{ data.draft?.preReview || '保存当前版本后可生成结构检查报告。' }}
          </p>
          <button v-if="!locked" class="primary mt-3" :disabled="busy" @click="action('review')">
            生成预评审
          </button>
        </template>
        <template v-if="section === 4">
          <details open>
            <summary>当前原稿</summary>
            <p class="pre">{{ content }}</p>
          </details>
          <details v-if="data.draft?.polishedContent" open>
            <summary>润色建议版本</summary>
            <p class="pre">{{ data.draft.polishedContent }}</p>
          </details>
          <button v-if="!locked" class="primary mt-3" :disabled="busy" @click="action('polish')">
            生成润色版本
          </button>
        </template>
        <template v-if="section === 5">
          <p>
            {{ locked ? '本申报书已提交并锁定。' : '请在完成预评审后确认提交，提交后不能继续修改。' }}
          </p>
          <button v-if="!locked" class="primary mt-3" :disabled="busy" @click="action('submit')">
            确认提交
          </button>
        </template>
        <div v-if="!locked" class="actions mt-4">
          <button class="btn" @click="action('save')" :disabled="busy">保存草稿</button>
          <button v-if="data.draft" class="btn" @click="action('remove')" :disabled="busy">
            删除草稿
          </button>
        </div>
      </section>
    </template>
  </template>
</template>

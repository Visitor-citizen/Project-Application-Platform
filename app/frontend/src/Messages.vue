<script setup>
import { ref, watch } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { api } from './api';
import { user, resource, mutate, say, date } from './ui';
const route = useRoute(),
  router = useRouter(),
  qa = route.meta.key === 'qa',
  archived = ref(false);
const selected = ref(Number(route.params.id) || null),
  body = ref(''),
  upload = ref(null),
  input = ref(null),
  busy = ref(false);
const { data, error, refresh } = resource(() => api(qa ? '/qa?archived=' + archived.value : '/chat'));
const messages = resource(
  () => (selected.value ? api((qa ? '/qa/' : '/chat/') + selected.value) : Promise.resolve([])),
  [],
);
watch(data, (d) => {
  if (!d) return;
  if (!d.some((t) => t.id === selected.value)) selected.value = d[0]?.id || null;
});
watch(
  selected,
  (id) => {
    body.value = '';
    upload.value = null;
    if (input.value) input.value.value = '';
    if (id && !qa) mutate('/chat/' + id + '/read').catch((e) => say(e.message));
  },
  { immediate: true },
);
async function file(event) {
  const f = event.target.files[0];
  upload.value = null;
  if (!f) return;
  if (f.size > 5 * 1024 * 1024 || f.size === 0) {
    input.value.value = '';
    say('附件须在 5 MB 以内');
    return;
  }
  const reader = new FileReader();
  reader.onload = () => {
    upload.value = { name: f.name, data: String(reader.result).split(',')[1] };
  };
  reader.readAsDataURL(f);
}
async function send() {
  if (!selected.value || busy.value) return;
  busy.value = true;
  try {
    const result = await mutate((qa ? '/qa/' : '/chat/') + selected.value + (qa ? '/ask' : ''), {
      content: body.value,
      attachment: upload.value,
    });
    if (result.blocked) {
      say(result.detail);
      return;
    }
    body.value = '';
    upload.value = null;
    if (input.value) input.value.value = '';
    refresh();
    messages.refresh();
  } catch (e) {
    say(e.message);
  } finally {
    busy.value = false;
  }
}
async function thread(action) {
  try {
    if (action === 'new') {
      const t = await mutate('/qa');
      archived.value = false;
      selected.value = t.id;
    } else if (action === 'handoff') {
      const r = await mutate('/qa/' + selected.value + '/handoff');
      await router.push('/researcher/chat/' + r.conversationId);
    } else {
      if (action === 'remove' && !window.confirm('确认删除此会话及附件？')) return;
      await mutate('/qa/' + selected.value + '/' + action);
      selected.value = null;
    }
    refresh();
  } catch (e) {
    say(e.message);
  }
}
async function change(path) {
  try {
    await mutate(path);
    messages.refresh();
  } catch (e) {
    say(e.message);
  }
}
function select(id) {
  if (qa) selected.value = id;
  else router.push('/' + route.meta.group + '/chat/' + id);
}
</script>
<template>
  <h1 class="heading">{{ qa ? '政策智能问答' : '沟通消息' }}</h1>
  <p v-if="error" class="error">
    {{ error }}
    <button @click="refresh">重试</button>
  </p>
  <div v-if="qa" class="toolbar">
    <button class="primary" @click="thread('new')">新建问答</button>
    <label>
      <input type="checkbox" v-model="archived" />
      已归档
    </label>
  </div>
  <div class="split">
    <section class="panel">
      <h2>历史会话</h2>
      <button
        v-for="t in data"
        :key="t.id"
        :class="['selectrow', { active: selected === t.id }]"
        @click="select(t.id)"
      >
        {{ t.title }}
      </button>
      <p v-if="data && !data.length" class="empty">暂无会话</p>
    </section>
    <section class="panel">
      <template v-if="selected">
        <div class="row between">
          <h2>{{ data?.find((t) => t.id === selected)?.title }}</h2>
          <div class="actions">
            <button class="linkbtn" @click="messages.refresh">刷新</button>
            <template v-if="qa">
              <button class="btn" @click="thread(archived ? 'restore' : 'archive')">
                {{ archived ? '恢复' : '归档' }}
              </button>
              <button class="btn" @click="thread('remove')">删除</button>
              <button v-if="user.role === 'RESEARCHER'" class="linkbtn" @click="thread('handoff')">
                转人工
              </button>
            </template>
          </div>
        </div>
        <p v-if="messages.error.value" class="error">
          {{ messages.error.value }}
        </p>
        <article
          v-for="m in messages.data.value"
          :key="m.id"
          :class="['thread', { mine: qa ? m.senderRole === 'USER' : m.senderId === user.id }]"
        >
          <small>
            {{
              qa ? (m.senderRole === 'USER' ? '我' : '政策库') : m.senderId === user.id ? '我' : '对方'
            }}
            · {{ date(m.createdAt) }}{{ m.status === 'READ' ? ' · 已读' : '' }}
          </small>
          <p class="pre">{{ m.content }}</p>
          <small v-if="m.citations">来源 · {{ m.citations }}</small>
          <a v-if="m.attachmentKey" :href="'/api/files/' + m.attachmentKey" class="linkbtn">
            下载{{ m.attachmentName || '附件' }}
          </a>
          <div v-if="qa && m.senderRole === 'ASSISTANT'" class="actions">
            <button class="linkbtn" @click="change('/answers/' + m.id + '/UP')">
              {{ m.feedback === 'UP' ? '已标记有帮助' : '有帮助' }}
            </button>
            <button class="linkbtn" @click="change('/answers/' + m.id + '/DOWN')">
              {{ m.feedback === 'DOWN' ? '已反馈' : '需改进' }}
            </button>
          </div>
          <button
            v-if="
              !qa &&
              m.senderId === user.id &&
              m.status !== 'RECALLED' &&
              Date.now() - Date.parse(m.createdAt + 'Z') <= 120000
            "
            class="linkbtn"
            @click="change('/messages/' + m.id + '/recall')"
          >
            撤回
          </button>
        </article>
        <form v-if="!archived" @submit.prevent="send">
          <label class="field">
            {{ qa ? '你的问题' : '消息内容' }}
            <textarea
              v-model="body"
              :required="qa || !upload"
              :maxlength="qa ? 2000 : 5000"
              :minlength="qa ? 2 : 1"
            ></textarea>
          </label>
          <label class="field">
            附件（不超过 5 MB）
            <input type="file" ref="input" @change="file" />
          </label>
          <button class="primary" :disabled="busy">发送{{ qa ? '问题' : '' }}</button>
        </form>
      </template>
      <p v-else class="empty">
        {{ qa ? '请新建或选择一个问答会话。' : '请从订单或咨询协同进入会话。' }}
      </p>
    </section>
  </div>
</template>

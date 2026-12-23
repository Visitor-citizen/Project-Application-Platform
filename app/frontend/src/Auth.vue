<script setup>
import { ref, computed } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { api } from './api';
import { mutate, roleHome, user, resource, say } from './ui';
import { IS_DEMO } from './demo/flag';
const demo = IS_DEMO;
const route = useRoute(),
  router = useRouter(),
  register = computed(() => route.path === '/register');
const username = ref(''),
  password = ref(''),
  name = ref(''),
  role = ref('RESEARCHER'),
  phone = ref(''),
  code = ref(''),
  sms = ref(false),
  busy = ref(false),
  error = ref('');
const { data: options } = resource(() => api('/auth/options'));
async function requestCode() {
  try {
    const res = await mutate('/auth/code/request', { phone: phone.value });
    say(res.demoCode ? '演示验证码 ' + res.demoCode : '验证码已请求');
  } catch (e) {
    error.value = e.message;
  }
}
async function submit() {
  busy.value = true;
  error.value = '';
  try {
    const path = register.value ? '/auth/register' : sms.value ? '/auth/code/login' : '/auth/login';
    const body = register.value
      ? {
          username: username.value,
          password: password.value,
          name: name.value,
          role: role.value,
          profile: { phone: phone.value },
        }
      : sms.value
        ? { phone: phone.value, code: code.value }
        : { username: username.value, password: password.value };
    user.value = await mutate(path, body);
    const next = route.query.next,
      group = '/' + user.value.role.toLowerCase() + '/';
    await router.replace(
      typeof next === 'string' && next.startsWith(group) ? next : roleHome[user.value.role],
    );
  } catch (e) {
    error.value = e.message;
  } finally {
    busy.value = false;
  }
}
</script>
<template>
  <form class="auth panel" @submit.prevent="submit">
    <h1 class="heading">{{ register ? '注册账号' : '登录工作台' }}</h1>
    <p v-if="demo" class="muted" style="font-size: 13px; line-height: 1.7; margin: 0 0 12px">
      演示账号：researcher / consultant / admin，任意密码即可登录；数据仅保存在本机浏览器。
    </p>
    <label v-if="!sms || register" class="field">
      账号
      <input v-model="username" required autocomplete="username" />
    </label>
    <label v-if="!sms || register" class="field">
      密码
      <input
        v-model="password"
        type="password"
        required
        :autocomplete="register ? 'new-password' : 'current-password'"
      />
    </label>
    <template v-if="register">
      <label class="field">
        姓名
        <input v-model="name" required minlength="2" />
      </label>
      <label class="field">
        身份
        <select v-model="role">
          <option value="RESEARCHER">科研人员</option>
          <option value="CONSULTANT">咨询师</option>
        </select>
      </label>
    </template>
    <label v-if="register || sms" class="field">
      手机号
      <input v-model="phone" type="tel" pattern="1[0-9]{10}" required />
    </label>
    <template v-if="!register && sms">
      <label class="field">
        验证码
        <input v-model="code" required pattern="[0-9]{6}" />
      </label>
      <button type="button" class="btn" @click="requestCode">获取验证码</button>
    </template>
    <p v-if="error" class="error">{{ error }}</p>
    <button class="primary" :disabled="busy">
      {{ register ? '创建账号' : '登录' }}
    </button>
    <div class="row between">
      <RouterLink :to="register ? '/login' : '/register'">
        {{ register ? '已有账号，登录' : '注册新账号' }}
      </RouterLink>
      <button type="button" v-if="!register && options?.code" @click="sms = !sms">
        {{ sms ? '密码登录' : '验证码登录' }}
      </button>
      <a v-if="!register && options?.oauth" href="/api/auth/oauth">Kimi 登录</a>
    </div>
  </form>
</template>

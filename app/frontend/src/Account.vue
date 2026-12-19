<script setup>
import { ref } from 'vue';
import { user, getUser, mutate, say, textStatus } from './ui';
const profile = ref({
  ...user.value.profile,
  name: user.value.name,
  serviceOnline: user.value.profile.serviceOnline ?? true,
});
const consultant = user.value.role === 'CONSULTANT';
const prices = ref({
  ...{ 申报书预评审: 2000, 申报策略咨询: 3600, 全流程辅导: 6800 },
  ...profile.value.packages,
});
async function update(path, body, method) {
  try {
    await mutate(path, body, method);
    await getUser();
    say('已保存');
  } catch (e) {
    say(e.message);
  }
}
</script>
<template>
  <h1 class="heading">资料与认证</h1>
  <form class="panel reading" @submit.prevent="update('/profile', profile, 'PUT')">
    <h2>个人档案</h2>
    <label
      v-for="[key, label] in [
        ['name', '姓名'],
        ['organization', '任职单位'],
        ['title', '职称'],
        ['researchFields', '研究方向'],
        ['bio', '个人简介'],
      ]"
      :key="key"
      class="field"
    >
      {{ label }}
      <textarea v-if="key === 'bio'" v-model="profile[key]" required></textarea>
      <input v-else v-model="profile[key]" required />
    </label>
    <label v-if="consultant">
      <input type="checkbox" v-model="profile.serviceOnline" />
      对外显示服务在线
    </label>
    <div class="actions">
      <button class="primary">保存资料</button>
      <button type="button" class="btn" @click="update('/profile/verify', {})">
        提交{{ consultant ? '资质' : '实名' }}审核
      </button>
      <small>
        {{ textStatus(user.profile[consultant ? 'certStatus' : 'authStatus'] || 'NOT_SUBMITTED') }}
      </small>
    </div>
  </form>
  <form
    v-if="consultant"
    class="panel reading"
    @submit.prevent="update('/profile/packages', prices, 'PUT')"
  >
    <h2>服务套餐报价</h2>
    <label v-for="(_, k) in prices" :key="k" class="field">
      {{ k }}（元）
      <input type="number" min="1" max="1000000" required v-model.number="prices[k]" />
    </label>
    <button class="primary">保存报价</button>
  </form>
</template>

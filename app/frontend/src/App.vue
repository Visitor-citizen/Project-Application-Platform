<script setup>
import { computed, onMounted } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { Layers3, ArrowUpRight, LogOut, Menu, X } from '@lucide/vue';
import { ref } from 'vue';
import { navigation } from './router';
import { user, getUser, notice, roleHome, mutate, say } from './ui';
import { IS_DEMO } from './demo/flag';
import { resetDemo } from './demo/reset';
import './theme.css';
const demo = IS_DEMO;
const route = useRoute(),
  router = useRouter(),
  open = ref(false);
async function resetDemoData() {
  if (!window.confirm('确认重置演示数据？')) return;
  await resetDemo();
  window.location.reload();
}
const group = computed(() => route.meta.group || 'portal');
onMounted(() => {
  getUser().catch((err) => say(err.message));
});
async function logout() {
  try {
    await mutate('/auth/logout');
    // 先离开工作台页面再清空用户，避免工作台视图在 user=null 时重新渲染报错
    await router.push('/portal');
    user.value = null;
  } catch (err) {
    say(err.message);
  }
}
</script>
<template>
  <div
    v-if="demo"
    style="background: #0f2a55; color: #fff; font-size: 13px; padding: 6px 14px; display: flex; gap: 12px; align-items: center; justify-content: center; flex-wrap: wrap"
  >
    <span>GitHub Pages 演示环境：数据保存在浏览器本地，接口由内置示例数据模拟。</span>
    <button
      type="button"
      style="background: rgba(255, 255, 255, 0.16); border: 0; color: #fff; padding: 2px 10px; border-radius: 6px; cursor: pointer"
      @click="resetDemoData"
    >
      重置演示数据
    </button>
  </div>
  <header class="mast">
    <div class="mast-inner">
      <RouterLink to="/portal" class="brand">
        <span class="brand-mark"><Layers3 :size="22" /></span>
        科创项目申报辅助平台
      </RouterLink>
      <nav class="topnav">
        <RouterLink
          v-for="[label, key] in navigation.portal"
          :key="key"
          :to="'/portal' + (key ? '/' + key : '')"
        >
          {{ label }}
        </RouterLink>
      </nav>
      <div class="right-tools">
        <RouterLink v-if="user" class="btn" :to="roleHome[user.role]">
          {{ user.name }}
          <ArrowUpRight :size="15" />
        </RouterLink>
        <RouterLink v-else class="primary" to="/login">登录工作台</RouterLink>
        <button v-if="user" @click="logout" title="退出登录">
          <LogOut :size="18" />
        </button>
        <button class="mobile-menu" aria-label="导航菜单" @click="open = !open">
          <component :is="open ? X : Menu" :size="21" />
        </button>
      </div>
    </div>
  </header>
  <div :class="['frame', { workspace: group !== 'portal' }]">
    <aside v-if="group !== 'portal' || open" :class="{ visible: open }">
      <h2>
        {{
          {
            researcher: '科研工作台',
            consultant: '咨询师工作台',
            admin: '运营管理',
            portal: '门户导航',
          }[group]
        }}
      </h2>
      <RouterLink
        v-for="[label, key] in navigation[group]"
        :key="key"
        :to="'/' + group + (key ? '/' + key : '')"
        @click="open = false"
      >
        {{ label }}
      </RouterLink>
    </aside>
    <main><RouterView :key="route.path" /></main>
  </div>
  <div v-if="notice" class="toast" role="status">
    {{ notice }}
    <button @click="notice = ''" aria-label="关闭提示">×</button>
  </div>
</template>

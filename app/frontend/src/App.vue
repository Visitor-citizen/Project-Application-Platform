<script setup>
import { computed, onMounted } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { Layers3, ArrowUpRight, LogOut, Menu, X } from '@lucide/vue';
import { ref } from 'vue';
import { navigation } from './router';
import { user, getUser, notice, roleHome, mutate, say } from './ui';
import './theme.css';
const route = useRoute(),
  router = useRouter(),
  open = ref(false);
const group = computed(() => route.meta.group || 'portal');
onMounted(() => {
  getUser().catch((err) => say(err.message));
});
async function logout() {
  try {
    await mutate('/auth/logout');
    user.value = null;
    await router.push('/portal');
  } catch (err) {
    say(err.message);
  }
}
</script>
<template>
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

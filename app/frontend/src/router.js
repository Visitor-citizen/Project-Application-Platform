import { createRouter, createWebHistory } from 'vue-router';
import { getUser, roleHome, user } from './ui';
import Portal from './Portal.vue';
import Auth from './Auth.vue';
import Research from './Research.vue';
import Assist from './Assist.vue';
import Orders from './Orders.vue';
import Messages from './Messages.vue';
import Admin from './Admin.vue';
import Account from './Account.vue';

export const navigation = {
  portal: [
    ['门户首页', ''],
    ['平台能力', 'capabilities'],
    ['服务流程', 'process'],
    ['政策资讯', 'policies'],
    ['帮助与合规', 'help'],
  ],
  researcher: [
    ['首页总览', 'home'],
    ['待办任务', 'tasks'],
    ['可申请项目', 'projects'],
    ['推荐项目', 'recommendations'],
    ['辅助申报', 'assist'],
    ['科技成果', 'achievements'],
    ['认证咨询师', 'consultants'],
    ['我的订单', 'orders'],
    ['沟通消息', 'chat'],
    ['个人数据库', 'database'],
    ['智能问答', 'qa'],
    ['新闻政策', 'news'],
    ['个人档案', 'profile'],
  ],
  consultant: [
    ['服务总览', 'dashboard'],
    ['项目操作台', 'console'],
    ['沟通消息', 'chat'],
    ['智能问答', 'qa'],
    ['咨询数据库', 'database'],
    ['资料与资质', 'profile'],
  ],
  admin: [
    ['数据看板', 'dashboard'],
    ['用户管理', 'users'],
    ['项目管理', 'projects'],
    ['系统管理', 'system'],
    ['政策管理', 'policies'],
    ['数据治理', 'data'],
    ['技术管理', 'tech'],
    ['安全管理', 'security'],
    ['管理员管理', 'admins'],
    ['审计日志', 'logs'],
  ],
};
const screens = {
  assist: Assist,
  orders: Orders,
  console: Orders,
  consultants: Orders,
  chat: Messages,
  qa: Messages,
  profile: Account,
};
const routes = [
  { path: '/', redirect: '/portal' },
  { path: '/login', component: Auth },
  { path: '/register', component: Auth },
  {
    path: '/auth/role-redirect',
    component: Auth,
    beforeEnter: async () => roleHome[(await getUser())?.role] || '/login',
  },
];
for (const [group, links] of Object.entries(navigation)) {
  if (group !== 'portal') routes.push({ path: '/' + group, redirect: roleHome[group.toUpperCase()] });
  for (const [label, key] of links) {
    let path = '/' + group + (key ? '/' + key : '');
    if (['assist', 'chat'].includes(key)) path += '/:id(\\d+)?';
    const component =
      group === 'portal'
        ? Portal
        : group === 'admin'
          ? Admin
          : screens[key] || (group === 'consultant' && key === 'dashboard' ? Orders : Research);
    routes.push({ path, component, meta: { group, key, label } });
  }
}
routes.push({
  path: '/:pathMatch(.*)*',
  component: Portal,
  meta: { group: 'portal', key: 'missing', label: '未找到页面' },
});
const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes,
  scrollBehavior: () => ({ top: 0 }),
});
router.beforeEach(async (to) => {
  const group = to.meta.group;
  if (group && group !== 'portal') {
    const active = await getUser();
    if (!active) return { path: '/login', query: { next: to.fullPath } };
    if (active.role.toLowerCase() !== group) return roleHome[active.role] || '/portal';
  }
  document.title = (to.meta.label || '账号入口') + ' · 科创项目申报辅助平台';
});
export default router;

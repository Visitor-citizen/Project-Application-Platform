import { ref, watchEffect, onScopeDispose } from 'vue';
import { api } from './api';

export const user = ref(null);
export const notice = ref('');
let noticeTimer;
export function say(message) {
  clearTimeout(noticeTimer);
  notice.value = message;
  noticeTimer = setTimeout(() => {
    notice.value = '';
  }, 5200);
}
export const roleHome = {
  RESEARCHER: '/researcher/home',
  CONSULTANT: '/consultant/dashboard',
  ADMIN: '/admin/dashboard',
};
export async function getUser() {
  try {
    user.value = await api('/auth/me');
  } catch (err) {
    if (err.status !== 401) throw err;
    user.value = null;
  }
  return user.value;
}
export function resource(loader, initial = null) {
  const data = ref(initial),
    error = ref(''),
    loading = ref(false),
    version = ref(0);
  let request = 0;
  const refresh = () => {
    version.value++;
  };
  watchEffect(async () => {
    void version.value;
    const id = ++request;
    loading.value = true;
    error.value = '';
    try {
      const next = await loader();
      if (id === request) data.value = next;
    } catch (err) {
      if (id === request) error.value = err.message;
    } finally {
      if (id === request) loading.value = false;
    }
  });
  onScopeDispose(() => {
    request++;
  });
  return { data, error, loading, refresh };
}
export async function mutate(path, body = {}, method = 'POST') {
  return api(path, { method, body });
}
export const date = (value) => (value ? String(value).slice(0, 10) : '—');
export const money = (value) =>
  new Intl.NumberFormat('zh-CN', { maximumFractionDigits: 2 }).format(Number(value));
export function textStatus(value) {
  const labels = {
    PENDING: '待处理',
    PROCESSING: '进行中',
    IN_PROGRESS: '进行中',
    COMPLETED: '已完成',
    IGNORED: '已忽略',
    ACTIVE: '正常',
    active: '正常',
    disabled: '已停用',
    locked: '已锁定',
    ARCHIVED: '已归档',
    FROZEN: '已冻结',
    DELETED: '已删除',
    PUBLISHED: '已发布',
    CLOSED: '已关闭',
    EDITING: '编辑中',
    SUBMITTED: '已提交',
    PENDING_PAYMENT: '待支付',
    PAID: '待接单',
    IN_SERVICE: '服务中',
    DELIVERED: '待验收',
    CANCELLED: '已取消',
    HIGH: '高',
    MEDIUM: '中',
    LOW: '低',
    DRAFT: '草稿',
    OFFLINE: '已下线',
    APPROVED: '审核通过',
    REJECTED: '未通过',
    UNVERIFIED: '未认证',
    VERIFIED: '已认证',
    NOT_SUBMITTED: '未提交',
    OPEN: '待处理',
    RESOLVED: '已处理',
    INFO: '记录',
    RESEARCHER: '科研人员',
    CONSULTANT: '咨询师',
    ADMIN: '管理员',
  };
  return labels[value] || value || '—';
}

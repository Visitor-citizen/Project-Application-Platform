// 是否处于 GitHub Pages 静态演示构建（由 vite --mode demo 读取 .env.demo 注入）
const raw = typeof import.meta !== 'undefined' && import.meta.env ? import.meta.env.VITE_DEMO : '';
export const IS_DEMO = raw === true || ['1', 'true'].includes(String(raw || '').toLowerCase());

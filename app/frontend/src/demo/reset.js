// 重置浏览器本地演示数据（动态加载，避免把演示数据打进正常构建的主包）
export async function resetDemo() {
  const { resetDemo: reset } = await import('./mock');
  reset();
}

import { defineConfig, loadEnv } from 'vite';
import vue from '@vitejs/plugin-vue';

// VITE_BASE 控制部署子路径：本地/服务器构建默认为 '/'，
// GitHub Pages 演示构建（--mode demo，读取 .env.demo）为 '/Project-Application-Platform/'。
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '');
  return {
    base: env.VITE_BASE || '/',
    plugins: [vue()],
  };
});

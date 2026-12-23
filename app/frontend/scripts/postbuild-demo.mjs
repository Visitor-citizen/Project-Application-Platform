// GitHub Pages 部署附带文件：SPA 深链接回退用的 404.html 与禁用 Jekyll 的 .nojekyll
import fs from 'node:fs';
import path from 'node:path';

const dist = path.resolve('dist');
const index = path.join(dist, 'index.html');
if (!fs.existsSync(index)) {
  console.error('缺少 dist/index.html，请先执行 vite build');
  process.exit(1);
}
fs.copyFileSync(index, path.join(dist, '404.html'));
fs.writeFileSync(path.join(dist, '.nojekyll'), '');
console.log('GitHub Pages 产物已准备：404.html（SPA 回退）、.nojekyll');

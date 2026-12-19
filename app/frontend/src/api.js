export async function api(path, options = {}) {
  const headers = new Headers(options.headers);
  let body = options.body;
  if (
    body != null &&
    typeof body === 'object' &&
    !(body instanceof FormData) &&
    !(body instanceof Blob) &&
    !(body instanceof URLSearchParams)
  ) {
    headers.set('Content-Type', 'application/json');
    body = JSON.stringify(body);
  }
  const response = await fetch('/api' + path, { ...options, headers, body, credentials: 'same-origin' });
  const contentType = response.headers.get('content-type') || '';
  const data =
    response.status === 204
      ? null
      : contentType.includes('json')
        ? await response.json()
        : await response.text();
  if (!response.ok) {
    const detail = data?.detail;
    const message = Array.isArray(detail) ? detail.map((item) => item.msg).join('，') : detail;
    const error = new Error(message || '请求未成功，请稍后重试');
    error.status = response.status;
    throw error;
  }
  return data;
}

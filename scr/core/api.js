const baseURL = '/api';

async function request(method, url, data, extraOptions = {}) {
  const token = localStorage.getItem('dino_admin_token');
  const headers = new Headers(extraOptions.headers || {});
  if (token) headers.set('X-Admin-Token', token);

  let body = undefined;
  if (data instanceof FormData) {
    body = data; // Browser sets proper multipart boundary
  } else if (data !== undefined && data !== null) {
    headers.set('Content-Type', 'application/json');
    body = JSON.stringify(data);
  }

  const res = await fetch(baseURL + url, {
    method,
    headers,
    body,
    credentials: 'same-origin',
    redirect: 'follow',
    ...extraOptions,
  });

  const contentType = res.headers.get('Content-Type') || '';
  const isJson = contentType.includes('application/json');
  const payload = isJson ? await res.json() : await res.text();

  if (!res.ok) {
    if (res.status === 401) {
      try {
        localStorage.removeItem('dino_admin_token');
        window.dispatchEvent(new CustomEvent('dino:unauthorized'));
      } catch (_) {}
    }
    const error = new Error(`Request failed with status ${res.status}`);
    error.response = { data: payload, status: res.status, headers: res.headers };
    throw error;
  }

  return { data: payload, status: res.status, headers: res.headers };
}

const api = {
  get(url, options) {
    return request('GET', url, undefined, options);
  },
  post(url, data, options) {
    return request('POST', url, data, options);
  },
};

export default api;
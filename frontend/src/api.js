// Обёртка над fetch: базовый URL /api/v1, JWT из localStorage,
// при 401 — сброс токена и редирект на /login
import { getToken, logout } from './auth';

const BASE_URL = '/api/v1';

async function request(path, { method = 'GET', body } = {}) {
  const headers = {};
  const token = getToken();
  if (token) headers['Authorization'] = 'Bearer ' + token;
  if (body !== undefined) headers['Content-Type'] = 'application/json';

  const res = await fetch(BASE_URL + path, {
    method,
    headers,
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });

  if (res.status === 401) {
    logout();
    if (window.location.pathname !== '/login') {
      window.location.assign('/login');
    }
    throw new Error('Сессия истекла. Выполните вход заново.');
  }

  if (!res.ok) {
    let message = 'Ошибка запроса (код ' + res.status + ')';
    try {
      const data = await res.json();
      if (data && typeof data.detail === 'string') message = data.detail;
    } catch (e) {
      /* тело не JSON — оставляем сообщение по умолчанию */
    }
    throw new Error(message);
  }

  if (res.status === 204) return null;
  const text = await res.text();
  return text ? JSON.parse(text) : null;
}

// Скачивание бинарного ответа (экспорт отчётов PDF/XLSX): имя файла берётся
// из заголовка Content-Disposition, само сохранение — через временную ссылку
async function download(path) {
  const token = getToken();
  const res = await fetch(BASE_URL + path, {
    headers: token ? { Authorization: 'Bearer ' + token } : {},
  });
  if (res.status === 401) {
    logout();
    if (window.location.pathname !== '/login') window.location.assign('/login');
    throw new Error('Сессия истекла. Выполните вход заново.');
  }
  if (!res.ok) throw new Error('Не удалось сформировать отчёт (код ' + res.status + ')');

  const disposition = res.headers.get('Content-Disposition') || '';
  const match = disposition.match(/filename="?([^"]+)"?/);
  const filename = match ? match[1] : 'report';
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

const api = {
  get: (path) => request(path),
  post: (path, body) => request(path, { method: 'POST', body }),
  patch: (path, body) => request(path, { method: 'PATCH', body }),
  del: (path) => request(path, { method: 'DELETE' }),
  download,
};

// Форматирование чисел русской локалью
const nf0 = new Intl.NumberFormat('ru-RU', { maximumFractionDigits: 0 });
const nf1 = new Intl.NumberFormat('ru-RU', { maximumFractionDigits: 1 });
const nf2 = new Intl.NumberFormat('ru-RU', { maximumFractionDigits: 2 });

export function fmtNum(value, digits = 0) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return '—';
  const nf = digits >= 2 ? nf2 : digits === 1 ? nf1 : nf0;
  return nf.format(Number(value));
}

export function fmtDate(value) {
  if (!value) return '—';
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return String(value);
  return d.toLocaleDateString('ru-RU');
}

export function fmtDateTime(value) {
  if (!value) return '—';
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return String(value);
  return d.toLocaleDateString('ru-RU') + ' ' + d.toLocaleTimeString('ru-RU', { hour: '2-digit', minute: '2-digit' });
}

export default api;

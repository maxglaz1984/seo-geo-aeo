// Авторизация: хранение JWT в localStorage
const TOKEN_KEY = 'sga_access_token';
const REFRESH_KEY = 'sga_refresh_token';

export function getToken() {
  return localStorage.getItem(TOKEN_KEY);
}

export function isAuthenticated() {
  return Boolean(getToken());
}

export async function login(username, password) {
  const res = await fetch('/api/v1/auth/login', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username, password }),
  });
  if (!res.ok) {
    if (res.status === 401 || res.status === 403) {
      throw new Error('Неверное имя пользователя или пароль');
    }
    throw new Error('Не удалось выполнить вход (код ' + res.status + ')');
  }
  const data = await res.json();
  localStorage.setItem(TOKEN_KEY, data.access_token);
  if (data.refresh_token) {
    localStorage.setItem(REFRESH_KEY, data.refresh_token);
  }
  return data;
}

export function logout() {
  localStorage.removeItem(TOKEN_KEY);
  localStorage.removeItem(REFRESH_KEY);
}

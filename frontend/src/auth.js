// Авторизация: хранение JWT в localStorage
const TOKEN_KEY = 'sga_access_token';
const REFRESH_KEY = 'sga_refresh_token';

export function getToken() {
  return localStorage.getItem(TOKEN_KEY);
}

export function isAuthenticated() {
  return Boolean(getToken());
}

// Ошибка входа, для которой требуется второй фактор: клиент показывает поле кода
export class TotpRequiredError extends Error {
  constructor() {
    super('Введите код из приложения-аутентификатора');
    this.name = 'TotpRequiredError';
  }
}

export async function login(username, password, totpCode) {
  const body = { username, password };
  if (totpCode) body.totp_code = totpCode;
  const res = await fetch('/api/v1/auth/login', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  if (!res.ok) {
    let detail = '';
    try {
      detail = (await res.json())?.detail || '';
    } catch (e) {
      /* тело не JSON */
    }
    // Пароль верен, но нужен второй фактор — сервер помечает это маркером
    if (detail === 'totp_required') throw new TotpRequiredError();
    if (res.status === 401 || res.status === 403) {
      throw new Error(detail && detail !== 'totp_required'
        ? detail
        : 'Неверное имя пользователя или пароль');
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

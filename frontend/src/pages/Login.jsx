import { useState } from 'react';
import { useNavigate, Navigate } from 'react-router-dom';
import { login, isAuthenticated, TotpRequiredError } from '../auth';

export default function Login() {
  const navigate = useNavigate();
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [totpCode, setTotpCode] = useState('');
  const [totpRequired, setTotpRequired] = useState(false);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  if (isAuthenticated()) {
    return <Navigate to="/" replace />;
  }

  async function handleSubmit(e) {
    e.preventDefault();
    setError('');
    setBusy(true);
    try {
      await login(username.trim(), password, totpRequired ? totpCode.trim() : undefined);
      navigate('/', { replace: true });
    } catch (err) {
      if (err instanceof TotpRequiredError) {
        // Первый шаг пройден — запрашиваем код второго фактора
        setTotpRequired(true);
        setError('');
      } else {
        setError(err.message || 'Не удалось выполнить вход');
      }
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="login-page">
      <form className="login-card card" onSubmit={handleSubmit}>
        <div className="login-logo">
          <div className="logo-mark logo-mark-lg">V</div>
        </div>
        <h1 className="login-title">Система анализа видимости</h1>
        <p className="login-subtitle">SEO / GEO / AEO — мониторинг и рекомендации</p>

        <label className="field">
          <span className="field-label">Имя пользователя</span>
          <input
            className="input"
            type="text"
            autoComplete="username"
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            required
            autoFocus
          />
        </label>

        <label className="field">
          <span className="field-label">Пароль</span>
          <input
            className="input"
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
            readOnly={totpRequired}
          />
        </label>

        {totpRequired && (
          <label className="field">
            <span className="field-label">Код подтверждения</span>
            <input
              className="input"
              type="text"
              inputMode="numeric"
              autoComplete="one-time-code"
              placeholder="6 цифр из приложения-аутентификатора"
              value={totpCode}
              onChange={(e) => setTotpCode(e.target.value)}
              required
              autoFocus
            />
          </label>
        )}

        {error && <div className="alert alert-error">{error}</div>}

        <button className="btn btn-primary btn-block" type="submit" disabled={busy}>
          {busy ? 'Вход…' : totpRequired ? 'Подтвердить' : 'Войти'}
        </button>
      </form>
    </div>
  );
}

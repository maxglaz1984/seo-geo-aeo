import { useEffect, useState, useCallback } from 'react';
import { useOutletContext } from 'react-router-dom';
import api, { fmtNum } from '../api';
import Loader from '../components/Loader';

const GA4_WARNING =
  'Использование Google Analytics 4 образует трансграничную передачу персональных данных ' +
  'и требует предварительного уведомления Роскомнадзора (152-ФЗ). ' +
  'Ответственность лежит на операторе персональных данных.';

export default function Settings() {
  const { project, projects, reloadProjects, user, reloadUser } = useOutletContext();

  // --- Создание проекта ---
  const [newProject, setNewProject] = useState({
    name: '',
    domain: '',
    region: '',
    engines: { yandex: true, google: true },
  });
  const [projectMsg, setProjectMsg] = useState('');
  const [projectErr, setProjectErr] = useState('');
  const [creating, setCreating] = useState(false);

  // --- Ключевые фразы ---
  const [keywords, setKeywords] = useState([]);
  const [keywordsTotal, setKeywordsTotal] = useState(0);
  const [kwLoading, setKwLoading] = useState(false);
  const [kwText, setKwText] = useState('');
  const [kwMsg, setKwMsg] = useState('');
  const [kwErr, setKwErr] = useState('');

  // --- Источники данных ---
  const [sources, setSources] = useState([]);
  const [sourcesLoading, setSourcesLoading] = useState(false);
  const [sourcesErr, setSourcesErr] = useState('');

  // --- Сбор данных ---
  const [collectMsg, setCollectMsg] = useState('');
  const [collecting, setCollecting] = useState(false);

  // --- Веса групп VVI и пороговое правило ---
  const [weights, setWeights] = useState(null);
  const [threshold, setThreshold] = useState('');
  const [maxDrop, setMaxDrop] = useState('');
  const [weightsMsg, setWeightsMsg] = useState('');
  const [weightsErr, setWeightsErr] = useState('');
  const [savingWeights, setSavingWeights] = useState(false);

  // --- Экспорт отчёта ---
  const [reportErr, setReportErr] = useState('');
  const [exporting, setExporting] = useState('');

  // --- Двухфакторная аутентификация ---
  const [totpSetup, setTotpSetup] = useState(null); // {secret, otpauth_uri}
  const [totpCode, setTotpCode] = useState('');
  const [totpMsg, setTotpMsg] = useState('');
  const [totpErr, setTotpErr] = useState('');
  const [totpBusy, setTotpBusy] = useState(false);

  const loadKeywords = useCallback(async () => {
    if (!project) return;
    setKwLoading(true);
    setKwErr('');
    try {
      const d = await api.get(`/projects/${project.id}/keywords?limit=500&offset=0`);
      setKeywords(d?.items || []);
      setKeywordsTotal(d?.total ?? (d?.items || []).length);
    } catch (e) {
      setKeywords([]);
      setKeywordsTotal(0);
      setKwErr(e.message);
    } finally {
      setKwLoading(false);
    }
  }, [project]);

  const loadSources = useCallback(async () => {
    if (!project) return;
    setSourcesLoading(true);
    setSourcesErr('');
    try {
      const d = await api.get(`/projects/${project.id}/sources`);
      setSources(Array.isArray(d) ? d : []);
    } catch (e) {
      setSources([]);
      setSourcesErr(e.message);
    } finally {
      setSourcesLoading(false);
    }
  }, [project]);

  useEffect(() => {
    loadKeywords();
    loadSources();
    setCollectMsg('');
    setKwMsg('');
    setWeightsMsg('');
    setWeightsErr('');
    if (project) {
      setWeights({ ...project.vvi_weights });
      setThreshold(String(project.vvi_threshold ?? ''));
      setMaxDrop(String(project.vvi_max_drop ?? ''));
    }
  }, [loadKeywords, loadSources, project]);

  // --- Обработчики: проекты ---
  async function handleCreateProject(e) {
    e.preventDefault();
    setProjectErr('');
    setProjectMsg('');
    const engines = Object.entries(newProject.engines)
      .filter(([, v]) => v)
      .map(([k]) => k);
    if (engines.length === 0) {
      setProjectErr('Выберите хотя бы одну поисковую систему.');
      return;
    }
    setCreating(true);
    try {
      await api.post('/projects', {
        name: newProject.name.trim(),
        domain: newProject.domain.trim(),
        region: newProject.region.trim(),
        engines,
      });
      setProjectMsg('Проект создан.');
      setNewProject({ name: '', domain: '', region: '', engines: { yandex: true, google: true } });
      await reloadProjects();
    } catch (err) {
      setProjectErr(err.message);
    } finally {
      setCreating(false);
    }
  }

  async function handleDeleteProject(p) {
    if (!window.confirm(`Удалить проект «${p.name}» (${p.domain})? Действие необратимо.`)) return;
    setProjectErr('');
    try {
      await api.del(`/projects/${p.id}`);
      await reloadProjects();
    } catch (err) {
      setProjectErr(err.message);
    }
  }

  // --- Обработчики: ключевые фразы ---
  async function handleAddKeywords() {
    if (!project) return;
    setKwErr('');
    setKwMsg('');
    const items = kwText
      .split('\n')
      .map((line) => line.trim())
      .filter(Boolean)
      .map((line) => {
        const [phrase, intent, priority] = line.split(';').map((s) => (s || '').trim());
        const item = { phrase };
        if (intent) item.intent = intent;
        const pr = Number(priority);
        if (priority && !Number.isNaN(pr)) item.priority = pr;
        return item;
      })
      .filter((it) => it.phrase);
    if (items.length === 0) {
      setKwErr('Добавьте хотя бы одну фразу (формат: фраза;интент;приоритет).');
      return;
    }
    try {
      await api.post(`/projects/${project.id}/keywords`, { items });
      setKwMsg(`Добавлено фраз: ${fmtNum(items.length)}.`);
      setKwText('');
      await loadKeywords();
    } catch (e) {
      setKwErr(e.message);
    }
  }

  async function handleDeleteKeyword(kid) {
    setKwErr('');
    try {
      await api.del(`/projects/${project.id}/keywords/${kid}`);
      setKeywords((prev) => prev.filter((k) => k.id !== kid));
      setKeywordsTotal((t) => Math.max(0, t - 1));
    } catch (e) {
      setKwErr(e.message);
    }
  }

  // --- Обработчики: источники ---
  async function handleToggleSource(src) {
    if (!project) return;
    setSourcesErr('');
    const enabled = !src.enabled;
    // Оптимистичное обновление
    setSources((prev) => prev.map((s) => (s.code === src.code ? { ...s, enabled } : s)));
    try {
      await api.patch(`/projects/${project.id}/sources/${src.code}`, { enabled });
    } catch (e) {
      setSources((prev) =>
        prev.map((s) => (s.code === src.code ? { ...s, enabled: src.enabled } : s))
      );
      setSourcesErr(e.message);
    }
  }

  // --- Обработчики: сбор ---
  async function handleCollect() {
    if (!project) return;
    setCollecting(true);
    setCollectMsg('');
    try {
      const d = await api.post(`/projects/${project.id}/collect`);
      setCollectMsg(
        'Внеплановый сбор запущен.' + (d?.task_id ? ` Идентификатор задачи: ${d.task_id}.` : '')
      );
    } catch (e) {
      setCollectMsg('Ошибка запуска сбора: ' + e.message);
    } finally {
      setCollecting(false);
    }
  }

  // --- Обработчики: веса групп VVI ---
  const weightsSum = weights
    ? Object.values(weights).reduce((s, v) => s + (Number(v) || 0), 0)
    : 0;

  function handleWeightChange(group, value) {
    setWeights((prev) => ({ ...prev, [group]: value === '' ? '' : Number(value) }));
    setWeightsMsg('');
  }

  async function handleSaveWeights(e) {
    e.preventDefault();
    setWeightsErr('');
    setWeightsMsg('');
    if (Math.abs(weightsSum - 1) > 1e-6) {
      setWeightsErr(`Сумма весов групп должна равняться 1 (сейчас ${fmtNum(weightsSum, 2)}).`);
      return;
    }
    setSavingWeights(true);
    try {
      await api.patch(`/projects/${project.id}`, {
        vvi_weights: weights,
        vvi_threshold: Number(threshold),
        vvi_max_drop: Number(maxDrop),
      });
      setWeightsMsg('Настройки индекса сохранены.');
      await reloadProjects();
    } catch (err) {
      setWeightsErr(err.message);
    } finally {
      setSavingWeights(false);
    }
  }

  async function handleExport(fmt) {
    if (!project) return;
    setReportErr('');
    setExporting(fmt);
    try {
      await api.download(`/projects/${project.id}/reports?fmt=${fmt}`);
    } catch (err) {
      setReportErr(err.message);
    } finally {
      setExporting('');
    }
  }

  // --- Обработчики: двухфакторная аутентификация ---
  async function handleTotpSetup() {
    setTotpErr('');
    setTotpMsg('');
    setTotpBusy(true);
    try {
      const d = await api.post('/auth/2fa/setup');
      setTotpSetup(d);
    } catch (err) {
      setTotpErr(err.message);
    } finally {
      setTotpBusy(false);
    }
  }

  async function handleTotpConfirm(e) {
    e.preventDefault();
    setTotpErr('');
    setTotpBusy(true);
    try {
      await api.post('/auth/2fa/confirm', { code: totpCode.trim() });
      setTotpSetup(null);
      setTotpCode('');
      setTotpMsg('Двухфакторная аутентификация подключена.');
      await reloadUser();
    } catch (err) {
      setTotpErr(err.message);
    } finally {
      setTotpBusy(false);
    }
  }

  async function handleTotpDisable() {
    const password = window.prompt('Для отключения второго фактора введите пароль:');
    if (!password) return;
    setTotpErr('');
    setTotpMsg('');
    setTotpBusy(true);
    try {
      await api.post('/auth/2fa/disable', { password });
      setTotpMsg('Двухфакторная аутентификация отключена.');
      await reloadUser();
    } catch (err) {
      setTotpErr(err.message);
    } finally {
      setTotpBusy(false);
    }
  }

  const GROUP_LABELS = {
    seo: 'SEO — классическая оптимизация',
    tech: 'Техническое здоровье',
    geo: 'GEO — локальное присутствие',
    aeo: 'AEO — присутствие в ИИ-ответах',
  };

  return (
    <div className="page">
      <h1 className="page-title">Настройки</h1>
      <p className="page-subtitle">
        Проекты, ключевые фразы, источники данных, настройка индекса и экспорт отчётов
      </p>

      {/* ===== Проекты ===== */}
      <div className="card settings-card">
        <h2 className="card-title">Проекты</h2>

        {projects.length === 0 ? (
          <div className="empty-state">Проектов пока нет — создайте первый ниже.</div>
        ) : (
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Название</th>
                  <th>Домен</th>
                  <th>Регион</th>
                  <th>Поисковые системы</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                {projects.map((p) => (
                  <tr key={p.id} className={project?.id === p.id ? 'row-selected' : ''}>
                    <td>{p.name}</td>
                    <td>{p.domain}</td>
                    <td>{p.region || '—'}</td>
                    <td>
                      {(p.engines || [])
                        .map((e) => (e === 'yandex' ? 'Яндекс' : e === 'google' ? 'Google' : e))
                        .join(', ') || '—'}
                    </td>
                    <td className="num">
                      <button className="btn btn-danger btn-sm" onClick={() => handleDeleteProject(p)}>
                        Удалить
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        <h3 className="section-subtitle">Создать проект</h3>
        <form className="project-form" onSubmit={handleCreateProject}>
          <label className="field">
            <span className="field-label">Название</span>
            <input
              className="input"
              value={newProject.name}
              onChange={(e) => setNewProject({ ...newProject, name: e.target.value })}
              placeholder="Мой сайт"
              required
            />
          </label>
          <label className="field">
            <span className="field-label">Домен</span>
            <input
              className="input"
              value={newProject.domain}
              onChange={(e) => setNewProject({ ...newProject, domain: e.target.value })}
              placeholder="example.ru"
              required
            />
          </label>
          <label className="field">
            <span className="field-label">Регион</span>
            <input
              className="input"
              value={newProject.region}
              onChange={(e) => setNewProject({ ...newProject, region: e.target.value })}
              placeholder="Москва"
            />
          </label>
          <div className="field">
            <span className="field-label">Поисковые системы</span>
            <div className="checkbox-row">
              <label className="checkbox">
                <input
                  type="checkbox"
                  checked={newProject.engines.yandex}
                  onChange={(e) =>
                    setNewProject({
                      ...newProject,
                      engines: { ...newProject.engines, yandex: e.target.checked },
                    })
                  }
                />
                Яндекс
              </label>
              <label className="checkbox">
                <input
                  type="checkbox"
                  checked={newProject.engines.google}
                  onChange={(e) =>
                    setNewProject({
                      ...newProject,
                      engines: { ...newProject.engines, google: e.target.checked },
                    })
                  }
                />
                Google
              </label>
            </div>
          </div>
          <div className="field field-submit">
            <button className="btn btn-primary" type="submit" disabled={creating}>
              {creating ? 'Создание…' : 'Создать проект'}
            </button>
          </div>
        </form>
        {projectMsg && <div className="alert alert-success">{projectMsg}</div>}
        {projectErr && <div className="alert alert-error">{projectErr}</div>}
      </div>

      {/* ===== Ключевые фразы ===== */}
      <div className="card settings-card">
        <h2 className="card-title">
          Ключевые фразы {project ? `— ${project.name}` : ''}
          {keywordsTotal > 0 && <span className="count-badge">{fmtNum(keywordsTotal)}</span>}
        </h2>

        {!project ? (
          <div className="empty-state">Сначала создайте и выберите проект.</div>
        ) : (
          <>
            <p className="hint-text">
              Массовое добавление: по одной фразе на строку в формате{' '}
              <code>фраза;интент;приоритет</code> (интент и приоритет необязательны). Пример:{' '}
              <code>купить лазерный детектор;commercial;1</code>
            </p>
            <textarea
              className="textarea"
              rows={5}
              value={kwText}
              onChange={(e) => setKwText(e.target.value)}
              placeholder={'купить лазерный детектор;commercial;1\nлазерный детектор принцип работы;informational;2'}
            />
            <div className="form-actions">
              <button className="btn btn-primary" onClick={handleAddKeywords}>
                Добавить фразы
              </button>
            </div>
            {kwMsg && <div className="alert alert-success">{kwMsg}</div>}
            {kwErr && <div className="alert alert-error">{kwErr}</div>}

            {kwLoading ? (
              <Loader />
            ) : keywords.length === 0 ? (
              <div className="empty-state">Фраз пока нет.</div>
            ) : (
              <div className="table-wrap">
                <table className="table">
                  <thead>
                    <tr>
                      <th>Фраза</th>
                      <th>Интент</th>
                      <th className="num">Приоритет</th>
                      <th>ИИ-мониторинг</th>
                      <th></th>
                    </tr>
                  </thead>
                  <tbody>
                    {keywords.map((k) => (
                      <tr key={k.id}>
                        <td>{k.phrase}</td>
                        <td>{k.intent || '—'}</td>
                        <td className="num">{k.priority != null ? fmtNum(k.priority) : '—'}</td>
                        <td>
                          {k.ai_monitor ? (
                            <span className="badge badge-green">да</span>
                          ) : (
                            <span className="badge badge-gray">нет</span>
                          )}
                        </td>
                        <td className="num">
                          <button
                            className="btn btn-danger btn-sm"
                            onClick={() => handleDeleteKeyword(k.id)}
                          >
                            Удалить
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </>
        )}
      </div>

      {/* ===== Источники данных ===== */}
      <div className="card settings-card">
        <h2 className="card-title">Источники данных</h2>
        {!project ? (
          <div className="empty-state">Сначала создайте и выберите проект.</div>
        ) : sourcesLoading ? (
          <Loader />
        ) : sources.length === 0 ? (
          <div className="empty-state">Список коннекторов недоступен.</div>
        ) : (
          <ul className="source-list">
            {sources.map((src) => (
              <li key={src.code} className="source-item">
                <div className="source-row">
                  <div className="source-info">
                    <span className="source-name">{src.name}</span>
                    <span className="source-code">{src.code}</span>
                    {src.optional && <span className="badge badge-gray">опционально</span>}
                  </div>
                  <label className="switch">
                    <input
                      type="checkbox"
                      checked={Boolean(src.enabled)}
                      onChange={() => handleToggleSource(src)}
                    />
                    <span className="slider" />
                  </label>
                </div>
                {src.code === 'ga4' && src.enabled && (
                  <div className="alert alert-warning">{src.warning || GA4_WARNING}</div>
                )}
                {src.code !== 'ga4' && src.enabled && src.warning && (
                  <div className="alert alert-warning">{src.warning}</div>
                )}
              </li>
            ))}
          </ul>
        )}
        {sourcesErr && <div className="alert alert-error">{sourcesErr}</div>}
      </div>

      {/* ===== Сбор данных ===== */}
      <div className="card settings-card">
        <h2 className="card-title">Сбор данных</h2>
        {!project ? (
          <div className="empty-state">Сначала создайте и выберите проект.</div>
        ) : (
          <>
            <p className="hint-text">
              Плановый сбор выполняется автоматически по расписанию. Кнопка ниже запускает
              внеплановый сбор данных по всем включённым источникам.
            </p>
            <button className="btn btn-primary" onClick={handleCollect} disabled={collecting}>
              {collecting ? 'Запуск…' : 'Запустить внеплановый сбор'}
            </button>
            {collectMsg && (
              <div
                className={
                  collectMsg.startsWith('Ошибка') ? 'alert alert-error' : 'alert alert-success'
                }
              >
                {collectMsg}
              </div>
            )}
          </>
        )}
      </div>

      {/* ===== Веса групп индекса VVI ===== */}
      <div className="card settings-card">
        <h2 className="card-title">Веса групп индекса VVI</h2>
        {!project || !weights ? (
          <div className="empty-state">Сначала создайте и выберите проект.</div>
        ) : (
          <form onSubmit={handleSaveWeights}>
            <p className="hint-text">
              Веса групп Wg задают приоритеты продвижения: для интернет-магазина федерального
              масштаба повышают вес SEO-группы, для локального бизнеса — GEO-группы. Сумма весов
              должна равняться 1. Веса показателей внутри групп заданы методически и равномерны.
            </p>
            <div className="weights-grid">
              {['seo', 'tech', 'geo', 'aeo'].map((g) => (
                <label className="field" key={g}>
                  <span className="field-label">{GROUP_LABELS[g]}</span>
                  <input
                    className="input"
                    type="number"
                    min="0"
                    max="1"
                    step="0.05"
                    value={weights[g] ?? ''}
                    onChange={(e) => handleWeightChange(g, e.target.value)}
                  />
                </label>
              ))}
            </div>
            <div className={'weights-sum ' + (Math.abs(weightsSum - 1) > 1e-6 ? 'invalid' : 'valid')}>
              Сумма весов: {fmtNum(weightsSum, 2)} {Math.abs(weightsSum - 1) > 1e-6 ? '(должна быть 1)' : '✓'}
            </div>

            <p className="hint-text" style={{ marginTop: '16px' }}>
              Пороговое правило управления по отклонению: рекомендации формируются, если индекс
              опускается ниже порога V* или снижается за период больше, чем на δ.
            </p>
            <div className="weights-grid">
              <label className="field">
                <span className="field-label">Порог V* (0–100)</span>
                <input
                  className="input"
                  type="number"
                  min="0"
                  max="100"
                  step="1"
                  value={threshold}
                  onChange={(e) => setThreshold(e.target.value)}
                />
              </label>
              <label className="field">
                <span className="field-label">Допустимое снижение δ</span>
                <input
                  className="input"
                  type="number"
                  min="0"
                  step="0.5"
                  value={maxDrop}
                  onChange={(e) => setMaxDrop(e.target.value)}
                />
              </label>
            </div>

            <div className="form-actions">
              <button className="btn btn-primary" type="submit" disabled={savingWeights}>
                {savingWeights ? 'Сохранение…' : 'Сохранить настройки индекса'}
              </button>
            </div>
            {weightsMsg && <div className="alert alert-success">{weightsMsg}</div>}
            {weightsErr && <div className="alert alert-error">{weightsErr}</div>}
          </form>
        )}
      </div>

      {/* ===== Двухфакторная аутентификация ===== */}
      <div className="card settings-card">
        <h2 className="card-title">Двухфакторная аутентификация (TOTP)</h2>
        {user?.totp_enabled ? (
          <>
            <div className="alert alert-success">
              Второй фактор подключён — при входе запрашивается код из приложения-аутентификатора.
            </div>
            <div className="form-actions">
              <button className="btn btn-secondary" onClick={handleTotpDisable} disabled={totpBusy}>
                Отключить
              </button>
            </div>
          </>
        ) : totpSetup ? (
          <form onSubmit={handleTotpConfirm}>
            <p className="hint-text">
              Добавьте ключ в приложение-аутентификатор (Google Authenticator, Яндекс.Ключ и др.),
              введя его вручную, затем подтвердите шестизначным кодом.
            </p>
            <div className="totp-secret">
              <span className="field-label">Секретный ключ (base32):</span>
              <code className="totp-key">{totpSetup.secret}</code>
            </div>
            <label className="field" style={{ maxWidth: '260px' }}>
              <span className="field-label">Код подтверждения</span>
              <input
                className="input"
                type="text"
                inputMode="numeric"
                placeholder="6 цифр"
                value={totpCode}
                onChange={(e) => setTotpCode(e.target.value)}
                required
                autoFocus
              />
            </label>
            <div className="form-actions">
              <button className="btn btn-primary" type="submit" disabled={totpBusy}>
                {totpBusy ? 'Проверка…' : 'Подтвердить и включить'}
              </button>
              <button className="btn btn-secondary" type="button" onClick={() => setTotpSetup(null)}>
                Отмена
              </button>
            </div>
          </form>
        ) : (
          <>
            <p className="hint-text">
              Второй фактор защищает учётную запись даже при компрометации пароля: при входе
              дополнительно запрашивается одноразовый код из приложения-аутентификатора.
            </p>
            <div className="form-actions">
              <button className="btn btn-primary" onClick={handleTotpSetup} disabled={totpBusy}>
                {totpBusy ? 'Подготовка…' : 'Подключить'}
              </button>
            </div>
          </>
        )}
        {totpMsg && <div className="alert alert-success">{totpMsg}</div>}
        {totpErr && <div className="alert alert-error">{totpErr}</div>}
      </div>

      {/* ===== Экспорт отчёта ===== */}
      <div className="card settings-card">
        <h2 className="card-title">Экспорт отчёта</h2>
        {!project ? (
          <div className="empty-state">Сначала создайте и выберите проект.</div>
        ) : (
          <>
            <p className="hint-text">
              Отчёт о видимости сводит текущее состояние проекта: индекс VVI и его группы, ключевые
              показатели, присутствие в ИИ-ответах и приоритезированные рекомендации.
            </p>
            <div className="form-actions">
              <button
                className="btn btn-secondary"
                onClick={() => handleExport('pdf')}
                disabled={Boolean(exporting)}
              >
                {exporting === 'pdf' ? 'Формирование…' : 'Скачать PDF'}
              </button>
              <button
                className="btn btn-secondary"
                onClick={() => handleExport('xlsx')}
                disabled={Boolean(exporting)}
              >
                {exporting === 'xlsx' ? 'Формирование…' : 'Скачать XLSX'}
              </button>
            </div>
            {reportErr && <div className="alert alert-error">{reportErr}</div>}
          </>
        )}
      </div>
    </div>
  );
}

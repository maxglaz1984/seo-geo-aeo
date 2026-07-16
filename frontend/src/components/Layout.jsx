import { useEffect, useState, useCallback } from 'react';
import { NavLink, Outlet, useNavigate } from 'react-router-dom';
import api from '../api';
import { logout } from '../auth';

const NAV_ITEMS = [
  { to: '/', label: 'Сводный дашборд', end: true },
  { to: '/positions', label: 'Мониторинг позиций' },
  { to: '/ai-answers', label: 'ИИ-ответы (AEO)' },
  { to: '/web-vitals', label: 'Core Web Vitals' },
  { to: '/recommendations', label: 'Рекомендации' },
  { to: '/settings', label: 'Настройки' },
];

const PROJECT_KEY = 'sga_project_id';

export default function Layout() {
  const navigate = useNavigate();
  const [user, setUser] = useState(null);
  const [projects, setProjects] = useState([]);
  const [projectId, setProjectId] = useState(localStorage.getItem(PROJECT_KEY) || '');
  const [loaded, setLoaded] = useState(false);

  const reloadProjects = useCallback(async () => {
    try {
      const list = await api.get('/projects');
      setProjects(list || []);
      return list || [];
    } catch (e) {
      setProjects([]);
      return [];
    }
  }, []);

  const reloadUser = useCallback(async () => {
    const me = await api.get('/auth/me').catch(() => null);
    if (me) setUser(me);
    return me;
  }, []);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const [me, list] = await Promise.all([
          api.get('/auth/me').catch(() => null),
          api.get('/projects').catch(() => []),
        ]);
        if (cancelled) return;
        setUser(me);
        setProjects(list || []);
      } finally {
        if (!cancelled) setLoaded(true);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  // Если выбранный проект отсутствует в списке — выбираем первый
  useEffect(() => {
    if (!loaded) return;
    if (projects.length === 0) {
      if (projectId) selectProject('');
      return;
    }
    const exists = projects.some((p) => String(p.id) === String(projectId));
    if (!exists) {
      selectProject(String(projects[0].id));
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [projects, loaded]);

  function selectProject(id) {
    setProjectId(id);
    if (id) localStorage.setItem(PROJECT_KEY, id);
    else localStorage.removeItem(PROJECT_KEY);
  }

  function handleLogout() {
    logout();
    navigate('/login', { replace: true });
  }

  const project = projects.find((p) => String(p.id) === String(projectId)) || null;

  return (
    <div className="layout">
      <aside className="sidebar">
        <div className="sidebar-logo">
          <div className="logo-mark">V</div>
          <div>
            <div className="logo-title">Видимость</div>
            <div className="logo-subtitle">SEO / GEO / AEO</div>
          </div>
        </div>
        <nav className="sidebar-nav">
          {NAV_ITEMS.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.end}
              className={({ isActive }) => 'nav-link' + (isActive ? ' active' : '')}
            >
              {item.label}
            </NavLink>
          ))}
        </nav>
      </aside>

      <div className="main-area">
        <header className="topbar">
          <div className="topbar-left">
            <label className="project-select-label" htmlFor="project-select">
              Проект:
            </label>
            <select
              id="project-select"
              className="select project-select"
              value={projectId}
              onChange={(e) => selectProject(e.target.value)}
              disabled={projects.length === 0}
            >
              {projects.length === 0 && <option value="">Нет проектов</option>}
              {projects.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name} ({p.domain})
                </option>
              ))}
            </select>
          </div>
          <div className="topbar-right">
            <div className="user-info">
              <div className="user-avatar">
                {(user?.full_name || user?.username || '?').slice(0, 1).toUpperCase()}
              </div>
              <div className="user-meta">
                <span className="user-name">{user?.full_name || user?.username || 'Пользователь'}</span>
                <span className="user-role">{user?.role === 'admin' ? 'Администратор' : user?.role || ''}</span>
              </div>
            </div>
            <button className="btn btn-ghost" onClick={handleLogout}>
              Выйти
            </button>
          </div>
        </header>

        <main className="content">
          <Outlet context={{ project, projects, reloadProjects, user, reloadUser }} />
        </main>
      </div>
    </div>
  );
}

import { useEffect, useState } from 'react';
import { Link, useOutletContext } from 'react-router-dom';
import api, { fmtNum, fmtDate } from '../api';
import Loader from '../components/Loader';

const GROUP_LABELS = {
  seo: 'SEO',
  tech: 'Тех',
  geo: 'GEO',
  aeo: 'AEO',
};

const STATUS_LABELS = {
  new: 'Новая',
  in_progress: 'В работе',
  done: 'Выполнена',
  dismissed: 'Отклонена',
};

const STATUS_CLASSES = {
  new: 'badge badge-blue',
  in_progress: 'badge badge-yellow',
  done: 'badge badge-green',
  dismissed: 'badge badge-gray',
};

const STATUS_ACTIONS = {
  new: [
    { status: 'in_progress', label: 'Взять в работу' },
    { status: 'dismissed', label: 'Отклонить' },
  ],
  in_progress: [
    { status: 'done', label: 'Выполнена' },
    { status: 'dismissed', label: 'Отклонить' },
  ],
  done: [{ status: 'in_progress', label: 'Вернуть в работу' }],
  dismissed: [{ status: 'new', label: 'Восстановить' }],
};

export default function Recommendations() {
  const { project } = useOutletContext();
  const [group, setGroup] = useState('');
  const [status, setStatus] = useState('');
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [patching, setPatching] = useState(null);

  useEffect(() => {
    if (!project) return;
    let cancelled = false;
    setLoading(true);
    setError('');
    const params = new URLSearchParams();
    if (status) params.set('status', status);
    if (group) params.set('group', group);
    const qs = params.toString();
    api
      .get(`/projects/${project.id}/recommendations` + (qs ? '?' + qs : ''))
      .then((d) => {
        if (!cancelled) setItems(Array.isArray(d) ? d : []);
      })
      .catch((e) => {
        if (!cancelled) {
          setItems([]);
          setError(e.message);
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [project, group, status]);

  async function changeStatus(rec, newStatus) {
    setPatching(rec.id);
    try {
      await api.patch(`/recommendations/${rec.id}`, { status: newStatus });
      setItems((prev) =>
        prev.map((r) => (r.id === rec.id ? { ...r, status: newStatus } : r))
      );
    } catch (e) {
      setError(e.message);
    } finally {
      setPatching(null);
    }
  }

  if (!project) {
    return (
      <div className="page">
        <h1 className="page-title">Рекомендации</h1>
        <div className="empty-state card">
          Проект не выбран. Создайте проект в разделе <Link to="/settings">Настройки</Link>.
        </div>
      </div>
    );
  }

  return (
    <div className="page">
      <h1 className="page-title">Рекомендации</h1>
      <p className="page-subtitle">
        Автоматически сформированные рекомендации по повышению видимости {project.domain}
      </p>

      <div className="filters card">
        <label className="filter">
          <span className="field-label">Группа</span>
          <select className="select" value={group} onChange={(e) => setGroup(e.target.value)}>
            <option value="">Все группы</option>
            <option value="seo">SEO</option>
            <option value="tech">Техническое здоровье</option>
            <option value="geo">GEO</option>
            <option value="aeo">AEO</option>
          </select>
        </label>
        <label className="filter">
          <span className="field-label">Статус</span>
          <select className="select" value={status} onChange={(e) => setStatus(e.target.value)}>
            <option value="">Все статусы</option>
            <option value="new">Новая</option>
            <option value="in_progress">В работе</option>
            <option value="done">Выполнена</option>
            <option value="dismissed">Отклонена</option>
          </select>
        </label>
      </div>

      {error && <div className="alert alert-error">{error}</div>}

      {loading ? (
        <Loader />
      ) : items.length === 0 ? (
        <div className="empty-state card">
          Нет данных за период. Запустите сбор в <Link to="/settings">Настройках</Link>.
        </div>
      ) : (
        <div className="rec-list">
          {items.map((rec) => (
            <div className="card rec-card" key={rec.id}>
              <div className="rec-head">
                <span className="priority-badge" title="Приоритет">
                  {fmtNum(rec.priority, 2)}
                </span>
                <span className={'tag tag-' + (rec.group || 'seo')}>
                  {GROUP_LABELS[rec.group] || rec.group}
                </span>
                <h2 className="rec-title">{rec.title}</h2>
                <span className={STATUS_CLASSES[rec.status] || 'badge badge-gray'}>
                  {STATUS_LABELS[rec.status] || rec.status}
                </span>
              </div>

              {rec.description && <p className="rec-description">{rec.description}</p>}

              <div className="rec-meta">
                {rec.metric_code && (
                  <span className="rec-meta-item">
                    Показатель: <b>{rec.metric_code}</b>
                    {rec.fact_value != null && rec.target_value != null && (
                      <>
                        {' '}
                        — факт {fmtNum(rec.fact_value, 2)}, цель {fmtNum(rec.target_value, 2)}
                      </>
                    )}
                  </span>
                )}
                {rec.expected_effect != null && (
                  <span className="rec-meta-item">
                    Ожидаемый эффект: <b>{fmtNum(rec.expected_effect, 1)}</b>
                  </span>
                )}
                {rec.effort != null && (
                  <span className="rec-meta-item">
                    Трудоёмкость: <b>{fmtNum(rec.effort, 1)}</b>
                  </span>
                )}
                {rec.confidence != null && (
                  <span className="rec-meta-item">
                    Уверенность: <b>{fmtNum(rec.confidence * 100, 0)} %</b>
                  </span>
                )}
                {rec.created_at && (
                  <span className="rec-meta-item">Создана: {fmtDate(rec.created_at)}</span>
                )}
              </div>

              <div className="rec-actions">
                {(STATUS_ACTIONS[rec.status] || []).map((action) => (
                  <button
                    key={action.status}
                    className="btn btn-secondary btn-sm"
                    disabled={patching === rec.id}
                    onClick={() => changeStatus(rec, action.status)}
                  >
                    {action.label}
                  </button>
                ))}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

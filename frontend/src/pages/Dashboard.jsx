import { useEffect, useState } from 'react';
import { Link, useOutletContext } from 'react-router-dom';
import {
  ResponsiveContainer,
  ComposedChart,
  Line,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ReferenceLine,
} from 'recharts';
import api, { fmtNum, fmtDate, fmtDateTime } from '../api';
import KpiTile from '../components/KpiTile';
import Loader from '../components/Loader';

const GROUP_LABELS = {
  seo: 'SEO',
  tech: 'Техническое здоровье',
  geo: 'GEO',
  aeo: 'AEO',
};

const GROUP_COLORS = {
  seo: '#3b6ef5',
  tech: '#8b5cf6',
  geo: '#0ea5a4',
  aeo: '#f59e0b',
};

const LEVEL_CLASS = {
  info: 'dot dot-blue',
  warning: 'dot dot-yellow',
  error: 'dot dot-red',
  critical: 'dot dot-red',
};

export default function Dashboard() {
  const { project } = useOutletContext();
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    if (!project) return;
    let cancelled = false;
    setLoading(true);
    setError('');
    api
      .get(`/projects/${project.id}/dashboard`)
      .then((d) => {
        if (!cancelled) setData(d);
      })
      .catch((e) => {
        if (!cancelled) {
          setData(null);
          setError(e.message);
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [project]);

  if (!project) {
    return (
      <div className="page">
        <h1 className="page-title">Сводный дашборд видимости</h1>
        <div className="empty-state card">
          Проект не выбран. Создайте проект в разделе <Link to="/settings">Настройки</Link>.
        </div>
      </div>
    );
  }

  if (loading) return <Loader />;

  if (error) {
    return (
      <div className="page">
        <h1 className="page-title">Сводный дашборд видимости</h1>
        <div className="alert alert-error">{error}</div>
      </div>
    );
  }

  const vvi = data?.vvi || null;
  const current = vvi?.current || null;
  const series = vvi?.series || [];
  const groups = current?.groups || null;
  const quality = vvi?.quality || null;
  const notifications = data?.notifications || [];
  const topRecs = data?.top_recommendations || [];
  const hasAny =
    current || series.length > 0 || notifications.length > 0 || topRecs.length > 0;

  if (!data || !hasAny) {
    return (
      <div className="page">
        <h1 className="page-title">Сводный дашборд видимости</h1>
        <div className="empty-state card">
          Нет данных за период. Запустите сбор в{' '}
          <Link to="/settings">Настройках</Link>.
        </div>
      </div>
    );
  }

  return (
    <div className="page">
      <h1 className="page-title">Сводный дашборд видимости</h1>
      <p className="page-subtitle">
        Проект: {project.name} ({project.domain})
      </p>

      {quality && !quality.reliable && (
        <div className="alert alert-warning">
          Индекс помечен признаком «неполные данные»: недостаточно показателей по
          группам{' '}
          {quality.incomplete_groups
            .map((g) => GROUP_LABELS[g] || g)
            .join(', ')}
          . Сигналы и рекомендации не формируются до восполнения данных.
        </div>
      )}
      {quality?.cross_check && (
        <div className="alert alert-warning">{quality.cross_check}</div>
      )}

      <div className="kpi-grid">
        <KpiTile
          title="Индекс VVI"
          value={current?.vvi}
          digits={1}
          delta={current?.delta_month}
          deltaLabel="за месяц"
          hint="Интегральный индекс видимости, 0–100"
        />
        <KpiTile
          title="Запросов в ТОП-10"
          value={data?.top10_count?.value}
          delta={data?.top10_count?.delta}
        />
        <KpiTile
          title="Средняя позиция"
          value={data?.avg_position?.value}
          digits={1}
          delta={data?.avg_position?.delta}
          invertDelta
        />
        <KpiTile
          title="Присутствие в ИИ-ответах"
          value={data?.ai_presence?.value}
          unit="%"
          digits={1}
          delta={data?.ai_presence?.delta}
        />
      </div>

      <div className="card chart-card">
        <h2 className="card-title">Динамика VVI и органического трафика</h2>
        {series.length === 0 ? (
          <div className="empty-state">
            Нет данных за период. Запустите сбор в <Link to="/settings">Настройках</Link>.
          </div>
        ) : (
          <ResponsiveContainer width="100%" height={320}>
            <ComposedChart data={series} margin={{ top: 10, right: 20, bottom: 0, left: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="var(--chart-grid)" />
              <XAxis
                dataKey="date"
                tickFormatter={fmtDate}
                tick={{ fontSize: 12 }}
                minTickGap={30}
              />
              <YAxis
                yAxisId="vvi"
                domain={[0, 100]}
                tick={{ fontSize: 12 }}
                label={{ value: 'VVI', angle: -90, position: 'insideLeft', fontSize: 12 }}
              />
              <YAxis
                yAxisId="traffic"
                orientation="right"
                tick={{ fontSize: 12 }}
                tickFormatter={(v) => fmtNum(v)}
              />
              <Tooltip
                labelFormatter={fmtDate}
                formatter={(value, name) => [
                  fmtNum(value, 1),
                  name === 'vvi' ? 'Индекс VVI' : 'Органический трафик',
                ]}
              />
              <Legend
                formatter={(name) =>
                  name === 'vvi' ? 'Индекс VVI' : 'Органический трафик'
                }
              />
              <Bar
                yAxisId="traffic"
                dataKey="organic_traffic"
                name="organic_traffic"
                fill="#a5c0fb"
                radius={[4, 4, 0, 0]}
                barSize={14}
              />
              <Line
                yAxisId="vvi"
                type="monotone"
                dataKey="vvi"
                name="vvi"
                stroke="#3b6ef5"
                strokeWidth={2.5}
                dot={false}
              />
              {vvi?.implementation_date && (
                <ReferenceLine
                  yAxisId="vvi"
                  x={vvi.implementation_date}
                  stroke="#ef4444"
                  strokeDasharray="6 4"
                  label={{ value: 'внедрение', position: 'top', fill: '#ef4444', fontSize: 12 }}
                />
              )}
            </ComposedChart>
          </ResponsiveContainer>
        )}
      </div>

      <div className="dashboard-row">
        <div className="card">
          <h2 className="card-title">Покрытие по парадигмам</h2>
          {groups ? (
            <div className="paradigm-list">
              {['seo', 'tech', 'geo', 'aeo'].map((key) => {
                const val = Number(groups[key] ?? 0);
                return (
                  <div className="paradigm-row" key={key}>
                    <span className="paradigm-label">{GROUP_LABELS[key]}</span>
                    <div className="progress">
                      <div
                        className="progress-fill"
                        style={{
                          width: Math.max(0, Math.min(100, val)) + '%',
                          background: GROUP_COLORS[key],
                        }}
                      />
                    </div>
                    <span className="paradigm-value">{fmtNum(val, 1)}</span>
                  </div>
                );
              })}
            </div>
          ) : (
            <div className="empty-state">Нет данных за период.</div>
          )}
        </div>

        <KpiTile
          title="Прогноз VVI на 4 недели"
          value={vvi?.forecast_4w}
          digits={1}
          delta={
            vvi?.forecast_4w != null && current?.vvi != null
              ? vvi.forecast_4w - current.vvi
              : null
          }
          deltaLabel="к текущему"
          hint="Прогноз построен по модели временных рядов"
        />
      </div>

      <div className="dashboard-row">
        <div className="card">
          <h2 className="card-title">Уведомления</h2>
          {notifications.length === 0 ? (
            <div className="empty-state">Новых уведомлений нет.</div>
          ) : (
            <ul className="notification-list">
              {notifications.map((n) => (
                <li key={n.id} className="notification-item">
                  <span className={LEVEL_CLASS[n.level] || 'dot dot-gray'} />
                  <div>
                    <div className="notification-message">{n.message}</div>
                    <div className="notification-date">{fmtDateTime(n.created_at)}</div>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className="card">
          <h2 className="card-title">Топ-5 рекомендаций</h2>
          {topRecs.length === 0 ? (
            <div className="empty-state">Рекомендаций пока нет.</div>
          ) : (
            <ul className="top-recs-list">
              {topRecs.slice(0, 5).map((r) => (
                <li key={r.id} className="top-rec-item">
                  <span className="priority-badge">{fmtNum(r.priority, 2)}</span>
                  <span className={'tag tag-' + (r.group || 'seo')}>
                    {GROUP_LABELS[r.group] || r.group}
                  </span>
                  <span className="top-rec-title">{r.title}</span>
                </li>
              ))}
            </ul>
          )}
          <div className="card-footer">
            <Link to="/recommendations" className="link">
              Все рекомендации →
            </Link>
          </div>
        </div>
      </div>
    </div>
  );
}

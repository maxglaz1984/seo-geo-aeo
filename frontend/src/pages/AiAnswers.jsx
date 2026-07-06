import { useEffect, useState } from 'react';
import { Link, useOutletContext } from 'react-router-dom';
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  PieChart,
  Pie,
  Cell,
  Legend,
} from 'recharts';
import api, { fmtNum, fmtDate } from '../api';
import KpiTile from '../components/KpiTile';
import Loader from '../components/Loader';

const ENGINE_NAMES = {
  google_aio: 'Google AI Overviews',
  yandex_neuro: 'Яндекс Нейро',
  alice: 'Алиса',
};

const TYPE_NAMES = {
  direct_link: 'Прямая ссылка',
  link: 'Прямая ссылка',
  brand_mention: 'Упоминание бренда',
  mention: 'Упоминание бренда',
  text_quote: 'Цитата текста',
  quote: 'Цитата текста',
};

const PIE_COLORS = ['#3b6ef5', '#f59e0b', '#0ea5a4', '#8b5cf6', '#ef4444'];

const PERIODS = [
  { value: 30, label: '30 дней' },
  { value: 90, label: '90 дней' },
  { value: 180, label: '180 дней' },
];

function engineName(code) {
  return ENGINE_NAMES[code] || code || '—';
}

function typeName(code) {
  return TYPE_NAMES[code] || code || '—';
}

function YesNo({ value }) {
  return value ? (
    <span className="badge badge-green">да</span>
  ) : (
    <span className="badge badge-gray">нет</span>
  );
}

export default function AiAnswers() {
  const { project } = useOutletContext();
  const [period, setPeriod] = useState(30);
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    if (!project) return;
    let cancelled = false;
    setLoading(true);
    setError('');
    api
      .get(`/projects/${project.id}/ai-answers/summary?period_days=${period}`)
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
  }, [project, period]);

  if (!project) {
    return (
      <div className="page">
        <h1 className="page-title">Мониторинг ИИ-ответов (AEO)</h1>
        <div className="empty-state card">
          Проект не выбран. Создайте проект в разделе <Link to="/settings">Настройки</Link>.
        </div>
      </div>
    );
  }

  const byEngine = (data?.by_engine || []).map((r) => ({
    ...r,
    name: engineName(r.engine),
  }));
  const byType = (data?.by_type || []).map((r) => ({
    ...r,
    name: typeName(r.type),
  }));
  const items = data?.items || [];
  const isEmpty =
    !data ||
    ((data.queries_with_ai == null || data.queries_with_ai === 0) &&
      items.length === 0 &&
      byEngine.length === 0);

  return (
    <div className="page">
      <h1 className="page-title">Мониторинг ИИ-ответов (AEO)</h1>
      <p className="page-subtitle">
        Присутствие домена {project.domain} в генеративных ответах поисковых систем
      </p>

      <div className="filters card">
        <label className="filter">
          <span className="field-label">Период</span>
          <select
            className="select"
            value={period}
            onChange={(e) => setPeriod(Number(e.target.value))}
          >
            {PERIODS.map((p) => (
              <option key={p.value} value={p.value}>
                {p.label}
              </option>
            ))}
          </select>
        </label>
      </div>

      {loading ? (
        <Loader />
      ) : error ? (
        <div className="alert alert-error">{error}</div>
      ) : isEmpty ? (
        <div className="empty-state card">
          Нет данных за период. Запустите сбор в <Link to="/settings">Настройках</Link>.
        </div>
      ) : (
        <>
          <div className="kpi-grid">
            <KpiTile title="Запросов с ИИ-блоком" value={data.queries_with_ai} hint="Шаг 1 воронки" />
            <KpiTile title="Домен процитирован" value={data.domain_cited} hint="Шаг 2 воронки" />
            <KpiTile
              title="Доля цитирования"
              value={data.citation_share}
              unit="%"
              digits={1}
              hint="Домен процитирован / запросов с ИИ-блоком"
            />
            <KpiTile
              title="Средний порядок цитирования"
              value={data.avg_cite_position}
              digits={1}
              hint="Чем меньше, тем заметнее источник"
            />
          </div>

          <div className="dashboard-row">
            <div className="card chart-card">
              <h2 className="card-title">Цитируемость по ИИ-движкам</h2>
              {byEngine.length === 0 ? (
                <div className="empty-state">Нет данных за период.</div>
              ) : (
                <ResponsiveContainer width="100%" height={280}>
                  <BarChart data={byEngine} margin={{ top: 10, right: 20, bottom: 0, left: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="var(--chart-grid)" />
                    <XAxis dataKey="name" tick={{ fontSize: 12 }} interval={0} />
                    <YAxis
                      tick={{ fontSize: 12 }}
                      unit="%"
                      domain={[0, 100]}
                    />
                    <Tooltip formatter={(v) => [fmtNum(v, 1) + ' %', 'Доля цитирования']} />
                    <Bar dataKey="citation_share" fill="#3b6ef5" radius={[6, 6, 0, 0]} barSize={48} />
                  </BarChart>
                </ResponsiveContainer>
              )}
            </div>

            <div className="card chart-card">
              <h2 className="card-title">Типы цитирования</h2>
              {byType.length === 0 ? (
                <div className="empty-state">Нет данных за период.</div>
              ) : (
                <ResponsiveContainer width="100%" height={280}>
                  <PieChart>
                    <Pie
                      data={byType}
                      dataKey="count"
                      nameKey="name"
                      cx="50%"
                      cy="50%"
                      innerRadius={55}
                      outerRadius={90}
                      paddingAngle={2}
                    >
                      {byType.map((entry, i) => (
                        <Cell key={entry.type || i} fill={PIE_COLORS[i % PIE_COLORS.length]} />
                      ))}
                    </Pie>
                    <Tooltip formatter={(v, name) => [fmtNum(v), name]} />
                    <Legend />
                  </PieChart>
                </ResponsiveContainer>
              )}
            </div>
          </div>

          <div className="card table-card">
            <h2 className="card-title">Проверки запросов</h2>
            {items.length === 0 ? (
              <div className="empty-state">Нет данных за период.</div>
            ) : (
              <div className="table-wrap">
                <table className="table">
                  <thead>
                    <tr>
                      <th>Фраза</th>
                      <th>Движок</th>
                      <th>ИИ-блок</th>
                      <th>Цитирование</th>
                      <th className="num">Порядок</th>
                      <th>Тип</th>
                      <th>Дата</th>
                    </tr>
                  </thead>
                  <tbody>
                    {items.map((row, i) => (
                      <tr key={i}>
                        <td>{row.phrase}</td>
                        <td>{engineName(row.engine)}</td>
                        <td>
                          <YesNo value={row.ai_present} />
                        </td>
                        <td>
                          <YesNo value={row.domain_cited} />
                        </td>
                        <td className="num">
                          {row.cite_position != null ? fmtNum(row.cite_position) : '—'}
                        </td>
                        <td>{row.cite_type ? typeName(row.cite_type) : '—'}</td>
                        <td>{fmtDate(row.checked_at)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </>
      )}
    </div>
  );
}

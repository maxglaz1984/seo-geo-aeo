import { useEffect, useState } from 'react';
import { Link, useOutletContext } from 'react-router-dom';
import {
  ResponsiveContainer,
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ReferenceArea,
} from 'recharts';
import api, { fmtNum, fmtDate } from '../api';
import Loader from '../components/Loader';

const PERIODS = [
  { value: 30, label: '30 дней' },
  { value: 90, label: '90 дней' },
  { value: 180, label: '180 дней' },
];

const ENGINES = [
  { value: 'all', label: 'Все поисковые системы' },
  { value: 'yandex', label: 'Яндекс' },
  { value: 'google', label: 'Google' },
];

function isoDaysAgo(days) {
  const d = new Date();
  d.setDate(d.getDate() - days);
  return d.toISOString().slice(0, 10);
}

function DeltaCell({ delta }) {
  if (delta === null || delta === undefined || Number(delta) === 0) {
    return <span className="delta neutral">—</span>;
  }
  const d = Number(delta);
  // Позиция уменьшилась (delta < 0) — рост, зелёный
  if (d < 0) {
    return (
      <span className="delta up">
        ↑ {fmtNum(Math.abs(d))}
      </span>
    );
  }
  return (
    <span className="delta down">
      ↓ {fmtNum(Math.abs(d))}
    </span>
  );
}

export default function Positions() {
  const { project } = useOutletContext();
  const [period, setPeriod] = useState(30);
  const [engine, setEngine] = useState('all');
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [selected, setSelected] = useState(null); // {keyword_id, phrase}
  const [series, setSeries] = useState([]);
  const [seriesLoading, setSeriesLoading] = useState(false);

  useEffect(() => {
    if (!project) return;
    let cancelled = false;
    setLoading(true);
    setError('');
    setSelected(null);
    setSeries([]);
    api
      .get(`/projects/${project.id}/rankings/summary?period_days=${period}`)
      .then((d) => {
        if (!cancelled) setItems(d?.items || []);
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
  }, [project, period]);

  useEffect(() => {
    if (!project || !selected) return;
    let cancelled = false;
    setSeriesLoading(true);
    const dateFrom = isoDaysAgo(period);
    const dateTo = new Date().toISOString().slice(0, 10);
    api
      .get(
        `/projects/${project.id}/rankings/series?keyword_id=${selected.keyword_id}` +
          `&date_from=${dateFrom}&date_to=${dateTo}`
      )
      .then((d) => {
        if (!cancelled) setSeries(d?.points || []);
      })
      .catch(() => {
        if (!cancelled) setSeries([]);
      })
      .finally(() => {
        if (!cancelled) setSeriesLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [project, selected, period]);

  if (!project) {
    return (
      <div className="page">
        <h1 className="page-title">Мониторинг позиций</h1>
        <div className="empty-state card">
          Проект не выбран. Создайте проект в разделе <Link to="/settings">Настройки</Link>.
        </div>
      </div>
    );
  }

  const showYandex = engine === 'all' || engine === 'yandex';
  const showGoogle = engine === 'all' || engine === 'google';

  return (
    <div className="page">
      <h1 className="page-title">Мониторинг позиций</h1>
      <p className="page-subtitle">
        Позиции ключевых фраз проекта {project.name} в Яндекс и Google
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
        <label className="filter">
          <span className="field-label">Поисковая система</span>
          <select className="select" value={engine} onChange={(e) => setEngine(e.target.value)}>
            {ENGINES.map((e2) => (
              <option key={e2.value} value={e2.value}>
                {e2.label}
              </option>
            ))}
          </select>
        </label>
      </div>

      {loading ? (
        <Loader />
      ) : error ? (
        <div className="alert alert-error">{error}</div>
      ) : items.length === 0 ? (
        <div className="empty-state card">
          Нет данных за период. Запустите сбор в <Link to="/settings">Настройках</Link>.
        </div>
      ) : (
        <div className="card table-card">
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Фраза</th>
                  <th className="num">Частотность</th>
                  <th>Целевой URL</th>
                  {showYandex && <th className="num">Позиция Яндекс</th>}
                  {showGoogle && <th className="num">Позиция Google</th>}
                </tr>
              </thead>
              <tbody>
                {items.map((row) => (
                  <tr
                    key={row.keyword_id}
                    className={
                      'row-clickable' +
                      (selected?.keyword_id === row.keyword_id ? ' row-selected' : '')
                    }
                    onClick={() =>
                      setSelected({ keyword_id: row.keyword_id, phrase: row.phrase })
                    }
                  >
                    <td>{row.phrase}</td>
                    <td className="num">{fmtNum(row.frequency)}</td>
                    <td className="url-cell" title={row.target_url}>
                      {row.target_url || '—'}
                    </td>
                    {showYandex && (
                      <td className="num">
                        <span className="pos-value">
                          {row.yandex?.position != null ? fmtNum(row.yandex.position) : '—'}
                        </span>{' '}
                        <DeltaCell delta={row.yandex?.delta} />
                      </td>
                    )}
                    {showGoogle && (
                      <td className="num">
                        <span className="pos-value">
                          {row.google?.position != null ? fmtNum(row.google.position) : '—'}
                        </span>{' '}
                        <DeltaCell delta={row.google?.delta} />
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="table-hint">Кликните по строке, чтобы увидеть динамику позиций фразы.</div>
        </div>
      )}

      {selected && (
        <div className="card chart-card">
          <h2 className="card-title">Динамика позиций: «{selected.phrase}»</h2>
          {seriesLoading ? (
            <Loader />
          ) : series.length === 0 ? (
            <div className="empty-state">
              Нет данных за период. Запустите сбор в <Link to="/settings">Настройках</Link>.
            </div>
          ) : (
            <ResponsiveContainer width="100%" height={320}>
              <LineChart data={series} margin={{ top: 10, right: 20, bottom: 0, left: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--chart-grid)" />
                <XAxis
                  dataKey="date"
                  tickFormatter={fmtDate}
                  tick={{ fontSize: 12 }}
                  minTickGap={30}
                />
                <YAxis
                  reversed
                  domain={[1, 'auto']}
                  allowDecimals={false}
                  tick={{ fontSize: 12 }}
                  label={{ value: 'Позиция', angle: -90, position: 'insideLeft', fontSize: 12 }}
                />
                <Tooltip
                  labelFormatter={fmtDate}
                  formatter={(value, name) => [
                    fmtNum(value),
                    name === 'yandex' ? 'Яндекс' : 'Google',
                  ]}
                />
                <Legend formatter={(name) => (name === 'yandex' ? 'Яндекс' : 'Google')} />
                {/* Зона ТОП-10 */}
                <ReferenceArea
                  y1={1}
                  y2={10}
                  fill="#22c55e"
                  fillOpacity={0.08}
                  strokeOpacity={0}
                  label={{ value: 'ТОП-10', position: 'insideTopRight', fill: '#16a34a', fontSize: 12 }}
                />
                {showYandex && (
                  <Line
                    type="monotone"
                    dataKey="yandex"
                    name="yandex"
                    stroke="#ef4444"
                    strokeWidth={2.5}
                    dot={{ r: 2 }}
                    connectNulls
                  />
                )}
                {showGoogle && (
                  <Line
                    type="monotone"
                    dataKey="google"
                    name="google"
                    stroke="#3b6ef5"
                    strokeWidth={2.5}
                    dot={{ r: 2 }}
                    connectNulls
                  />
                )}
              </LineChart>
            </ResponsiveContainer>
          )}
        </div>
      )}
    </div>
  );
}

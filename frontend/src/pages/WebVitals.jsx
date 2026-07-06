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
  Legend,
} from 'recharts';
import api, { fmtNum } from '../api';
import StatusBadge from '../components/StatusBadge';
import Loader from '../components/Loader';

const METRIC_CONFIG = {
  lcp: {
    label: 'LCP',
    full: 'Largest Contentful Paint',
    unit: 'с',
    digits: 2,
    thresholdText: '≤ 2,5 с',
  },
  inp: {
    label: 'INP',
    full: 'Interaction to Next Paint',
    unit: 'мс',
    digits: 0,
    thresholdText: '≤ 200 мс',
  },
  cls: {
    label: 'CLS',
    full: 'Cumulative Layout Shift',
    unit: '',
    digits: 2,
    thresholdText: '≤ 0,1',
  },
  fcp: {
    label: 'FCP',
    full: 'First Contentful Paint',
    unit: 'с',
    digits: 2,
    thresholdText: '≤ 1,8 с',
  },
  ttfb: {
    label: 'TTFB',
    full: 'Time to First Byte',
    unit: 'мс',
    digits: 0,
    thresholdText: '≤ 800 мс',
  },
  good_share: {
    label: 'Доля URL Good',
    full: 'Доля страниц со статусом Good',
    unit: '%',
    digits: 1,
    thresholdText: '≥ 90 %',
  },
};

const METRIC_ORDER = ['lcp', 'inp', 'cls', 'fcp', 'ttfb', 'good_share'];

export default function WebVitals() {
  const { project } = useOutletContext();
  const [strategy, setStrategy] = useState('mobile');
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    if (!project) return;
    let cancelled = false;
    setLoading(true);
    setError('');
    api
      .get(`/projects/${project.id}/webvitals?strategy=${strategy}`)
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
  }, [project, strategy]);

  if (!project) {
    return (
      <div className="page">
        <h1 className="page-title">Аудит Core Web Vitals</h1>
        <div className="empty-state card">
          Проект не выбран. Создайте проект в разделе <Link to="/settings">Настройки</Link>.
        </div>
      </div>
    );
  }

  const metrics = data?.metrics || null;
  const dist = data?.distribution || null;
  const pages = data?.pages || [];
  const isEmpty = !metrics && !dist && pages.length === 0;

  const distData = dist
    ? [
        {
          name: 'URL',
          good: dist.good || 0,
          needs_improvement: dist.needs_improvement || 0,
          poor: dist.poor || 0,
        },
      ]
    : [];

  return (
    <div className="page">
      <h1 className="page-title">Аудит Core Web Vitals</h1>
      <p className="page-subtitle">
        Технические показатели скорости и стабильности страниц {project.domain}
      </p>

      <div className="filters card">
        <div className="segmented">
          <button
            className={'segmented-btn' + (strategy === 'mobile' ? ' active' : '')}
            onClick={() => setStrategy('mobile')}
          >
            Мобильные
          </button>
          <button
            className={'segmented-btn' + (strategy === 'desktop' ? ' active' : '')}
            onClick={() => setStrategy('desktop')}
          >
            Десктоп
          </button>
        </div>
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
          <div className="vitals-grid">
            {METRIC_ORDER.map((key) => {
              const cfg = METRIC_CONFIG[key];
              const m = metrics?.[key];
              return (
                <div className="card vital-card" key={key}>
                  <div className="vital-head">
                    <span className="vital-name" title={cfg.full}>
                      {cfg.label}
                    </span>
                    <StatusBadge status={m?.status} />
                  </div>
                  <div className="vital-value">
                    {m?.value != null ? fmtNum(m.value, cfg.digits) : '—'}
                    {cfg.unit && <span className="kpi-unit">{cfg.unit}</span>}
                  </div>
                  <div className="vital-threshold">
                    Порог:{' '}
                    {m?.threshold != null
                      ? fmtNum(m.threshold, cfg.digits) + (cfg.unit ? ' ' + cfg.unit : '')
                      : cfg.thresholdText}
                  </div>
                </div>
              );
            })}
          </div>

          <div className="card chart-card">
            <h2 className="card-title">Распределение URL по статусам</h2>
            {distData.length === 0 ? (
              <div className="empty-state">Нет данных за период.</div>
            ) : (
              <ResponsiveContainer width="100%" height={140}>
                <BarChart
                  data={distData}
                  layout="vertical"
                  margin={{ top: 5, right: 30, bottom: 5, left: 10 }}
                >
                  <CartesianGrid strokeDasharray="3 3" stroke="var(--chart-grid)" horizontal={false} />
                  <XAxis type="number" tick={{ fontSize: 12 }} allowDecimals={false} />
                  <YAxis type="category" dataKey="name" tick={{ fontSize: 12 }} width={40} />
                  <Tooltip
                    formatter={(v, name) => [
                      fmtNum(v),
                      name === 'good'
                        ? 'Good'
                        : name === 'needs_improvement'
                        ? 'Требует улучшения'
                        : 'Poor',
                    ]}
                  />
                  <Legend
                    formatter={(name) =>
                      name === 'good'
                        ? 'Good'
                        : name === 'needs_improvement'
                        ? 'Требует улучшения'
                        : 'Poor'
                    }
                  />
                  <Bar dataKey="good" stackId="a" fill="#22c55e" barSize={28} />
                  <Bar dataKey="needs_improvement" stackId="a" fill="#eab308" barSize={28} />
                  <Bar dataKey="poor" stackId="a" fill="#ef4444" barSize={28} radius={[0, 6, 6, 0]} />
                </BarChart>
              </ResponsiveContainer>
            )}
          </div>

          <div className="card table-card">
            <h2 className="card-title">Страницы, требующие оптимизации</h2>
            {pages.length === 0 ? (
              <div className="empty-state">Проблемных страниц не обнаружено.</div>
            ) : (
              <div className="table-wrap">
                <table className="table">
                  <thead>
                    <tr>
                      <th>URL</th>
                      <th>Проблемная метрика</th>
                      <th className="num">Значение</th>
                      <th>Статус</th>
                    </tr>
                  </thead>
                  <tbody>
                    {pages.map((p, i) => {
                      const cfg = METRIC_CONFIG[String(p.metric || '').toLowerCase()] || null;
                      return (
                        <tr key={i}>
                          <td className="url-cell" title={p.url}>
                            {p.url}
                          </td>
                          <td>{cfg ? cfg.label : String(p.metric || '').toUpperCase()}</td>
                          <td className="num">
                            {fmtNum(p.value, cfg ? cfg.digits : 2)}
                            {cfg?.unit ? ' ' + cfg.unit : ''}
                          </td>
                          <td>
                            <StatusBadge status={p.status} />
                          </td>
                        </tr>
                      );
                    })}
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

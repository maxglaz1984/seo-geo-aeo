import { fmtNum } from '../api';

/**
 * Плитка KPI: заголовок, крупное значение, дельта за период.
 * invertDelta — для метрик, где уменьшение является улучшением
 * (например, средняя позиция).
 */
export default function KpiTile({
  title,
  value,
  unit = '',
  digits = 0,
  delta = null,
  deltaLabel = 'за период',
  invertDelta = false,
  hint = '',
}) {
  const hasDelta = delta !== null && delta !== undefined && !Number.isNaN(Number(delta));
  const d = hasDelta ? Number(delta) : 0;
  const improved = invertDelta ? d < 0 : d > 0;
  const worsened = invertDelta ? d > 0 : d < 0;
  const deltaClass = !hasDelta || d === 0 ? 'delta neutral' : improved ? 'delta up' : 'delta down';
  const arrow = !hasDelta || d === 0 ? '•' : d > 0 ? '↑' : '↓';

  return (
    <div className="kpi-tile card">
      <div className="kpi-title">{title}</div>
      <div className="kpi-value">
        {fmtNum(value, digits)}
        {unit && <span className="kpi-unit">{unit}</span>}
      </div>
      <div className="kpi-bottom">
        {hasDelta ? (
          <span className={deltaClass}>
            <span className="delta-arrow">{arrow}</span>
            {fmtNum(Math.abs(d), digits)} {deltaLabel}
          </span>
        ) : (
          <span className="delta neutral">нет данных</span>
        )}
      </div>
      {hint && <div className="kpi-hint">{hint}</div>}
    </div>
  );
}

/**
 * Цветной бейдж статуса Core Web Vitals и других метрик.
 * status: "good" | "needs_improvement" | "poor"
 */
const LABELS = {
  good: 'Good',
  needs_improvement: 'Требует улучшения',
  need_improvement: 'Требует улучшения',
  'needs-improvement': 'Требует улучшения',
  poor: 'Poor',
};

const CLASSES = {
  good: 'badge badge-green',
  needs_improvement: 'badge badge-yellow',
  need_improvement: 'badge badge-yellow',
  'needs-improvement': 'badge badge-yellow',
  poor: 'badge badge-red',
};

export default function StatusBadge({ status }) {
  const key = String(status || '').toLowerCase();
  const label = LABELS[key] || status || '—';
  const cls = CLASSES[key] || 'badge badge-gray';
  return <span className={cls}>{label}</span>;
}

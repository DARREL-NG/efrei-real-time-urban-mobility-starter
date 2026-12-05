import PropTypes from 'prop-types'
import { formatNumber, formatPercent } from '../lib/format.js'

function share(part, total) {
  return total ? `${formatNumber((part / total) * 100, 1)} % de la sélection` : ' '
}

export default function KpiGrid({ kpis, loading }) {
  const k = kpis || {}
  const items = [
    { label: 'Véhicules', value: formatNumber(k.total), hint: 'dans la sélection', tone: 'neutral', icon: '🚲' },
    { label: 'Disponibles', value: formatNumber(k.available), hint: share(k.available, k.total), tone: 'cyan', icon: '✓' },
    { label: 'Batterie moyenne', value: formatPercent(k.avg_battery), hint: 'charge moyenne', tone: 'green', icon: '🔋',
      gauge: k.avg_battery },
    { label: 'Critiques < 20 %', value: formatNumber(k.critical), hint: share(k.critical, k.total), tone: 'red', icon: '⚠' },
    { label: 'Faibles 20–40 %', value: formatNumber(k.low), hint: share(k.low, k.total), tone: 'amber', icon: '◔' },
    { label: 'Désactivés', value: formatNumber(k.disabled), hint: share(k.disabled, k.total), tone: 'slate', icon: '⏻' },
    { label: 'Réservés', value: formatNumber(k.reserved), hint: share(k.reserved, k.total), tone: 'violet', icon: '⏱' },
    { label: 'Autonomie moyenne', value: k.avg_range_km == null ? '—' : `${formatNumber(k.avg_range_km, 1)} km`,
      hint: 'estimée par Dott', tone: 'blue', icon: '↔' },
  ]

  return (
    <section className="kpis" aria-busy={loading}>
      {items.map((item) => (
        <article key={item.label} className={`kpi tone-${item.tone} ${loading ? 'skeleton' : ''}`}>
          <div className="kpi-head">
            <span className="kpi-label">{item.label}</span>
            <span className="kpi-icon" aria-hidden="true">{item.icon}</span>
          </div>
          <div className="kpi-value">{item.value}</div>
          {item.gauge != null ? (
            <div className="gauge"><span style={{ width: `${Math.min(100, item.gauge)}%` }} /></div>
          ) : (
            <div className="kpi-hint">{item.hint}</div>
          )}
        </article>
      ))}
    </section>
  )
}

KpiGrid.propTypes = {
  kpis: PropTypes.objectOf(PropTypes.oneOfType([PropTypes.number, PropTypes.string])),
  loading: PropTypes.bool,
}

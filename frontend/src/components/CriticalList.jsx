import PropTypes from 'prop-types'
import { vehicleShape } from './shapes.js'
import { formatNumber, formatPercent, relativeAge } from '../lib/format.js'

const MAX_ROWS = 50

export default function CriticalList({ vehicles, onSelect }) {
  // L'API renvoie les véhicules triés par batterie croissante.
  const critical = vehicles.filter((v) => v.battery_level === 'critical')
  const rows = critical.slice(0, MAX_ROWS)

  return (
    <section className="card critical-list">
      <div className="card-head">
        <h2>À recharger</h2>
        <span className="count-badge">{formatNumber(critical.length)}</span>
      </div>
      {rows.length === 0 ? (
        <p className="muted empty">Aucun véhicule critique dans la sélection 🎉</p>
      ) : (
        <ul>
          {rows.map((v) => (
            <li key={v.bike_id}>
              <button type="button" onClick={() => onSelect({ ...v })} title="Localiser sur la carte">
                <span className="battery-bar"><span style={{ width: `${v.battery_pct ?? 0}%` }} /></span>
                <span className="mono">{formatPercent(v.battery_pct, 0)}</span>
                <span className="muted id">{v.bike_id.slice(0, 8)}</span>
                <span className="muted age">{relativeAge(v.last_reported)}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
      {critical.length > MAX_ROWS && <p className="muted more">+ {critical.length - MAX_ROWS} autres sur la carte</p>}
    </section>
  )
}


CriticalList.propTypes = {
  vehicles: PropTypes.arrayOf(vehicleShape).isRequired,
  onSelect: PropTypes.func.isRequired,
}

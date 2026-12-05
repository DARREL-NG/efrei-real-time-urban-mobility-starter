import PropTypes from 'prop-types'
import { BATTERY_COLORS, DEFAULT_FILTERS, LEVEL_LABELS, countActiveFilters, criticalPreset } from '../lib/format.js'

const PERIODS = [
  { value: 1, label: '1 h' },
  { value: 6, label: '6 h' },
  { value: 24, label: '24 h' },
  { value: 168, label: '7 j' },
]

function RangeField({ label, unit, min, max, low, high, onChange }) {
  return (
    <div className="field">
      <div className="field-head">
        <span>{label}</span>
        <span className="mono accent">{low}–{high} {unit}</span>
      </div>
      <div className="dual-range">
        <input type="range" min={min} max={max} value={low} aria-label={`${label} minimum`}
          onChange={(e) => onChange(Math.min(Number(e.target.value), high), high)} />
        <input type="range" min={min} max={max} value={high} aria-label={`${label} maximum`}
          onChange={(e) => onChange(low, Math.max(Number(e.target.value), low))} />
      </div>
    </div>
  )
}

export default function Filters({ filters, onChange, hours, onHoursChange, types }) {
  const set = (patch) => onChange({ ...filters, ...patch })
  const active = countActiveFilters(filters)
  const criticalOnly = filters.batteryLevel === 'critical'

  return (
    <section className="card filters">
      <div className="card-head">
        <h2>Filtres</h2>
        {active > 0 && (
          <button type="button" className="link" onClick={() => onChange(DEFAULT_FILTERS)}>
            Réinitialiser ({active})
          </button>
        )}
      </div>

      <button
        type="button"
        className={`btn btn-critical ${criticalOnly ? 'active' : ''}`}
        onClick={() => onChange(criticalOnly ? { ...filters, batteryLevel: '' } : criticalPreset(filters))}
      >
        ⚡ {criticalOnly ? 'Afficher toute la flotte' : 'Batterie < 20 % uniquement'}
      </button>

      <RangeField label="Batterie" unit="%" min={0} max={100} low={filters.batteryMin} high={filters.batteryMax}
        onChange={(lo, hi) => set({ batteryMin: lo, batteryMax: hi })} />

      <RangeField label="Autonomie" unit="km" min={0} max={filters.rangeCeiling} low={filters.rangeMin}
        high={filters.rangeMax} onChange={(lo, hi) => set({ rangeMin: lo, rangeMax: hi })} />

      <div className="field">
        <div className="field-head"><span>Niveau de batterie</span></div>
        <div className="chips">
          {['critical', 'low', 'ok'].map((level) => (
            <button key={level} type="button"
              className={`chip ${filters.batteryLevel === level ? 'active' : ''}`}
              style={{ '--chip': BATTERY_COLORS[level] }}
              onClick={() => set({ batteryLevel: filters.batteryLevel === level ? '' : level })}>
              <span className="chip-dot" />{LEVEL_LABELS[level]}
            </button>
          ))}
        </div>
      </div>

      <div className="field">
        <label className="field-head" htmlFor="availability"><span>Disponibilité</span></label>
        <select id="availability" value={filters.availability} onChange={(e) => set({ availability: e.target.value })}>
          <option value="all">Tous les véhicules</option>
          <option value="available">Disponibles (estimé)</option>
          <option value="unavailable">Réservés ou désactivés</option>
        </select>
      </div>

      <div className="field">
        <label className="field-head" htmlFor="vtype"><span>Type de véhicule</span></label>
        <select id="vtype" value={filters.vehicleType} onChange={(e) => set({ vehicleType: e.target.value })}>
          <option value="">Tous les types</option>
          {types.map((t) => (
            <option key={t.vehicle_type_id} value={t.vehicle_type_id}>
              {t.vehicle_type_id}{t.propulsion_type ? ` · ${t.propulsion_type}` : ''} ({t.count})
            </option>
          ))}
        </select>
      </div>

      <div className="field">
        <div className="field-head"><span>Période (historique)</span></div>
        <div className="segmented">
          {PERIODS.map((p) => (
            <button key={p.value} type="button" className={hours === p.value ? 'active' : ''}
              onClick={() => onHoursChange(p.value)}>{p.label}</button>
          ))}
        </div>
      </div>
    </section>
  )
}

RangeField.propTypes = {
  label: PropTypes.string.isRequired,
  unit: PropTypes.string.isRequired,
  min: PropTypes.number.isRequired,
  max: PropTypes.number.isRequired,
  low: PropTypes.number.isRequired,
  high: PropTypes.number.isRequired,
  onChange: PropTypes.func.isRequired,
}

Filters.propTypes = {
  filters: PropTypes.shape({
    batteryMin: PropTypes.number, batteryMax: PropTypes.number, rangeMin: PropTypes.number,
    rangeMax: PropTypes.number, rangeCeiling: PropTypes.number, availability: PropTypes.string,
    vehicleType: PropTypes.string, batteryLevel: PropTypes.string,
  }).isRequired,
  onChange: PropTypes.func.isRequired,
  hours: PropTypes.number.isRequired,
  onHoursChange: PropTypes.func.isRequired,
  types: PropTypes.arrayOf(PropTypes.shape({
    vehicle_type_id: PropTypes.string, propulsion_type: PropTypes.string, count: PropTypes.number,
  })).isRequired,
}

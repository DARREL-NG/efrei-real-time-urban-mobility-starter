import PropTypes from 'prop-types'
import { formatDateTime, formatNumber, freshness, relativeAge } from '../lib/format.js'

const FRESHNESS_LABEL = { fresh: 'Données à jour', stale: 'Données en retard', down: 'Ingestion interrompue' }

export default function Header({ ingestion, weather, loading, autoRefresh, onToggleAuto, onRefresh }) {
  const last = ingestion?.last_success_ts || ingestion?.snapshot_ts
  const state = freshness(last)

  return (
    <header className="header">
      <div className="brand">
        <div className="brand-logo" aria-hidden="true">
          <svg viewBox="0 0 32 32" width="34" height="34">
            <circle cx="10" cy="21" r="5" fill="none" stroke="currentColor" strokeWidth="2.5" />
            <circle cx="22" cy="21" r="5" fill="none" stroke="currentColor" strokeWidth="2.5" />
            <path d="M10 21l5-9h6l1 9M13 12h4" fill="none" stroke="#a3e635" strokeWidth="2.5"
              strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        </div>
        <div>
          <h1>Urban Mobility Intelligence</h1>
          <p className="subtitle">Flotte Dott · Paris · supervision opérationnelle</p>
        </div>
      </div>

      <div className="header-right">
        {weather && (
          <div className="pill weather" title="Open-Meteo, conditions au dernier snapshot">
            <span className="pill-icon">{weather.precipitation_mm > 0 ? '🌧' : '⛅'}</span>
            <span className="mono">{formatNumber(weather.temperature_c, 1)} °C</span>
            <span className="muted">· {formatNumber(weather.humidity_pct)} % HR · {formatNumber(weather.wind_speed_kmh, 1)} km/h</span>
          </div>
        )}

        <div className={`pill freshness ${state}`} title={`Dernière ingestion : ${formatDateTime(last)}`}>
          <span className="dot" />
          <span>{FRESHNESS_LABEL[state]}</span>
          <span className="muted">· {last ? `${formatDateTime(last)} (${relativeAge(last)})` : 'aucune'}</span>
        </div>

        <label className="toggle">
          <input type="checkbox" checked={autoRefresh} onChange={onToggleAuto} />
          <span className="toggle-track"><span className="toggle-thumb" /></span>
          Auto 60 s
        </label>

        <button type="button" className="btn btn-primary" onClick={onRefresh} disabled={loading}>
          <span className={loading ? 'spin' : ''}>↻</span>{' '}Actualiser
        </button>
      </div>
    </header>
  )
}

Header.propTypes = {
  ingestion: PropTypes.shape({ last_success_ts: PropTypes.string, snapshot_ts: PropTypes.string }),
  weather: PropTypes.shape({
    temperature_c: PropTypes.number, humidity_pct: PropTypes.number,
    wind_speed_kmh: PropTypes.number, precipitation_mm: PropTypes.number,
  }),
  loading: PropTypes.bool.isRequired,
  autoRefresh: PropTypes.bool.isRequired,
  onToggleAuto: PropTypes.func.isRequired,
  onRefresh: PropTypes.func.isRequired,
}

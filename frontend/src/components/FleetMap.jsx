import PropTypes from 'prop-types'
import { vehicleShape } from './shapes.js'
import { useEffect, useState } from 'react'
import { CircleMarker, MapContainer, Popup, TileLayer, useMap } from 'react-leaflet'
import { LineChart, Line, ResponsiveContainer, Tooltip, YAxis } from 'recharts'
import { loadHistory } from '../lib/api.js'
import {
  BATTERY_COLORS, LEVEL_LABELS, STATUS_LABELS, batteryColor, formatDateTime, formatNumber, formatPercent,
  formatTime, relativeAge,
} from '../lib/format.js'

const PARIS = [48.8566, 2.3422]

function FlyTo({ focus }) {
  const map = useMap()
  useEffect(() => {
    if (focus) map.flyTo([focus.lat, focus.lon], 17, { duration: 0.8 })
  }, [focus, map])
  return null
}

function VehicleHistory({ bikeId }) {
  const [state, setState] = useState({ loading: true })
  useEffect(() => {
    const ctrl = new AbortController()
    loadHistory(bikeId, { signal: ctrl.signal })
      .then((h) => setState({ points: [...h.points].reverse() }))
      .catch((e) => e.name !== 'AbortError' && setState({ error: e.message }))
    return () => ctrl.abort()
  }, [bikeId])

  if (state.loading) return <div className="popup-note">Chargement de l'historique…</div>
  if (state.error) return <div className="popup-note">Historique indisponible ({state.error})</div>
  if (!state.points?.length) return <div className="popup-note">Pas encore d'historique</div>
  return (
    <div className="popup-chart">
      <div className="popup-note">Batterie sur {state.points.length} snapshots (Cassandra)</div>
      <ResponsiveContainer width="100%" height={60}>
        <LineChart data={state.points}>
          <YAxis domain={[0, 100]} hide />
          <Tooltip formatter={(v) => formatPercent(v)} labelFormatter={(_, p) => formatTime(p?.[0]?.payload?.snapshot_ts)} />
          <Line type="monotone" dataKey="battery_pct" stroke="#22d3ee" strokeWidth={2} dot={false} />
        </LineChart>
      </ResponsiveContainer>
    </div>
  )
}

function VehiclePopup({ v }) {
  return (
    <div className="popup">
      <div className="popup-head">
        <span className="badge" style={{ background: batteryColor(v.battery_pct) }}>
          {formatPercent(v.battery_pct, 0)}
        </span>
        <strong>{LEVEL_LABELS[v.battery_level]}</strong>
      </div>
      <dl>
        <dt>Identifiant</dt><dd className="mono small">{v.bike_id}</dd>
        <dt>Type</dt><dd>{v.vehicle_type_id}</dd>
        <dt>Statut</dt><dd>{STATUS_LABELS[v.status] || v.status}</dd>
        <dt>Autonomie</dt><dd>{v.range_km == null ? '—' : `${formatNumber(v.range_km, 1)} km`}</dd>
        <dt>Position</dt><dd className="mono small">{v.lat.toFixed(5)}, {v.lon.toFixed(5)}</dd>
        <dt>Remontée</dt><dd>{formatDateTime(v.last_reported)} <span className="muted">({relativeAge(v.last_reported)})</span></dd>
      </dl>
      <VehicleHistory bikeId={v.bike_id} />
    </div>
  )
}

export default function FleetMap({ vehicles, total, focus }) {
  return (
    <section className="card map-card">
      <div className="card-head">
        <h2>Carte de la flotte</h2>
        <div className="legend">
          {['critical', 'low', 'ok'].map((level) => (
            <span key={level}><i style={{ background: BATTERY_COLORS[level] }} />{LEVEL_LABELS[level]}</span>
          ))}
          <span className="muted">{formatNumber(vehicles.length)} / {formatNumber(total)} affichés</span>
        </div>
      </div>
      <div className="map-wrap">
        <MapContainer center={PARIS} zoom={12} preferCanvas scrollWheelZoom className="map">
          <TileLayer
            attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
            url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
            className="dark-tiles"
          />
          {vehicles.map((v) => (
            <CircleMarker
              key={v.bike_id}
              center={[v.lat, v.lon]}
              radius={focus?.bike_id === v.bike_id ? 9 : 4}
              pathOptions={{
                color: focus?.bike_id === v.bike_id ? '#ffffff' : batteryColor(v.battery_pct),
                fillColor: batteryColor(v.battery_pct),
                fillOpacity: 0.85,
                weight: focus?.bike_id === v.bike_id ? 2 : 0.5,
              }}
            >
              <Popup minWidth={260}><VehiclePopup v={v} /></Popup>
            </CircleMarker>
          ))}
          <FlyTo focus={focus} />
        </MapContainer>
      </div>
    </section>
  )
}


FlyTo.propTypes = { focus: vehicleShape }
VehicleHistory.propTypes = { bikeId: PropTypes.string.isRequired }
VehiclePopup.propTypes = { v: vehicleShape.isRequired }
FleetMap.propTypes = {
  vehicles: PropTypes.arrayOf(vehicleShape).isRequired,
  total: PropTypes.number.isRequired,
  focus: vehicleShape,
}

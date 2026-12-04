// Règles d'affichage partagées (couleurs batterie, libellés, formats, requêtes).

export const BATTERY_COLORS = {
  critical: '#f43f5e',
  low: '#f59e0b',
  ok: '#22c55e',
  unknown: '#64748b',
}

export const LEVEL_LABELS = {
  critical: 'Critique (< 20 %)',
  low: 'Faible (20–40 %)',
  ok: 'Correct (≥ 40 %)',
  unknown: 'Inconnue',
}

export const STATUS_LABELS = {
  available: 'Disponible',
  reserved: 'Réservé',
  disabled: 'Désactivé',
}

export const STATUS_COLORS = {
  available: '#22d3ee',
  reserved: '#a78bfa',
  disabled: '#64748b',
}

/** Catégorie de batterie (seuils du cahier des charges). */
export function batteryLevel(pct) {
  if (pct === null || pct === undefined || Number.isNaN(pct)) return 'unknown'
  if (pct < 20) return 'critical'
  if (pct < 40) return 'low'
  return 'ok'
}

export function batteryColor(pct) {
  return BATTERY_COLORS[batteryLevel(pct)]
}

const numberFmt = new Intl.NumberFormat('fr-FR')

export function formatNumber(value, digits = 0) {
  if (value === null || value === undefined || Number.isNaN(value)) return '—'
  return digits
    ? new Intl.NumberFormat('fr-FR', { minimumFractionDigits: digits, maximumFractionDigits: digits }).format(value)
    : numberFmt.format(Math.round(value))
}

export function formatPercent(value, digits = 1) {
  const text = formatNumber(value, digits)
  return text === '—' ? text : `${text} %`
}

export function formatDateTime(iso) {
  if (!iso) return '—'
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return '—'
  return date.toLocaleString('fr-FR', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' })
}

export function formatTime(iso) {
  if (!iso) return ''
  const date = new Date(iso)
  return Number.isNaN(date.getTime()) ? '' : date.toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' })
}

/** « il y a 3 min » ; null si la date est absente. */
export function relativeAge(iso, now = Date.now()) {
  if (!iso) return null
  const seconds = Math.max(0, Math.round((now - new Date(iso).getTime()) / 1000))
  if (seconds < 60) return `il y a ${seconds} s`
  const minutes = Math.round(seconds / 60)
  if (minutes < 60) return `il y a ${minutes} min`
  const hours = Math.round(minutes / 60)
  return hours < 48 ? `il y a ${hours} h` : `il y a ${Math.round(hours / 24)} j`
}

/** Fraîcheur : fresh (< 10 min), stale (< 30 min), down sinon. */
export function freshness(iso, now = Date.now()) {
  if (!iso) return 'down'
  const minutes = (now - new Date(iso).getTime()) / 60000
  if (minutes < 10) return 'fresh'
  if (minutes < 30) return 'stale'
  return 'down'
}

/** Convertit l'état des filtres UI en paramètres d'API (valeurs neutres omises). */
export function filtersToParams(filters) {
  const params = {}
  if (filters.batteryMin > 0) params.min_battery = filters.batteryMin
  if (filters.batteryMax < 100) params.max_battery = filters.batteryMax
  if (filters.rangeMin > 0) params.min_range_km = filters.rangeMin
  if (filters.rangeMax < filters.rangeCeiling) params.max_range_km = filters.rangeMax
  if (filters.availability === 'available') params.available = true
  if (filters.availability === 'unavailable') params.available = false
  if (filters.vehicleType) params.vehicle_type = filters.vehicleType
  if (filters.batteryLevel) params.battery_level = filters.batteryLevel
  return params
}

export function toQueryString(params) {
  const search = new URLSearchParams()
  Object.entries(params)
    .filter(([, value]) => value !== undefined && value !== null && value !== '')
    .forEach(([key, value]) => search.append(key, String(value)))
  const text = search.toString()
  return text ? `?${text}` : ''
}

export const DEFAULT_FILTERS = {
  batteryMin: 0,
  batteryMax: 100,
  rangeMin: 0,
  rangeMax: 100,
  rangeCeiling: 100,
  availability: 'all',
  vehicleType: '',
  batteryLevel: '',
}

/** Préréglage du cas d'usage : véhicules dont la batterie est inférieure à 20 %. */
export function criticalPreset(filters) {
  return { ...filters, batteryMin: 0, batteryMax: 100, batteryLevel: 'critical' }
}

export function countActiveFilters(filters) {
  return Object.keys(filtersToParams(filters)).length
}

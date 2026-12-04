import { toQueryString } from './format.js'

// Même origine par défaut : nginx (prod) ou Vite (dev) relaie /api vers FastAPI.
const BASE_URL = (typeof import.meta !== 'undefined' && import.meta.env?.VITE_API_URL) || ''

export class ApiError extends Error {
  constructor(message, status) {
    super(message)
    this.status = status
  }
}

export async function apiGet(path, params = {}, { fetchImpl = fetch, signal, baseUrl = BASE_URL } = {}) {
  let response
  try {
    response = await fetchImpl(`${baseUrl}${path}${toQueryString(params)}`, {
      signal,
      headers: { Accept: 'application/json' },
    })
  } catch (error) {
    if (error?.name === 'AbortError') throw error
    throw new ApiError('API injoignable', 0)
  }
  if (!response.ok) {
    let detail = response.statusText
    try {
      const body = await response.json()
      if (typeof body?.detail === 'string') detail = body.detail
    } catch {
      /* corps non JSON : on garde le statusText */
    }
    throw new ApiError(detail || `HTTP ${response.status}`, response.status)
  }
  return response.json()
}

/** Charge toutes les données du dashboard en parallèle. */
export async function loadDashboard(params, hours, options = {}) {
  const get = (path, p) => apiGet(path, p, options)
  const settle = (promise) => promise.then((value) => value, () => null)
  const [kpis, vehicles, distributions, timeseries, ingestion, weather, types] = await Promise.all([
    get('/api/kpis', params),
    get('/api/vehicles', params),
    get('/api/stats/distributions', params),
    get('/api/stats/timeseries', { hours }),
    settle(get('/api/ingestion/latest')),
    settle(get('/api/weather/current')),
    settle(get('/api/vehicle-types')),
  ])
  return { kpis, vehicles, distributions, timeseries, ingestion, weather, types: types || [] }
}

export function loadHistory(bikeId, options = {}) {
  return apiGet(`/api/vehicles/${encodeURIComponent(bikeId)}/history`, { limit: 96 }, options)
}

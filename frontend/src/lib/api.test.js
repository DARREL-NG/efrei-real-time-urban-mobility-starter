import { describe, expect, it, vi } from 'vitest'
import { ApiError, apiGet, loadDashboard, loadHistory } from './api.js'

function response(body, { ok = true, status = 200, statusText = 'OK', json = true } = {}) {
  return {
    ok, status, statusText,
    json: json ? async () => body : async () => { throw new SyntaxError('not json') },
  }
}

describe('apiGet', () => {
  it('builds the URL with query params', async () => {
    const fetchImpl = vi.fn().mockResolvedValue(response({ ok: 1 }))
    await expect(apiGet('/api/kpis', { max_battery: 19.99 }, { fetchImpl, baseUrl: 'http://api' })).resolves.toEqual({ ok: 1 })
    expect(fetchImpl.mock.calls[0][0]).toBe('http://api/api/kpis?max_battery=19.99')
  })

  it('raises ApiError with backend detail', async () => {
    const fetchImpl = vi.fn().mockResolvedValue(response({ detail: 'Service indisponible' }, { ok: false, status: 503 }))
    await expect(apiGet('/x', {}, { fetchImpl })).rejects.toMatchObject({ message: 'Service indisponible', status: 503 })
  })

  it('falls back to statusText when body is not JSON', async () => {
    const fetchImpl = vi.fn().mockResolvedValue(response(null, { ok: false, status: 502, statusText: 'Bad Gateway', json: false }))
    await expect(apiGet('/x', {}, { fetchImpl })).rejects.toMatchObject({ message: 'Bad Gateway' })
    const empty = vi.fn().mockResolvedValue(response({}, { ok: false, status: 500, statusText: '' }))
    await expect(apiGet('/x', {}, { fetchImpl: empty })).rejects.toMatchObject({ message: 'HTTP 500' })
  })

  it('maps network errors and re-throws aborts', async () => {
    const down = vi.fn().mockRejectedValue(new TypeError('Failed to fetch'))
    await expect(apiGet('/x', {}, { fetchImpl: down })).rejects.toBeInstanceOf(ApiError)
    const abort = Object.assign(new Error('aborted'), { name: 'AbortError' })
    await expect(apiGet('/x', {}, { fetchImpl: vi.fn().mockRejectedValue(abort) })).rejects.toBe(abort)
  })
})

describe('loadDashboard', () => {
  it('loads all resources and tolerates optional failures', async () => {
    const fetchImpl = vi.fn(async (url) => {
      if (url.startsWith('/api/weather')) return response({ detail: 'none' }, { ok: false, status: 404 })
      if (url.startsWith('/api/vehicle-types')) return response(null, { ok: false, status: 500, json: false })
      return response({ url })
    })
    const data = await loadDashboard({ battery_level: 'critical' }, 6, { fetchImpl, baseUrl: '' })
    expect(data.kpis.url).toBe('/api/kpis?battery_level=critical')
    expect(data.timeseries.url).toBe('/api/stats/timeseries?hours=6')
    expect(data.weather).toBeNull()
    expect(data.types).toEqual([])
  })

  it('loads vehicle history with encoded id', async () => {
    const fetchImpl = vi.fn().mockResolvedValue(response({ points: [] }))
    await loadHistory('a/b', { fetchImpl, baseUrl: '' })
    expect(fetchImpl.mock.calls[0][0]).toBe('/api/vehicles/a%2Fb/history?limit=96')
  })
})

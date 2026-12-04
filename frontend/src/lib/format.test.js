import { describe, expect, it } from 'vitest'
import {
  BATTERY_COLORS, DEFAULT_FILTERS, batteryColor, batteryLevel, countActiveFilters, criticalPreset, filtersToParams,
  formatDateTime, formatNumber, formatPercent, formatTime, freshness, relativeAge, toQueryString,
} from './format.js'

describe('batteryLevel / batteryColor', () => {
  it.each([
    [0, 'critical'], [19.9, 'critical'], [20, 'low'], [39.9, 'low'], [40, 'ok'], [100, 'ok'],
    [null, 'unknown'], [undefined, 'unknown'], [Number.NaN, 'unknown'],
  ])('%s -> %s', (pct, level) => {
    expect(batteryLevel(pct)).toBe(level)
    expect(batteryColor(pct)).toBe(BATTERY_COLORS[level])
  })
})

describe('formatters', () => {
  it('formats numbers in French', () => {
    expect(formatNumber(4974).replace(/\s/g, ' ')).toBe('4 974')
    expect(formatNumber(54.04, 1)).toBe('54,0')
    expect(formatNumber(null)).toBe('—')
    expect(formatPercent(12.34)).toBe('12,3 %')
    expect(formatPercent(undefined)).toBe('—')
  })

  it('formats dates defensively', () => {
    expect(formatDateTime(null)).toBe('—')
    expect(formatDateTime('not a date')).toBe('—')
    expect(formatDateTime('2026-12-04T12:00:00Z')).toMatch(/04\/12/)
    expect(formatTime(null)).toBe('')
    expect(formatTime('bad')).toBe('')
    expect(formatTime('2026-12-04T12:05:00Z')).toMatch(/\d{2}:05/)
  })

  it('computes relative age', () => {
    const now = Date.parse('2026-12-04T12:00:00Z')
    expect(relativeAge(null, now)).toBeNull()
    expect(relativeAge('2026-12-04T11:59:30Z', now)).toBe('il y a 30 s')
    expect(relativeAge('2026-12-04T11:55:00Z', now)).toBe('il y a 5 min')
    expect(relativeAge('2026-12-04T09:00:00Z', now)).toBe('il y a 3 h')
    expect(relativeAge('2026-11-30T12:00:00Z', now)).toBe('il y a 4 j')
  })

  it('classifies freshness', () => {
    const now = Date.parse('2026-12-04T12:00:00Z')
    expect(freshness('2026-12-04T11:55:00Z', now)).toBe('fresh')
    expect(freshness('2026-12-04T11:40:00Z', now)).toBe('stale')
    expect(freshness('2026-12-04T10:00:00Z', now)).toBe('down')
    expect(freshness(null, now)).toBe('down')
  })
})

describe('filters', () => {
  it('omits neutral values', () => {
    expect(filtersToParams(DEFAULT_FILTERS)).toEqual({})
    expect(countActiveFilters(DEFAULT_FILTERS)).toBe(0)
  })

  it('maps every filter to API params', () => {
    const params = filtersToParams({
      ...DEFAULT_FILTERS, batteryMin: 10, batteryMax: 60, rangeMin: 5, rangeMax: 50,
      availability: 'available', vehicleType: 'dott_bicycle', batteryLevel: 'low',
    })
    expect(params).toEqual({
      min_battery: 10, max_battery: 60, min_range_km: 5, max_range_km: 50, available: true,
      vehicle_type: 'dott_bicycle', battery_level: 'low',
    })
    expect(filtersToParams({ ...DEFAULT_FILTERS, availability: 'unavailable' })).toEqual({ available: false })
  })

  it('critical preset targets battery < 20 %', () => {
    const preset = criticalPreset({ ...DEFAULT_FILTERS, batteryMin: 50 })
    expect(filtersToParams(preset)).toEqual({ battery_level: 'critical' })
  })

  it('builds query strings', () => {
    expect(toQueryString({})).toBe('')
    expect(toQueryString({ a: 1, b: '', c: null, d: true })).toBe('?a=1&d=true')
  })
})

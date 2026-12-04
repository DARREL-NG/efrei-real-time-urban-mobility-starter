import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { loadDashboard } from './lib/api.js'
import { DEFAULT_FILTERS, filtersToParams } from './lib/format.js'
import Header from './components/Header.jsx'
import Filters from './components/Filters.jsx'
import KpiGrid from './components/KpiGrid.jsx'
import FleetMap from './components/FleetMap.jsx'
import Charts from './components/Charts.jsx'
import CriticalList from './components/CriticalList.jsx'

const AUTO_REFRESH_MS = 60_000

export default function App() {
  const [filters, setFilters] = useState(DEFAULT_FILTERS)
  const [hours, setHours] = useState(24)
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)
  const [loading, setLoading] = useState(false)
  const [autoRefresh, setAutoRefresh] = useState(true)
  const [focus, setFocus] = useState(null)
  const controller = useRef(null)

  const params = useMemo(() => filtersToParams(filters), [filters])

  const refresh = useCallback(async () => {
    controller.current?.abort()
    const ctrl = new AbortController()
    controller.current = ctrl
    setLoading(true)
    try {
      const result = await loadDashboard(params, hours, { signal: ctrl.signal })
      setData(result)
      setError(null)
    } catch (err) {
      if (err.name !== 'AbortError') setError(err.message || 'Erreur inconnue')
    } finally {
      if (controller.current === ctrl) setLoading(false)
    }
  }, [params, hours])

  // Rechargement (avec anti-rebond) à chaque changement de filtre ou de période
  useEffect(() => {
    const timer = setTimeout(refresh, 250)
    return () => clearTimeout(timer)
  }, [refresh])

  useEffect(() => {
    if (!autoRefresh) return undefined
    const timer = setInterval(refresh, AUTO_REFRESH_MS)
    return () => clearInterval(timer)
  }, [autoRefresh, refresh])

  return (
    <div className="app">
      <Header
        ingestion={data?.ingestion}
        weather={data?.weather}
        loading={loading}
        autoRefresh={autoRefresh}
        onToggleAuto={() => setAutoRefresh((v) => !v)}
        onRefresh={refresh}
      />

      {error && (
        <div className="banner banner-error" role="alert">
          <strong>Données indisponibles :</strong> {error}. Nouvelle tentative au prochain rafraîchissement.
        </div>
      )}

      <div className="layout">
        <aside className="sidebar">
          <Filters
            filters={filters}
            onChange={setFilters}
            hours={hours}
            onHoursChange={setHours}
            types={data?.types || []}
          />
          <CriticalList vehicles={data?.vehicles?.items || []} onSelect={setFocus} />
        </aside>

        <main className="content">
          <KpiGrid kpis={data?.kpis} loading={!data && loading} />
          <FleetMap
            vehicles={data?.vehicles?.items || []}
            total={data?.vehicles?.total_matching ?? 0}
            focus={focus}
          />
          <Charts distributions={data?.distributions} timeseries={data?.timeseries} hours={hours} />
        </main>
      </div>

      <footer className="footer">
        Données : Dott GBFS (free_bike_status) & Open-Meteo · Disponibilité estimée = ni désactivé ni réservé
        (règle simplifiée, pas une garantie commerciale) · API <a href="/docs">/docs</a>
      </footer>
    </div>
  )
}

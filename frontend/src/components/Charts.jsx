import PropTypes from 'prop-types'
import {
  Area, AreaChart, Bar, BarChart, CartesianGrid, Cell, ComposedChart, Legend, Line, Pie, PieChart,
  ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts'
import {
  BATTERY_COLORS, LEVEL_LABELS, STATUS_COLORS, STATUS_LABELS, batteryLevel, formatNumber, formatTime,
} from '../lib/format.js'

const AXIS = { stroke: '#64748b', fontSize: 11, tickLine: false, axisLine: false }
const GRID = <CartesianGrid stroke="#1e293b" vertical={false} />
const TOOLTIP = {
  contentStyle: { background: '#0b1220', border: '1px solid #1e293b', borderRadius: 10, fontSize: 12 },
  labelStyle: { color: '#94a3b8' },
  cursor: { fill: 'rgba(148,163,184,0.08)' },
}

function ChartCard({ title, subtitle, children, wide }) {
  return (
    <article className={`card chart ${wide ? 'wide' : ''}`}>
      <div className="card-head">
        <div>
          <h3>{title}</h3>
          {subtitle && <p className="muted small">{subtitle}</p>}
        </div>
      </div>
      <div className="chart-body">{children}</div>
    </article>
  )
}

function periodLabel(hours) {
  if (hours >= 168) return '7 derniers jours'
  if (hours === 1) return 'dernière heure'
  return `${hours} dernières heures`
}

function legendText(label) {
  return <span className="legend-text">{label}</span>
}

function Empty() {
  return <div className="chart-empty">Pas encore assez d'historique — les points s'ajoutent à chaque ingestion (5 min).</div>
}

function Donut({ data, nameKey, colors, labels }) {
  const total = data.reduce((s, d) => s + d.count, 0)
  return (
    <ResponsiveContainer width="100%" height={220}>
      <PieChart>
        <Pie data={data} dataKey="count" isAnimationActive={false} nameKey={nameKey} innerRadius="58%" outerRadius="85%" paddingAngle={2}
          stroke="none">
          {data.map((d) => <Cell key={d[nameKey]} fill={colors[d[nameKey]]} />)}
        </Pie>
        <Tooltip {...TOOLTIP} formatter={(v, n) => [`${formatNumber(v)} (${total ? Math.round((v / total) * 100) : 0} %)`, labels[n] || n]} />
        <Legend formatter={(n) => legendText(labels[n] || n)} iconType="circle" />
        <text x="50%" y="45%" textAnchor="middle" dominantBaseline="middle" className="donut-total">{formatNumber(total)}</text>
      </PieChart>
    </ResponsiveContainer>
  )
}

export default function Charts({ distributions, timeseries, hours }) {
  const d = distributions || { battery: [], range: [], status: [], battery_level: [] }
  const points = (timeseries?.points || []).map((p) => ({ ...p, t: formatTime(p.snapshot_ts) }))
  const period = periodLabel(hours)
  const levels = d.battery_level.filter((l) => l.level !== 'unknown' || l.count > 0)

  return (
    <section className="charts">
      <ChartCard title="Répartition des niveaux de batterie" subtitle="Nombre de véhicules par tranche de 10 %">
        <ResponsiveContainer width="100%" height={220}>
          <BarChart data={d.battery}>
            {GRID}
            <XAxis dataKey="bucket" {...AXIS} interval={0} angle={-30} textAnchor="end" height={45} />
            <YAxis {...AXIS} width={40} />
            <Tooltip {...TOOLTIP} formatter={(v) => [formatNumber(v), 'Véhicules']} />
            <Bar dataKey="count" isAnimationActive={false} radius={[6, 6, 0, 0]}>
              {d.battery.map((b) => <Cell key={b.bucket} fill={BATTERY_COLORS[batteryLevel(b.min)]} />)}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </ChartCard>

      <ChartCard title="Distribution des autonomies" subtitle="Autonomie estimée (km)">
        <ResponsiveContainer width="100%" height={220}>
          <BarChart data={d.range}>
            {GRID}
            <XAxis dataKey="bucket" {...AXIS} interval={0} angle={-30} textAnchor="end" height={45} />
            <YAxis {...AXIS} width={40} />
            <Tooltip {...TOOLTIP} formatter={(v) => [formatNumber(v), 'Véhicules']} />
            <defs>
              <linearGradient id="rangeGrad" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="#38bdf8" />
                <stop offset="100%" stopColor="#6366f1" />
              </linearGradient>
            </defs>
            <Bar dataKey="count" isAnimationActive={false} fill="url(#rangeGrad)" radius={[6, 6, 0, 0]} />
          </BarChart>
        </ResponsiveContainer>
      </ChartCard>

      <ChartCard title="Répartition des statuts" subtitle="Disponible = ni désactivé ni réservé">
        <Donut data={d.status} nameKey="status" colors={STATUS_COLORS} labels={STATUS_LABELS} />
      </ChartCard>

      <ChartCard title="Niveaux de charge" subtitle="Seuils : 20 % et 40 %">
        <Donut data={levels} nameKey="level" colors={BATTERY_COLORS} labels={LEVEL_LABELS} />
      </ChartCard>

      <ChartCard title="Évolution de la batterie moyenne" subtitle={period} wide>
        {points.length < 2 ? <Empty /> : (
          <ResponsiveContainer width="100%" height={240}>
            <AreaChart data={points}>
              <defs>
                <linearGradient id="battGrad" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor="#22c55e" stopOpacity={0.45} />
                  <stop offset="100%" stopColor="#22c55e" stopOpacity={0} />
                </linearGradient>
              </defs>
              {GRID}
              <XAxis dataKey="t" {...AXIS} minTickGap={30} />
              <YAxis {...AXIS} width={40} unit="%" domain={['dataMin - 5', 'dataMax + 5']} tickFormatter={(v) => Math.round(v)} />
              <Tooltip {...TOOLTIP} formatter={(v) => [`${formatNumber(v, 1)} %`, 'Batterie moyenne']} />
              <Area isAnimationActive={false} type="monotone" dataKey="avg_battery" stroke="#22c55e" strokeWidth={2.5} fill="url(#battGrad)" />
            </AreaChart>
          </ResponsiveContainer>
        )}
      </ChartCard>

      <ChartCard title="Évolution des véhicules critiques" subtitle={`${period} · avec température (Open-Meteo)`} wide>
        {points.length < 2 ? <Empty /> : (
          <ResponsiveContainer width="100%" height={240}>
            <ComposedChart data={points}>
              {GRID}
              <XAxis dataKey="t" {...AXIS} minTickGap={30} />
              <YAxis yAxisId="n" {...AXIS} width={45} />
              <YAxis yAxisId="t" orientation="right" {...AXIS} width={40} unit="°" />
              <Tooltip {...TOOLTIP} />
              <Legend formatter={legendText} />
              <Area isAnimationActive={false} yAxisId="n" type="monotone" dataKey="critical" name="Critiques (< 20 %)" stroke="#f43f5e"
                fill="#f43f5e" fillOpacity={0.15} strokeWidth={2.5} />
              <Line isAnimationActive={false} yAxisId="n" type="monotone" dataKey="low" name="Faibles (20–40 %)" stroke="#f59e0b"
                strokeWidth={1.5} dot={false} />
              <Line isAnimationActive={false} yAxisId="t" type="monotone" dataKey="temperature_c" name="Température (°C)" stroke="#94a3b8"
                strokeDasharray="4 4" dot={false} />
            </ComposedChart>
          </ResponsiveContainer>
        )}
      </ChartCard>
    </section>
  )
}

ChartCard.propTypes = {
  title: PropTypes.string.isRequired,
  subtitle: PropTypes.string,
  children: PropTypes.node.isRequired,
  wide: PropTypes.bool,
}

Donut.propTypes = {
  data: PropTypes.arrayOf(PropTypes.object).isRequired,
  nameKey: PropTypes.string.isRequired,
  colors: PropTypes.objectOf(PropTypes.string).isRequired,
  labels: PropTypes.objectOf(PropTypes.string).isRequired,
}

Charts.propTypes = {
  distributions: PropTypes.shape({
    battery: PropTypes.array, range: PropTypes.array, status: PropTypes.array, battery_level: PropTypes.array,
  }),
  timeseries: PropTypes.shape({ points: PropTypes.array }),
  hours: PropTypes.number.isRequired,
}

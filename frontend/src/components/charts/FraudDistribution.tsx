import { BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Cell } from 'recharts'
import type { FraudSummaryItem } from '@/lib/schemas'

interface FraudDistributionProps {
  data: FraudSummaryItem[]
}

export function FraudDistribution({ data }: FraudDistributionProps) {
  // Backend returns [{enumerator_name, scores: [float]}]
  // Compute average per enumerator for the bar chart
  const chartData = data.map(d => ({
    name: d.enumerator_name,
    score: d.scores.length > 0
      ? d.scores.reduce((a, b) => a + b, 0) / d.scores.length
      : 0,
    count: d.scores.length,
  }))

  const getColor = (score: number) => {
    if (score < 0.3) return 'var(--color-accent)' // Green
    if (score < 0.7) return 'var(--color-warning)' // Amber
    return 'var(--color-danger)' // Red
  }

  return (
    <div className="h-[300px] w-full">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart
          data={chartData}
          margin={{ top: 20, right: 30, left: 0, bottom: 5 }}
        >
          <CartesianGrid strokeDasharray="3 3" stroke="var(--color-border)" vertical={false} />
          <XAxis 
            dataKey="name" 
            stroke="var(--color-text-muted)" 
            tick={{ fill: 'var(--color-text-secondary)', fontSize: 12 }} 
            tickLine={false}
            axisLine={false}
          />
          <YAxis 
            stroke="var(--color-text-muted)"
            tick={{ fill: 'var(--color-text-secondary)', fontSize: 12 }}
            tickLine={false}
            axisLine={false}
            domain={[0, 1]}
          />
          <Tooltip 
            cursor={{ fill: 'var(--color-bg-hover)' }}
            contentStyle={{ 
              backgroundColor: 'var(--color-bg-secondary)', 
              border: '1px solid var(--color-border)',
              borderRadius: '8px',
              color: 'var(--color-text-primary)'
            }}
            formatter={(value: any) => [value?.toFixed(2), 'Avg Suspicion Score']}
          />
          <Bar dataKey="score" radius={[4, 4, 0, 0]}>
            {chartData.map((entry, index) => (
              <Cell key={`cell-${index}`} fill={getColor(entry.score)} />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}

import { BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer } from 'recharts'

interface AnswerDistributionProps {
  data: Array<{
    value: string
    count: number
  }>
}

export function AnswerDistribution({ data }: AnswerDistributionProps) {
  return (
    <div className="h-[300px] w-full">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart
          data={data}
          layout="vertical"
          margin={{ top: 5, right: 30, left: 20, bottom: 5 }}
        >
          <CartesianGrid strokeDasharray="3 3" stroke="var(--color-border)" horizontal={false} />
          <XAxis 
            type="number"
            stroke="var(--color-text-muted)" 
            tick={{ fill: 'var(--color-text-secondary)', fontSize: 12 }}
            tickLine={false}
            axisLine={false}
          />
          <YAxis 
            dataKey="value" 
            type="category"
            stroke="var(--color-text-muted)" 
            tick={{ fill: 'var(--color-text-primary)', fontSize: 12 }}
            tickLine={false}
            axisLine={false}
            width={150}
          />
          <Tooltip 
            cursor={{ fill: 'var(--color-bg-hover)' }}
            contentStyle={{ 
              backgroundColor: 'var(--color-bg-secondary)', 
              border: '1px solid var(--color-border)',
              borderRadius: '8px',
              color: 'var(--color-text-primary)'
            }}
          />
          <Bar dataKey="count" fill="var(--color-accent)" radius={[0, 4, 4, 0]} barSize={24} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}

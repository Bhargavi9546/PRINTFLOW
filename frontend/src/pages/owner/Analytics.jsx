import { ResponsiveContainer, LineChart, Line, BarChart, Bar, XAxis, YAxis, Tooltip, CartesianGrid, PieChart, Pie, Cell, Legend } from 'recharts'
import { ClipboardList, IndianRupee, Clock, AlertTriangle, TrendingUp } from 'lucide-react'
import { api, inr, fmtDate } from '../../api'
import { Card, CardHeader, Empty, ErrorBox, PageHeader, Spinner, Stat, useLoad } from '../../components/ui'
import Insights from './Insights'

const COLORS = ['#6366f1', '#8b5cf6', '#0ea5e9', '#10b981', '#f59e0b', '#f43f5e', '#64748b', '#14b8a6', '#ec4899']
const ax = { tick: { fontSize: 12, fill: '#64748b' }, axisLine: false, tickLine: false }

export default function Analytics() {
  const { data, loading, error } = useLoad(() => api('/api/owner/analytics', { auth: true }))
  if (loading) return <Spinner />
  if (error) return <ErrorBox error={error} />
  const month = (m) => new Date(m + '-01').toLocaleDateString('en-IN', { month: 'short', year: '2-digit' })
  return (
    <>
      <PageHeader title="Analytics & AI insights" subtitle="Calculated live from your shop's database." />
      <Insights />
      <h2 className="mb-3 text-sm font-semibold uppercase tracking-wide text-slate-500">All-time overview</h2>
      <div className="grid grid-cols-2 gap-4 md:grid-cols-5">
        <Stat label="Total orders" value={data.total_orders} icon={ClipboardList} />
        <Stat label="Revenue" value={inr(data.revenue)} icon={IndianRupee} tone="green" />
        <Stat label="Avg order value" value={inr(data.avg_order_value)} icon={TrendingUp} tone="violet" />
        <Stat label="Pending orders" value={data.pending_orders} icon={Clock} tone="amber" />
        <Stat label="Delayed orders" value={data.delayed_orders.length} icon={AlertTriangle} tone="rose" />
      </div>
      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <Card><CardHeader title="Monthly order trend" />
          <div className="h-64 p-4"><ResponsiveContainer><LineChart data={data.monthly}><CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
            <XAxis dataKey="month" tickFormatter={month} {...ax} /><YAxis allowDecimals={false} width={30} {...ax} /><Tooltip labelFormatter={month} />
            <Line dataKey="orders" name="Orders" stroke="#6366f1" strokeWidth={2} dot={{ r: 3 }} /></LineChart></ResponsiveContainer></div></Card>
        <Card><CardHeader title="Monthly revenue" />
          <div className="h-64 p-4"><ResponsiveContainer><BarChart data={data.monthly}><CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
            <XAxis dataKey="month" tickFormatter={month} {...ax} /><YAxis width={50} tickFormatter={v => '₹' + (v / 1000).toFixed(0) + 'k'} {...ax} /><Tooltip formatter={inr} labelFormatter={month} />
            <Bar dataKey="revenue" name="Revenue" fill="#8b5cf6" radius={[4, 4, 0, 0]} barSize={30} /></BarChart></ResponsiveContainer></div></Card>
        <Card><CardHeader title="Most requested products" />
          <div className="h-64 p-4"><ResponsiveContainer><BarChart data={data.top_products} layout="vertical"><CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" horizontal={false} />
            <XAxis type="number" allowDecimals={false} {...ax} /><YAxis type="category" dataKey="product" width={110} {...ax} /><Tooltip />
            <Bar dataKey="orders" name="Orders" fill="#0ea5e9" radius={[0, 4, 4, 0]} barSize={22} /></BarChart></ResponsiveContainer></div></Card>
        <Card><CardHeader title="Orders by status" />
          <div className="h-64 p-4"><ResponsiveContainer><PieChart><Pie data={data.status_breakdown} dataKey="count" nameKey="status" innerRadius={55} outerRadius={85} paddingAngle={2}>
            {data.status_breakdown.map((_, i) => <Cell key={i} fill={COLORS[i % COLORS.length]} />)}</Pie><Tooltip /><Legend layout="vertical" align="right" verticalAlign="middle" wrapperStyle={{ fontSize: 11 }} /></PieChart></ResponsiveContainer></div></Card>
      </div>
      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <Card><CardHeader title="Delayed orders" subtitle="Past their approved / estimated date and not finished" icon={AlertTriangle} />
          {data.delayed_orders.length ? <ul className="divide-y divide-slate-100">{data.delayed_orders.map(o => <li key={o.id} className="flex justify-between px-5 py-2.5 text-sm"><span className="font-medium">{o.ref}</span><span className="text-rose-600">due {fmtDate(o.deadline)} · {o.status}</span></li>)}</ul> : <Empty title="No delayed orders" />}</Card>
        <Card><CardHeader title="Deadline risk" subtitle="Estimated completion later than customer request" icon={Clock} />
          {data.deadline_risk.length ? <ul className="divide-y divide-slate-100">{data.deadline_risk.map(o => <li key={o.id} className="flex justify-between px-5 py-2.5 text-sm"><span className="font-medium">{o.ref}</span><span className="text-amber-700">asked {fmtDate(o.requested)} · est. {fmtDate(o.estimated)}</span></li>)}</ul> : <Empty title="No deadline conflicts" />}</Card>
      </div>
    </>
  )
}

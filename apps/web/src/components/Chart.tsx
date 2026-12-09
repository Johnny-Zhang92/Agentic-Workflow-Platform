import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

export type BenchmarkMetrics = {
  theory_bias?: number | null;
  q_learning?: { optimal_action_rate?: number; mean_bias?: number };
  double_q_learning?: { optimal_action_rate?: number; mean_bias?: number };
};

const COLORS = ["#6366f1", "#10b981"];

export function ExperimentChart({ metrics }: { metrics: BenchmarkMetrics }) {
  const rows = [
    {
      name: "Q-learning",
      mean_bias: metrics.q_learning?.mean_bias ?? 0,
      optimal_action_rate: metrics.q_learning?.optimal_action_rate ?? 0,
    },
    {
      name: "Double Q",
      mean_bias: metrics.double_q_learning?.mean_bias ?? 0,
      optimal_action_rate: metrics.double_q_learning?.optimal_action_rate ?? 0,
    },
  ];
  if (!metrics.q_learning && !metrics.double_q_learning) {
    return <div className="text-xs text-muted-foreground">该实验没有可绘制的指标。</div>;
  }
  return (
    <div className="space-y-4">
      <div>
        <div className="mb-1 text-xs font-medium text-muted-foreground">
          过估计偏差（mean bias，越低越好）
          {typeof metrics.theory_bias === "number" && (
            <span className="ml-2 text-muted-foreground/80">
              理论静态最大值偏差 ≈ {metrics.theory_bias.toFixed(3)}
            </span>
          )}
        </div>
        <ResponsiveContainer width="100%" height={180}>
          <BarChart data={rows} margin={{ top: 8, right: 12, bottom: 0, left: -18 }}>
            <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#22262e" />
            <XAxis dataKey="name" tick={{ fontSize: 12 }} axisLine={false} tickLine={false} />
            <YAxis tick={{ fontSize: 11 }} axisLine={false} tickLine={false} />
            <Tooltip
              contentStyle={{ fontSize: 12, borderRadius: 8, border: "1px solid #2a2f38", background: "#12151a", color: "#e5e7eb" }}
              formatter={(value: number) => value.toFixed(4)}
            />

            <Bar dataKey="mean_bias" radius={[6, 6, 0, 0]}>
              {rows.map((_, index) => (
                <Cell key={index} fill={COLORS[index % COLORS.length]} />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>

      <div>
        <div className="mb-1 text-xs font-medium text-muted-foreground">最优动作率（optimal action rate，越高越好）</div>
        <ResponsiveContainer width="100%" height={180}>
          <BarChart data={rows} margin={{ top: 8, right: 12, bottom: 0, left: -18 }}>
            <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#22262e" />
            <XAxis dataKey="name" tick={{ fontSize: 12 }} axisLine={false} tickLine={false} />
            <YAxis domain={[0, 1]} tick={{ fontSize: 11 }} axisLine={false} tickLine={false} />
            <Tooltip
              contentStyle={{ fontSize: 12, borderRadius: 8, border: "1px solid #2a2f38", background: "#12151a", color: "#e5e7eb" }}
              formatter={(value: number) => value.toFixed(3)}
            />
            <Legend wrapperStyle={{ fontSize: 11 }} />
            <Bar dataKey="optimal_action_rate" name="最优动作率" radius={[6, 6, 0, 0]}>
              {rows.map((_, index) => (
                <Cell key={index} fill={COLORS[index % COLORS.length]} />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}

type MetricCardProps = {
  label: string;
  value: string;
  meta: string;
  tone?: "good" | "bad" | "neutral";
};

export function MetricCard({ label, value, meta, tone = "neutral" }: MetricCardProps) {
  return (
    <section className={`metric-card ${tone}`}>
      <span>{label}</span>
      <strong>{value}</strong>
      <small>{meta}</small>
    </section>
  );
}

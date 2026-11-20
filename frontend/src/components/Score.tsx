import type { Recommendation } from "../api";

const BADGE_CLASS: Record<Recommendation, string> = {
  "Strong Yes": "badge-strong-yes",
  Yes: "badge-yes",
  Maybe: "badge-maybe",
  No: "badge-no",
};

export function RecommendationBadge({ value }: { value: Recommendation }) {
  return <span className={`badge ${BADGE_CLASS[value]}`}>{value}</span>;
}

// Same bands as the scoring guidance in the evaluation prompt
export function scoreColor(score: number): string {
  if (score >= 90) return "var(--good)";
  if (score >= 70) return "var(--ok)";
  if (score >= 50) return "var(--warn)";
  return "var(--bad)";
}

export function Score({ value }: { value: number }) {
  return (
    <span className="score" aria-label={`Fit score ${value} out of 100`}>
      <span className="score-num">{value}</span>
      <span className="score-bar" aria-hidden="true">
        <span style={{ width: `${value}%`, background: scoreColor(value) }} />
      </span>
    </span>
  );
}

export function Chips({ items, tone, empty = "—" }: { items: string[]; tone?: "good" | "warn" | "bad"; empty?: string }) {
  if (!items.length) return <span className="muted small">{empty}</span>;
  return (
    <div className="tags">
      {items.map((item, i) => (
        <span key={`${item}-${i}`} className={`chip${tone ? ` chip-${tone}` : ""}`}>
          {item}
        </span>
      ))}
    </div>
  );
}

export function displayName(name: string | null): string {
  return name?.trim() || "Unknown";
}

import type { CandidateResult } from "../api";

export function formatYears(years: number): string {
  if (years < 1) return "Less than 1 year";
  const rounded = Math.round(years * 2) / 2; // nearest half year
  return `${rounded} ${rounded === 1 ? "year" : "years"}`;
}

// Years of experience and education, each shown only when the resume has it
export default function CandidateFacts({ candidate }: { candidate: CandidateResult }) {
  const years = candidate.years_experience;
  const education = candidate.education ?? [];
  if (years == null && !education.length) return null;
  return (
    <div className="facts">
      {years != null && (
        <div className="fact">
          <div className="fact-label">Years of experience</div>
          <div className="fact-value">{formatYears(years)}</div>
        </div>
      )}
      {education.length > 0 && (
        <div className="fact">
          <div className="fact-label">Education</div>
          <ul className="fact-list">
            {education.map((e, i) => (
              <li key={i}>{e}</li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

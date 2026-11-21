import { useCallback } from "react";
import { api, type CandidateResult } from "../api";
import Dialog from "./Dialog";
import DocumentText from "./DocumentText";
import { RecommendationBadge, displayName } from "./Score";

export default function ResumeDialog({
  demoId,
  candidate,
  onClose,
}: {
  demoId: string;
  candidate: CandidateResult;
  onClose: () => void;
}) {
  const load = useCallback(
    () => api.demoResume(demoId, candidate.resume_file).then((r) => r.text),
    [demoId, candidate.resume_file],
  );
  return (
    <Dialog
      title={displayName(candidate.candidate_name)}
      subtitle={candidate.resume_file}
      onClose={onClose}
      actions={
        <>
          <span className="small">
            Fit score <strong>{candidate.overall_fit_score}</strong>
          </span>
          <RecommendationBadge value={candidate.recommendation} />
          <a className="btn btn-primary btn-sm" href={api.demoResumePdfUrl(demoId, candidate.resume_file)} download>
            Download PDF
          </a>
        </>
      }
    >
      <DocumentText load={load} />
      <p className="small muted" style={{ marginBottom: 0 }}>
        Text extracted from the resume file. Layout and formatting aren't kept.
      </p>
    </Dialog>
  );
}

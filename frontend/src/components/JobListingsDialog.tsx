import { useCallback, useState } from "react";
import { api, type DemoSummary } from "../api";
import Dialog from "./Dialog";
import DocumentText from "./DocumentText";

interface Props {
  demos: DemoSummary[];
  initialId?: string | null;
  onShowResults: (id: string) => void;
  onClose: () => void;
}

// All demo job listings by title; picking one shows its full description
export default function JobListingsDialog({ demos, initialId = null, onShowResults, onClose }: Props) {
  const [selectedId, setSelectedId] = useState<string | null>(initialId);
  const selected = demos.find((d) => d.id === selectedId);
  const load = useCallback(() => api.demoJob(selectedId!).then((j) => j.text), [selectedId]);

  if (!selected) {
    return (
      <Dialog title="Job listings" subtitle={`${demos.length} sample job descriptions`} onClose={onClose}>
        <ul className="listings">
          {demos.map((d) => (
            <li key={d.id}>
              <button type="button" className="listing" onClick={() => setSelectedId(d.id)}>
                <span className="listing-title">{d.title}</span>
                <span className="small muted">
                  {d.candidates} candidates screened · top score {d.top_score ?? "—"}
                </span>
                <span className="chev" aria-hidden="true">
                  ›
                </span>
              </button>
            </li>
          ))}
        </ul>
      </Dialog>
    );
  }

  return (
    <Dialog
      title={selected.title}
      subtitle={selected.job_file}
      onClose={onClose}
      actions={
        <>
          <button type="button" className="btn btn-ghost" onClick={() => setSelectedId(null)}>
            ‹ All listings
          </button>
          <button type="button" className="btn btn-primary" onClick={() => onShowResults(selected.id)}>
            See ranked candidates
          </button>
        </>
      }
    >
      <DocumentText load={load} />
    </Dialog>
  );
}

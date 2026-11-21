import { useEffect, useRef } from "react";

interface Props {
  title: React.ReactNode;
  subtitle?: React.ReactNode;
  onClose: () => void;
  actions?: React.ReactNode;
  children: React.ReactNode;
}

// Native <dialog>: focus trapping, Escape to close and the backdrop come from the browser
export default function Dialog({ title, subtitle, onClose, actions, children }: Props) {
  const ref = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const dialog = ref.current;
    if (dialog && !dialog.open) dialog.showModal();
    document.body.style.overflow = "hidden";
    return () => {
      document.body.style.overflow = "";
    };
  }, []);

  return (
    <dialog
      ref={ref}
      className="dialog"
      aria-labelledby="dialog-title"
      onClose={onClose}
      onClick={(e) => {
        if (e.target === ref.current) onClose(); // click on the backdrop
      }}
    >
      <div className="dialog-head">
        <div style={{ minWidth: 0 }}>
          <h2 id="dialog-title">{title}</h2>
          {subtitle && <div className="small muted">{subtitle}</div>}
        </div>
        <button type="button" className="btn btn-ghost dialog-close" onClick={onClose} aria-label="Close">
          ✕
        </button>
      </div>
      {actions && <div className="dialog-actions">{actions}</div>}
      <div className="dialog-body">{children}</div>
    </dialog>
  );
}

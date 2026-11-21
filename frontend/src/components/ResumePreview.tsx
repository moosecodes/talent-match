import type { Contact, ResumeContent } from "../api";

// On-page preview of the tailored resume; the PDF and DOCX follow the same order
export default function ResumePreview({ name, contact, resume }: { name: string; contact: Contact; resume: ResumeContent }) {
  const contactLine = [contact.location, contact.phone, contact.email, ...(contact.links ?? [])].filter(Boolean);
  const dates = (s?: string | null, e?: string | null) => (s && e ? `${s} – ${e}` : s || e || "");

  return (
    <article className="resume-doc" aria-label="Tailored resume preview">
      <header>
        <h2 className="resume-name">{name}</h2>
        {resume.headline && <div className="resume-headline">{resume.headline}</div>}
        {contactLine.length > 0 && <div className="resume-contact">{contactLine.join(" · ")}</div>}
      </header>

      {resume.summary && (
        <Section title="Summary">
          <p>{resume.summary}</p>
        </Section>
      )}

      {resume.experience.length > 0 && (
        <Section title="Experience">
          {resume.experience.map((job, i) => (
            <div key={i} className="resume-role">
              <div className="resume-role-head">
                <strong>
                  {job.title}, {job.company}
                </strong>
                <span>{[job.location, dates(job.start, job.end)].filter(Boolean).join(" | ")}</span>
              </div>
              <ul>
                {job.bullets.map((b, j) => (
                  <li key={j}>{b}</li>
                ))}
              </ul>
            </div>
          ))}
        </Section>
      )}

      {resume.projects.length > 0 && (
        <Section title="Projects">
          {resume.projects.map((p, i) => (
            <p key={i}>
              <strong>{p.name}</strong>: {p.description}
            </p>
          ))}
        </Section>
      )}

      {resume.education.length > 0 && (
        <Section title="Education">
          {resume.education.map((ed, i) => (
            <p key={i}>
              <strong>{ed.degree}</strong>
              {[ed.school, ed.year].filter(Boolean).map((x) => `, ${x}`)}
              {ed.details ? ` — ${ed.details}` : ""}
            </p>
          ))}
        </Section>
      )}

      {resume.skills.length > 0 && (
        <Section title="Skills">
          {resume.skills.map((s, i) => (
            <p key={i}>
              <strong>{s.category}:</strong> {s.items.join(", ")}
            </p>
          ))}
        </Section>
      )}

      {resume.certifications.length > 0 && (
        <Section title="Certifications">
          <ul>
            {resume.certifications.map((c, i) => (
              <li key={i}>{c}</li>
            ))}
          </ul>
        </Section>
      )}

      {resume.work_authorization && <p className="resume-note">{resume.work_authorization}</p>}
    </article>
  );
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section>
      <h3>{title}</h3>
      {children}
    </section>
  );
}

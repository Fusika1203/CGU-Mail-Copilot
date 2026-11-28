// Keeps ISO dates (2026-12-15) on one line; browsers otherwise break them at the hyphen.
export default function NoBreakDates({ text }: { text: string }) {
  const parts = text.split(/(\d{4}-\d{2}-\d{2})/g);
  return <>{parts.map((p, i) => (i % 2 ? <span key={i} className="nowrap">{p}</span> : p))}</>;
}

import type { Priority } from '../../types';

/** Priority marker. Shape carries the meaning as much as color does:
 *  High = filled square, Medium = filled circle, Low = hollow ring. */
export default function Seal({ priority, withLabel = false, size = 'md' }: {
  priority: Priority; withLabel?: boolean; size?: 'sm' | 'md' | 'lg';
}) {
  const mark = <span className={`pmark pmark-${priority.toLowerCase()} pmark-${size}`} aria-hidden="true" />;
  if (!withLabel) return <span className="pmark-wrap" role="img" aria-label={`${priority} priority`}>{mark}</span>;
  return (
    <span className={`pmark-wrap pmark-labelled ptext-${priority.toLowerCase()}`}>
      {mark}
      <span>{priority}</span>
    </span>
  );
}

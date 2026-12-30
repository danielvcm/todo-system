import type { ReactNode } from 'react';
import { messages } from '../i18n/en';

export interface OccurrenceRowProps {
  title: string;
  assignee?: string;
  assignmentScope?: 'individual' | 'shared' | 'unassigned';
  dueLabel?: string;
  overdue?: boolean;
  recurrence?: boolean;
  completed?: boolean;
  onComplete?: () => void;
  onSkip?: () => void;
  actionPending?: boolean;
  children?: ReactNode;
}

function OccurrenceRow({
  title,
  assignee,
  assignmentScope,
  dueLabel,
  overdue = false,
  recurrence = false,
  completed = false,
  onComplete,
  onSkip,
  actionPending = false,
  children
}: OccurrenceRowProps) {
  return (
    <article className="card occurrence-row" aria-label={`Occurrence ${title}`}>
      <div className="occurrence-row__content">
        <div className="occurrence-row__title-row">
          <h3>{title}</h3>
          {overdue && !completed ? (
            <span className="pill pill--overdue">{messages.overdue}</span>
          ) : null}
          {completed ? <span className="pill">Completed</span> : null}
        </div>
        {assignmentScope === 'shared' ? (
          <p className="meta">{messages.sharedTask}</p>
        ) : assignmentScope === 'unassigned' ? (
          <p className="meta">{messages.unassigned}</p>
        ) : assignee ? (
          <p className="meta">{messages.assignedTo}: {assignee}</p>
        ) : null}
        {dueLabel ? <p className="meta">{dueLabel}</p> : null}
        {recurrence ? <p className="meta">{messages.recurrence}</p> : null}
        {children}
      </div>
      <button
        type="button"
        className="primary-button"
        aria-label={`${messages.markComplete} ${title}`}
        onClick={onComplete}
        disabled={actionPending || completed}
      >
        {messages.markComplete}
      </button>
      {recurrence && onSkip ? (
        <button
          type="button"
          className="secondary-button"
          aria-label={`${messages.skipOccurrence} ${title}`}
          onClick={onSkip}
          disabled={actionPending || completed}
        >
          {messages.skipOccurrence}
        </button>
      ) : null}
    </article>
  );
}

export default OccurrenceRow;

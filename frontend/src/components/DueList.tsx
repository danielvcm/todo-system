import { useEffect, useState } from 'react';
import { messages } from '../i18n/en';
import { request } from '../services/haConnector';
import OccurrenceRow from './OccurrenceRow';

interface OccurrenceItem {
  occurrence_id?: number;
  task_id?: number;
  due_date?: string;
  completed_at?: string | null;
  task?: {
    id?: number;
    title?: string;
    assignment_scope?: 'individual' | 'shared' | 'unassigned';
    assignee_username?: string | null;
    assignee_usernames?: string[];
    due_date?: string | null;
    start_due_date?: string | null;
    end_due_date?: string | null;
    recurrence_rule?: string | Record<string, unknown> | null;
  };
}

function localIsoDate(): string {
  const now = new Date();
  const year = now.getFullYear();
  const month = String(now.getMonth() + 1).padStart(2, '0');
  const day = String(now.getDate()).padStart(2, '0');
  return `${year}-${month}-${day}`;
}

interface DueListProps {
  queryDate?: string;
}

function DueList({ queryDate: queryDateProp }: DueListProps) {
  const [items, setItems] = useState<OccurrenceItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [actionPending, setActionPending] = useState(false);
  const [reload, setReload] = useState(0);
  const [defaultQueryDate] = useState(localIsoDate);
  const queryDate = queryDateProp ?? defaultQueryDate;

  useEffect(() => {
    let isMounted = true;

    setLoading(true);
    setError(null);
    request('list_due', { date: queryDate })
      .then((response) => {
        if (!isMounted) {
          return;
        }
        setItems(response.occurrences as OccurrenceItem[]);
        setLoading(false);
      })
      .catch((err: Error) => {
        if (!isMounted) {
          return;
        }
        setError(err.message || messages.error);
        setLoading(false);
      });

    return () => {
      isMounted = false;
    };
  }, [queryDate, reload]);

  const completeOccurrence = async (item: OccurrenceItem) => {
    if (item.task_id === undefined || !item.due_date) {
      setError(messages.actionError);
      return;
    }
    setActionPending(true);
    setError(null);
    try {
      const result = await request('complete_occurrence', {
        task_id: item.task_id,
        due_date: item.due_date
      });
      setNotice(
        result.already_completed
          ? messages.alreadyCompleted
          : result.completed.completed_by_username
            ? `${messages.completed} ${messages.completedBy} ${result.completed.completed_by_username}.`
            : messages.completed
      );
      setReload((value) => value + 1);
    } catch {
      setError(messages.actionError);
    } finally {
      setActionPending(false);
    }
  };

  const skipOccurrence = async (item: OccurrenceItem) => {
    if (item.task_id === undefined || !item.due_date) {
      setError(messages.actionError);
      return;
    }
    setActionPending(true);
    setError(null);
    try {
      const result = await request('skip_occurrence', {
        task_id: item.task_id,
        due_date: item.due_date
      });
      setNotice(
        result.next_due_date
          ? `${messages.skippedUntil} ${result.next_due_date}`
          : messages.recurrenceEnded
      );
      setReload((value) => value + 1);
    } catch {
      setError(messages.actionError);
    } finally {
      setActionPending(false);
    }
  };

  if (loading) {
    return <p className="state-card">{messages.loading}</p>;
  }

  if (error) {
    return <p className="state-card error">{error}</p>;
  }

  if (!items.length) {
    return (
      <>
        {notice ? <p className="state-card" role="status">{notice}</p> : null}
        <p className="state-card">{messages.empty}</p>
      </>
    );
  }

  return (
    <>
      {notice ? <p className="state-card" role="status">{notice}</p> : null}
      <div className="list-stack" role="list">
        {items.map((item) => {
          const isOverdue = Boolean(
            !item.completed_at && item.due_date && item.due_date < queryDate
          );
          const dueLabel = item.task?.start_due_date && item.task?.end_due_date
            ? `Due window ${item.task.start_due_date} – ${item.task.end_due_date}`
            : item.due_date
              ? `Due ${item.due_date}`
              : undefined;
          return (
            <OccurrenceRow
              key={item.occurrence_id ?? `${item.task_id}-${item.due_date}`}
              title={item.task?.title ?? 'Untitled'}
              assignee={item.task?.assignee_username ?? undefined}
              assignmentScope={item.task?.assignment_scope}
              dueLabel={dueLabel}
              overdue={isOverdue}
              recurrence={Boolean(item.task?.recurrence_rule)}
              completed={Boolean(item.completed_at)}
              actionPending={actionPending}
              onComplete={() => void completeOccurrence(item)}
              onSkip={() => void skipOccurrence(item)}
            />
          );
        })}
      </div>
    </>
  );
}

export default DueList;

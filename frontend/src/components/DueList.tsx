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
    recurrence_rule?: string | Record<string, unknown> | null;
  };
}

function DueList() {
  const [items, setItems] = useState<OccurrenceItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let isMounted = true;

    request('list_due', { date: new Date().toISOString().slice(0, 10) })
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
  }, []);

  if (loading) {
    return <p className="state-card">{messages.loading}</p>;
  }

  if (error) {
    return <p className="state-card error">{error}</p>;
  }

  if (!items.length) {
    return <p className="state-card">{messages.empty}</p>;
  }

  return (
    <div className="list-stack" role="list">
      {items.map((item) => (
        <OccurrenceRow
          key={item.occurrence_id ?? `${item.task_id}-${item.due_date}`}
          title={item.task?.title ?? 'Untitled'}
          assignee={item.task?.assignee_username ?? undefined}
          assignmentScope={item.task?.assignment_scope}
          dueLabel={item.due_date ? `Due ${item.due_date}` : undefined}
          recurrence={Boolean(item.task?.recurrence_rule)}
          completed={Boolean(item.completed_at)}
          onComplete={() => undefined}
        />
      ))}
    </div>
  );
}

export default DueList;

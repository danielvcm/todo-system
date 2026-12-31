import { FormEvent, useCallback, useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { messages } from '../i18n/en';
import {
  request,
  type TaskHistoryResult,
  type TaskRecord,
} from '../services/haConnector';

const HISTORY_PAGE_SIZE = 10;

function localIsoDate(): string {
  const now = new Date();
  const year = now.getFullYear();
  const month = String(now.getMonth() + 1).padStart(2, '0');
  const day = String(now.getDate()).padStart(2, '0');
  return `${year}-${month}-${day}`;
}

function TaskDetail() {
  const { taskId } = useParams<{ taskId: string }>();
  const numericTaskId = Number(taskId);

  const [task, setTask] = useState<TaskRecord | null>(null);
  const [members, setMembers] = useState<string[]>([]);
  const [scope, setScope] = useState<'individual' | 'shared' | 'unassigned'>('unassigned');
  const [assignee, setAssignee] = useState('');
  const [completionDate, setCompletionDate] = useState(localIsoDate);

  const [history, setHistory] = useState<TaskHistoryResult['occurrences']>([]);
  const [historyTotal, setHistoryTotal] = useState(0);
  const [historyOffset, setHistoryOffset] = useState(0);
  const [fromDate, setFromDate] = useState('');
  const [toDate, setToDate] = useState('');

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actionStatus, setActionStatus] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const loadHistory = useCallback(async () => {
    if (!Number.isInteger(numericTaskId) || numericTaskId <= 0) return;
    const params: Record<string, unknown> = {
      task_id: numericTaskId,
      limit: HISTORY_PAGE_SIZE,
      offset: historyOffset,
    };
    if (fromDate) params.from_date = fromDate;
    if (toDate) params.to_date = toDate;
    const result = await request('get_task_history', params);
    setHistory(result.occurrences ?? []);
    setHistoryTotal(result.total ?? 0);
  }, [numericTaskId, historyOffset, fromDate, toDate]);

  useEffect(() => {
    if (!Number.isInteger(numericTaskId) || numericTaskId <= 0) {
      setError(messages.taskNotFound);
      setLoading(false);
      return;
    }
    let cancelled = false;
    setLoading(true);
    setError(null);

    Promise.all([
      request('list_tasks', { limit: 200, offset: 0 }),
      request('list_users'),
      request('get_task_history', {
        task_id: numericTaskId,
        limit: HISTORY_PAGE_SIZE,
        offset: historyOffset,
        ...(fromDate ? { from_date: fromDate } : {}),
        ...(toDate ? { to_date: toDate } : {}),
      }),
    ])
      .then(([tasksResult, usersResult, historyResult]) => {
        if (cancelled) return;
        const found = (tasksResult.tasks ?? []).find((item) => item.id === numericTaskId) ?? null;
        if (!found) {
          setError(messages.taskNotFound);
          return;
        }
        setTask(found);
        setScope(found.assignment_scope);
        setAssignee(found.assignee_username ?? '');
        if (found.due_date) {
          setCompletionDate(found.due_date);
        } else if (found.start_due_date) {
          setCompletionDate(found.start_due_date);
        }

        const names = (usersResult.users ?? [])
          .map((u) => u.username)
          .filter((name): name is string => Boolean(name && name.trim()));
        setMembers(names);

        setHistory(historyResult.occurrences ?? []);
        setHistoryTotal(historyResult.total ?? 0);
      })
      .catch((err) => {
        if (cancelled) return;
        setError(err instanceof Error ? err.message : messages.historyLoadError);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [numericTaskId, historyOffset, fromDate, toDate]);

  async function handleAssignmentUpdate(event: FormEvent) {
    event.preventDefault();
    if (!task) return;
    setActionError(null);
    setActionStatus(null);
    setSubmitting(true);
    try {
      const fields: Record<string, unknown> = {
        assignment_scope: scope,
      };
      if (scope === 'individual') {
        fields.assignee_username = assignee;
      }
      await request('update_task', { task_id: task.id, fields });
      setTask({
        ...task,
        assignment_scope: scope,
        assignee_username: scope === 'individual' ? assignee : null,
      });
      setActionStatus(messages.assignmentUpdated);
    } catch (err) {
      setActionError(err instanceof Error ? err.message : messages.actionError);
    } finally {
      setSubmitting(false);
    }
  }

  async function handleComplete(event: FormEvent) {
    event.preventDefault();
    if (!task) return;
    setActionError(null);
    setActionStatus(null);
    setSubmitting(true);
    try {
      const result = await request('complete_occurrence', {
        task_id: task.id,
        due_date: completionDate,
      });
      setActionStatus(
        result.already_completed ? messages.alreadyCompleted : messages.completed
      );
      await loadHistory();
    } catch (err) {
      setActionError(err instanceof Error ? err.message : messages.actionError);
    } finally {
      setSubmitting(false);
    }
  }

  const currentPage = Math.floor(historyOffset / HISTORY_PAGE_SIZE) + 1;
  const totalPages = Math.max(1, Math.ceil(historyTotal / HISTORY_PAGE_SIZE));

  return (
    <main className="page-shell">
      <section className="card page-header" aria-labelledby="task-detail-title">
        <div>
          <p className="eyebrow">Home Assistant</p>
          <h1 id="task-detail-title">{task ? task.title : messages.tasksTitle}</h1>
        </div>
        <div className="page-header__actions">
          <Link className="secondary-button" to="/tasks">
            {messages.allTasks}
          </Link>
          <Link className="secondary-button" to="/">
            {messages.dueTodayTitle}
          </Link>
        </div>
      </section>

      {loading && <div className="state-card">{messages.loading}</div>}
      {error && <div className="state-card error">{error}</div>}

      {!loading && !error && task && (
        <>
          <section className="card form-stack" aria-label="Task details">
            {task.description && <p className="meta">{task.description}</p>}
            <p className="meta">
              {messages.assignmentScopeLabel}:{' '}
              {task.assignment_scope === 'shared'
                ? messages.sharedTask
                : task.assignment_scope === 'individual'
                  ? `${messages.assignedTo} ${task.assignee_username ?? messages.unassigned}`
                  : messages.unassigned}
            </p>

            <form className="form-stack" onSubmit={handleAssignmentUpdate}>
              <div className="date-grid">
                <label className="input-group" htmlFor="detail-scope">
                  <span>{messages.assignmentScopeLabel}</span>
                  <select
                    id="detail-scope"
                    value={scope}
                    onChange={(e) =>
                      setScope(e.target.value as 'individual' | 'shared' | 'unassigned')
                    }
                  >
                    <option value="individual">{messages.individualScope}</option>
                    <option value="shared">{messages.sharedScope}</option>
                    <option value="unassigned">{messages.unassignedScope}</option>
                  </select>
                </label>

                {scope === 'individual' && (
                  <label className="input-group" htmlFor="detail-assignee">
                    <span>{messages.assigneeLabel}</span>
                    <select
                      id="detail-assignee"
                      value={assignee}
                      onChange={(e) => setAssignee(e.target.value)}
                      required
                    >
                      <option value="">Select member</option>
                      {members.map((name) => (
                        <option key={name} value={name}>
                          {name}
                        </option>
                      ))}
                    </select>
                  </label>
                )}
              </div>
              <div>
                <button type="submit" className="secondary-button" disabled={submitting}>
                  {messages.saveAssignment}
                </button>
              </div>
            </form>

            <form className="page-header__actions" onSubmit={handleComplete}>
              <label className="input-group" htmlFor="detail-complete-date">
                <span>{messages.occurrenceDateLabel}</span>
                <input
                  id="detail-complete-date"
                  type="date"
                  value={completionDate}
                  onChange={(e) => setCompletionDate(e.target.value)}
                  required
                />
              </label>
              <button type="submit" className="primary-button" disabled={submitting}>
                {messages.markComplete}
              </button>
            </form>

            {actionStatus && <p className="success">{actionStatus}</p>}
            {actionError && <p className="error">{actionError}</p>}
          </section>

          <section className="card form-stack" aria-labelledby="history-heading">
            <h2 id="history-heading">{messages.historyTitle}</h2>
            <div className="date-grid">
              <label className="input-group" htmlFor="history-from-date">
                <span>{messages.fromDateLabel}</span>
                <input
                  id="history-from-date"
                  type="date"
                  value={fromDate}
                  onChange={(e) => {
                    setFromDate(e.target.value);
                    setHistoryOffset(0);
                  }}
                />
              </label>
              <label className="input-group" htmlFor="history-to-date">
                <span>{messages.toDateLabel}</span>
                <input
                  id="history-to-date"
                  type="date"
                  value={toDate}
                  onChange={(e) => {
                    setToDate(e.target.value);
                    setHistoryOffset(0);
                  }}
                />
              </label>
            </div>

            {history.length === 0 ? (
              <p className="meta">{messages.noHistory}</p>
            ) : (
              <div className="list-stack">
                {history.map((entry) => (
                  <div className="occurrence-row" key={entry.occurrence_id}>
                    <div className="occurrence-row__content">
                      <strong>Due {entry.due_date}</strong>
                      <span className="meta">
                        Completed {entry.completed_at} · {messages.completedBy}{' '}
                        {entry.completed_by_username ?? messages.unknownMember}
                      </span>
                    </div>
                  </div>
                ))}
              </div>
            )}

            {historyTotal > HISTORY_PAGE_SIZE && (
              <nav className="page-header" aria-label="History pagination">
                <button
                  type="button"
                  className="secondary-button"
                  disabled={historyOffset === 0}
                  onClick={() =>
                    setHistoryOffset((prev) => Math.max(0, prev - HISTORY_PAGE_SIZE))
                  }
                >
                  {messages.previousPage}
                </button>
                <span className="meta">
                  Page {currentPage} of {totalPages} ({historyTotal} total)
                </span>
                <button
                  type="button"
                  className="secondary-button"
                  disabled={historyOffset + HISTORY_PAGE_SIZE >= historyTotal}
                  onClick={() => setHistoryOffset((prev) => prev + HISTORY_PAGE_SIZE)}
                >
                  {messages.nextPage}
                </button>
              </nav>
            )}
          </section>
        </>
      )}
    </main>
  );
}

export default TaskDetail;

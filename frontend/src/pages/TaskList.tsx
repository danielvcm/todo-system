import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { messages } from '../i18n/en';
import { request, type TaskRecord } from '../services/haConnector';

const PAGE_SIZE = 10;

function formatAssignment(task: TaskRecord): string {
  if (task.assignment_scope === 'shared') {
    return messages.sharedTask;
  }
  if (task.assignment_scope === 'individual') {
    return `${messages.assignedTo} ${task.assignee_username ?? messages.unassigned}`;
  }
  return messages.unassigned;
}

function formatSchedule(task: TaskRecord): string {
  if (task.due_date) {
    return `Due ${task.due_date}`;
  }
  if (task.start_due_date && task.end_due_date) {
    return `Window ${task.start_due_date} to ${task.end_due_date}`;
  }
  if (task.start_due_date && task.recurrence_rule) {
    const freq = typeof task.recurrence_rule.freq === 'string' ? task.recurrence_rule.freq : 'recurring';
    return `${messages.recurrence} (${freq}) from ${task.start_due_date}`;
  }
  return 'Unscheduled';
}

function TaskList() {
  const [tasks, setTasks] = useState<TaskRecord[]>([]);
  const [total, setTotal] = useState(0);
  const [offset, setOffset] = useState(0);
  const [members, setMembers] = useState<string[]>([]);
  const [scopeFilter, setScopeFilter] = useState('');
  const [assigneeFilter, setAssigneeFilter] = useState('');
  const [dateFilter, setDateFilter] = useState('');
  const [recurrenceFilter, setRecurrenceFilter] = useState<'any' | 'recurring' | 'non_recurring'>('any');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    request('list_users')
      .then((result) => {
        if (cancelled) return;
        const names = (result.users ?? [])
          .map((u) => u.username)
          .filter((name): name is string => Boolean(name && name.trim()));
        setMembers(names);
      })
      .catch(() => {
        // Member filter dropdown remains empty if list_users fails
      });
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);

    const params: Record<string, unknown> = {
      limit: PAGE_SIZE,
      offset,
      recurrence: recurrenceFilter,
    };
    if (scopeFilter) params.assignment_scope = scopeFilter;
    if (assigneeFilter) params.assignee_username = assigneeFilter;
    if (dateFilter) params.date = dateFilter;

    request('list_tasks', params)
      .then((result) => {
        if (cancelled) return;
        setTasks(result.tasks ?? []);
        setTotal(result.total ?? 0);
      })
      .catch((err) => {
        if (cancelled) return;
        setError(err instanceof Error ? err.message : messages.tasksLoadError);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [scopeFilter, assigneeFilter, dateFilter, recurrenceFilter, offset]);

  const currentPage = Math.floor(offset / PAGE_SIZE) + 1;
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));

  return (
    <main className="page-shell">
      <section className="card page-header" aria-labelledby="tasks-list-title">
        <div>
          <p className="eyebrow">Home Assistant</p>
          <h1 id="tasks-list-title">{messages.tasksTitle}</h1>
        </div>
        <div className="page-header__actions">
          <Link className="secondary-button" to="/">
            {messages.dueTodayTitle}
          </Link>
          <Link className="primary-button" to="/create">
            {messages.createTask}
          </Link>
        </div>
      </section>

      <section className="card date-grid" aria-label="Task filters">
        <label className="input-group" htmlFor="filter-scope">
          <span>{messages.assignmentScopeLabel}</span>
          <select
            id="filter-scope"
            value={scopeFilter}
            onChange={(e) => {
              setScopeFilter(e.target.value);
              setOffset(0);
            }}
          >
            <option value="">All scopes</option>
            <option value="individual">{messages.individualScope}</option>
            <option value="shared">{messages.sharedScope}</option>
            <option value="unassigned">{messages.unassignedScope}</option>
          </select>
        </label>

        <label className="input-group" htmlFor="filter-assignee">
          <span>{messages.assigneeLabel}</span>
          <select
            id="filter-assignee"
            value={assigneeFilter}
            onChange={(e) => {
              setAssigneeFilter(e.target.value);
              setOffset(0);
            }}
          >
            <option value="">All members</option>
            {members.map((name) => (
              <option key={name} value={name}>
                {name}
              </option>
            ))}
          </select>
        </label>

        <label className="input-group" htmlFor="filter-date">
          <span>{messages.dueDateLabel}</span>
          <input
            id="filter-date"
            type="date"
            value={dateFilter}
            onChange={(e) => {
              setDateFilter(e.target.value);
              setOffset(0);
            }}
          />
        </label>

        <label className="input-group" htmlFor="filter-recurrence">
          <span>{messages.recurrenceLabel}</span>
          <select
            id="filter-recurrence"
            value={recurrenceFilter}
            onChange={(e) => {
              setRecurrenceFilter(e.target.value as 'any' | 'recurring' | 'non_recurring');
              setOffset(0);
            }}
          >
            <option value="any">All schedules</option>
            <option value="recurring">Recurring</option>
            <option value="non_recurring">Non-recurring</option>
          </select>
        </label>
      </section>

      {loading && <div className="state-card">{messages.loading}</div>}
      {error && <div className="state-card error">{error}</div>}
      {!loading && !error && tasks.length === 0 && (
        <div className="state-card">{messages.noTasks}</div>
      )}

      {!loading && !error && tasks.length > 0 && (
        <section className="list-stack" aria-label="Tasks">
          {tasks.map((task) => (
            <article className="card occurrence-row" key={task.id}>
              <div className="occurrence-row__content">
                <div className="occurrence-row__title-row">
                  <h3>
                    <Link to={`/tasks/${task.id}`}>{task.title}</Link>
                  </h3>
                  <span className="pill">{formatAssignment(task)}</span>
                </div>
                {task.description && <p className="meta">{task.description}</p>}
                <p className="meta">{formatSchedule(task)}</p>
              </div>
              <Link className="secondary-button" to={`/tasks/${task.id}`}>
                Details
              </Link>
            </article>
          ))}
        </section>
      )}

      {total > PAGE_SIZE && (
        <nav className="card page-header" aria-label="Task pagination">
          <button
            type="button"
            className="secondary-button"
            disabled={offset === 0}
            onClick={() => setOffset((prev) => Math.max(0, prev - PAGE_SIZE))}
          >
            {messages.previousPage}
          </button>
          <span className="meta">
            Page {currentPage} of {totalPages} ({total} total)
          </span>
          <button
            type="button"
            className="secondary-button"
            disabled={offset + PAGE_SIZE >= total}
            onClick={() => setOffset((prev) => prev + PAGE_SIZE)}
          >
            {messages.nextPage}
          </button>
        </nav>
      )}
    </main>
  );
}

export default TaskList;

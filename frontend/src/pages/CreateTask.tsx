import { FormEvent, useEffect, useMemo, useState } from 'react';
import { messages } from '../i18n/en';
import { request } from '../services/haConnector';

function CreateTask() {
  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [members, setMembers] = useState<string[]>([]);
  const [assignmentScope, setAssignmentScope] = useState('unassigned');
  const [assignee, setAssignee] = useState('');
  const [startDate, setStartDate] = useState('');
  const [endDate, setEndDate] = useState('');
  const [recurrence, setRecurrence] = useState('');
  const [membersError, setMembersError] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState(false);

  useEffect(() => {
    let isMounted = true;

    request('list_users')
      .then((response) => {
        if (!isMounted) {
          return;
        }
        const names = response.users
          .map((member) => member.username)
          .filter((name): name is string => typeof name === 'string' && name.trim().length > 0);
        setMembers(names);
      })
      .catch((err: Error) => {
        if (isMounted) {
          setMembersError(err.message || messages.error);
        }
      });

    return () => {
      isMounted = false;
    };
  }, []);

  const isValid = useMemo(() => {
    const hasOneDate = Boolean(startDate) !== Boolean(endDate);
    const scheduleIsValid = recurrence
      ? Boolean(startDate) && !endDate
      : !hasOneDate && (!startDate || !endDate || endDate >= startDate);
    return title.trim().length > 0
      && (assignmentScope !== 'individual' || Boolean(assignee))
      && scheduleIsValid;
  }, [title, assignmentScope, assignee, startDate, endDate, recurrence]);

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    if (!isValid) {
      setError(messages.invalidInterval);
      return;
    }

    setError(null);
    try {
      const task: Record<string, unknown> = {
        title,
        description,
        assignment_scope: assignmentScope
      };
      if (assignmentScope === 'individual') {
        task.assignee_username = assignee;
      }
      if (recurrence) {
        const recurrenceRule: Record<string, unknown> = { freq: recurrence, interval: 1 };
        if (recurrence === 'weekly') {
          const date = new Date(`${startDate}T00:00:00`);
          recurrenceRule.byweekday = [(date.getDay() + 6) % 7 + 1];
        } else if (recurrence === 'monthly') {
          recurrenceRule.bymonthday = Number(startDate.slice(-2));
        }
        task.start_due_date = startDate;
        task.recurrence_rule = recurrenceRule;
      } else if (startDate && endDate) {
        task.start_due_date = startDate;
        task.end_due_date = endDate;
      }
      await request('create_task', { task });
      setSuccess(true);
    } catch (err) {
      setSuccess(false);
      setError(err instanceof Error ? err.message : messages.error);
    }
  }

  return (
    <main className="page-shell">
      <section className="card" aria-labelledby="create-task-title">
        <h1 id="create-task-title">{messages.createTask}</h1>
        <form className="form-stack" onSubmit={handleSubmit}>
          <label className="input-group">
            <span>{messages.titleLabel}</span>
            <input value={title} onChange={(event) => setTitle(event.target.value)} required />
          </label>
          <label className="input-group">
            <span>{messages.descriptionLabel}</span>
            <textarea value={description} onChange={(event) => setDescription(event.target.value)} />
          </label>
          <label className="input-group">
            <span>{messages.assignmentScopeLabel}</span>
            <select
              value={assignmentScope}
              onChange={(event) => {
                setAssignmentScope(event.target.value);
                setAssignee('');
              }}
            >
              <option value="individual">{messages.individualScope}</option>
              <option value="shared">{messages.sharedScope}</option>
              <option value="unassigned">{messages.unassignedScope}</option>
            </select>
          </label>
          {assignmentScope === 'individual' ? (
            <label className="input-group">
              <span>{messages.assigneeLabel}</span>
              <select value={assignee} onChange={(event) => setAssignee(event.target.value)} required>
                <option value="">Select a household member</option>
                {members.map((member) => (
                  <option key={member} value={member}>{member}</option>
                ))}
              </select>
            </label>
          ) : null}
          {membersError ? <p className="error">{membersError}</p> : null}
          <div className="date-grid">
            <label className="input-group">
              <span>{messages.startDateLabel}</span>
              <input type="date" value={startDate} onChange={(event) => setStartDate(event.target.value)} />
            </label>
            <label className="input-group">
              <span>{messages.endDateLabel}</span>
              <input type="date" value={endDate} onChange={(event) => setEndDate(event.target.value)} />
            </label>
          </div>
          <label className="input-group">
            <span>{messages.recurrenceLabel}</span>
            <select value={recurrence} onChange={(event) => setRecurrence(event.target.value)}>
              <option value="">None</option>
              <option value="daily">Daily</option>
              <option value="weekly">Weekly</option>
              <option value="monthly">Monthly</option>
            </select>
          </label>
          {error ? <p className="error">{error}</p> : null}
          {success ? <p className="success">Task saved.</p> : null}
          <button className="primary-button" type="submit" disabled={!isValid}>
            {messages.submit}
          </button>
        </form>
      </section>
    </main>
  );
}

export default CreateTask;

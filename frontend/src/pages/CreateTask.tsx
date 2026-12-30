import { FormEvent, useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { messages } from '../i18n/en';
import { request } from '../services/haConnector';

const ISO_WEEKDAYS = [
  { value: 1, label: 'Monday' },
  { value: 2, label: 'Tuesday' },
  { value: 3, label: 'Wednesday' },
  { value: 4, label: 'Thursday' },
  { value: 5, label: 'Friday' },
  { value: 6, label: 'Saturday' },
  { value: 7, label: 'Sunday' }
];

const ORDINALS = [
  { value: 1, label: '1st' },
  { value: 2, label: '2nd' },
  { value: 3, label: '3rd' },
  { value: 4, label: '4th' },
  { value: 5, label: '5th' },
  { value: -1, label: 'Last' }
];

function isoWeekdayFromDate(isoDate: string): number | null {
  if (!isoDate) {
    return null;
  }
  const parsed = new Date(`${isoDate}T00:00:00`);
  if (Number.isNaN(parsed.getTime())) {
    return null;
  }
  return ((parsed.getDay() + 6) % 7) + 1;
}

type ScheduleType = 'none' | 'single' | 'interval' | 'recurring';

function CreateTask() {
  const navigate = useNavigate();
  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [members, setMembers] = useState<string[]>([]);
  const [assignmentScope, setAssignmentScope] = useState('unassigned');
  const [assignee, setAssignee] = useState('');
  const [scheduleType, setScheduleType] = useState<ScheduleType>('none');
  const [dueDate, setDueDate] = useState('');
  const [startDate, setStartDate] = useState('');
  const [endDate, setEndDate] = useState('');
  const [recurrence, setRecurrence] = useState('');
  const [interval, setInterval] = useState('1');
  const [recurrenceMode, setRecurrenceMode] = useState<'fixed_interval' | 'after_completion'>('fixed_interval');
  const [until, setUntil] = useState('');
  const [byweekday, setByweekday] = useState<number[]>([]);
  const [monthlyPattern, setMonthlyPattern] = useState<'monthday' | 'weekday'>('monthday');
  const [bymonthday, setBymonthday] = useState('');
  const [bysetpos, setBysetpos] = useState('1');
  const [membersError, setMembersError] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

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

  function handleScheduleTypeChange(nextType: ScheduleType) {
    setScheduleType(nextType);
    if (nextType !== 'single') {
      setDueDate('');
    }
    if (nextType !== 'interval') {
      setEndDate('');
    }
    if (nextType !== 'recurring') {
      setRecurrence('');
      setUntil('');
      setByweekday([]);
      setBymonthday('');
    } else if (!recurrence) {
      setRecurrence('daily');
    }
    if (nextType === 'none') {
      setStartDate('');
    }
  }

  function handleRecurrenceChange(nextRecurrence: string) {
    setRecurrence(nextRecurrence);
    if (nextRecurrence === 'weekly' && byweekday.length === 0) {
      const weekday = isoWeekdayFromDate(startDate);
      if (weekday !== null) {
        setByweekday([weekday]);
      }
    }
    if (nextRecurrence === 'monthly' && !bymonthday && startDate) {
      setBymonthday(String(Number(startDate.slice(-2))));
    }
  }

  function handleStartDateChange(nextStartDate: string) {
    setStartDate(nextStartDate);
    if (recurrence === 'weekly' && byweekday.length === 0) {
      const weekday = isoWeekdayFromDate(nextStartDate);
      if (weekday !== null) {
        setByweekday([weekday]);
      }
    }
    if (recurrence === 'monthly' && !bymonthday && nextStartDate) {
      setBymonthday(String(Number(nextStartDate.slice(-2))));
    }
  }

  function toggleWeekday(day: number) {
    setByweekday((prev) =>
      prev.includes(day) ? prev.filter((d) => d !== day) : [...prev, day].sort((a, b) => a - b)
    );
  }

  const parsedInterval = Number(interval);
  const parsedMonthday = Number(bymonthday);
  const parsedSetpos = Number(bysetpos);

  const intervalRangeError =
    scheduleType === 'interval' && Boolean(startDate) && Boolean(endDate) && endDate < startDate
      ? messages.invalidInterval
      : null;

  const isValid = useMemo(() => {
    let scheduleIsValid = false;
    if (scheduleType === 'none') {
      scheduleIsValid = true;
    } else if (scheduleType === 'single') {
      scheduleIsValid = Boolean(dueDate);
    } else if (scheduleType === 'interval') {
      scheduleIsValid = Boolean(startDate) && Boolean(endDate) && endDate >= startDate;
    } else if (scheduleType === 'recurring') {
      const validInterval = Number.isInteger(parsedInterval) && parsedInterval >= 1;
      const validUntil = !until || (Boolean(startDate) && until >= startDate);
      let validSelectors = true;
      if (recurrence === 'weekly') {
        validSelectors = byweekday.length > 0;
      } else if (recurrence === 'monthly') {
        if (monthlyPattern === 'monthday') {
          validSelectors =
            bymonthday.trim().length > 0 &&
            Number.isInteger(parsedMonthday) &&
            parsedMonthday >= -31 &&
            parsedMonthday <= 31 &&
            parsedMonthday !== 0;
        } else {
          validSelectors =
            byweekday.length > 0 &&
            Number.isInteger(parsedSetpos) &&
            parsedSetpos >= -5 &&
            parsedSetpos <= 5 &&
            parsedSetpos !== 0;
        }
      }
      scheduleIsValid = Boolean(startDate) && Boolean(recurrence) && validInterval && validUntil && validSelectors;
    }

    return (
      title.trim().length > 0 &&
      (assignmentScope !== 'individual' || Boolean(assignee)) &&
      scheduleIsValid
    );
  }, [
    title,
    assignmentScope,
    assignee,
    scheduleType,
    dueDate,
    startDate,
    endDate,
    recurrence,
    parsedInterval,
    until,
    byweekday,
    monthlyPattern,
    bymonthday,
    parsedMonthday,
    parsedSetpos
  ]);

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    if (!isValid || isSubmitting) {
      if (!isValid) {
        setError(messages.invalidInterval);
      }
      return;
    }

    setError(null);
    setIsSubmitting(true);
    try {
      const task: Record<string, unknown> = {
        title,
        description,
        assignment_scope: assignmentScope
      };
      if (assignmentScope === 'individual') {
        task.assignee_username = assignee;
      }
      if (scheduleType === 'single') {
        task.due_date = dueDate;
      } else if (scheduleType === 'interval') {
        task.start_due_date = startDate;
        task.end_due_date = endDate;
      } else if (scheduleType === 'recurring' && recurrence) {
        const recurrenceRule: Record<string, unknown> = {
          freq: recurrence,
          interval: parsedInterval,
          mode: recurrenceMode
        };
        if (recurrence === 'weekly') {
          recurrenceRule.byweekday = byweekday;
        } else if (recurrence === 'monthly') {
          if (monthlyPattern === 'monthday') {
            recurrenceRule.bymonthday = parsedMonthday;
          } else {
            recurrenceRule.byweekday = byweekday;
            recurrenceRule.bysetpos = parsedSetpos;
          }
        }
        if (until) {
          recurrenceRule.until = until;
        }
        task.start_due_date = startDate;
        task.recurrence_rule = recurrenceRule;
      }
      await request('create_task', { task });
      navigate('/');
    } catch (err) {
      setError(err instanceof Error ? err.message : messages.error);
      setIsSubmitting(false);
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
          <label className="input-group">
            <span>{messages.scheduleTypeLabel}</span>
            <select
              value={scheduleType}
              onChange={(event) => handleScheduleTypeChange(event.target.value as ScheduleType)}
            >
              <option value="none">{messages.noScheduleOption}</option>
              <option value="single">{messages.singleDateOption}</option>
              <option value="interval">{messages.intervalOption}</option>
              <option value="recurring">{messages.recurringOption}</option>
            </select>
          </label>

          {scheduleType === 'single' ? (
            <label className="input-group">
              <span>{messages.dueDateLabel}</span>
              <input type="date" value={dueDate} onChange={(event) => setDueDate(event.target.value)} required />
            </label>
          ) : null}

          {scheduleType === 'interval' ? (
            <>
              <div className="date-grid">
                <label className="input-group">
                  <span>{messages.startDateLabel}</span>
                  <input
                    type="date"
                    value={startDate}
                    onChange={(event) => handleStartDateChange(event.target.value)}
                    required
                  />
                </label>
                <label className="input-group">
                  <span>{messages.endDateLabel}</span>
                  <input type="date" value={endDate} onChange={(event) => setEndDate(event.target.value)} required />
                </label>
              </div>
              {intervalRangeError ? <p className="error">{intervalRangeError}</p> : null}
            </>
          ) : null}

          {scheduleType === 'recurring' ? (
            <>
              <div className="date-grid">
                <label className="input-group">
                  <span>{messages.startDateLabel}</span>
                  <input
                    type="date"
                    value={startDate}
                    onChange={(event) => handleStartDateChange(event.target.value)}
                    required
                  />
                </label>
                <label className="input-group">
                  <span>{messages.recurrenceLabel}</span>
                  <select value={recurrence} onChange={(event) => handleRecurrenceChange(event.target.value)}>
                    <option value="daily">Daily</option>
                    <option value="weekly">Weekly</option>
                    <option value="monthly">Monthly</option>
                  </select>
                </label>
              </div>
              <div className="date-grid">
                <label className="input-group">
                  <span>{messages.repeatEveryLabel}</span>
                  <input
                    type="number"
                    min={1}
                    step={1}
                    value={interval}
                    onChange={(event) => setInterval(event.target.value)}
                  />
                </label>
                <label className="input-group">
                  <span>{messages.scheduleModeLabel}</span>
                  <select
                    value={recurrenceMode}
                    onChange={(event) =>
                      setRecurrenceMode(event.target.value as 'fixed_interval' | 'after_completion')
                    }
                  >
                    <option value="fixed_interval">{messages.fixedIntervalMode}</option>
                    <option value="after_completion">{messages.afterCompletionMode}</option>
                  </select>
                </label>
                <label className="input-group">
                  <span>{messages.untilLabel}</span>
                  <input type="date" value={until} onChange={(event) => setUntil(event.target.value)} />
                </label>
              </div>

              {recurrence === 'monthly' ? (
                <div className="date-grid">
                  <label className="input-group">
                    <span>{messages.monthlyPatternLabel}</span>
                    <select
                      value={monthlyPattern}
                      onChange={(event) => setMonthlyPattern(event.target.value as 'monthday' | 'weekday')}
                    >
                      <option value="monthday">{messages.monthdayPattern}</option>
                      <option value="weekday">{messages.weekdayPattern}</option>
                    </select>
                  </label>
                  {monthlyPattern === 'monthday' ? (
                    <label className="input-group">
                      <span>{messages.monthdayLabel}</span>
                      <input
                        type="number"
                        min={-31}
                        max={31}
                        step={1}
                        value={bymonthday}
                        onChange={(event) => setBymonthday(event.target.value)}
                      />
                    </label>
                  ) : (
                    <label className="input-group">
                      <span>{messages.ordinalLabel}</span>
                      <select value={bysetpos} onChange={(event) => setBysetpos(event.target.value)}>
                        {ORDINALS.map((ord) => (
                          <option key={ord.value} value={ord.value}>{ord.label}</option>
                        ))}
                      </select>
                    </label>
                  )}
                </div>
              ) : null}

              {recurrence === 'weekly' || (recurrence === 'monthly' && monthlyPattern === 'weekday') ? (
                <fieldset className="input-group">
                  <legend>{messages.weekdaysLabel}</legend>
                  <div className="weekday-grid">
                    {ISO_WEEKDAYS.map((day) => (
                      <label key={day.value} className="weekday-option">
                        <input
                          type="checkbox"
                          checked={byweekday.includes(day.value)}
                          onChange={() => toggleWeekday(day.value)}
                        />
                        <span>{day.label}</span>
                      </label>
                    ))}
                  </div>
                </fieldset>
              ) : null}
            </>
          ) : null}

          {error ? <p className="error">{error}</p> : null}
          <div className="form-actions">
            <button className="primary-button" type="submit" disabled={!isValid || isSubmitting}>
              {isSubmitting ? messages.saving : messages.submit}
            </button>
            <button
              className="secondary-button"
              type="button"
              onClick={() => navigate('/')}
              disabled={isSubmitting}
            >
              {messages.cancel}
            </button>
          </div>
        </form>
      </section>
    </main>
  );
}

export default CreateTask;

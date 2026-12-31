import { FormEvent, useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  DateRangeCalendar,
  MonthdayRangePicker,
  WeekdayRangePicker
} from '../components/DayRangePicker';
import { messages } from '../i18n/en';
import { request } from '../services/haConnector';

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

function unitForRecurrence(recurrence: string): string {
  if (recurrence === 'weekly') {
    return messages.unitWeeks;
  }
  if (recurrence === 'monthly') {
    return messages.unitMonths;
  }
  return messages.unitDays;
}

function CreateTask() {
  const navigate = useNavigate();
  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [members, setMembers] = useState<string[]>([]);
  const [assignmentScope, setAssignmentScope] = useState('unassigned');
  const [assignee, setAssignee] = useState('');
  const [isRecurring, setIsRecurring] = useState(false);
  const [dateRange, setDateRange] = useState<string[]>([]);
  const [startDate, setStartDate] = useState('');
  const [recurrence, setRecurrence] = useState('daily');
  const [interval, setInterval] = useState('1');
  const [recurrenceMode, setRecurrenceMode] = useState<'fixed_interval' | 'after_completion'>('fixed_interval');
  const [until, setUntil] = useState('');
  const [weeklyRange, setWeeklyRange] = useState<number[]>([]);
  const [monthlyPattern, setMonthlyPattern] = useState<'monthday' | 'weekday'>('monthday');
  const [monthdayRange, setMonthdayRange] = useState<number[]>([]);
  const [monthlyWeekday, setMonthlyWeekday] = useState<number[]>([]);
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

  function syncSelectorsForStartDate(nextStartDate: string, nextRecurrence: string) {
    if (!nextStartDate) {
      return;
    }
    if (nextRecurrence === 'weekly' && weeklyRange.length === 0) {
      const weekday = isoWeekdayFromDate(nextStartDate);
      if (weekday !== null) {
        setWeeklyRange([weekday]);
      }
    }
    if (nextRecurrence === 'monthly' && monthdayRange.length === 0) {
      const day = Number(nextStartDate.slice(-2));
      if (Number.isInteger(day) && day >= 1 && day <= 31) {
        setMonthdayRange([day]);
      }
    }
  }

  function handleRepeatToggle(nextRecurring: boolean) {
    setIsRecurring(nextRecurring);
    if (nextRecurring) {
      const effectiveRecurrence = recurrence || 'daily';
      if (!recurrence) {
        setRecurrence(effectiveRecurrence);
      }
      if (!startDate && dateRange.length > 0) {
        const carriedDate = dateRange[0];
        setStartDate(carriedDate);
        syncSelectorsForStartDate(carriedDate, effectiveRecurrence);
      } else if (startDate) {
        syncSelectorsForStartDate(startDate, effectiveRecurrence);
      }
    } else if (dateRange.length === 0 && startDate) {
      setDateRange([startDate]);
    }
  }

  function handleRecurrenceChange(nextRecurrence: string) {
    setRecurrence(nextRecurrence);
    syncSelectorsForStartDate(startDate, nextRecurrence);
  }

  function handleStartDateChange(nextStartDate: string) {
    setStartDate(nextStartDate);
    syncSelectorsForStartDate(nextStartDate, recurrence);
  }

  const parsedInterval = Number(interval);
  const parsedSetpos = Number(bysetpos);

  const isValid = useMemo(() => {
    let scheduleIsValid = true;
    if (isRecurring) {
      const validInterval = Number.isInteger(parsedInterval) && parsedInterval >= 1;
      const validUntil = !until || (Boolean(startDate) && until >= startDate);
      let validSelectors = true;
      if (recurrence === 'weekly') {
        validSelectors = weeklyRange.length >= 1 && weeklyRange.length <= 2;
      } else if (recurrence === 'monthly') {
        if (monthlyPattern === 'monthday') {
          validSelectors = monthdayRange.length >= 1 && monthdayRange.length <= 2;
        } else {
          validSelectors =
            monthlyWeekday.length === 1 &&
            Number.isInteger(parsedSetpos) &&
            parsedSetpos >= -5 &&
            parsedSetpos <= 5 &&
            parsedSetpos !== 0;
        }
      }
      scheduleIsValid =
        Boolean(startDate) && Boolean(recurrence) && validInterval && validUntil && validSelectors;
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
    isRecurring,
    startDate,
    recurrence,
    parsedInterval,
    until,
    weeklyRange,
    monthlyPattern,
    monthdayRange,
    monthlyWeekday,
    parsedSetpos
  ]);

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    if (!isValid || isSubmitting) {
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
      if (!isRecurring) {
        if (dateRange.length === 1) {
          task.due_date = dateRange[0];
        } else if (dateRange.length === 2) {
          task.start_due_date = dateRange[0];
          task.end_due_date = dateRange[1];
        }
      } else {
        const recurrenceRule: Record<string, unknown> = {
          freq: recurrence,
          interval: parsedInterval,
          mode: recurrenceMode
        };
        if (recurrence === 'weekly') {
          recurrenceRule.byweekday = weeklyRange;
        } else if (recurrence === 'monthly') {
          if (monthlyPattern === 'monthday') {
            recurrenceRule.bymonthday =
              monthdayRange.length === 1 ? monthdayRange[0] : monthdayRange;
          } else {
            recurrenceRule.byweekday = monthlyWeekday;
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

  const repeatUnit = unitForRecurrence(recurrence);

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

          {!isRecurring ? (
            <DateRangeCalendar value={dateRange} onChange={setDateRange} />
          ) : null}

          <label className="switch-row">
            <input
              type="checkbox"
              role="switch"
              className="switch-input"
              checked={isRecurring}
              onChange={(event) => handleRepeatToggle(event.target.checked)}
            />
            <span>{messages.repeatToggleLabel}</span>
          </label>

          {isRecurring ? (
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
                  <span>{`${messages.repeatEveryLabel} (${repeatUnit})`}</span>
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
                  <div className="inline-field-row">
                    <input type="date" value={until} onChange={(event) => setUntil(event.target.value)} />
                    {until ? (
                      <button
                        type="button"
                        className="text-button"
                        aria-label={`${messages.clearSelection} ${messages.untilLabel.toLowerCase()}`}
                        onClick={() => setUntil('')}
                      >
                        {messages.clearSelection}
                      </button>
                    ) : null}
                  </div>
                </label>
              </div>

              {recurrence === 'weekly' ? (
                <WeekdayRangePicker value={weeklyRange} onChange={setWeeklyRange} />
              ) : null}

              {recurrence === 'monthly' ? (
                <>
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
                    {monthlyPattern === 'weekday' ? (
                      <label className="input-group">
                        <span>{messages.ordinalLabel}</span>
                        <select value={bysetpos} onChange={(event) => setBysetpos(event.target.value)}>
                          {ORDINALS.map((ord) => (
                            <option key={ord.value} value={ord.value}>{ord.label}</option>
                          ))}
                        </select>
                      </label>
                    ) : null}
                  </div>

                  {monthlyPattern === 'monthday' ? (
                    <MonthdayRangePicker value={monthdayRange} onChange={setMonthdayRange} />
                  ) : (
                    <WeekdayRangePicker
                      singleSelect
                      value={monthlyWeekday}
                      onChange={setMonthlyWeekday}
                    />
                  )}
                </>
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

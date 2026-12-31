import { useEffect, useMemo, useRef, useState } from 'react';
import { messages } from '../i18n/en';
import {
  applyRangeClick,
  formatDateRangeSummary,
  parseIsoDate,
  toIsoDate
} from './rangeUtils';

const WEEKDAYS = [
  { value: 1, short: 'Mon', full: 'Monday' },
  { value: 2, short: 'Tue', full: 'Tuesday' },
  { value: 3, short: 'Wed', full: 'Wednesday' },
  { value: 4, short: 'Thu', full: 'Thursday' },
  { value: 5, short: 'Fri', full: 'Friday' },
  { value: 6, short: 'Sat', full: 'Saturday' },
  { value: 7, short: 'Sun', full: 'Sunday' }
];

const MONTH_DAYS = Array.from({ length: 31 }, (_, idx) => idx + 1);

function rangeCellClass<T extends string | number>(
  value: T[],
  item: T,
  compare: (a: T, b: T) => number = (a, b) => (a < b ? -1 : a > b ? 1 : 0)
): string {
  const classes = ['range-cell'];
  if (value.length === 1 && compare(value[0], item) === 0) {
    classes.push('range-cell--single');
  } else if (value.length === 2) {
    const [start, end] = value;
    const isStart = compare(item, start) === 0;
    const isEnd = compare(item, end) === 0;
    if (isStart) {
      classes.push('range-cell--start');
    } else if (isEnd) {
      classes.push('range-cell--end');
    } else if (compare(item, start) > 0 && compare(item, end) < 0) {
      classes.push('range-cell--in-range');
    }
  }
  return classes.join(' ');
}

function isSelected<T extends string | number>(value: T[], item: T): boolean {
  return value.includes(item);
}

export interface WeekdayRangePickerProps {
  value: number[];
  onChange: (next: number[]) => void;
  singleSelect?: boolean;
  label?: string;
}

export function WeekdayRangePicker({
  value,
  onChange,
  singleSelect = false,
  label
}: WeekdayRangePickerProps) {
  const legend = label ?? (singleSelect ? messages.weekdaySingleLabel : messages.weekdayWindowLabel);

  const summary = useMemo(() => {
    if (value.length === 0) {
      return singleSelect ? '' : messages.rangeHint;
    }
    const nameFor = (day: number) => WEEKDAYS.find((item) => item.value === day)?.full ?? String(day);
    if (value.length === 1) {
      return `${messages.selectedSingleDay} ${nameFor(value[0])}`;
    }
    return `${messages.selectedWindow} ${nameFor(value[0])} – ${nameFor(value[1])}`;
  }, [value, singleSelect]);

  return (
    <fieldset className="input-group range-fieldset">
      <legend>{legend}</legend>
      <div className="range-grid range-grid--weekly">
        {WEEKDAYS.map((day) => {
          const pressed = isSelected(value, day.value);
          return (
            <button
              key={day.value}
              type="button"
              className={rangeCellClass(value, day.value)}
              aria-label={day.full}
              aria-pressed={pressed}
              onClick={() => {
                if (singleSelect) {
                  onChange([day.value]);
                } else {
                  onChange(applyRangeClick(value, day.value));
                }
              }}
            >
              {day.short}
            </button>
          );
        })}
      </div>
      <div className="range-footer">
        {summary ? <span className="meta range-caption">{summary}</span> : <span />}
        {value.length > 0 ? (
          <button
            type="button"
            className="text-button"
            onClick={() => onChange([])}
          >
            {messages.clearSelection}
          </button>
        ) : null}
      </div>
    </fieldset>
  );
}

export interface MonthdayRangePickerProps {
  value: number[];
  onChange: (next: number[]) => void;
  label?: string;
}

export function MonthdayRangePicker({
  value,
  onChange,
  label = messages.monthdayWindowLabel
}: MonthdayRangePickerProps) {
  const summary = useMemo(() => {
    if (value.length === 0) {
      return messages.rangeHint;
    }
    if (value.length === 1) {
      return `${messages.selectedSingleDay} Day ${value[0]}`;
    }
    return `${messages.selectedWindow} Day ${value[0]} – Day ${value[1]}`;
  }, [value]);

  return (
    <fieldset className="input-group range-fieldset">
      <legend>{label}</legend>
      <div className="range-grid range-grid--monthly">
        {MONTH_DAYS.map((day) => {
          const pressed = isSelected(value, day);
          return (
            <button
              key={day}
              type="button"
              className={rangeCellClass(value, day)}
              aria-label={`Day ${day}`}
              aria-pressed={pressed}
              onClick={() => onChange(applyRangeClick(value, day))}
            >
              {day}
            </button>
          );
        })}
      </div>
      <div className="range-footer">
        <span className="meta range-caption">{summary}</span>
        {value.length > 0 ? (
          <button
            type="button"
            className="text-button"
            onClick={() => onChange([])}
          >
            {messages.clearSelection}
          </button>
        ) : null}
      </div>
      <p className="meta range-caption">{messages.monthdayClampHint}</p>
    </fieldset>
  );
}

export interface DateRangeCalendarProps {
  value: string[];
  onChange: (next: string[]) => void;
  label?: string;
}

interface CalendarCell {
  iso: string;
  day: number;
  inCurrentMonth: boolean;
}

function buildMonthGrid(year: number, monthIndex: number): CalendarCell[] {
  const firstDay = new Date(year, monthIndex, 1);
  const startOffset = (firstDay.getDay() + 6) % 7; // Monday = 0
  const daysInMonth = new Date(year, monthIndex + 1, 0).getDate();
  const cells: CalendarCell[] = [];

  const prevMonthDate = new Date(year, monthIndex, 0);
  const prevYear = prevMonthDate.getFullYear();
  const prevMonth = prevMonthDate.getMonth();
  const prevDays = prevMonthDate.getDate();

  for (let i = startOffset - 1; i >= 0; i -= 1) {
    const day = prevDays - i;
    cells.push({
      iso: toIsoDate(prevYear, prevMonth, day),
      day,
      inCurrentMonth: false
    });
  }

  for (let day = 1; day <= daysInMonth; day += 1) {
    cells.push({
      iso: toIsoDate(year, monthIndex, day),
      day,
      inCurrentMonth: true
    });
  }

  const remainder = cells.length % 7;
  if (remainder > 0) {
    const nextMonthDate = new Date(year, monthIndex + 1, 1);
    const nextYear = nextMonthDate.getFullYear();
    const nextMonth = nextMonthDate.getMonth();
    const needed = 7 - remainder;
    for (let day = 1; day <= needed; day += 1) {
      cells.push({
        iso: toIsoDate(nextYear, nextMonth, day),
        day,
        inCurrentMonth: false
      });
    }
  }

  return cells;
}

export function DateRangeCalendar({
  value,
  onChange,
  label = messages.dateRangeLabel
}: DateRangeCalendarProps) {
  const [isOpen, setIsOpen] = useState(false);
  const wrapperRef = useRef<HTMLDivElement | null>(null);

  const initialAnchor = useMemo(() => {
    if (value.length > 0) {
      return parseIsoDate(value[0]);
    }
    return new Date();
  }, [value]);

  const [viewYear, setViewYear] = useState(initialAnchor.getFullYear());
  const [viewMonth, setViewMonth] = useState(initialAnchor.getMonth());

  useEffect(() => {
    if (!isOpen) {
      return;
    }
    function handleOutsideClick(event: MouseEvent) {
      if (wrapperRef.current && !event.composedPath().includes(wrapperRef.current)) {
        setIsOpen(false);
      }
    }
    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === 'Escape') {
        setIsOpen(false);
      }
    }
    document.addEventListener('mousedown', handleOutsideClick);
    document.addEventListener('keydown', handleKeyDown);
    return () => {
      document.removeEventListener('mousedown', handleOutsideClick);
      document.removeEventListener('keydown', handleKeyDown);
    };
  }, [isOpen]);

  function openCalendar() {
    const anchor = value.length > 0 ? parseIsoDate(value[0]) : new Date();
    setViewYear(anchor.getFullYear());
    setViewMonth(anchor.getMonth());
    setIsOpen(true);
  }

  function stepMonth(delta: number) {
    const next = new Date(viewYear, viewMonth + delta, 1);
    setViewYear(next.getFullYear());
    setViewMonth(next.getMonth());
  }

  const monthTitle = useMemo(
    () =>
      new Intl.DateTimeFormat(undefined, {
        month: 'long',
        year: 'numeric'
      }).format(new Date(viewYear, viewMonth, 1)),
    [viewYear, viewMonth]
  );

  const cells = useMemo(() => buildMonthGrid(viewYear, viewMonth), [viewYear, viewMonth]);
  const summary = useMemo(() => formatDateRangeSummary(value), [value]);

  return (
    <div className="input-group date-picker-wrapper" ref={wrapperRef}>
      <span id="date-range-picker-label">{label}</span>
      <div className="date-picker-control">
        <button
          type="button"
          className="date-picker-trigger"
          aria-labelledby="date-range-picker-label"
          aria-expanded={isOpen}
          onClick={() => (isOpen ? setIsOpen(false) : openCalendar())}
        >
          <span>{summary || messages.noDueDate}</span>
        </button>
        {value.length > 0 ? (
          <button
            type="button"
            className="text-button"
            aria-label={`${messages.clearSelection} ${label.toLowerCase()}`}
            onClick={() => onChange([])}
          >
            {messages.clearSelection}
          </button>
        ) : null}
      </div>

      {isOpen ? (
        <div className="date-picker-panel" role="dialog" aria-label={label}>
          <div className="date-picker-header">
            <button
              type="button"
              className="secondary-button date-picker-nav"
              aria-label={messages.previousMonth}
              onClick={() => stepMonth(-1)}
            >
              ‹
            </button>
            <strong className="date-picker-month">{monthTitle}</strong>
            <button
              type="button"
              className="secondary-button date-picker-nav"
              aria-label={messages.nextMonth}
              onClick={() => stepMonth(1)}
            >
              ›
            </button>
          </div>
          <div className="range-grid range-grid--headers" aria-hidden="true">
            {WEEKDAYS.map((day) => (
              <span key={day.value} className="range-header-cell">
                {day.short}
              </span>
            ))}
          </div>
          <div className="range-grid">
            {cells.map((cell) => {
              const pressed = isSelected(value, cell.iso);
              const classes = [
                rangeCellClass(value, cell.iso),
                cell.inCurrentMonth ? '' : 'range-cell--outside'
              ]
                .filter(Boolean)
                .join(' ');
              return (
                <button
                  key={cell.iso}
                  type="button"
                  className={classes}
                  aria-label={cell.iso}
                  aria-pressed={pressed}
                  onClick={() => onChange(applyRangeClick(value, cell.iso))}
                >
                  {cell.day}
                </button>
              );
            })}
          </div>
          <p className="meta range-caption">
            {summary ? summary : messages.rangeHint}
          </p>
          <div className="date-picker-footer">
            <button
              type="button"
              className="text-button"
              disabled={value.length === 0}
              onClick={() => onChange([])}
            >
              {messages.clearSelection}
            </button>
            <button
              type="button"
              className="primary-button"
              onClick={() => setIsOpen(false)}
            >
              {messages.done}
            </button>
          </div>
        </div>
      ) : null}
    </div>
  );
}

import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { useState } from 'react';
import {
  DateRangeCalendar,
  MonthdayRangePicker,
  WeekdayRangePicker
} from './DayRangePicker';
import { applyRangeClick, formatDateRangeSummary } from './rangeUtils';

describe('applyRangeClick', () => {
  it('handles empty -> single -> same day -> auto-sorted window -> restart', () => {
    expect(applyRangeClick<number>([], 5)).toEqual([5]);
    expect(applyRangeClick([5], 5)).toEqual([5]);
    expect(applyRangeClick([5], 2)).toEqual([2, 5]);
    expect(applyRangeClick([2, 5], 7)).toEqual([7]);
  });
});

describe('formatDateRangeSummary', () => {
  it('formats single dates and same-year ranges with day count', () => {
    expect(formatDateRangeSummary(['2026-06-14'], 'en-US')).toBe('Jun 14, 2026');
    expect(formatDateRangeSummary(['2026-06-14', '2026-06-17'], 'en-US')).toBe(
      'Jun 14 – Jun 17, 2026 (4 days)'
    );
  });
});

describe('WeekdayRangePicker', () => {
  it('allows selecting up to two weekdays, restarts on a third, and supports Clear', async () => {
    const user = userEvent.setup();
    function Harness() {
      const [value, setValue] = useState<number[]>([]);
      return <WeekdayRangePicker value={value} onChange={setValue} />;
    }
    render(<Harness />);

    await user.click(screen.getByRole('button', { name: 'Saturday' }));
    expect(screen.getByText(/single day: saturday/i)).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Thursday' }));
    expect(screen.getByText(/window: thursday – saturday/i)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Friday' })).toHaveClass('range-cell--in-range');

    await user.click(screen.getByRole('button', { name: 'Monday' }));
    expect(screen.getByText(/single day: monday/i)).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Clear' }));
    expect(screen.getByRole('button', { name: 'Monday' })).toHaveAttribute('aria-pressed', 'false');
  });

  it('replaces selection with one day in singleSelect mode', async () => {
    const user = userEvent.setup();
    function Harness() {
      const [value, setValue] = useState<number[]>([]);
      return <WeekdayRangePicker singleSelect value={value} onChange={setValue} />;
    }
    render(<Harness />);

    await user.click(screen.getByRole('button', { name: 'Monday' }));
    await user.click(screen.getByRole('button', { name: 'Friday' }));
    expect(screen.getByRole('button', { name: 'Monday' })).toHaveAttribute('aria-pressed', 'false');
    expect(screen.getByRole('button', { name: 'Friday' })).toHaveAttribute('aria-pressed', 'true');
  });
});

describe('MonthdayRangePicker', () => {
  it('renders 1-31 grid with clamping note and enforces max two endpoints', async () => {
    const user = userEvent.setup();
    function Harness() {
      const [value, setValue] = useState<number[]>([]);
      return <MonthdayRangePicker value={value} onChange={setValue} />;
    }
    render(<Harness />);

    expect(screen.getByText(/shorter months automatically use their last day/i)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /last day/i })).not.toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Day 25' }));
    await user.click(screen.getByRole('button', { name: 'Day 31' }));
    expect(screen.getByText(/window: day 25 – day 31/i)).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Day 10' }));
    expect(screen.getByText(/single day: day 10/i)).toBeInTheDocument();
  });
});

describe('DateRangeCalendar', () => {
  it('starts closed, supports single/interval selection, Escape close, and Clear', async () => {
    const user = userEvent.setup();
    function Harness() {
      const [value, setValue] = useState<string[]>([]);
      return <DateRangeCalendar value={value} onChange={setValue} />;
    }
    render(<Harness />);

    const trigger = screen.getByRole('button', { name: /due date or window/i });
    expect(trigger).toHaveTextContent('No due date');
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();

    await user.click(trigger);
    expect(screen.getByRole('dialog')).toBeInTheDocument();

    // Navigate to a predictable month if needed using aria-label ISO dates in the current view
    const buttons = screen.getAllByRole('button').filter((btn) =>
      /^\d{4}-\d{2}-15$/.test(btn.getAttribute('aria-label') ?? '')
    );
    const firstIso = buttons[0].getAttribute('aria-label')!;
    const secondIso = firstIso.replace(/-15$/, '-18');

    await user.click(screen.getByRole('button', { name: firstIso }));
    await user.click(screen.getByRole('button', { name: secondIso }));
    await user.keyboard('{Escape}');
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(trigger).toHaveTextContent(/4 days/i);

    await user.click(screen.getByRole('button', { name: /clear due date or window/i }));
    expect(trigger).toHaveTextContent('No due date');
  });

  it('stays open on clicks whose composedPath includes the picker (Shadow DOM safe) and closes on outside clicks', async () => {
    const user = userEvent.setup();
    function Harness() {
      const [value, setValue] = useState<string[]>([]);
      return (
        <div>
          <DateRangeCalendar value={value} onChange={setValue} />
          <button type="button">Outside</button>
        </div>
      );
    }
    render(<Harness />);

    await user.click(screen.getByRole('button', { name: /due date or window/i }));
    const dialog = screen.getByRole('dialog');
    expect(dialog).toBeInTheDocument();

    const dayBtn = screen
      .getAllByRole('button')
      .find((btn) => /^\d{4}-\d{2}-15$/.test(btn.getAttribute('aria-label') ?? ''))!;
    await user.click(dayBtn);
    expect(screen.getByRole('dialog')).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Outside' }));
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });
});

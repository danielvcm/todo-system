import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import CreateTask from './CreateTask';
import * as haConnector from '../services/haConnector';

vi.mock('../services/haConnector', () => ({
  request: vi.fn()
}));

function renderCreateTask() {
  return render(
    <MemoryRouter initialEntries={['/create']}>
      <Routes>
        <Route path="/" element={<div>Due Today Page</div>} />
        <Route path="/create" element={<CreateTask />} />
      </Routes>
    </MemoryRouter>
  );
}

describe('CreateTask', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('loads readable members, submits a weekly individual task, and navigates to Due Today', async () => {
    const user = userEvent.setup();
    vi.mocked(haConnector.request)
      .mockResolvedValueOnce({
        users: [{ username: 'alex' }, { username: 'sam' }]
      })
      .mockResolvedValueOnce({ created_id: 1, task: { id: 1 } });

    renderCreateTask();

    await user.type(screen.getByLabelText(/title/i), 'Clean kitchen');
    await user.type(screen.getByLabelText(/description/i), 'Take out trash');
    await user.selectOptions(screen.getByLabelText(/assignment scope/i), 'individual');
    await user.selectOptions(await screen.findByLabelText(/assignee/i), 'sam');
    await user.click(screen.getByRole('switch', { name: /repeat/i }));
    await user.type(screen.getByLabelText(/start date/i), '2026-06-27');
    await user.selectOptions(screen.getByLabelText(/recurrence/i), 'weekly');

    expect(screen.getByLabelText(/repeat every \(weeks\)/i)).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /save task/i }));

    expect(haConnector.request).toHaveBeenCalledWith('create_task', {
      task: {
        title: 'Clean kitchen',
        description: 'Take out trash',
        assignment_scope: 'individual',
        assignee_username: 'sam',
        start_due_date: '2026-06-27',
        recurrence_rule: {
          freq: 'weekly',
          interval: 1,
          byweekday: [6],
          mode: 'fixed_interval'
        }
      }
    });
    expect(await screen.findByText('Due Today Page')).toBeInTheDocument();
  });

  it('supports selecting a weekly 2-day window and restarts on a third click', async () => {
    const user = userEvent.setup();
    vi.mocked(haConnector.request)
      .mockResolvedValueOnce({ users: [{ username: 'alex' }] })
      .mockResolvedValueOnce({ created_id: 11, task: { id: 11 } });

    renderCreateTask();
    await user.type(screen.getByLabelText(/title/i), 'Weekend laundry');
    await user.click(screen.getByRole('switch', { name: /repeat/i }));
    await user.type(screen.getByLabelText(/start date/i), '2026-06-27');
    await user.selectOptions(screen.getByLabelText(/recurrence/i), 'weekly');

    await user.click(screen.getByRole('button', { name: 'Sunday' }));
    expect(screen.getByText(/window: saturday – sunday/i)).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Monday' }));
    expect(screen.getByText(/single day: monday/i)).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Friday' }));
    await user.click(screen.getByRole('button', { name: /save task/i }));

    expect(haConnector.request).toHaveBeenLastCalledWith('create_task', {
      task: {
        title: 'Weekend laundry',
        description: '',
        assignment_scope: 'unassigned',
        start_due_date: '2026-06-27',
        recurrence_rule: {
          freq: 'weekly',
          interval: 1,
          byweekday: [1, 5],
          mode: 'fixed_interval'
        }
      }
    });
  });

  it.each(['shared', 'unassigned'])('submits %s scope without an individual assignee', async (scope) => {
    const user = userEvent.setup();
    vi.mocked(haConnector.request)
      .mockResolvedValueOnce({ users: [{ username: 'alex' }] })
      .mockResolvedValueOnce({ created_id: 1, task: { id: 1 } });

    renderCreateTask();
    await user.type(screen.getByLabelText(/title/i), 'Household task');
    await user.selectOptions(screen.getByLabelText(/assignment scope/i), scope);
    await user.click(screen.getByRole('button', { name: /save task/i }));

    expect(haConnector.request).toHaveBeenLastCalledWith('create_task', {
      task: {
        title: 'Household task',
        description: '',
        assignment_scope: scope
      }
    });
    expect(await screen.findByText('Due Today Page')).toBeInTheDocument();
  });

  it('submits custom daily after_completion recurrence with inclusive until and supports Clear', async () => {
    const user = userEvent.setup();
    vi.mocked(haConnector.request)
      .mockResolvedValueOnce({ users: [{ username: 'alex' }] })
      .mockResolvedValueOnce({ created_id: 2, task: { id: 2 } });

    renderCreateTask();
    await user.type(screen.getByLabelText(/title/i), 'Water plants');
    await user.click(screen.getByRole('switch', { name: /repeat/i }));
    await user.type(screen.getByLabelText(/start date/i), '2026-06-14');

    const intervalInput = screen.getByLabelText(/repeat every \(days\)/i);
    await user.clear(intervalInput);
    await user.type(intervalInput, '3');
    await user.selectOptions(screen.getByLabelText(/schedule mode/i), 'after_completion');
    await user.type(screen.getByLabelText(/until/i), '2026-07-01');

    expect(screen.getByRole('button', { name: /clear until/i })).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /save task/i }));

    expect(haConnector.request).toHaveBeenLastCalledWith('create_task', {
      task: {
        title: 'Water plants',
        description: '',
        assignment_scope: 'unassigned',
        start_due_date: '2026-06-14',
        recurrence_rule: {
          freq: 'daily',
          interval: 3,
          mode: 'after_completion',
          until: '2026-07-01'
        }
      }
    });
  });

  it('submits monthly weekday-of-month recurrence using single-select weekday bar', async () => {
    const user = userEvent.setup();
    vi.mocked(haConnector.request)
      .mockResolvedValueOnce({ users: [{ username: 'alex' }] })
      .mockResolvedValueOnce({ created_id: 3, task: { id: 3 } });

    renderCreateTask();
    await user.type(screen.getByLabelText(/title/i), 'Deep clean');
    await user.click(screen.getByRole('switch', { name: /repeat/i }));
    await user.type(screen.getByLabelText(/start date/i), '2026-06-01');
    await user.selectOptions(screen.getByLabelText(/recurrence/i), 'monthly');
    expect(screen.getByLabelText(/repeat every \(months\)/i)).toBeInTheDocument();

    await user.selectOptions(screen.getByLabelText(/monthly pattern/i), 'weekday');
    await user.selectOptions(screen.getByLabelText(/ordinal/i), '-1');
    await user.click(screen.getByRole('button', { name: 'Monday' }));
    await user.click(screen.getByRole('button', { name: 'Friday' }));

    await user.click(screen.getByRole('button', { name: /save task/i }));

    expect(haConnector.request).toHaveBeenLastCalledWith('create_task', {
      task: {
        title: 'Deep clean',
        description: '',
        assignment_scope: 'unassigned',
        start_due_date: '2026-06-01',
        recurrence_rule: {
          freq: 'monthly',
          interval: 1,
          byweekday: [5],
          bysetpos: -1,
          mode: 'fixed_interval'
        }
      }
    });
  });

  it('submits monthly day-of-month recurrence with custom interval', async () => {
    const user = userEvent.setup();
    vi.mocked(haConnector.request)
      .mockResolvedValueOnce({ users: [{ username: 'alex' }] })
      .mockResolvedValueOnce({ created_id: 4, task: { id: 4 } });

    renderCreateTask();
    await user.type(screen.getByLabelText(/title/i), 'Pay rent');
    await user.click(screen.getByRole('switch', { name: /repeat/i }));
    await user.type(screen.getByLabelText(/start date/i), '2026-01-31');
    await user.selectOptions(screen.getByLabelText(/recurrence/i), 'monthly');
    const intervalInput = screen.getByLabelText(/repeat every \(months\)/i);
    await user.clear(intervalInput);
    await user.type(intervalInput, '2');

    await user.click(screen.getByRole('button', { name: /save task/i }));

    expect(haConnector.request).toHaveBeenLastCalledWith('create_task', {
      task: {
        title: 'Pay rent',
        description: '',
        assignment_scope: 'unassigned',
        start_due_date: '2026-01-31',
        recurrence_rule: {
          freq: 'monthly',
          interval: 2,
          bymonthday: 31,
          mode: 'fixed_interval'
        }
      }
    });
  });

  it('supports monthly day window via the 1-31 calendar grid with clamping note', async () => {
    const user = userEvent.setup();
    vi.mocked(haConnector.request)
      .mockResolvedValueOnce({ users: [{ username: 'alex' }] })
      .mockResolvedValueOnce({ created_id: 10, task: { id: 10 } });

    renderCreateTask();
    await user.type(screen.getByLabelText(/title/i), 'Deep clean');
    await user.click(screen.getByRole('switch', { name: /repeat/i }));
    await user.type(screen.getByLabelText(/start date/i), '2026-01-01');
    await user.selectOptions(screen.getByLabelText(/recurrence/i), 'monthly');

    expect(screen.getByText(/shorter months automatically use their last day/i)).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Clear' }));
    await user.click(screen.getByRole('button', { name: 'Day 15' }));
    await user.click(screen.getByRole('button', { name: 'Day 31' }));

    await user.click(screen.getByRole('button', { name: /save task/i }));

    expect(haConnector.request).toHaveBeenLastCalledWith('create_task', {
      task: {
        title: 'Deep clean',
        description: '',
        assignment_scope: 'unassigned',
        start_due_date: '2026-01-01',
        recurrence_rule: {
          freq: 'monthly',
          interval: 1,
          mode: 'fixed_interval',
          bymonthday: [15, 31]
        }
      }
    });
  });

  it('keeps weekly and monthly weekday selections decoupled', async () => {
    const user = userEvent.setup();
    vi.mocked(haConnector.request)
      .mockResolvedValueOnce({ users: [{ username: 'alex' }] })
      .mockResolvedValueOnce({ created_id: 12, task: { id: 12 } });

    renderCreateTask();
    await user.type(screen.getByLabelText(/title/i), 'Decoupled test');
    await user.click(screen.getByRole('switch', { name: /repeat/i }));
    await user.type(screen.getByLabelText(/start date/i), '2026-06-01');
    await user.selectOptions(screen.getByLabelText(/recurrence/i), 'weekly');
    await user.click(screen.getByRole('button', { name: 'Wednesday' }));

    await user.selectOptions(screen.getByLabelText(/recurrence/i), 'monthly');
    await user.selectOptions(screen.getByLabelText(/monthly pattern/i), 'weekday');
    expect(screen.getByRole('button', { name: 'Monday' })).toHaveAttribute('aria-pressed', 'false');
    expect(screen.getByRole('button', { name: 'Wednesday' })).toHaveAttribute('aria-pressed', 'false');

    await user.selectOptions(screen.getByLabelText(/recurrence/i), 'weekly');
    expect(screen.getByRole('button', { name: 'Monday' })).toHaveAttribute('aria-pressed', 'true');
    expect(screen.getByRole('button', { name: 'Wednesday' })).toHaveAttribute('aria-pressed', 'true');
  });

  it('prevents duplicate submissions while a save is in flight', async () => {
    const user = userEvent.setup();
    let resolveSave!: (value: unknown) => void;
    const pendingSave = new Promise((resolve) => {
      resolveSave = resolve;
    });

    vi.mocked(haConnector.request)
      .mockResolvedValueOnce({ users: [{ username: 'alex' }] })
      .mockReturnValueOnce(pendingSave as Promise<never>);

    renderCreateTask();
    await user.type(screen.getByLabelText(/title/i), 'Take out bins');

    const submitButton = screen.getByRole('button', { name: /save task/i });
    await user.click(submitButton);
    expect(submitButton).toBeDisabled();
    await user.click(submitButton);

    expect(haConnector.request).toHaveBeenCalledTimes(2); // 1 list_users + 1 create_task

    resolveSave({ created_id: 5, task: { id: 5 } });
    await waitFor(() => {
      expect(screen.getByText('Due Today Page')).toBeInTheDocument();
    });
  });

  it('navigates back to Due Today on Cancel without persisting', async () => {
    const user = userEvent.setup();
    vi.mocked(haConnector.request).mockResolvedValueOnce({ users: [{ username: 'alex' }] });

    renderCreateTask();
    await user.type(screen.getByLabelText(/title/i), 'Draft task');
    await user.click(screen.getByRole('button', { name: /cancel/i }));

    expect(await screen.findByText('Due Today Page')).toBeInTheDocument();
    expect(haConnector.request).toHaveBeenCalledTimes(1);
  });

  it('submits a single due date from the closed-by-default calendar picker', async () => {
    const user = userEvent.setup();
    vi.mocked(haConnector.request)
      .mockResolvedValueOnce({ users: [{ username: 'alex' }] })
      .mockResolvedValueOnce({ created_id: 6, task: { id: 6 } });

    renderCreateTask();
    await user.type(screen.getByLabelText(/title/i), 'Submit meter reading');

    const trigger = screen.getByRole('button', { name: /due date or window/i });
    expect(trigger).toHaveTextContent('No due date');
    await user.click(trigger);

    const candidate = screen
      .getAllByRole('button')
      .find((btn) => /^\d{4}-\d{2}-15$/.test(btn.getAttribute('aria-label') ?? ''))!;
    const iso = candidate.getAttribute('aria-label')!;
    await user.click(candidate);
    await user.click(screen.getByRole('button', { name: 'Done' }));

    await user.click(screen.getByRole('button', { name: /save task/i }));

    expect(haConnector.request).toHaveBeenLastCalledWith('create_task', {
      task: {
        title: 'Submit meter reading',
        description: '',
        assignment_scope: 'unassigned',
        due_date: iso
      }
    });
    expect(await screen.findByText('Due Today Page')).toBeInTheDocument();
  });

  it('submits an inclusive due interval and preserves it across Repeat toggle round-trip', async () => {
    const user = userEvent.setup();
    vi.mocked(haConnector.request)
      .mockResolvedValueOnce({ users: [{ username: 'alex' }] })
      .mockResolvedValueOnce({ created_id: 7, task: { id: 7 } });

    renderCreateTask();
    await user.type(screen.getByLabelText(/title/i), 'Clean gutters');

    await user.click(screen.getByRole('button', { name: /due date or window/i }));
    const firstBtn = screen
      .getAllByRole('button')
      .find((btn) => /^\d{4}-\d{2}-14$/.test(btn.getAttribute('aria-label') ?? ''))!;
    const startIso = firstBtn.getAttribute('aria-label')!;
    const endIso = startIso.replace(/-14$/, '-17');

    await user.click(firstBtn);
    await user.click(screen.getByRole('button', { name: endIso }));
    await user.click(screen.getByRole('button', { name: 'Done' }));

    // Toggle Repeat ON -> carries start date; toggle OFF -> keeps original 2-day window
    const repeatSwitch = screen.getByRole('switch', { name: /repeat/i });
    await user.click(repeatSwitch);
    expect(screen.getByLabelText(/start date/i)).toHaveValue(startIso);
    await user.click(repeatSwitch);

    await user.click(screen.getByRole('button', { name: /save task/i }));

    expect(haConnector.request).toHaveBeenLastCalledWith('create_task', {
      task: {
        title: 'Clean gutters',
        description: '',
        assignment_scope: 'unassigned',
        start_due_date: startIso,
        end_due_date: endIso
      }
    });
  });

  it('restores recurring rule settings when Repeat is toggled off and back on', async () => {
    const user = userEvent.setup();
    vi.mocked(haConnector.request)
      .mockResolvedValueOnce({ users: [{ username: 'alex' }] })
      .mockResolvedValueOnce({ created_id: 8, task: { id: 8 } });

    renderCreateTask();
    await user.type(screen.getByLabelText(/title/i), 'Restore rule');

    const repeatSwitch = screen.getByRole('switch', { name: /repeat/i });
    await user.click(repeatSwitch);
    await user.type(screen.getByLabelText(/start date/i), '2026-06-27');
    await user.selectOptions(screen.getByLabelText(/recurrence/i), 'weekly');
    await user.click(screen.getByRole('button', { name: 'Sunday' }));

    await user.click(repeatSwitch);
    await user.click(repeatSwitch);

    await user.click(screen.getByRole('button', { name: /save task/i }));

    expect(haConnector.request).toHaveBeenLastCalledWith('create_task', {
      task: {
        title: 'Restore rule',
        description: '',
        assignment_scope: 'unassigned',
        start_due_date: '2026-06-27',
        recurrence_rule: {
          freq: 'weekly',
          interval: 1,
          byweekday: [6, 7],
          mode: 'fixed_interval'
        }
      }
    });
  });
});

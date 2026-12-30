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
    await user.selectOptions(screen.getByLabelText(/schedule/i), 'recurring');
    await user.type(screen.getByLabelText(/start date/i), '2026-06-27');
    await user.selectOptions(screen.getByLabelText(/recurrence/i), 'weekly');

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

  it('submits custom daily after_completion recurrence with inclusive until', async () => {
    const user = userEvent.setup();
    vi.mocked(haConnector.request)
      .mockResolvedValueOnce({ users: [{ username: 'alex' }] })
      .mockResolvedValueOnce({ created_id: 2, task: { id: 2 } });

    renderCreateTask();
    await user.type(screen.getByLabelText(/title/i), 'Water plants');
    await user.selectOptions(screen.getByLabelText(/schedule/i), 'recurring');
    await user.type(screen.getByLabelText(/start date/i), '2026-06-14');
    await user.selectOptions(screen.getByLabelText(/recurrence/i), 'daily');

    const intervalInput = screen.getByLabelText(/repeat every/i);
    await user.clear(intervalInput);
    await user.type(intervalInput, '3');
    await user.selectOptions(screen.getByLabelText(/schedule mode/i), 'after_completion');
    await user.type(screen.getByLabelText(/until/i), '2026-07-01');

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

  it('submits monthly weekday-of-month recurrence with byweekday and bysetpos', async () => {
    const user = userEvent.setup();
    vi.mocked(haConnector.request)
      .mockResolvedValueOnce({ users: [{ username: 'alex' }] })
      .mockResolvedValueOnce({ created_id: 3, task: { id: 3 } });

    renderCreateTask();
    await user.type(screen.getByLabelText(/title/i), 'Deep clean');
    await user.selectOptions(screen.getByLabelText(/schedule/i), 'recurring');
    await user.type(screen.getByLabelText(/start date/i), '2026-06-01');
    await user.selectOptions(screen.getByLabelText(/recurrence/i), 'monthly');
    await user.selectOptions(screen.getByLabelText(/monthly pattern/i), 'weekday');
    await user.selectOptions(screen.getByLabelText(/ordinal/i), '-1');
    await user.click(screen.getByRole('checkbox', { name: /friday/i }));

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
    await user.selectOptions(screen.getByLabelText(/schedule/i), 'recurring');
    await user.type(screen.getByLabelText(/start date/i), '2026-01-31');
    await user.selectOptions(screen.getByLabelText(/recurrence/i), 'monthly');
    const intervalInput = screen.getByLabelText(/repeat every/i);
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
    expect(haConnector.request).toHaveBeenCalledTimes(1); // Only list_users, no create_task
  });

  it('submits a single due date task without interval or recurrence fields', async () => {
    const user = userEvent.setup();
    vi.mocked(haConnector.request)
      .mockResolvedValueOnce({ users: [{ username: 'alex' }] })
      .mockResolvedValueOnce({ created_id: 6, task: { id: 6 } });

    renderCreateTask();
    await user.type(screen.getByLabelText(/title/i), 'Submit meter reading');
    await user.selectOptions(screen.getByLabelText(/schedule/i), 'single');
    await user.type(screen.getByLabelText(/due date/i), '2026-06-15');
    await user.click(screen.getByRole('button', { name: /save task/i }));

    expect(haConnector.request).toHaveBeenLastCalledWith('create_task', {
      task: {
        title: 'Submit meter reading',
        description: '',
        assignment_scope: 'unassigned',
        due_date: '2026-06-15'
      }
    });
    expect(await screen.findByText('Due Today Page')).toBeInTheDocument();
  });

  it('submits an inclusive due interval and requires both start and end dates', async () => {
    const user = userEvent.setup();
    vi.mocked(haConnector.request)
      .mockResolvedValueOnce({ users: [{ username: 'alex' }] })
      .mockResolvedValueOnce({ created_id: 7, task: { id: 7 } });

    renderCreateTask();
    await user.type(screen.getByLabelText(/title/i), 'Clean gutters');
    await user.selectOptions(screen.getByLabelText(/schedule/i), 'interval');

    const submitButton = screen.getByRole('button', { name: /save task/i });
    expect(submitButton).toBeDisabled();

    await user.type(screen.getByLabelText(/start date/i), '2026-06-14');
    expect(submitButton).toBeDisabled();

    await user.type(screen.getByLabelText(/end date/i), '2026-06-17');
    expect(submitButton).toBeEnabled();

    await user.click(submitButton);

    expect(haConnector.request).toHaveBeenLastCalledWith('create_task', {
      task: {
        title: 'Clean gutters',
        description: '',
        assignment_scope: 'unassigned',
        start_due_date: '2026-06-14',
        end_due_date: '2026-06-17'
      }
    });
  });

  it('rejects an invalid interval where end date precedes start date', async () => {
    const user = userEvent.setup();
    vi.mocked(haConnector.request).mockResolvedValueOnce({ users: [{ username: 'alex' }] });

    renderCreateTask();
    await user.type(screen.getByLabelText(/title/i), 'Invalid interval task');
    await user.selectOptions(screen.getByLabelText(/schedule/i), 'interval');
    await user.type(screen.getByLabelText(/start date/i), '2026-06-17');
    await user.type(screen.getByLabelText(/end date/i), '2026-06-14');

    expect(screen.getByText(/end date must be on or after the start date/i)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /save task/i })).toBeDisabled();
    expect(haConnector.request).toHaveBeenCalledTimes(1);
  });

  it('keeps schedule forms mutually exclusive when switching schedule types', async () => {
    const user = userEvent.setup();
    vi.mocked(haConnector.request)
      .mockResolvedValueOnce({ users: [{ username: 'alex' }] })
      .mockResolvedValueOnce({ created_id: 8, task: { id: 8 } });

    renderCreateTask();
    await user.type(screen.getByLabelText(/title/i), 'Switch schedule');

    await user.selectOptions(screen.getByLabelText(/schedule/i), 'single');
    await user.type(screen.getByLabelText(/due date/i), '2026-06-20');
    expect(screen.queryByLabelText(/start date/i)).not.toBeInTheDocument();
    expect(screen.queryByLabelText(/recurrence/i)).not.toBeInTheDocument();

    await user.selectOptions(screen.getByLabelText(/schedule/i), 'interval');
    expect(screen.queryByLabelText(/due date/i)).not.toBeInTheDocument();
    expect(screen.queryByLabelText(/recurrence/i)).not.toBeInTheDocument();

    await user.type(screen.getByLabelText(/start date/i), '2026-06-14');
    await user.type(screen.getByLabelText(/end date/i), '2026-06-17');
    await user.click(screen.getByRole('button', { name: /save task/i }));

    expect(haConnector.request).toHaveBeenLastCalledWith('create_task', {
      task: {
        title: 'Switch schedule',
        description: '',
        assignment_scope: 'unassigned',
        start_due_date: '2026-06-14',
        end_due_date: '2026-06-17'
      }
    });
  });
});

import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import CreateTask from './CreateTask';
import * as haConnector from '../services/haConnector';

vi.mock('../services/haConnector', () => ({
  request: vi.fn()
}));

describe('CreateTask', () => {
  it('loads readable members and submits a named individual assignee', async () => {
    const user = userEvent.setup();
    vi.mocked(haConnector.request)
      .mockResolvedValueOnce({
        users: [{ username: 'alex' }, { username: 'sam' }]
      })
      .mockResolvedValueOnce({ created_id: 1, task: { id: 1 } });

    render(<CreateTask />);

    await user.type(screen.getByLabelText(/title/i), 'Clean kitchen');
    await user.type(screen.getByLabelText(/description/i), 'Take out trash');
    await user.selectOptions(screen.getByLabelText(/assignment scope/i), 'individual');
    await user.selectOptions(await screen.findByLabelText(/assignee/i), 'sam');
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
          byweekday: [6]
        }
      }
    });
  });

  it.each(['shared', 'unassigned'])('submits %s scope without an individual assignee', async (scope) => {
    const user = userEvent.setup();
    vi.mocked(haConnector.request)
      .mockResolvedValueOnce({ users: [{ username: 'alex' }] })
      .mockResolvedValueOnce({ created_id: 1, task: { id: 1 } });

    render(<CreateTask />);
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
  });
});

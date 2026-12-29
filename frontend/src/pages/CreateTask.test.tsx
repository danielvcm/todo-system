import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import CreateTask from './CreateTask';
import * as haConnector from '../services/haConnector';

vi.mock('../services/haConnector', () => ({
  request: vi.fn()
}));

describe('CreateTask', () => {
  it('submits the task and recurrence rule in the direct service contract', async () => {
    const user = userEvent.setup();
    vi.mocked(haConnector.request).mockResolvedValue({ created_id: 1, task: { id: 1 } });

    render(<CreateTask />);

    await user.type(screen.getByLabelText(/title/i), 'Clean kitchen');
    await user.type(screen.getByLabelText(/description/i), 'Take out trash');
    await user.type(screen.getByLabelText(/assignee/i), '1');
    await user.type(screen.getByLabelText(/start date/i), '2026-06-27');
    await user.selectOptions(screen.getByLabelText(/recurrence/i), 'weekly');

    await user.click(screen.getByRole('button', { name: /save task/i }));

    expect(haConnector.request).toHaveBeenCalledWith('create_task', {
      task: {
        title: 'Clean kitchen',
        description: 'Take out trash',
        assignee_ha_user_id: '1',
        start_due_date: '2026-06-27',
        recurrence_rule: {
          freq: 'weekly',
          interval: 1,
          byweekday: [6]
        }
      }
    });
  });
});

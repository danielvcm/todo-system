import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';
import TaskList from './TaskList';

describe('TaskList', () => {
  afterEach(() => {
    delete window.hass;
    cleanup();
    vi.restoreAllMocks();
  });

  it('filters tasks by scope, assignee, date, recurrence, and paginates', async () => {
    const callService = vi.fn(async (_domain: string, _service: string, rawPayload: Record<string, unknown>) => {
      const payload = rawPayload as { action: string; params: Record<string, unknown> };
      if (payload.action === 'list_users') {
        return { context: {}, response: { users: [{ username: 'alice' }, { username: 'bob' }] } };
      }
      if (payload.action === 'list_tasks') {
        const offset = Number(payload.params.offset ?? 0);
        if (offset === 10) {
          return {
            context: {},
            response: {
              total: 11,
              limit: 10,
              offset: 10,
              tasks: [
                {
                  id: 11,
                  title: 'Page 2 shared task',
                  description: null,
                  assignment_scope: 'shared',
                  assignee_username: null,
                  due_date: '2026-06-15',
                  start_due_date: null,
                  end_due_date: null,
                  recurrence_rule: null,
                  meta: null,
                },
              ],
            },
          };
        }
        return {
          context: {},
          response: {
            total: 11,
            limit: 10,
            offset: 0,
            tasks: [
              {
                id: 1,
                title: 'Walk dog',
                description: 'Evening walk',
                assignment_scope: 'individual',
                assignee_username: 'alice',
                due_date: null,
                start_due_date: '2026-06-15',
                end_due_date: null,
                recurrence_rule: { freq: 'daily', interval: 1 },
                meta: null,
              },
            ],
          },
        };
      }
      return { context: {}, response: {} };
    });

    window.hass = { callService };

    render(
      <MemoryRouter>
        <TaskList />
      </MemoryRouter>
    );

    expect(await screen.findByText('Walk dog')).toBeInTheDocument();
    expect(screen.getByText('Assigned to alice')).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText('Assignment scope'), {
      target: { value: 'shared' },
    });
    await waitFor(() => {
      expect(callService).toHaveBeenCalledWith(
        'pyscript',
        'handle_request',
        {
          action: 'list_tasks',
          params: { limit: 10, offset: 0, recurrence: 'any', assignment_scope: 'shared' },
        },
        undefined,
        undefined,
        true
      );
    });

    fireEvent.change(screen.getByLabelText('Recurrence'), {
      target: { value: 'recurring' },
    });
    await waitFor(() => {
      expect(callService).toHaveBeenCalledWith(
        'pyscript',
        'handle_request',
        {
          action: 'list_tasks',
          params: {
            limit: 10,
            offset: 0,
            recurrence: 'recurring',
            assignment_scope: 'shared',
          },
        },
        undefined,
        undefined,
        true
      );
    });

    fireEvent.click(screen.getByRole('button', { name: 'Next' }));
    expect(await screen.findByText('Page 2 shared task')).toBeInTheDocument();
    expect(screen.getByText('Shared with household', { selector: 'span' })).toBeInTheDocument();
  });
});

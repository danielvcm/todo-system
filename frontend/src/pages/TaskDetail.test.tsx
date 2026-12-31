import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';
import TaskDetail from './TaskDetail';

describe('TaskDetail', () => {
  afterEach(() => {
    delete window.hass;
    cleanup();
    vi.restoreAllMocks();
  });

  it('renders readable history, filters by date, and refreshes on completion', async () => {
    let completed = false;
    const callService = vi.fn(async (_domain: string, _service: string, rawPayload: Record<string, unknown>) => {
      const payload = rawPayload as { action: string; params: Record<string, unknown> };
      if (payload.action === 'list_users') {
        return { context: {}, response: { users: [{ username: 'alice' }, { username: 'bob' }] } };
      }
      if (payload.action === 'list_tasks') {
        return {
          context: {},
          response: {
            total: 1,
            limit: 200,
            offset: 0,
            tasks: [
              {
                id: 7,
                title: 'Clean kitchen',
                description: 'Wipe counters',
                assignment_scope: 'individual',
                assignee_username: 'alice',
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
      if (payload.action === 'get_task_history') {
        const occurrences: Array<{
          occurrence_id: number;
          task_id: number;
          due_date: string;
          completed_at: string;
          completed_by_username: string | null;
        }> = [
          {
            occurrence_id: 10,
            task_id: 7,
            due_date: '2026-06-01',
            completed_at: '2026-06-01T10:00:00+00:00',
            completed_by_username: null,
          },
        ];
        if (completed) {
          occurrences.unshift({
            occurrence_id: 11,
            task_id: 7,
            due_date: '2026-06-15',
            completed_at: '2026-06-15T12:00:00+00:00',
            completed_by_username: 'bob',
          });
        }
        return {
          context: {},
          response: {
            task_id: 7,
            total: occurrences.length,
            limit: 10,
            offset: 0,
            occurrences,
          },
        };
      }
      if (payload.action === 'complete_occurrence') {
        completed = true;
        return {
          context: {},
          response: {
            completed: {
              occurrence_id: 11,
              task_id: 7,
              due_date: '2026-06-15',
              completed_at: '2026-06-15T12:00:00+00:00',
              completed_by_username: 'bob',
            },
            already_completed: false,
          },
        };
      }
      return { context: {}, response: {} };
    });

    window.hass = { callService };

    render(
      <MemoryRouter initialEntries={['/tasks/7']}>
        <Routes>
          <Route path="/tasks/:taskId" element={<TaskDetail />} />
        </Routes>
      </MemoryRouter>
    );

    expect(await screen.findByText('Clean kitchen')).toBeInTheDocument();
    expect(screen.getByText(/Unknown member/)).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Mark complete' }));
    expect(await screen.findByText('Occurrence completed.')).toBeInTheDocument();
    expect(await screen.findByText(/Completed by bob/)).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText('From date'), {
      target: { value: '2026-06-10' },
    });
    await waitFor(() => {
      expect(callService).toHaveBeenCalledWith(
        'pyscript',
        'handle_request',
        {
          action: 'get_task_history',
          params: {
            task_id: 7,
            limit: 10,
            offset: 0,
            from_date: '2026-06-10',
          },
        },
        undefined,
        undefined,
        true
      );
    });
  });
});

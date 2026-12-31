import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { vi } from 'vitest';
import DueList from './DueList';
import * as haConnector from '../services/haConnector';

vi.mock('../services/haConnector', () => ({
  request: vi.fn()
}));

describe('DueList', () => {
  it('renders an empty state when no chores are due', async () => {
    vi.mocked(haConnector.request).mockResolvedValue({ date: '2026-06-27', occurrences: [] });

    render(<DueList />);

    await waitFor(() => expect(screen.getByText(/nothing due today/i)).toBeInTheDocument());
  });

  it('renders occurrence fields from the direct service result', async () => {
    vi.mocked(haConnector.request).mockResolvedValue({
      date: '2026-06-27',
      occurrences: [{
        occurrence_id: null,
        task_id: 3,
        due_date: '2026-06-27',
        completed_at: null,
        task: {
          id: 3,
          title: 'Wash dishes',
          assignment_scope: 'individual',
          assignee_username: 'Alex'
        }
      }]
    });

    render(<DueList />);

    expect(await screen.findByRole('heading', { name: 'Wash dishes' })).toBeInTheDocument();
    expect(screen.getByText('Assigned to: Alex')).toBeInTheDocument();
    expect(screen.getByText('Due 2026-06-27')).toBeInTheDocument();
  });

  it('clearly labels a shared household task', async () => {
    vi.mocked(haConnector.request).mockResolvedValue({
      date: '2026-06-27',
      occurrences: [{
        occurrence_id: null,
        task_id: 4,
        due_date: '2026-06-27',
        completed_at: null,
        task: {
          id: 4,
          title: 'Clean shared room',
          assignment_scope: 'shared',
          assignee_usernames: ['Alex', 'Sam']
        }
      }]
    });

    render(<DueList />);

    expect(await screen.findByText('Shared with household')).toBeInTheDocument();
  });

  it('skips a recurring occurrence and reports the next schedule date', async () => {
    vi.mocked(haConnector.request)
      .mockResolvedValueOnce({
        date: '2026-06-27',
        occurrences: [{
          occurrence_id: null,
          task_id: 5,
          due_date: '2026-06-27',
          completed_at: null,
          task: {
            id: 5,
            title: 'Water plants',
            assignment_scope: 'shared',
            recurrence_rule: { interval_days: 7 }
          }
        }]
      })
      .mockResolvedValueOnce({
        skipped: { task_id: 5, due_date: '2026-06-27', skipped_at: '2026-06-27T12:00:00Z' },
        next_due_date: '2026-07-04'
      })
      .mockResolvedValueOnce({ date: '2026-06-27', occurrences: [] });

    render(<DueList />);

    fireEvent.click(await screen.findByRole('button', { name: 'Skip occurrence Water plants' }));

    expect(await screen.findByRole('status')).toHaveTextContent('2026-07-04');
    expect(haConnector.request).toHaveBeenCalledWith('skip_occurrence', {
      task_id: 5,
      due_date: '2026-06-27'
    });
  });

  it('badges overdue one-time, interval, and recurring items with original due dates or windows', async () => {
    vi.mocked(haConnector.request).mockResolvedValue({
      date: '2026-06-27',
      occurrences: [
        {
          occurrence_id: null,
          task_id: 10,
          due_date: '2026-06-24',
          completed_at: null,
          task: {
            id: 10,
            title: 'Overdue one-time',
            assignment_scope: 'shared',
            due_date: '2026-06-24'
          }
        },
        {
          occurrence_id: null,
          task_id: 11,
          due_date: '2026-06-25',
          completed_at: null,
          task: {
            id: 11,
            title: 'Overdue interval',
            assignment_scope: 'shared',
            start_due_date: '2026-06-22',
            end_due_date: '2026-06-25'
          }
        },
        {
          occurrence_id: null,
          task_id: 12,
          due_date: '2026-06-26',
          completed_at: null,
          task: {
            id: 12,
            title: 'Overdue recurring',
            assignment_scope: 'shared',
            recurrence_rule: { interval_days: 7 }
          }
        },
        {
          occurrence_id: null,
          task_id: 13,
          due_date: '2026-06-27',
          completed_at: null,
          task: {
            id: 13,
            title: 'Due today',
            assignment_scope: 'shared',
            due_date: '2026-06-27'
          }
        }
      ]
    });

    render(<DueList queryDate="2026-06-27" />);

    expect(await screen.findByRole('heading', { name: 'Overdue one-time' })).toBeInTheDocument();
    expect(screen.getAllByText('Overdue')).toHaveLength(3);
    expect(screen.getByText('Due 2026-06-24')).toBeInTheDocument();
    expect(screen.getByText('Due window 2026-06-22 – 2026-06-25')).toBeInTheDocument();
    expect(screen.getByText('Due 2026-06-26')).toBeInTheDocument();
    expect(screen.getByText('Due 2026-06-27')).toBeInTheDocument();
  });
});

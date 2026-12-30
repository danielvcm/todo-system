import { test, expect } from '@playwright/test';

test('Due Today flow renders the panel shell', async ({ page }) => {
  await page.goto('http://127.0.0.1:4173/');
  await expect(page.getByRole('heading', { name: /due today/i })).toBeVisible();
  await expect(page.getByRole('link', { name: /create task/i })).toBeVisible();
});

test('shared work is visible to both members and can be completed or skipped', async ({ page }) => {
  await page.addInitScript(() => {
    const stateKey = 'todo-system-e2e-state';
    const memberKey = 'todo-system-e2e-member';
    const today = new Date().toISOString().slice(0, 10);
    const yesterday = new Date(Date.now() - 24 * 60 * 60 * 1000)
      .toISOString()
      .slice(0, 10);
    const nextWeek = new Date(Date.now() + 7 * 24 * 60 * 60 * 1000)
      .toISOString()
      .slice(0, 10);
    if (!localStorage.getItem(stateKey)) {
      localStorage.setItem(stateKey, JSON.stringify({
        nextWeek,
        tasks: [
          {
            id: 1,
            title: 'Shared completion',
            due_date: today,
            recurrence_rule: null,
            assignment_scope: 'shared',
            completed_by: null,
            skipped: false
          },
          {
            id: 2,
            title: 'Overdue recurring',
            due_date: yesterday,
            recurrence_rule: { interval_days: 7 },
            assignment_scope: 'shared',
            completed_by: null,
            skipped: false
          },
          {
            id: 6,
            title: 'Overdue interval',
            due_date: yesterday,
            start_due_date: new Date(Date.now() - 3 * 24 * 60 * 60 * 1000)
              .toISOString()
              .slice(0, 10),
            end_due_date: yesterday,
            recurrence_rule: null,
            assignment_scope: 'shared',
            completed_by: null,
            skipped: false
          },
          {
            id: 3,
            title: 'Alex individual task',
            due_date: today,
            recurrence_rule: null,
            assignment_scope: 'individual',
            assignee: 'member-one',
            completed_by: null,
            skipped: false
          },
          {
            id: 4,
            title: 'Sam individual task',
            due_date: today,
            recurrence_rule: null,
            assignment_scope: 'individual',
            assignee: 'member-two',
            completed_by: null,
            skipped: false
          },
          {
            id: 5,
            title: 'Unassigned task',
            due_date: today,
            recurrence_rule: null,
            assignment_scope: 'unassigned',
            completed_by: null,
            skipped: false
          }
        ]
      }));
    }
    if (!localStorage.getItem(memberKey)) {
      localStorage.setItem(memberKey, 'member-one');
    }
    window.hass = {
      callService: async (_domain, _service, payload) => {
        const request = payload as {
          action: string;
          params: Record<string, unknown>;
        };
        const state = JSON.parse(localStorage.getItem(stateKey) || '{}');
        const user = localStorage.getItem(memberKey) || 'member-one';
        if (request.action === 'list_due') {
          return {
            response: {
              date: request.params.date,
              occurrences: state.tasks
                .filter((task: {
                  completed_by: string | null;
                  skipped: boolean;
                  assignment_scope: string;
                  assignee?: string;
                }) =>
                  (!task.completed_by && !task.skipped)
                  && (task.assignment_scope === 'shared'
                    || task.assignment_scope === 'individual' && task.assignee === user))
                .map((task: {
                  id: number;
                  title: string;
                  due_date: string;
                  start_due_date?: string;
                  end_due_date?: string;
                  recurrence_rule: Record<string, unknown> | null;
                  assignment_scope: string;
                }) => ({
                  occurrence_id: null,
                  task_id: task.id,
                  due_date: task.due_date,
                  completed_at: null,
                  task: {
                    id: task.id,
                    title: task.title,
                    assignment_scope: task.assignment_scope,
                    start_due_date: task.start_due_date ?? null,
                    end_due_date: task.end_due_date ?? null,
                    recurrence_rule: task.recurrence_rule
                  }
                }))
            }
          };
        }
        const task = state.tasks.find(
          (item: { id: number }) => item.id === request.params.task_id
        );
        if (request.action === 'complete_occurrence' && task) {
          task.completed_by = user;
          localStorage.setItem(stateKey, JSON.stringify(state));
          return {
            response: {
              completed: {
                occurrence_id: task.id,
                task_id: task.id,
                due_date: request.params.due_date,
                completed_at: new Date().toISOString(),
                completed_by_username: user === 'member-one' ? 'Alex' : 'Sam'
              },
              already_completed: false
            }
          };
        }
        if (request.action === 'skip_occurrence' && task) {
          task.skipped = true;
          localStorage.setItem(stateKey, JSON.stringify(state));
          return {
            response: {
              skipped: {
                task_id: task.id,
                due_date: request.params.due_date,
                skipped_at: new Date().toISOString()
              },
              next_due_date: state.nextWeek
            }
          };
        }
        if (request.action === 'get_task_history') {
          return {
            response: {
              task_id: task?.id,
              total: task?.completed_by ? 1 : 0,
              occurrences: task?.completed_by
                ? [{ completed_by_username: task.completed_by === 'member-one' ? 'Alex' : 'Sam' }]
                : []
            }
          };
        }
        throw new Error(`Unsupported test action: ${request.action}`);
      }
    };
  });

  await page.goto('http://127.0.0.1:4173/');
  await expect(await page.getByRole('heading', { name: 'Shared completion' })).toBeVisible();
  await expect(await page.getByRole('heading', { name: 'Overdue recurring' })).toBeVisible();
  await expect(await page.getByRole('heading', { name: 'Overdue interval' })).toBeVisible();
  await expect(page.getByText('Overdue', { exact: true })).toHaveCount(2);
  await expect(page.getByText(/Due window /)).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Alex individual task' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Sam individual task' })).toHaveCount(0);
  await expect(page.getByRole('heading', { name: 'Unassigned task' })).toHaveCount(0);

  await page.evaluate(() => localStorage.setItem('todo-system-e2e-member', 'member-two'));
  await page.reload();
  await expect(page.getByRole('heading', { name: 'Shared completion' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Overdue recurring' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Sam individual task' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Alex individual task' })).toHaveCount(0);
  await expect(page.getByRole('heading', { name: 'Unassigned task' })).toHaveCount(0);

  await page.evaluate(() => localStorage.setItem('todo-system-e2e-member', 'member-one'));
  await page.reload();
  await page.getByRole('button', { name: 'Mark complete Shared completion' }).click();
  await expect(page.getByRole('status')).toHaveText(/completed by Alex/i);

  const history = await page.evaluate(async () =>
    window.hass?.callService?.(
      'pyscript',
      'handle_request',
      { action: 'get_task_history', params: { task_id: 1 } }
    )
  );
  expect(history).toMatchObject({
    response: {
      occurrences: [{ completed_by_username: 'Alex' }]
    }
  });

  await page.getByRole('button', { name: 'Skip occurrence Overdue recurring' }).click();
  await expect(page.getByRole('status')).toContainText(
    new Date(Date.now() + 7 * 24 * 60 * 60 * 1000).toISOString().slice(0, 10)
  );
});

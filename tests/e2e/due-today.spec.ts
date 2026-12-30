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

test('task list and detail/history routes support filters, pagination, and readable actors without HA IDs', async ({ page }) => {
  await page.addInitScript(() => {
    const tasks = Array.from({ length: 12 }, (_, index) => {
      const id = index + 1;
      return {
        id,
        title: id === 1 ? 'Water plants' : id === 12 ? 'Page two chore' : `Household chore ${id}`,
        description: id === 1 ? 'Balcony pots' : null,
        assignment_scope: id % 3 === 0 ? 'shared' : id % 2 === 0 ? 'unassigned' : 'individual',
        assignee_username: id % 3 === 0 || id % 2 === 0 ? null : id === 1 ? 'Alex' : 'Sam',
        due_date: id % 4 === 0 ? null : '2026-06-15',
        start_due_date: id % 4 === 0 ? '2026-06-15' : null,
        end_due_date: null,
        recurrence_rule: id % 4 === 0 ? { freq: 'weekly', interval: 1, byweekday: [1] } : null,
        meta: null
      };
    });
    const historyByTask: Record<number, Array<{
      occurrence_id: number;
      task_id: number;
      due_date: string;
      completed_at: string;
      completed_by_username: string | null;
    }>> = {
      1: [
        {
          occurrence_id: 101,
          task_id: 1,
          due_date: '2026-06-01',
          completed_at: '2026-06-01T09:00:00+00:00',
          completed_by_username: null
        }
      ]
    };

    window.hass = {
      callService: async (_domain, _service, payload) => {
        const request = payload as { action: string; params: Record<string, unknown> };
        if (request.action === 'list_due') {
          return { response: { date: request.params.date, occurrences: [] } };
        }
        if (request.action === 'list_users') {
          return { response: { users: [{ username: 'Alex' }, { username: 'Sam' }] } };
        }
        if (request.action === 'list_tasks') {
          const scope = request.params.assignment_scope as string | undefined;
          const assignee = request.params.assignee_username as string | undefined;
          const recurrence = (request.params.recurrence as string | undefined) ?? 'any';
          const limit = Number(request.params.limit ?? 50);
          const offset = Number(request.params.offset ?? 0);
          const filtered = tasks.filter((t) => {
            if (scope && t.assignment_scope !== scope) return false;
            if (assignee && t.assignee_username !== assignee) return false;
            if (recurrence === 'recurring' && !t.recurrence_rule) return false;
            if (recurrence === 'non_recurring' && t.recurrence_rule) return false;
            return true;
          });
          return {
            response: {
              total: filtered.length,
              limit,
              offset,
              tasks: filtered.slice(offset, offset + limit)
            }
          };
        }
        if (request.action === 'get_task_history') {
          const taskId = Number(request.params.task_id);
          const fromDate = request.params.from_date as string | undefined;
          const toDate = request.params.to_date as string | undefined;
          const all = historyByTask[taskId] ?? [];
          const filtered = all.filter((item) => {
            if (fromDate && item.due_date < fromDate) return false;
            if (toDate && item.due_date > toDate) return false;
            return true;
          });
          return {
            response: {
              task_id: taskId,
              total: filtered.length,
              limit: Number(request.params.limit ?? 10),
              offset: Number(request.params.offset ?? 0),
              occurrences: filtered
            }
          };
        }
        if (request.action === 'complete_occurrence') {
          const taskId = Number(request.params.task_id);
          const dueDate = String(request.params.due_date);
          const list = historyByTask[taskId] ?? (historyByTask[taskId] = []);
          const created = {
            occurrence_id: 200 + list.length,
            task_id: taskId,
            due_date: dueDate,
            completed_at: '2026-06-15T14:00:00+00:00',
            completed_by_username: 'Alex'
          };
          list.unshift(created);
          return { response: { completed: created, already_completed: false } };
        }
        throw new Error(`Unsupported test action: ${request.action}`);
      }
    };
  });

  await page.goto('http://127.0.0.1:4173/');
  await page.getByRole('link', { name: /all tasks/i }).click();
  await expect(page.getByRole('heading', { name: /household tasks/i })).toBeVisible();
  await expect(page.getByRole('link', { name: 'Water plants' })).toBeVisible();

  await page.getByRole('button', { name: 'Next' }).click();
  await expect(page.getByRole('link', { name: 'Page two chore' })).toBeVisible();

  await page.getByLabel('Assignment scope').selectOption('individual');
  await page.getByLabel('Assignee').selectOption('Alex');
  await expect(page.getByRole('link', { name: 'Water plants' })).toBeVisible();
  await expect(page.getByRole('link', { name: 'Page two chore' })).toHaveCount(0);

  await page.getByRole('link', { name: 'Water plants' }).click();
  await expect(page.getByRole('heading', { name: 'Water plants' })).toBeVisible();
  await expect(page.getByText(/Unknown member/)).toBeVisible();

  await page.getByRole('button', { name: 'Mark complete' }).click();
  await expect(page.getByText(/Completed by Alex/)).toBeVisible();

  const bodyText = await page.locator('body').innerText();
  expect(bodyText).not.toContain('ha-user');
  expect(bodyText).not.toContain('assignee_ha_user_id');
});

test('light and dark Home Assistant theme tokens apply across all routes', async ({ page }) => {
  await page.addInitScript(() => {
    const task = {
      id: 1,
      title: 'Theme check chore',
      description: 'Verify light and dark theme tokens',
      assignment_scope: 'shared',
      assignee_username: null,
      due_date: '2026-06-15',
      start_due_date: null,
      end_due_date: null,
      recurrence_rule: null,
      meta: null
    };
    window.hass = {
      callService: async (_domain, _service, payload) => {
        const request = payload as { action: string; params: Record<string, unknown> };
        if (request.action === 'list_due') {
          return { response: { date: request.params.date, occurrences: [] } };
        }
        if (request.action === 'list_users') {
          return { response: { users: [{ username: 'Alex' }] } };
        }
        if (request.action === 'list_tasks') {
          return { response: { total: 1, limit: 10, offset: 0, tasks: [task] } };
        }
        if (request.action === 'get_task_history') {
          return { response: { task_id: 1, total: 0, limit: 10, offset: 0, occurrences: [] } };
        }
        throw new Error(`Unsupported test action: ${request.action}`);
      }
    };
  });

  const themes = [
    {
      name: 'light',
      vars: {
        '--primary-background-color': 'rgb(250, 250, 250)',
        '--ha-card-background': 'rgb(255, 255, 255)',
        '--card-background-color': 'rgb(255, 255, 255)',
        '--primary-text-color': 'rgb(33, 33, 33)',
        '--primary-color': 'rgb(3, 169, 244)',
        '--text-primary-color': 'rgb(255, 255, 255)',
        '--mdc-theme-surface': 'rgb(255, 255, 255)'
      }
    },
    {
      name: 'dark',
      vars: {
        '--primary-background-color': 'rgb(17, 17, 17)',
        '--ha-card-background': 'rgb(28, 28, 28)',
        '--card-background-color': 'rgb(28, 28, 28)',
        '--primary-text-color': 'rgb(225, 225, 225)',
        '--primary-color': 'rgb(3, 169, 244)',
        '--text-primary-color': 'rgb(255, 255, 255)',
        '--mdc-theme-surface': 'rgb(36, 36, 36)'
      }
    }
  ];

  for (const theme of themes) {
    await page.goto('http://127.0.0.1:4173/');
    await expect(page.getByRole('heading', { name: /due today/i })).toBeVisible();

    await page.evaluate((vars) => {
      for (const [key, value] of Object.entries(vars)) {
        document.documentElement.style.setProperty(key, value);
      }
    }, theme.vars);

    const routeChecks: Array<{
      name: string;
      navigate?: () => Promise<void>;
      heading: RegExp;
    }> = [
      { name: '/', heading: /due today/i },
      {
        name: '/create',
        navigate: () => page.getByRole('link', { name: /create task/i }).click(),
        heading: /create task/i
      },
      {
        name: '/tasks',
        navigate: async () => {
          await page.getByRole('button', { name: /cancel/i }).click();
          await expect(page.getByRole('heading', { name: /due today/i })).toBeVisible();
          await page.getByRole('link', { name: /all tasks/i }).click();
        },
        heading: /household tasks/i
      },
      {
        name: '/tasks/1',
        navigate: () => page.getByRole('link', { name: 'Theme check chore' }).click(),
        heading: /theme check chore/i
      }
    ];

    for (const route of routeChecks) {
      if (route.navigate) {
        await route.navigate();
      }
      await expect(page.getByRole('heading', { name: route.heading })).toBeVisible();

      const styles = await page.evaluate(() => {
        const appShell = document.querySelector('.app-shell');
        const card = document.querySelector('.card');
        const input = document.querySelector('input, select, textarea');
        return {
          appBg: appShell ? getComputedStyle(appShell).backgroundColor : '',
          appColor: appShell ? getComputedStyle(appShell).color : '',
          cardBg: card ? getComputedStyle(card).backgroundColor : '',
          inputColor: input ? getComputedStyle(input).color : ''
        };
      });

      expect(styles.appBg, `${theme.name} app background on ${route.name}`).toBe(
        theme.vars['--primary-background-color']
      );
      expect(styles.appColor, `${theme.name} app text on ${route.name}`).toBe(
        theme.vars['--primary-text-color']
      );
      expect(styles.cardBg, `${theme.name} card background on ${route.name}`).toBe(
        theme.vars['--ha-card-background']
      );
      expect(styles.inputColor, `${theme.name} input text on ${route.name}`).toBe(
        theme.vars['--primary-text-color']
      );
    }
  }
});

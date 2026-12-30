export type ServiceAction =
  | 'list_due'
  | 'create_task'
  | 'update_task'
  | 'delete_task'
  | 'complete_occurrence'
  | 'get_task_history'
  | 'list_tasks'
  | 'list_users'
  | 'create_user'
  | 'skip_occurrence';

export interface ServiceResult {
  [key: string]: unknown;
}

export interface DueOccurrence {
  occurrence_id: number | null;
  task_id: number;
  due_date: string;
  completed_at: string | null;
  task: Record<string, unknown>;
}

export interface ListDueResult extends ServiceResult {
  date: string;
  occurrences: DueOccurrence[];
}

export interface CreateTaskResult extends ServiceResult {
  created_id: number;
  task: Record<string, unknown>;
}

export interface UpdateTaskResult extends ServiceResult {
  updated_id: number;
  fields: Record<string, unknown>;
}

export interface DeleteTaskResult extends ServiceResult {
  deleted_id: number;
}

export interface CompleteOccurrenceResult extends ServiceResult {
  completed: {
    occurrence_id: number;
    task_id: number;
    due_date: string;
    completed_at: string;
    completed_by_username: string | null;
  };
  already_completed: boolean;
}

export interface SkipOccurrenceResult extends ServiceResult {
  skipped: {
    task_id: number;
    due_date: string;
    skipped_at: string;
  };
  next_due_date: string | null;
}

export interface TaskHistoryResult extends ServiceResult {
  task_id: number;
  total: number;
  limit: number;
  offset: number;
  occurrences: Array<{
    occurrence_id: number;
    task_id: number;
    due_date: string;
    completed_at: string;
  }>;
}

export interface ListTasksResult extends ServiceResult {
  total: number;
  limit: number;
  offset: number;
  tasks: Array<Record<string, unknown>>;
}

export interface ListUsersResult extends ServiceResult {
  users: Array<{
    username: string | null;
  }>;
}

export interface CreateUserResult extends ServiceResult {
  created_id: number;
  ha_user_id: string;
  username: string;
}

export interface ServiceResultMap {
  list_due: ListDueResult;
  create_task: CreateTaskResult;
  update_task: UpdateTaskResult;
  delete_task: DeleteTaskResult;
  complete_occurrence: CompleteOccurrenceResult;
  skip_occurrence: SkipOccurrenceResult;
  get_task_history: TaskHistoryResult;
  list_tasks: ListTasksResult;
  list_users: ListUsersResult;
  create_user: CreateUserResult;
}

export interface HomeAssistantLike {
  callService?: (
    domain: string,
    service: string,
    payload: Record<string, unknown>,
    target?: Record<string, unknown>,
    notifyOnError?: boolean,
    returnResponse?: boolean
  ) => Promise<unknown>;
}

let homeAssistant: HomeAssistantLike | undefined;

declare global {
  interface Window {
    hass?: HomeAssistantLike;
  }
}

export function setHomeAssistant(hass: HomeAssistantLike | undefined): void {
  homeAssistant = hass;
}

export async function request<Action extends ServiceAction>(
  action: Action,
  params: Record<string, unknown> = {}
): Promise<ServiceResultMap[Action]> {
  const hass = homeAssistant ?? window.hass;
  if (!hass?.callService) {
    throw new Error('Home Assistant service connection is unavailable.');
  }

  const serviceCall = await hass.callService(
    'pyscript',
    'handle_request',
    { action, params },
    undefined,
    undefined,
    true
  );
  if (typeof serviceCall !== 'object' || serviceCall === null || !('response' in serviceCall)) {
    throw new Error(`Home Assistant returned no service response for ${action}.`);
  }
  const result = serviceCall.response;
  if (typeof result !== 'object' || result === null || Array.isArray(result)) {
    throw new Error(`Home Assistant returned an invalid result for ${action}.`);
  }
  return result as ServiceResultMap[Action];
}

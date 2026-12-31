import { afterEach, describe, expect, it, vi } from 'vitest';
import '../panel';
import { request, setHomeAssistant, type HomeAssistantLike } from './haConnector';

describe('request', () => {
  afterEach(() => {
    setHomeAssistant(undefined);
    delete window.hass;
    vi.restoreAllMocks();
  });

  it('requests a Home Assistant service response and returns its action result', async () => {
    const result = { date: '2026-06-27', occurrences: [] };
    const callService = vi.fn().mockResolvedValue({ context: {}, response: result });
    window.hass = { callService };

    await expect(request('list_due', { date: '2026-06-27' })).resolves.toBe(result);
    expect(callService).toHaveBeenCalledWith(
      'pyscript',
      'handle_request',
      { action: 'list_due', params: { date: '2026-06-27' } },
      undefined,
      undefined,
      true
    );
  });

  it('uses the hass object supplied by the custom-panel element', async () => {
    const result = { users: [] };
    const callService = vi.fn().mockResolvedValue({ context: {}, response: result });
    const panel = document.createElement('todo-system-panel') as HTMLElement & {
      hass: HomeAssistantLike;
    };
    panel.hass = { callService };

    await expect(request('list_users')).resolves.toBe(result);
    expect(callService).toHaveBeenCalled();
  });

  it('propagates rejected Home Assistant service calls', async () => {
    const error = new Error('service failed');
    window.hass = { callService: vi.fn().mockRejectedValue(error) };

    await expect(request('list_users')).rejects.toBe(error);
  });

  it('rejects when the Home Assistant service connection is unavailable', async () => {
    await expect(request('list_users')).rejects.toThrow('service connection is unavailable');
  });

  it('rejects a service call that does not contain a response payload', async () => {
    window.hass = { callService: vi.fn().mockResolvedValue({ context: {} }) };

    await expect(request('list_users')).rejects.toThrow('no service response');
  });
});

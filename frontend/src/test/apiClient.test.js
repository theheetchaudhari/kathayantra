import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

const mockGetSession = vi.fn();

vi.mock('../lib/supabase.js', () => ({
  supabase: {
    auth: {
      getSession: () => mockGetSession(),
    },
  },
}));

import { ApiError, apiRequest, registerUnauthorizedHandler } from '../lib/apiClient.js';
import { recordingListSchema } from '../lib/schemas.js';

describe('apiClient', () => {
  beforeEach(() => {
    mockGetSession.mockReset();
    registerUnauthorizedHandler(null);
    vi.stubGlobal('fetch', vi.fn());
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('attaches Bearer token and validates JSON responses with Zod', async () => {
    mockGetSession.mockResolvedValue({
      data: { session: { access_token: 'jwt-abc-123' } },
      error: null,
    });
    fetch.mockResolvedValue({
      ok: true,
      status: 200,
      headers: new Headers({ 'content-type': 'application/json' }),
      json: async () => ({ items: [], total: 0, limit: 50, offset: 0 }),
    });

    const data = await apiRequest('/api/v1/recordings', {
      schema: recordingListSchema,
    });
    expect(data).toEqual({ items: [], total: 0, limit: 50, offset: 0 });
    expect(fetch).toHaveBeenCalledWith(
      expect.stringMatching(/\/api\/v1\/recordings$/),
      expect.objectContaining({
        method: 'GET',
        headers: expect.objectContaining({ Authorization: 'Bearer jwt-abc-123' }),
      })
    );
  });

  it('parses standard backend error envelopes and invokes 401 handler', async () => {
    const onUnauthorized = vi.fn();
    registerUnauthorizedHandler(onUnauthorized);
    mockGetSession.mockResolvedValue({
      data: { session: { access_token: 'expired-jwt' } },
      error: null,
    });
    fetch.mockResolvedValue({
      ok: false,
      status: 401,
      headers: new Headers({ 'content-type': 'application/json' }),
      json: async () => ({
        error: { code: 'unauthorized', message: 'Invalid token.', details: null },
      }),
    });

    await expect(apiRequest('/api/v1/recordings')).rejects.toMatchObject({
      name: 'ApiError',
      status: 401,
      code: 'unauthorized',
      message: 'Invalid token.',
    });
    expect(onUnauthorized).toHaveBeenCalledWith('unauthorized');
  });

  it('throws typed ApiError on 409 conflict envelopes without logging out', async () => {
    const onUnauthorized = vi.fn();
    registerUnauthorizedHandler(onUnauthorized);
    mockGetSession.mockResolvedValue({
      data: { session: { access_token: 'valid-jwt' } },
      error: null,
    });
    fetch.mockResolvedValue({
      ok: false,
      status: 409,
      headers: new Headers({ 'content-type': 'application/json' }),
      json: async () => ({
        error: {
          code: 'invalid_state_transition',
          message: 'Only failed recordings can be retried.',
          details: null,
        },
      }),
    });

    let caught = null;
    try {
      await apiRequest('/api/v1/recordings/x/retry', { method: 'POST' });
    } catch (err) {
      caught = err;
    }
    expect(caught).toBeInstanceOf(ApiError);
    expect(caught.status).toBe(409);
    expect(caught.code).toBe('invalid_state_transition');
    expect(onUnauthorized).not.toHaveBeenCalled();
  });
});

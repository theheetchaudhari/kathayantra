import { errorEnvelopeSchema } from './schemas.js';
import { supabase } from './supabase.js';

export class ApiError extends Error {
  constructor({ status, code, message, details = null }) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

let unauthorizedHandler = null;

export function registerUnauthorizedHandler(handler) {
  unauthorizedHandler = handler;
}

export function getApiBaseUrl() {
  const configured = import.meta.env.VITE_API_BASE_URL;
  if (typeof configured === 'string' && configured.trim().length > 0) {
    return configured.trim().replace(/\/+$/, '');
  }
  return 'http://localhost:8000';
}

async function getAccessToken() {
  const { data, error } = await supabase.auth.getSession();
  if (error || !data?.session?.access_token) {
    return null;
  }
  return data.session.access_token;
}

function defaultMessageForStatus(status) {
  switch (status) {
    case 401:
      return 'Your session has expired. Please sign in again.';
    case 403:
      return 'You do not have permission to perform this action.';
    case 404:
      return 'The requested resource could not be found.';
    case 409:
      return 'This action conflicts with the current state of the recording.';
    case 503:
      return 'The service is temporarily unavailable. Please try again shortly.';
    default:
      return status >= 500
        ? 'Something went wrong on the server. Please try again.'
        : 'The request could not be completed.';
  }
}

function parseErrorPayload(status, payload) {
  const parsed = errorEnvelopeSchema.safeParse(payload);
  if (parsed.success) {
    return {
      code: parsed.data.error.code,
      message: parsed.data.error.message,
      details: parsed.data.error.details ?? null,
    };
  }
  return {
    code: `http_${status}`,
    message: defaultMessageForStatus(status),
    details: null,
  };
}

export async function apiRequest(
  path,
  {
    method = 'GET',
    body = undefined,
    headers = {},
    schema = null,
    signal = undefined,
    requireAuth = true,
  } = {}
) {
  const baseUrl = getApiBaseUrl();
  const url = `${baseUrl}${path.startsWith('/') ? path : `/${path}`}`;
  const requestHeaders = { ...headers };

  if (requireAuth) {
    const token = await getAccessToken();
    if (!token) {
      if (unauthorizedHandler) {
        unauthorizedHandler('missing_session');
      }
      throw new ApiError({
        status: 401,
        code: 'unauthorized',
        message: 'Your session has expired. Please sign in again.',
      });
    }
    requestHeaders.Authorization = `Bearer ${token}`;
  }

  const init = {
    method,
    headers: requestHeaders,
    signal,
  };

  if (body !== undefined) {
    requestHeaders['Content-Type'] = 'application/json';
    init.body = JSON.stringify(body);
  }

  let response;
  try {
    response = await fetch(url, init);
  } catch (err) {
    if (err?.name === 'AbortError') {
      throw err;
    }
    throw new ApiError({
      status: 0,
      code: 'network_error',
      message: 'Could not reach the Kathayantra backend. Check your connection.',
    });
  }

  if (response.status === 204) {
    return null;
  }

  const contentType = response.headers.get('content-type') || '';
  const isJson = contentType.includes('application/json');
  let payload = null;
  if (isJson) {
    try {
      payload = await response.json();
    } catch {
      payload = null;
    }
  }

  if (!response.ok) {
    const errorInfo = parseErrorPayload(response.status, payload);
    if (response.status === 401 && requireAuth && unauthorizedHandler) {
      unauthorizedHandler(errorInfo.code);
    }
    throw new ApiError({
      status: response.status,
      code: errorInfo.code,
      message: errorInfo.message,
      details: errorInfo.details,
    });
  }

  if (schema) {
    const validated = schema.safeParse(payload);
    if (!validated.success) {
      throw new ApiError({
        status: response.status,
        code: 'invalid_response_schema',
        message: 'Received an unexpected response format from the server.',
        details: validated.error.issues,
      });
    }
    return validated.data;
  }

  return payload;
}

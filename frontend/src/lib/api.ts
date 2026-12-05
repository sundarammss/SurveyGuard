const BASE_URL = import.meta.env.VITE_API_URL || '';

interface ApiError {
  message: string;
  detail?: string;
  status: number;
}

class ApiClientError extends Error {
  status: number;
  detail?: string;

  constructor({ message, detail, status }: ApiError) {
    super(message);
    this.name = 'ApiClientError';
    this.status = status;
    this.detail = detail;
  }
}

async function handleResponse<T>(response: Response): Promise<T> {
  if (!response.ok) {
    let errorData: { detail?: string | { loc?: string[]; msg: string }[]; message?: string } = {};
    try {
      errorData = await response.json();
    } catch {
      // Response body might not be JSON
    }
    const detail = Array.isArray(errorData.detail)
      ? errorData.detail.map(({ loc, msg }) => [loc?.slice(1).join('.'), msg].filter(Boolean).join(' — ')).join(' ')
      : errorData.detail;
    throw new ApiClientError({
      message: detail || errorData.message || `Request failed with status ${response.status}`,
      detail,
      status: response.status,
    });
  }

  if (response.status === 204) {
    return undefined as T;
  }

  return response.json();
}

function buildHeaders(hasBody: boolean): HeadersInit {
  const headers: HeadersInit = {
    Accept: 'application/json',
  };
  if (hasBody) {
    headers['Content-Type'] = 'application/json';
  }
  return headers;
}

export const api = {
  get<T>(url: string): Promise<T> {
    return fetch(`${BASE_URL}${url}`, {
      method: 'GET',
      headers: buildHeaders(false),
      credentials: 'include',
    }).then(handleResponse<T>);
  },

  post<T>(url: string, data?: unknown): Promise<T> {
    return fetch(`${BASE_URL}${url}`, {
      method: 'POST',
      headers: buildHeaders(data !== undefined),
      credentials: 'include',
      body: data !== undefined ? JSON.stringify(data) : undefined,
    }).then(handleResponse<T>);
  },

  put<T>(url: string, data: unknown): Promise<T> {
    return fetch(`${BASE_URL}${url}`, {
      method: 'PUT',
      headers: buildHeaders(true),
      credentials: 'include',
      body: JSON.stringify(data),
    }).then(handleResponse<T>);
  },

  patch<T>(url: string, data: unknown): Promise<T> {
    return fetch(`${BASE_URL}${url}`, {
      method: 'PATCH',
      headers: buildHeaders(true),
      credentials: 'include',
      body: JSON.stringify(data),
    }).then(handleResponse<T>);
  },

  delete<T>(url: string): Promise<T> {
    return fetch(`${BASE_URL}${url}`, {
      method: 'DELETE',
      headers: buildHeaders(false),
      credentials: 'include',
    }).then(handleResponse<T>);
  },
};

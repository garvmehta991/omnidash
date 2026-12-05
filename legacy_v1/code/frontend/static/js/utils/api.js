/**
 * OmniDash Shared Fetch & API Client.
 * Provides unified GET, POST, PUT, DELETE with timeout and error handling.
 */

(function () {
  class ApiError extends Error {
    constructor(message, status, data) {
      super(message || 'Network request failed');
      this.name = 'ApiError';
      this.status = status;
      this.data = data;
    }
  }

  async function request(url, options = {}) {
    const {
      method = 'GET',
      body,
      headers = {},
      timeout = 15000,
      ...customConfig
    } = options;

    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeout);

    const config = {
      method,
      headers: { ...headers },
      signal: controller.signal,
      ...customConfig,
    };

    if (body !== undefined) {
      if (body instanceof FormData) {
        config.body = body;
      } else {
        config.headers['Content-Type'] = 'application/json';
        config.body = typeof body === 'string' ? body : JSON.stringify(body);
      }
    }

    try {
      const response = await fetch(url, config);
      clearTimeout(timer);

      if (response.status === 204 || response.headers.get('content-length') === '0') {
        return null;
      }

      let data;
      const contentType = response.headers.get('content-type') || '';
      if (contentType.includes('application/json')) {
        data = await response.json();
      } else {
        data = await response.text();
      }

      if (!response.ok) {
        const errorMsg = (data && typeof data === 'object' && data.message)
          ? data.message
          : `HTTP ${response.status}: ${response.statusText}`;
        throw new ApiError(errorMsg, response.status, data);
      }

      return data;
    } catch (err) {
      clearTimeout(timer);
      if (err.name === 'AbortError') {
        throw new ApiError(`Request timeout after ${timeout}ms: ${url}`, 408, null);
      }
      if (err instanceof ApiError) {
        throw err;
      }
      throw new ApiError(err.message || 'Network error', 0, null);
    }
  }

  const api = {
    get: (url, options = {}) => request(url, { ...options, method: 'GET' }),
    post: (url, body, options = {}) => request(url, { ...options, method: 'POST', body }),
    put: (url, body, options = {}) => request(url, { ...options, method: 'PUT', body }),
    del: (url, body, options = {}) => request(url, { ...options, method: 'DELETE', body }),
    ApiError,
  };

  window.api = api;
  window.ApiError = ApiError;
})();

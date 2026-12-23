import axios from 'axios';

// Create two axios instances: one for quick endpoints, one for long-running operations
const apiClient = axios.create({
  baseURL: '/api/v1',
  headers: {
    'Content-Type': 'application/json',
  },
  timeout: 10000, // 10 second default timeout for quick endpoints
});

// Separate client for long-running operations (job polling, etc.)
const longRunningClient = axios.create({
  baseURL: '/api/v1',
  headers: {
    'Content-Type': 'application/json',
  },
  timeout: 300000, // 5 minute timeout for long-running operations
});

// Request deduplication cache for quick endpoints
const requestCache = new Map();
const pendingRequests = new Map();

// Generic request wrapper with deduplication and timeout handling
async function deduplicatedRequest(client, url, options = {}) {
  const cacheKey = `${options.method || 'GET'}:${url}:${JSON.stringify(options.params || {})}`;
  
  // Return cached response if available and not expired (5 min cache)
  if (requestCache.has(cacheKey)) {
    const { data, timestamp } = requestCache.get(cacheKey);
    if (Date.now() - timestamp < 5 * 60 * 1000) {
      return data;
    }
  }
  
  // If request is already pending, wait for it
  if (pendingRequests.has(cacheKey)) {
    return pendingRequests.get(cacheKey);
  }
  
  // Create new request
  const promise = client.request({ url, ...options })
    .then(response => {
      // Cache successful response
      requestCache.set(cacheKey, { data: response.data, timestamp: Date.now() });
      return response.data;
    })
    .finally(() => {
      // Clean up pending request
      pendingRequests.delete(cacheKey);
    });
  
  pendingRequests.set(cacheKey, promise);
  return promise;
}

// Response interceptor for error handling
function setupInterceptors(client) {
  client.interceptors.response.use(
    (response) => response,
    (error) => {
      if (error.code === 'ECONNABORTED') {
        return Promise.reject(new Error('Request timeout. The backend may be processing a heavy task. Please wait.'));
      }
      if (!error.response) {
        return Promise.reject(new Error('Network error. Please check your connection and ensure the backend is running on port 8000.'));
      }
      // Add status code to error for better handling
      error.status = error.response.status;
      error.statusText = error.response.statusText;
      return Promise.reject(error);
    }
  );
}

setupInterceptors(apiClient);
setupInterceptors(longRunningClient);

async function safeJsonParse(response) {
  const contentType = response.headers['content-type'] || '';
  if (!contentType.includes('application/json')) {
    const text = await response.text();
    if (text.trim().startsWith('<!DOCTYPE') || text.trim().startsWith('<html')) {
      throw new Error(`Server returned HTML instead of JSON. Status: ${response.status}. Check if backend is running and Vite proxy is configured.`);
    }
    throw new Error(`Unexpected content type: ${contentType}. Status: ${response.status}`);
  }
  return response.data;
}

// Language APIs - uses fast client with deduplication
export async function fetchLanguages() {
  // Use the fast client with 10s timeout for this lightweight endpoint
  const data = await deduplicatedRequest(apiClient, '/languages', { method: 'GET' });
  return data;
}

// Clear language cache (useful for testing or forced refresh)
export function clearLanguagesCache() {
  for (const key of requestCache.keys()) {
    if (key.includes('/languages')) {
      requestCache.delete(key);
    }
  }
}

// Job APIs - use long-running client
export async function startJob(jobId, targetLanguages, sourceLanguage) {
  const formData = new FormData();
  formData.append('target_languages', targetLanguages);
  if (sourceLanguage) {
    formData.append('source_language', sourceLanguage);
  }
  const response = await longRunningClient.post(`/jobs/${jobId}/start`, formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
  });
  return safeJsonParse(response);
}

export async function fetchJobStatus(jobId) {
  const response = await longRunningClient.get(`/jobs/${jobId}`);
  return safeJsonParse(response);
}

// Download APIs
export async function downloadAudio(audioId) {
  const response = await longRunningClient.get(`/download/${audioId}`, {
    responseType: 'blob',
  });
  return response.data;
}

export async function downloadZip(jobId) {
  const response = await longRunningClient.get(`/download/${jobId}/zip`, {
    responseType: 'blob',
  });
  return response.data;
}

export default apiClient;
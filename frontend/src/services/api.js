import axios from 'axios';

const apiClient = axios.create({
  baseURL: '/api/v1',
  headers: {
    'Content-Type': 'application/json',
  },
  timeout: 30000,
});

// Response interceptor for error handling
apiClient.interceptors.response.use(
  (response) => response,
  (error) => {
    // Handle network errors, timeouts, and non-JSON responses
    if (error.code === 'ECONNABORTED') {
      return Promise.reject(new Error('Request timeout. Please check if the backend is running.'));
    }
    if (!error.response) {
      return Promise.reject(new Error('Network error. Please check your connection and ensure the backend is running on port 8000.'));
    }
    // Return the error response for handling by callers
    return Promise.reject(error);
  }
);

/**
 * Safely parse JSON response, handling HTML error pages
 */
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

// Language APIs
export async function fetchLanguages() {
  const response = await apiClient.get('/languages');
  return safeJsonParse(response);
}

// Job APIs
export async function fetchJobs() {
  const response = await apiClient.get('/jobs');
  return safeJsonParse(response);
}

export async function fetchJob(jobId) {
  const response = await apiClient.get(`/jobs/${jobId}`);
  return safeJsonParse(response);
}

export async function startJob(jobId, targetLanguages, sourceLanguage) {
  const response = await apiClient.post(`/jobs/${jobId}/start`, {
    target_languages: targetLanguages,
    source_language: sourceLanguage,
  });
  return safeJsonParse(response);
}

export async function cancelJob(jobId) {
  const response = await apiClient.post(`/jobs/${jobId}/cancel`);
  return safeJsonParse(response);
}

export async function fetchJobTranscript(jobId) {
  const response = await apiClient.get(`/jobs/${jobId}/transcript`);
  return safeJsonParse(response);
}

export async function fetchJobResults(jobId) {
  const response = await apiClient.get(`/jobs/${jobId}/results`);
  return safeJsonParse(response);
}

// Download APIs
export async function downloadFile(fileId) {
  const response = await apiClient.get(`/download/${fileId}`, {
    responseType: 'blob',
  });
  return response.data;
}

export async function downloadZip(jobId) {
  const response = await apiClient.get(`/download/${jobId}/zip`, {
    responseType: 'blob',
  });
  return response.data;
}

export default apiClient;
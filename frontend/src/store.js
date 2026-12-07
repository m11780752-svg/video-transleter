import { create } from 'zustand';
import { fetchLanguages, fetchJobs } from './services/api';

// Mock data types for the store (as JSDoc comments for documentation)
/**
 * @typedef {Object} Language
 * @property {string} code
 * @property {string} name
 */

/**
 * @typedef {Object} TranslationCapability
 * @property {boolean} supports_tts
 * @property {string[]} supported_targets
 */

/**
 * @typedef {Object} LanguageData
 * @property {Language[]} languages
 * @property {Record<string, TranslationCapability>} translation_capabilities
 */

/**
 * @typedef {Object} Job
 * @property {string} job_id
 * @property {'pending'|'processing'|'completed'|'failed'|'cancelled'} status
 * @property {number} progress_percent
 * @property {string} current_stage
 * @property {string} [source_language]
 * @property {Language[]} [target_languages]
 * @property {string} [created_at]
 * @property {string} [completed_at]
 * @property {string} [error_message]
 */

/**
 * @typedef {Object} DashboardState
 * @property {number} totalJobs
 * @property {number} completedJobs
 * @property {number} processingJobs
 * @property {number} failedJobs
 * @property {Job[]} recentJobs
 * @property {LanguageData} supportedLanguages
 * @property {() => Promise<void>} fetchLanguages
 * @property {() => Promise<void>} fetchJobs
 */

export const useTranslationStore = create((set) => ({
  totalJobs: 0,
  completedJobs: 0,
  processingJobs: 0,
  failedJobs: 0,
  recentJobs: [],
  supportedLanguages: { languages: [], translation_capabilities: {} },
  
  fetchLanguages: async () => {
    try {
      const data = await fetchLanguages();
      set({ supportedLanguages: data });
    } catch (error) {
      console.error('Failed to fetch languages:', error);
    }
  },

  fetchJobs: async () => {
    try {
      const data = await fetchJobs();
      // Backend returns array of jobs, compute stats
      const jobs = Array.isArray(data) ? data : [];
      set({
        totalJobs: jobs.length,
        completedJobs: jobs.filter(j => j.status === 'completed').length,
        processingJobs: jobs.filter(j => j.status === 'processing').length,
        failedJobs: jobs.filter(j => j.status === 'failed').length,
        recentJobs: jobs,
      });
    } catch (error) {
      console.error('Failed to fetch jobs:', error);
    }
  },
}));
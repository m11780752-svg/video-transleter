import React, { useState, useEffect, useRef, useCallback } from 'react';
import { fetchLanguages, startJob, fetchJobStatus, downloadAudio, downloadZip, clearLanguagesCache } from './services/api';

function TranslationApp() {
  // Step 1: Upload
  const [uploadedFile, setUploadedFile] = useState(null);
  const [uploadError, setUploadError] = useState('');
  const [uploadSuccess, setUploadSuccess] = useState(false);
  const [jobId, setJobId] = useState(null);
  const fileInputRef = useRef(null);
  
  // Step 2: Language Selection
  const [languages, setLanguages] = useState([]);
  const [selectedLanguages, setSelectedLanguages] = useState([]);
  const [searchQuery, setSearchQuery] = useState('');
  const [detectedLanguage, setDetectedLanguage] = useState(null);
  const [showLanguageDropdown, setShowLanguageDropdown] = useState(false);
  
  // Language loading state
  const [languagesLoading, setLanguagesLoading] = useState(true);
  const [languagesError, setLanguagesError] = useState('');
  const languagesLoadedRef = useRef(false);
  
  // Step 3: Processing
  const [isProcessing, setIsProcessing] = useState(false);
  const [processError, setProcessError] = useState('');
  const [jobStatus, setJobStatus] = useState(null);
  const [progress, setProgress] = useState(0);
  const [currentStage, setCurrentStage] = useState('');
  const pollIntervalRef = useRef(null);
  
  // Step 4: Results
  const [generatedAudios, setGeneratedAudios] = useState([]);
  const [zipAvailable, setZipAvailable] = useState(false);
  
  // Current step
  const [currentStep, setCurrentStep] = useState(1); // 1=upload, 2=languages, 3=processing, 4=results

  // Fetch languages on mount - with deduplication to handle StrictMode
  const loadLanguages = useCallback(async () => {
    // Prevent duplicate loads
    if (languagesLoadedRef.current || languages.length > 0) {
      return;
    }
    
    setLanguagesLoading(true);
    setLanguagesError('');
    
    try {
      const data = await fetchLanguages();
      if (data.languages) {
        setLanguages(data.languages);
        languagesLoadedRef.current = true;
      }
    } catch (err) {
      // Don't set error if component unmounted
      if (!err.message?.includes('cancelled')) {
        setLanguagesError(err.message || 'Failed to load languages. Please check if the backend is running.');
        console.error('Failed to fetch languages:', err);
      }
    } finally {
      setLanguagesLoading(false);
    }
  }, [languages.length]);

  useEffect(() => {
    loadLanguages();
    
    // Cleanup function for StrictMode
    return () => {
      // Don't reset languagesLoadedRef on unmount - we want to keep the cache
    };
  }, [loadLanguages]);

  // Poll job status with retry logic for 502 errors
  useEffect(() => {
    if (isProcessing && jobId) {
      let consecutiveErrors = 0;
      const maxConsecutiveErrors = 5;
      let currentPollInterval = 2000; // Start with 2 seconds
      
      const poll = async () => {
        try {
          const status = await fetchJobStatus(jobId);
          consecutiveErrors = 0; // Reset on success
          currentPollInterval = Math.min(currentPollInterval * 1.5, 10000); // Exponential backoff up to 10s
          
          setJobStatus(status);
          setProgress(status.progress_percent || 0);
          setCurrentStage(status.current_stage || '');
          
          if (status.status === 'completed') {
            setIsProcessing(false);
            clearInterval(pollIntervalRef.current);
            
            // Get generated audios
            if (status.generated_audios) {
              setGeneratedAudios(status.generated_audios);
            }
            setZipAvailable(status.zip_available || false);
            setCurrentStep(4);
          } else if (status.status === 'failed') {
            setIsProcessing(false);
            clearInterval(pollIntervalRef.current);
            setProcessError(status.error_message || 'Processing failed');
            setCurrentStep(2); // Go back to language selection
          }
        } catch (err) {
          consecutiveErrors++;
          
          // Handle specific error codes
          if (err.status === 502 || err.status === 503 || err.status === 504) {
            console.warn(`Backend temporarily unavailable (${err.status}), retrying... (attempt ${consecutiveErrors}/${maxConsecutiveErrors})`);
            // Increase poll interval for server errors
            currentPollInterval = Math.min(currentPollInterval * 2, 30000);
          } else if (err.status === 404) {
            console.error('Job not found:', err);
            setIsProcessing(false);
            clearInterval(pollIntervalRef.current);
            setProcessError('Job not found. It may have been deleted or expired.');
            setCurrentStep(2);
            return;
          } else if (err.status === 400) {
            console.error('Bad request:', err);
          } else {
            console.error('Failed to fetch job status:', err);
          }
          
          // Stop polling after too many consecutive errors
          if (consecutiveErrors >= maxConsecutiveErrors) {
            console.error('Too many consecutive errors, stopping polling');
            setIsProcessing(false);
            clearInterval(pollIntervalRef.current);
            setProcessError('Lost connection to backend. Please check if the server is running and try again.');
            setCurrentStep(2);
          }
        }
      };
      
      // Initial poll
      poll();
      
      // Set up interval with dynamic timing
      pollIntervalRef.current = setInterval(poll, currentPollInterval);
      
      // Update interval when currentPollInterval changes
      const intervalCheck = setInterval(() => {
        if (pollIntervalRef.current) {
          clearInterval(pollIntervalRef.current);
          pollIntervalRef.current = setInterval(poll, currentPollInterval);
        }
      }, 5000);
      
      return () => {
        if (pollIntervalRef.current) {
          clearInterval(pollIntervalRef.current);
        }
        clearInterval(intervalCheck);
      };
    }
  }, [isProcessing, jobId]);

  // Auto-detect language when file is uploaded
  useEffect(() => {
    if (jobId && !detectedLanguage) {
      // The language will be detected during processing, but we can show it in step 2
      // For now, we'll wait for the job status to return it
    }
  }, [jobId]);

  // Handle file upload
  const handleFileUpload = async (e) => {
    const file = e.target.files[0];
    if (!file) return;
    
    setUploadError('');
    setUploadSuccess(false);
    
    const formData = new FormData();
    formData.append('file', file);
    
    try {
      const response = await fetch('/api/v1/upload', {
        method: 'POST',
        body: formData,
      });
      
      const data = await response.json();
      
      if (!response.ok) {
        throw new Error(data.detail || 'Upload failed');
      }
      
      setUploadedFile(file);
      setJobId(data.job_id);
      setUploadSuccess(true);
      setCurrentStep(2);
      
      // Trigger language detection
      // The backend will detect it when processing starts
      
    } catch (err) {
      setUploadError(err.message);
    }
  };

  // Handle language selection
  const toggleLanguage = (langCode) => {
    setSelectedLanguages(prev => {
      if (prev.includes(langCode)) {
        return prev.filter(l => l !== langCode);
      }
      return [...prev, langCode];
    });
  };

  const selectAllLanguages = () => {
    const filtered = languages.filter(l => 
      searchQuery ? l.name.toLowerCase().includes(searchQuery.toLowerCase()) : true
    );
    setSelectedLanguages(filtered.map(l => l.code));
  };

  const clearLanguages = () => {
    setSelectedLanguages([]);
  };

  // Start translation
  const handleStartTranslation = async () => {
    if (selectedLanguages.length === 0) {
      setProcessError('Please select at least one target language');
      return;
    }
    
    setIsProcessing(true);
    setProcessError('');
    setCurrentStep(3);
    
    try {
      const response = await startJob(jobId, selectedLanguages.join(','), detectedLanguage || undefined);
      console.log('Job started:', response);
    } catch (err) {
      setIsProcessing(false);
      setProcessError(err.response?.data?.detail || err.message || 'Failed to start translation');
      setCurrentStep(2);
    }
  };

  // Handle retry for failed language
  const handleRetry = async (languageCode) => {
    // For simplicity, re-run the whole job
    // In a more advanced version, we could retry just the failed language
    setIsProcessing(true);
    setProcessError('');
    setCurrentStep(3);
    
    try {
      await startJob(jobId, selectedLanguages.join(','), detectedLanguage || undefined);
    } catch (err) {
      setIsProcessing(false);
      setProcessError(err.response?.data?.detail || err.message || 'Retry failed');
      setCurrentStep(2);
    }
  };

  // Download individual audio
  const handleDownloadAudio = async (audioId, languageCode) => {
    try {
      const blob = await downloadAudio(audioId);
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `${languageCode}.mp3`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      console.error('Download failed:', err);
      alert('Download failed');
    }
  };

  // Download ZIP
  const handleDownloadZip = async () => {
    try {
      const blob = await downloadZip(jobId);
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = 'translated_audio_bundle.zip';
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      console.error('ZIP download failed:', err);
      alert('ZIP download failed');
    }
  };

  // Reset for new translation
  const handleNewTranslation = () => {
    setUploadedFile(null);
    setJobId(null);
    setSelectedLanguages([]);
    setDetectedLanguage(null);
    setIsProcessing(false);
    setJobStatus(null);
    setProgress(0);
    setCurrentStage('');
    setGeneratedAudios([]);
    setZipAvailable(false);
    setUploadError('');
    setUploadSuccess(false);
    setProcessError('');
    setSearchQuery('');
    setCurrentStep(1);
    if (fileInputRef.current) {
      fileInputRef.current.value = '';
    }
  };

  // Filter languages based on search
  const filteredLanguages = languages.filter(l => 
    l.name.toLowerCase().includes(searchQuery.toLowerCase())
  );

  // Render step indicator
  const renderStepIndicator = () => (
    <div style={styles.stepIndicator}>
      <div style={{
        ...styles.step,
        ...(currentStep >= 1 ? styles.stepActive : {}),
        ...(currentStep > 1 ? styles.stepCompleted : {})
      }}>
        <div style={styles.stepNumber}>1</div>
        <div style={styles.stepLabel}>Upload</div>
      </div>
      <div style={styles.stepConnector} />
      <div style={{
        ...styles.step,
        ...(currentStep >= 2 ? styles.stepActive : {}),
        ...(currentStep > 2 ? styles.stepCompleted : {})
      }}>
        <div style={styles.stepNumber}>2</div>
        <div style={styles.stepLabel}>Languages</div>
      </div>
      <div style={styles.stepConnector} />
      <div style={{
        ...styles.step,
        ...(currentStep >= 3 ? styles.stepActive : {}),
        ...(currentStep > 3 ? styles.stepCompleted : {})
      }}>
        <div style={styles.stepNumber}>3</div>
        <div style={styles.stepLabel}>Process</div>
      </div>
      <div style={styles.stepConnector} />
      <div style={{
        ...styles.step,
        ...(currentStep >= 4 ? styles.stepActive : {}),
      }}>
        <div style={styles.stepNumber}>4</div>
        <div style={styles.stepLabel}>Download</div>
      </div>
    </div>
  );

  return (
    <div style={styles.container}>
      <div style={styles.header}>
        <h1 style={styles.title}>AI Video Translation</h1>
        <p style={styles.subtitle}>Upload a video, select languages, get translated audio files</p>
      </div>
      
      {renderStepIndicator()}
      
      <div style={styles.main}>
        {/* Step 1: Upload Video */}
        {currentStep === 1 && (
          <div style={styles.stepContainer}>
            <h2 style={styles.stepTitle}>Step 1: Upload Video</h2>
            
            {uploadError && <div style={styles.error}>{uploadError}</div>}
            {uploadSuccess && <div style={styles.success}>Video uploaded successfully!</div>}
            
            <div style={styles.uploadArea}>
              <input
                ref={fileInputRef}
                type="file"
                accept=".mp4,.mov,.mkv"
                onChange={handleFileUpload}
                style={styles.fileInput}
                id="file-upload"
              />
              <label htmlFor="file-upload" style={styles.uploadLabel}>
                <div style={styles.uploadIcon}>📁</div>
                <div style={styles.uploadText}>Click or drag to upload video</div>
                <div style={styles.uploadHint}>MP4, MOV, MKV • Max 100MB</div>
              </label>
            </div>
            
            {uploadedFile && (
              <div style={styles.fileInfo}>
                <span>📄 {uploadedFile.name}</span>
                <span>({(uploadedFile.size / 1024 / 1024).toFixed(1)} MB)</span>
              </div>
            )}
          </div>
        )}
        
        {/* Step 2: Select Languages */}
        {currentStep === 2 && (
          <div style={styles.stepContainer}>
            <h2 style={styles.stepTitle}>Step 2: Select Target Languages</h2>
            
            {processError && <div style={styles.error}>{processError}</div>}
            {languagesError && <div style={styles.error}>{languagesError}</div>}
            
            {detectedLanguage && (
              <div style={styles.detectedLang}>
                Detected source language: <strong>{detectedLanguage}</strong>
              </div>
            )}
            
            {languagesLoading ? (
              <div style={styles.loadingContainer}>
                <div style={styles.spinner} />
                <span>Loading languages...</span>
              </div>
            ) : (
              <>
                <div style={styles.languageSearch}>
                  <input
                    type="text"
                    placeholder="Search languages..."
                    value={searchQuery}
                    onChange={(e) => setSearchQuery(e.target.value)}
                    style={styles.searchInput}
                  />
                </div>
                
                <div style={styles.languageActions}>
                  <button onClick={selectAllLanguages} style={styles.smallButton}>
                    Select All
                  </button>
                  <button onClick={clearLanguages} style={styles.smallButton}>
                    Clear
                  </button>
                </div>
                
                <div style={styles.languageList}>
                  {filteredLanguages.map(lang => (
                    <label key={lang.code} style={styles.languageItem}>
                      <input
                        type="checkbox"
                        checked={selectedLanguages.includes(lang.code)}
                        onChange={() => toggleLanguage(lang.code)}
                        style={styles.checkbox}
                      />
                      <span>{lang.name} ({lang.code})</span>
                    </label>
                  ))}
                </div>
                
                <div style={styles.selectedCount}>
                  {selectedLanguages.length} language(s) selected
                </div>
                
                <button
                  onClick={handleStartTranslation}
                  disabled={selectedLanguages.length === 0 || isProcessing}
                  style={{
                    ...styles.primaryButton,
                    ...(selectedLanguages.length === 0 ? styles.buttonDisabled : {})
                  }}
                >
                  Start Translation
                </button>
              </>
            )}
          </div>
        )}
        
        {/* Step 3: Processing */}
        {currentStep === 3 && (
          <div style={styles.stepContainer}>
            <h2 style={styles.stepTitle}>Step 3: Processing Translation</h2>
            
            <div style={styles.progressContainer}>
              <div style={styles.progressBar}>
                <div style={{
                  ...styles.progressFill,
                  width: `${progress}%`
                }} />
              </div>
              <div style={styles.progressText}>
                {progress}% • {currentStage || 'Initializing...'}
              </div>
            </div>
            
            <div style={styles.stageInfo}>
              <p>Source language: <strong>{detectedLanguage || jobStatus?.source_language || 'Detecting...'}</strong></p>
              <p>Target languages: <strong>{selectedLanguages.join(', ')}</strong></p>
              {currentStage === 'synchronizing' && (
                <div style={styles.processingNote}>
                  <span style={styles.spinner} /> 
                  <strong>AI model processing...</strong> 
                  <span>This can take 5-15 minutes on CPU. Please wait.</span>
                </div>
              )}
              {currentStage === 'translating' && (
                <div style={styles.processingNote}>
                  <span style={styles.spinner} /> 
                  <strong>Translating & generating speech...</strong> 
                  <span>Processing audio chunks for each language.</span>
                </div>
              )}
              {currentStage === 'transcribing' && (
                <div style={styles.processingNote}>
                  <span style={styles.spinner} /> 
                  <strong>Transcribing audio...</strong> 
                  <span>Converting speech to text with timestamps.</span>
                </div>
              )}
              {currentStage === 'extracting_audio' && (
                <div style={styles.processingNote}>
                  <span style={styles.spinner} /> 
                  <strong>Extracting audio from video...</strong>
                </div>
              )}
              {currentStage === 'generating_zip' && (
                <div style={styles.processingNote}>
                  <span style={styles.spinner} /> 
                  <strong>Creating download package...</strong>
                </div>
              )}
            </div>
            
            {processError && <div style={styles.error}>{processError}</div>}
          </div>
        )}
        
        {/* Step 4: Download */}
        {currentStep === 4 && (
          <div style={styles.stepContainer}>
            <h2 style={styles.stepTitle}>Step 4: Download Translated Audio</h2>
            
            <div style={styles.success}>Translation completed successfully!</div>
            
            <div style={styles.resultsList}>
              {generatedAudios.map((audio, index) => (
                <div key={index} style={styles.audioItem}>
                  <div style={styles.audioInfo}>
                    <span style={styles.languageBadge}>{audio.language_name || audio.language_code}</span>
                    <span>{audio.language_code}</span>
                    {audio.duration && <span>{audio.duration.toFixed(1)}s</span>}
                  </div>
                  <div style={styles.audioActions}>
                    <button
                      onClick={() => handleDownloadAudio(audio.id, audio.language_code)}
                      style={styles.downloadButton}
                    >
                      Download
                    </button>
                    {audio.status === 'failed' && (
                      <button
                        onClick={() => handleRetry(audio.language_code)}
                        style={styles.retryButton}
                      >
                        Retry
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
            
            {zipAvailable && (
              <button onClick={handleDownloadZip} style={styles.zipButton}>
                Download All as ZIP
              </button>
            )}
            
            <button onClick={handleNewTranslation} style={styles.secondaryButton}>
              New Translation
            </button>
          </div>
        )}
      </div>
    </div>
  );
}

const styles = {
  container: {
    maxWidth: '800px',
    margin: '0 auto',
    padding: '20px',
    fontFamily: '-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif',
    backgroundColor: '#f5f5f5',
    minHeight: '100vh',
  },
  header: {
    textAlign: 'center',
    marginBottom: '30px',
  },
  title: {
    margin: '0 0 10px 0',
    fontSize: '32px',
    color: '#333',
  },
  subtitle: {
    margin: 0,
    color: '#666',
    fontSize: '16px',
  },
  stepIndicator: {
    display: 'flex',
    justifyContent: 'space-between',
    marginBottom: '30px',
    position: 'relative',
  },
  stepConnector: {
    flex: 1,
    height: '2px',
    backgroundColor: '#ddd',
    marginTop: '15px',
  },
  step: {
    display: 'flex',
    flexDirection: 'column',
    alignItems: 'center',
    position: 'relative',
    zIndex: 1,
    color: '#999',
  },
  stepActive: {
    color: '#333',
  },
  stepCompleted: {
    color: '#28a745',
  },
  stepNumber: {
    width: '30px',
    height: '30px',
    borderRadius: '50%',
    backgroundColor: '#fff',
    border: '2px solid #ddd',
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    fontWeight: 'bold',
    marginBottom: '8px',
  },
  stepLabel: {
    fontSize: '12px',
    textAlign: 'center',
  },
  main: {
    backgroundColor: '#fff',
    borderRadius: '8px',
    padding: '30px',
    boxShadow: '0 2px 4px rgba(0,0,0,0.1)',
  },
  stepContainer: {
    minHeight: '300px',
  },
  stepTitle: {
    marginTop: 0,
    marginBottom: '20px',
    fontSize: '24px',
    color: '#333',
  },
  uploadArea: {
    position: 'relative',
    border: '2px dashed #ccc',
    borderRadius: '8px',
    padding: '40px 20px',
    textAlign: 'center',
    cursor: 'pointer',
    transition: 'border-color 0.2s',
  },
  fileInput: {
    position: 'absolute',
    width: '100%',
    height: '100%',
    top: 0,
    left: 0,
    opacity: 0,
    cursor: 'pointer',
  },
  uploadLabel: {
    cursor: 'pointer',
    display: 'block',
  },
  uploadIcon: {
    fontSize: '48px',
    marginBottom: '10px',
  },
  uploadText: {
    fontSize: '18px',
    color: '#333',
    marginBottom: '5px',
  },
  uploadHint: {
    fontSize: '14px',
    color: '#999',
  },
  fileInfo: {
    marginTop: '15px',
    padding: '10px',
    backgroundColor: '#f8f9fa',
    borderRadius: '4px',
    fontSize: '14px',
    color: '#333',
  },
  error: {
    backgroundColor: '#f8d7da',
    color: '#721c24',
    padding: '12px',
    borderRadius: '4px',
    marginBottom: '20px',
  },
  success: {
    backgroundColor: '#d4edda',
    color: '#155724',
    padding: '12px',
    borderRadius: '4px',
    marginBottom: '20px',
  },
  detectedLang: {
    backgroundColor: '#e7f3ff',
    color: '#004085',
    padding: '12px',
    borderRadius: '4px',
    marginBottom: '20px',
  },
  languageSearch: {
    marginBottom: '15px',
  },
  searchInput: {
    width: '100%',
    padding: '10px 15px',
    border: '1px solid #ccc',
    borderRadius: '4px',
    fontSize: '16px',
    boxSizing: 'border-box',
  },
  languageActions: {
    display: 'flex',
    gap: '10px',
    marginBottom: '15px',
  },
  smallButton: {
    padding: '8px 16px',
    border: '1px solid #ccc',
    backgroundColor: '#fff',
    borderRadius: '4px',
    cursor: 'pointer',
    fontSize: '14px',
  },
  languageList: {
    maxHeight: '300px',
    overflowY: 'auto',
    border: '1px solid #eee',
    borderRadius: '4px',
    marginBottom: '15px',
  },
  languageItem: {
    display: 'flex',
    alignItems: 'center',
    padding: '12px 15px',
    borderBottom: '1px solid #eee',
    cursor: 'pointer',
    transition: 'background-color 0.2s',
  },
  checkbox: {
    marginRight: '12px',
    width: '18px',
    height: '18px',
    cursor: 'pointer',
  },
  selectedCount: {
    marginBottom: '20px',
    fontSize: '14px',
    color: '#666',
  },
  primaryButton: {
    width: '100%',
    padding: '15px',
    backgroundColor: '#007bff',
    color: '#fff',
    border: 'none',
    borderRadius: '4px',
    fontSize: '16px',
    fontWeight: 'bold',
    cursor: 'pointer',
    transition: 'background-color 0.2s',
  },
  buttonDisabled: {
    backgroundColor: '#ccc',
    cursor: 'not-allowed',
  },
  progressContainer: {
    marginBottom: '20px',
  },
  progressBar: {
    height: '8px',
    backgroundColor: '#e9ecef',
    borderRadius: '4px',
    overflow: 'hidden',
  },
  progressFill: {
    height: '100%',
    backgroundColor: '#007bff',
    transition: 'width 0.3s',
  },
  progressText: {
    textAlign: 'center',
    marginTop: '10px',
    fontSize: '14px',
    color: '#666',
  },
  stageInfo: {
    backgroundColor: '#f8f9fa',
    padding: '15px',
    borderRadius: '4px',
    marginBottom: '20px',
  },
  resultsList: {
    marginBottom: '20px',
  },
  audioItem: {
    display: 'flex',
    justifyContent: 'space-between',
    alignItems: 'center',
    padding: '15px',
    border: '1px solid #eee',
    borderRadius: '4px',
    marginBottom: '10px',
  },
  audioInfo: {
    display: 'flex',
    alignItems: 'center',
    gap: '15px',
  },
  languageBadge: {
    backgroundColor: '#007bff',
    color: '#fff',
    padding: '4px 10px',
    borderRadius: '4px',
    fontSize: '14px',
    fontWeight: 'bold',
  },
  audioActions: {
    display: 'flex',
    gap: '10px',
  },
  downloadButton: {
    padding: '8px 20px',
    backgroundColor: '#28a745',
    color: '#fff',
    border: 'none',
    borderRadius: '4px',
    cursor: 'pointer',
    fontSize: '14px',
  },
  retryButton: {
    padding: '8px 20px',
    backgroundColor: '#ffc107',
    color: '#333',
    border: 'none',
    borderRadius: '4px',
    cursor: 'pointer',
    fontSize: '14px',
  },
  zipButton: {
    width: '100%',
    padding: '15px',
    backgroundColor: '#6f42c1',
    color: '#fff',
    border: 'none',
    borderRadius: '4px',
    fontSize: '16px',
    fontWeight: 'bold',
    cursor: 'pointer',
    marginBottom: '15px',
  },
  secondaryButton: {
    width: '100%',
    padding: '12px',
    backgroundColor: '#6c757d',
    color: '#fff',
    border: 'none',
    borderRadius: '4px',
    fontSize: '16px',
    cursor: 'pointer',
  },
  processingNote: {
    backgroundColor: '#fff3cd',
    border: '1px solid #ffeaa7',
    borderRadius: '4px',
    padding: '12px',
    marginTop: '15px',
    display: 'flex',
    alignItems: 'center',
    gap: '8px',
    color: '#856404',
  },
  spinner: {
    display: 'inline-block',
    width: '16px',
    height: '16px',
    border: '2px solid #ffc107',
    borderTopColor: 'transparent',
    borderRadius: '50%',
    animation: 'spin 1s linear infinite',
  },
  loadingContainer: {
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    gap: '10px',
    padding: '20px',
    color: '#666',
    fontSize: '16px',
  },
};

export default TranslationApp;
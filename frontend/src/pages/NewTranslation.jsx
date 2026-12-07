import React, { useState, useEffect } from 'react';
import { Card, Text, Input, Select, Option, Button, Progress, Alert } from '../styles';
import { useTranslationStore } from '../store';
import { fetchLanguages, startJob } from '../services/api';
import apiClient from '../services/api';

function NewTranslation() {
  const [files, setFiles] = useState([]);
  const [sourceLanguage, setSourceLanguage] = useState('en');
  const [targetLanguages, setTargetLanguages] = useState(['en']);
  const [targetLangOptions, setTargetLangOptions] = useState([
    { value: 'en', label: 'English' },
    { value: 'hi', label: 'Hindi' },
    { value: 'pa', label: 'Punjabi' },
  ]);
  const [isUploading, setIsUploading] = useState(false);
  const [isProcessing, setIsProcessing] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState(false);

  // Fetch languages from backend
  useEffect(() => {
    fetchLanguages()
      .then(data => {
        // Set available languages from backend response
        const langOptions = data.translation_capabilities 
          ? Object.entries(data.translation_capabilities)
              .filter(([_, cap]) => cap.supports_tts)
              .map(([code,]) => ({ value: code, label: data.languages.find(l => l.code === code)?.name || code }))
          : [
              { value: 'en', label: 'English' },
              { value: 'hi', label: 'Hindi' },
              { value: 'pa', label: 'Punjabi' },
            ];
        setTargetLangOptions(langOptions);
        setTargetLanguages(['en']);
      })
      .catch(err => {
        console.error('Failed to fetch languages:', err);
        setError('Failed to load languages. Ensure backend is running on port 8000.');
      });
  }, []);

  const handleFileChange = (e) => {
    const files = Array.from(e.target.files);
    setFiles(files);
  };

  const handleDragOver = (e) => {
    e.preventDefault();
    e.dataTransfer.effectAllowed = 'copy';
  };

  const handleDrop = (e) => {
    e.preventDefault();
    const files = Array.from(e.dataTransfer.files);
    setFiles(files);
  };

  const startProcessing = async () => {
    if (files.length === 0) {
      setError('Please upload a file first');
      return;
    }
    
    setIsUploading(true);
    setError('');
    setSuccess(false);

    try {
      // Upload files using axios client (handles proxy and errors)
      const formData = new FormData();
      files.forEach(file => formData.append('file', file));

      const response = await apiClient.post('/upload', formData, {
        headers: { 'Content-Type': 'multipart/form-data' },
      });
      const uploadData = response.data;
      
      // Start processing with target languages
      setIsProcessing(true);
      setSuccess(false);

      await startJob(uploadData.job_id, targetLanguages, sourceLanguage);

      setIsProcessing(false);
      setSuccess(true);
      // Navigate to results page
      window.location.href = `/results?job_id=${uploadData.job_id}`;
    } catch (err) {
      console.error('Error:', err);
      const message = err.response?.data?.detail || err.message || 'An error occurred';
      setError(message);
      setIsProcessing(false);
      setIsUploading(false);
    }
  };

  return (
    <Card maxWidth="full">
      <Text>New Translation</Text>
      
      {error && <Alert variant="destructive">{error}</Alert>}

      {success && <Alert variant="success">File uploaded successfully!</Alert>}

      <Card>
        <Text>Upload Audio/Video</Text>
        
        <div>
          <Input
            type="file"
            accept="audio/*,video/*,.mp4,.mov,.mkv,.avi,.webm"
            multiple
            onChange={handleFileChange}
          />
          <Button small outline>
            Browse Files
          </Button>
          {files.length > 0 && (
            <div className="mt-2 text-sm text-muted-foreground">
              {files.length} file(s) selected
            </div>
          )}
        </div>
      </Card>

      <Card>
        <Text>Source Language</Text>
        <Select onValueChange={setSourceLanguage} placeholder="Select source language">
          <Option value="en">English</Option>
          <Option value="hi">Hindi</Option>
          <Option value="pa">Punjabi</Option>
        </Select>
      </Card>

      <Card>
        <Text>Target Languages</Text>
        <Select multiple placeholder="Select target languages">
          {targetLangOptions.map((lang) => (
            <Option key={lang.value} value={lang.value}>
              {lang.label}
            </Option>
          ))}
        </Select>
        <Text small className="mt-2 text-muted-foreground">
          {targetLanguages.length} selected
        </Text>
      </Card>

      <Button 
        onClick={startProcessing}
        disabled={isUploading || isProcessing}
        variant="primary"
      >
        {isUploading ? 'Uploading...' : isProcessing ? 'Processing...' : 'Start Translation'}
      </Button>

      {isProcessing && (
        <Progress value={50} />
      )}
    </Card>
  );
}

export default NewTranslation;
import React, { useEffect, useState } from 'react';
import { Card, Text, Progress, Button, Alert } from '../styles';
import { fetchJob, cancelJob } from '../services/api';

function Processing({ jobId: propJobId }) {
  // Get jobId from props or URL search params
  const jobId = propJobId || new URLSearchParams(window.location.search).get('job_id') || '';
  const [job, setJob] = useState({
    status: 'pending',
    progress_percent: 0,
    current_stage: 'uploading',
    source_language: '',
    target_languages: [],
    error_message: '',
    job_id: jobId,
  });
  const [error, setError] = useState('');

  // Fetch job status periodically
  useEffect(() => {
    if (!jobId) {
      setError('No job ID provided');
      return;
    }
    
    let intervalId = setInterval(async () => {
      try {
        const response = await fetchJob(jobId);
        setJob(response);
        
        // Stop polling if job is completed, failed, or cancelled
        if (['completed', 'failed', 'cancelled'].includes(response.status)) {
          clearInterval(intervalId);
        }
      } catch (err) {
        console.error('Failed to fetch job status:', err);
        setError('Failed to fetch job status. Ensure backend is running on port 8000.');
      }
    }, 3000); // Poll every 3 seconds

    return () => clearInterval(intervalId);
  }, [jobId]);

  // Handle cancel
  const handleCancel = async () => {
    try {
      await cancelJob(jobId);
      setJob(prev => ({ ...prev, status: 'cancelled', progress_percent: 0 }));
    } catch (err) {
      setError('Failed to cancel job');
    }
  };

  return (
    <Card maxWidth="full">
      <Text>Processing Translation</Text>
      <Text>Job ID: {job.job_id}</Text>
      
      {error && <Alert variant="destructive">{error}</Alert>}

      <div className="grid grid-cols-2 gap-4 mb-6">
        <Card>
          <Text>Progress</Text>
          <Progress value={job.progress_percent} />
          <Text small>{job.progress_percent}%</Text>
        </Card>
        <Card>
          <Text>Stage</Text>
          <Text>{job.current_stage}</Text>
        </Card>
      </div>

      {job.source_language && (
        <Card>
          <Text>Source Language</Text>
          <Text>{job.source_language}</Text>
        </Card>
      )}

      {job.target_languages && job.target_languages.length > 0 && (
        <Card>
          <Text>Target Languages</Text>
          {job.target_languages.map((lang) => (
            <Text key={lang.code || lang}>{lang.name || lang}</Text>
          ))}
        </Card>
      )}

      {job.error_message && (
        <Alert variant="destructive">{job.error_message}</Alert>
      )}

      {job.status === 'processing' && (
        <Button onClick={handleCancel} variant="destructive">
          Cancel Job
        </Button>
      )}

      {job.status === 'completed' && (
        <Button 
          onClick={() => window.location.href = `/results?job_id=${job.job_id}`}
          variant="primary"
        >
          View Results
        </Button>
      )}
    </Card>
  );
}

export default Processing;
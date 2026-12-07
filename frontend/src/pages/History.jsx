import React, { useEffect, useState } from 'react';
import { Card, Text, Button, Alert } from '../styles';
import { fetchJobs } from '../services/api';

function History() {
  const [jobs, setJobs] = useState([]);
  const [error, setError] = useState('');

  useEffect(() => {
    fetchJobs()
      .then(data => {
        // Backend returns array of jobs directly
        setJobs(Array.isArray(data) ? data : []);
      })
      .catch(err => {
        console.error('Failed to fetch history:', err);
        setError('Failed to load history. Ensure backend is running on port 8000.');
      });
  }, []);

  return (
    <Card maxWidth="full">
      <Text>Translation History</Text>
      
      {error && <Alert variant="destructive">{error}</Alert>}

      {jobs.length === 0 && (
        <Text>No translation jobs found.</Text>
      )}

      {jobs.map((job) => (
        <Card key={job.job_id} className="mb-4">
          <Text>Job {job.job_id}</Text>
          <Text>Status: {job.status}</Text>
          <Text>Source: {job.source_language || 'Unknown'}</Text>
          <Text>Targets: {job.target_languages?.map((l) => l.name || l).join(', ') || 'N/A'}</Text>
          <Text small>{job.created_at ? new Date(job.created_at).toLocaleDateString() : 'N/A'}</Text>
          
          {job.status === 'completed' && (
            <Button small>
              <a href={`/results?job_id=${job.job_id}`}>View Results</a>
            </Button>
          )}
        </Card>
      ))}
    </Card>
  );
}

export default History;
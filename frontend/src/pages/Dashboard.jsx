import React, { useEffect, useState } from 'react';
import { Card, Text, Button, Alert } from '../styles';
import { useTranslationStore } from '../store';
import { fetchLanguages, fetchJobs } from '../services/api';

function Dashboard() {
  const { 
    totalJobs, 
    completedJobs, 
    processingJobs, 
    failedJobs, 
    recentJobs, 
    supportedLanguages,
    fetchJobs: storeFetchJobs
  } = useTranslationStore();
  const [error, setError] = useState('');

  useEffect(() => {
    // Fetch languages and jobs on mount
    fetchLanguages()
      .then(data => {
        // Languages fetched successfully, store would update if needed
        console.log('Languages loaded:', data.languages?.length || 0);
      })
      .catch(err => {
        console.error('Failed to fetch languages:', err);
        setError('Failed to load languages. Ensure backend is running on port 8000.');
      });

    storeFetchJobs().catch(err => {
      console.error('Failed to fetch jobs:', err);
    });
  }, [storeFetchJobs]);

  return (
    <Card>
      <Text>AI Multilingual Audio Translator</Text>
      <Text>Dashboard</Text>
      
      {error && <Alert variant="destructive">{error}</Alert>}

      <div className="grid grid-cols-2 gap-4 mb-6">
        <Card>
          <Text>Total Jobs</Text>
          <Text>{totalJobs}</Text>
        </Card>
        <Card>
          <Text>Completed</Text>
          <Text>{completedJobs}</Text>
        </Card>
        <Card>
          <Text>Processing</Text>
          <Text>{processingJobs}</Text>
        </Card>
        <Card>
          <Text>Failed</Text>
          <Text>{failedJobs}</Text>
        </Card>
      </div>

      <Card>
        <Text>Recent Activity</Text>
        {recentJobs.map((job, index) => (
          <div key={index} className="p-3 border-t pt-3">
            <Text>{job.source_language || 'Unknown'} → 
              {job.target_languages?.map((l) => l.name).join(', ') || 'N/A'}
            </Text>
            <Text small>{job.created_at ? new Date(job.created_at).toLocaleDateString() : 'N/A'}</Text>
          </div>
        ))}
      </Card>

      <Button 
        onClick={() => window.location.href = '/new-translation'}
        variant="primary"
      >
        Quick Start Translation
      </Button>
    </Card>
  );
}

export default Dashboard;
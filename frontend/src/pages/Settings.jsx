import React, { useState, useEffect } from 'react';
import { Card, Text, Input, Select, Option, Button, Alert } from '../styles';
import { fetchLanguages } from '../services/api';
import apiClient from '../services/api';

function Settings() {
  const [defaultSourceLanguage, setDefaultSourceLanguage] = useState('en');
  const [defaultTargetLanguages, setDefaultTargetLanguages] = useState(['en']);
  const [cpuGpuStatus, setCpuGpuStatus] = useState('cpu');
  const [modelInfo, setModelInfo] = useState({});
  const [storageInfo, setStorageInfo] = useState({});
  const [error, setError] = useState('');

  useEffect(() => {
    // Fetch models info from backend
    apiClient.get('/models')
      .then(res => res.data)
      .then(data => setModelInfo(data))
      .catch(err => {
        console.error('Failed to fetch models:', err);
        setError('Failed to load model info. Ensure backend is running on port 8000.');
      });

    // Fetch languages for dropdown options
    fetchLanguages()
      .then(data => {
        // Could update language options here if needed
      })
      .catch(err => console.error('Failed to fetch languages:', err));
  }, []);

  const handleSave = async () => {
    // Save settings to backend
    try {
      // In a real app, would POST to /api/v1/settings
      console.log('Settings saved:', {
        defaultSourceLanguage,
        defaultTargetLanguages,
        cpuGpuStatus,
      });
    } catch (err) {
      console.error('Failed to save settings:', err);
    }
  };

  return (
    <Card maxWidth="full">
      <Text>Settings</Text>
      
      {error && <Alert variant="destructive">{error}</Alert>}

      <Card>
        <Text>Processing Preferences</Text>
        
        <Select onValueChange={setCpuGpuStatus} placeholder="CPU/GPU Status">
          <Option value="cpu">CPU</Option>
          <Option value="cuda">GPU (NVIDIA)</Option>
          <Option value="auto">Auto-detect</Option>
        </Select>
      </Card>

      <Card>
        <Text>Default Languages</Text>
        
        <Select onValueChange={setDefaultSourceLanguage} placeholder="Default source language">
          <Option value="en">English</Option>
          <Option value="hi">Hindi</Option>
          <Option value="pa">Punjabi</Option>
        </Select>
      </Card>

      <Card>
        <Select multiple onValueChange={setDefaultTargetLanguages} placeholder="Default target languages">
          <Option value="en">English</Option>
          <Option value="hi">Hindi</Option>
          <Option value="pa">Punjabi</Option>
          <Option value="es">Spanish</Option>
          <Option value="fr">French</Option>
          <Option value="de">German</Option>
        </Select>
        <Text className="mt-2 text-sm text-muted-foreground">
          {defaultTargetLanguages.length} selected
        </Text>
      </Card>

      <Button onClick={handleSave} variant="primary" className="w-full">
        Save Settings
      </Button>
    </Card>
  );
}

export default Settings;
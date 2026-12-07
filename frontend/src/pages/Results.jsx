import React, { useEffect, useState } from 'react';
import { Card, Text, Progress, Button, Alert, Image } from '../styles';
import { fetchJobResults, downloadFile, downloadZip } from '../services/api';

function Results({ match }) {
  const jobId = match.params.jobId || new URLSearchParams(window.location.search).get('job_id') || '';
  const [job, setJob] = useState({
    status: 'pending',
    source_language: '',
    target_languages: [],
    generated_audios: [],
    output_zip: '',
  });
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!jobId) {
      setError('No job ID provided');
      setLoading(false);
      return;
    }
    fetchJobResults(jobId)
      .then(data => {
        setJob(data);
        setLoading(false);
      })
      .catch(err => {
        console.error('Failed to fetch results:', err);
        setError('Failed to load results. Ensure backend is running on port 8000.');
        setLoading(false);
      });
  }, [jobId]);

  const handleDownloadAudio = async (audioId) => {
    try {
      const blob = await downloadFile(audioId);
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `${job.target_languages?.[0]?.name || 'audio'}.mp3`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      console.error('Download failed:', err);
    }
  };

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
      console.error('Zip download failed:', err);
    }
  };

  if (loading) {
    return <Card>Loading results...</Card>;
  }

  return (
    <Card maxWidth="full">
      <Text>Translation Results</Text>
      
      {error && <Alert variant="destructive">{error}</Alert>}

      {job.status === 'completed' && (
        <div className="grid grid-cols-2 gap-6 mb-6">
          {/* Original Audio Preview */}
          <Card>
            <Text>Original Audio</Text>
            <Text>Original language: {job.source_language}</Text>
          </Card>

          {/* Dubbed Audio Preview */}
          <Card>
            <Text>Dubbed Audio</Text>
            {job.target_languages?.map((lang) => (
              <div key={lang.language_code || lang}>
                <Text>{lang.name || lang}: Audio generated</Text>
              </div>
            ))}
          </Card>
        </div>
      )}

      {job.generated_audios && job.generated_audios.length > 0 && (
        <div>
          {job.generated_audios.map((audio, index) => (
            <Card key={index}>
              <Text>Audio {index + 1}: {audio.language_code}</Text>
              <Button 
                onClick={() => handleDownloadAudio(audio.id || audio.audio_id || index)}
                small
              >
                Download
              </Button>
            </Card>
          ))}
        </div>
      )}

      {/* Download ZIP */}
      {job.zip_available && (
        <Button 
          onClick={handleDownloadZip}
          variant="outline"
          className="w-full"
        >
          Download All as ZIP
        </Button>
      )}

      {/* Navigation back */}
      {job.status === 'completed' && (
        <Button 
          onClick={() => window.location.href = '/history'}
          small
        >
          Back to History
        </Button>
      )}
    </Card>
  );
}

export default Results;
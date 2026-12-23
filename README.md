# AI Multilingual Video Converter

## Project Overview

The **AI Multilingual Video Converter** is a comprehensive platform for translating videos into multiple languages using artificial intelligence. The system supports automatic speech recognition (ASR), machine translation, text-to-speech (TTS), and audio-video synchronization to produce translated video content.

The platform consists of a FastAPI backend and a React/Vite frontend, integrating multiple AI models including Whisper for speech recognition, mBART50 for text translation, gTTS for text-to-speech, and SeamlessM4T for speech-to-speech translation.

## Features

- **Video Upload and Processing**: Support for MP4, MOV, and MKV format videos up to 100MB
- **Automatic Speech Recognition (ASR)**: Whisper model for transcribing video audio to text with timestamp alignment
- **Multilingual Translation**: mBART50 transformer model for text translation between supported languages
- **Text-to-Speech (TTS)**: gTTS for generating natural speech in target languages
- **Speech-to-Speech Translation**: SeamlessM4T v2 model for direct speech-to-speech translation
- **Audio-Video Synchronization**: FFmpeg-based audio synchronization to match original video timing
- **ZIP Bundle Generation**: Complete package including translated audio, muxed videos, and transcript
- **Language Support**: 18+ languages including English, Hindi, Punjabi, Bengali, Gujarati, Marathi, Tamil, Telugu, Spanish, French, German, and more
- **Language Detection**: Automatic source language detection
- **Progress Tracking**: Real-time job progress monitoring through API

## Supported Languages

The system supports translation between the following languages:

| Language Code | Language Name |
|--------------|--------------|
| `en` | English |
| `hi` | Hindi |
| `pa` | Punjabi |
| `bn` | Bengali |
| `gu` | Gujarati |
| `mr` | Marathi |
| `ta` | Tamil |
| `te` | Telugu |
| `es` | Spanish |
| `fr` | French |
| `de` | German |
| `ar` | Arabic |
| `ja` | Japanese |
| `kn` | Kannada |
| `ml` | Malayalam |
| `or` | Odia |
| `as` | Assamese |
| `ur` | Urdu |

**TTS Support**: All languages above support TTS except Arabic (`ar`).
**S2ST Support**: SeamlessM4T supports additional languages beyond the mBART50 set.

## Frontend Technologies

- **React 19** with functional components and hooks
- **Vite 8** for fast development and building
- **Tailwind CSS 4** for styling
- **Zustand** for state management
- **React Router DOM 7** for navigation
- **Axios** for API requests

## Backend Technologies

- **FastAPI** for the REST API framework
- **SQLAlchemy** with SQLite for database ORM
- **Transformers** (PyTorch) for AI models
- **FFmpeg** for audio/video processing
- **Pydantic** for data validation

## Installation Instructions

### Prerequisites

- Python 3.10+
- Node.js 18+
- FFmpeg (system installation)
- Git

### Backend Setup

1. Navigate to the backend directory:
   ```bash
   cd backend
   ```

2. Create and activate a virtual environment:
   ```bash
   python -m venv venv
   source venv/bin/activate  # On Windows: venv\Scripts\activate
   ```

3. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

4. Copy the environment example and configure:
   ```bash
   cp .env.example .env
   # Edit .env as needed
   ```

5. Initialize the database:
   ```bash
   python -c "from database.base import init_db; init_db()"
   ```

6. Start the FastAPI server:
   ```bash
   uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
   ```

The backend will be available at `http://localhost:8000` with API docs at `http://localhost:8000/docs`.

### Frontend Setup

1. Navigate to the frontend directory:
   ```bash
   cd frontend
   ```

2. Install dependencies:
   ```bash
   npm install
   ```

3. Start the development server:
   ```bash
   npm run dev
   ```

The frontend will be available at `http://localhost:5173` (default Vite port).

### Full Stack

Run both the backend and frontend as described above. The system is designed to work with:
- Backend on `http://0.0.0.0:8000`
- Frontend on `http://localhost:5173`

CORS is configured to allow requests from the frontend development server.

## Environment Configuration

Create a `.env` file based on `.env.example`:

```env
# AI Video Dubbing Platform Configuration
DEBUG=True
PORT=8000
HOST=0.0.0.0

# File Directories
UPLOAD_DIR=storage/uploads
EXTRACTED_DIR=storage/extracted
OUTPUT_DIR=storage/outputs
TEMP_DIR=storage/temp

# Audio Processing
TARGET_SAMPLE_RATE=16000
TARGET_CHANNELS=1
MAX_UPLOAD_SIZE_MB=100

# AI Model Settings
DEVICE=AUTO  # auto, cpu, cuda
GPU_MEMORY_LIMIT_GB=4

# Model Cache
MODEL_CACHE_DIR=.model_cache

# CORS
BACKEND_CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
```

**Important**: Never commit `.env` files with real credentials. The `.env.example` contains placeholder values only.

## API Overview

### Base Endpoint: `http://localhost:8000/api/v1`

### Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/upload` | Upload a video file (MP4, MOV, MKV, max 100MB) |
| `POST` | `/jobs/{job_id}/start` | Start translation job with target languages |
| `GET` | `/jobs/{job_id}` | Get job status and progress |
| `POST` | `/jobs/{job_id}/cancel` | Cancel a pending/processing job |
| `GET` | `/download/{audio_id}` | Download a generated audio file |
| `GET` | `/download/{job_id}/zip` | Download ZIP bundle of translated audio and videos |
| `GET` | `/languages` | Get supported languages with TTS support |
| `GET` | `/system/health` | System health check including CUDA status |

### Request Flow

1. **Upload**: POST `/upload` - upload video file, receive `job_id`
2. **Start**: POST `/jobs/{job_id}/start` - specify target languages (comma-separated), receive job status "queued"
3. **Monitor**: GET `/jobs/{job_id}` - check progress, currently_stage, progress_percent
4. **Complete**: Job reaches status "completed"
5. **Download**: GET `/download/{job_id}/zip` - download complete bundle

### Job Status Values

- `pending`: Job waiting to be processed
- `queued`: Job queued for background worker
- `processing`: Job currently being processed
- `completed`: Job finished successfully
- `failed`: Job failed with errors
- `cancelled`: Job cancelled by user

## How to Run Video Conversion

1. **Start the backend server** (FastAPI on port 8000)
2. **Start the frontend** (Vite on port 5173)
3. **Open the frontend** in your browser
4. **Upload a video file** (MP4, MOV, or MKV, max 100MB)
5. **Select target languages** from the supported list (e.g., "hi,pa,es" for Hindi, Punjabi, Spanish)
6. **Optional**: Specify source language (auto-detected if not provided)
7. **Click "Start Translation"** to begin the processing pipeline
8. **Monitor progress** through the UI or API
9. **Download the ZIP bundle** when complete, containing:
   - Translated audio files (MP3/WAV) per language
   - Muxed videos (original video with translated audio)
   - Transcript text file

## Current Limitations

- **File Size Limit**: 100MB maximum upload size
- **Processing Time**: Video translation is CPU-intensive and may take significant time depending on video length and language models used
- **Language Dependencies**: 
  - mBART50 translation model supports the 18 languages listed above
  - gTTS TTS supports all 18 languages
  - SeamlessM4T v2 supports 36+ languages for speech-to-speech, including additional languages
- **Audio Quality**: TTS generated audio quality varies by language
- **Video Format**: Tested with MP4, MOV, and MKV formats; other formats may work but are not guaranteed
- **Concurrent Processing**: Single-user focus; concurrent job processing may have limitations
- **Model Loading**: AI models are loaded on first use, which may cause initial request latency
- **Memory**: Model loading requires significant RAM; CPU mode is supported but slower than GPU

## Project Structure

```
backend/
  app/          # FastAPI application
  ai/           # AI engines (Whisper, mBART, gTTS, SeamlessM4T)
  database/     # SQLAlchemy models and session management
  media/        # FFmpeg-based audio/video processors
  workers/      # Background job workers
  services/     # Pipeline services

frontend/
  src/          # React source components
  package.json  # Frontend dependencies
  vite.config.js # Vite configuration

.env.example   # Environment variable examples
.gitignore     # Git ignore rules
README.md      # This file
```
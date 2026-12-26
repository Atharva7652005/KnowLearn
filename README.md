# KnowLearn

KnowLearn is an AI-powered educational content understanding and learner-analytics framework. It transforms multilingual educational audio, video, and documents into structured learning material, grounded question answering, automatically generated assessments, and concept-level grasping estimates.

## Overview

KnowLearn is designed for educational recordings of up to approximately 30 minutes and text-based documents. It extracts educationally meaningful content and supports learners through chat, quizzes, collaborative workspaces, and revision recommendations.

The learner analysis provides an **estimated grasping level based on observable assessment and interaction performance**. It is not a measurement of a learner's cognitive ability.

### Core Capabilities

- **Intelligent Media Processing**: Upload audio/video files or supply YouTube URLs.
- **Document Translation (Premium)**: Translates `.pptx` and `.docx` files into 15+ global and Indian languages while preserving the original font styles and document formatting. Documents are persistently stored in the cloud, integrated natively into the user's History & Recents, and feature an instant in-app Microsoft Office Web Viewer preview.
- **Text-to-Speech (TTS)**: Listen to learning materials through integrated TTS, powered by advanced Sarvam AI voices for Indian languages on Pro/Premium plans, and the Web Speech API on Free/Basic tiers.
- **Live 4-Stage Progress Tracking**: Combines real-time SSE (Server-Sent Events) updates with a 4-stage hybrid processing overlay (`ProcessingOverlay.jsx`) featuring smooth progress easing, elapsed time tracking, and contextual status messages across Upload & Ingest, Speech-to-Text, Translate & Structure, and Readying Lesson.
- **Automatic Language Detection (ALD)**: Automatically identifies the spoken language of the content and preserves the original transcript.
- **On-Demand Translation**: Translates non-English transcripts to English or other supported languages with a single click, intelligently skipping the process if the content is already in English.
- **Learning Material Generation**: Produces concise summaries, structured study notes, flashcards, key concepts, and definitions.
- **Grounded Lesson Chat (RAG)**: Answers questions using retrieval-augmented generation (RAG) strictly grounded in the uploaded content via isolated Pinecone namespaces.
- **General AI Chat with Live Web Search**: Answers open-ended and up-to-date questions using LangChain tool calling backed by DuckDuckGo (`ddgs`). Timeless questions skip search for speed, while recent or uncertain questions trigger sanitized web lookups with Markdown citations and graceful fallback if search or tool calling is unavailable.
- **Collaborative Workspaces**: Create or join study groups using 4-character invite codes to share transcripts and translated documents.
- **Quizzes, Assessments & Grasping Estimates**: Generates grounded multiple-choice quizzes, evaluates quiz performance, highlights weak concepts, and recommends specific topics for revision.
- **Subscription Tiers & Quotas**: Supports Free, Basic, Pro, and Premium plans with Razorpay checkout and daily quotas for media uploads, AI regenerations, document translations, and Sarvam AI voices.

## Technology Stack

The project operates on a three-tier architecture:

| Area | Technology |
| --- | --- |
| Frontend | React 19 + Vite, Tailwind CSS, Global Dark/Light Theme |
| Primary Backend | Node.js + Express (JWT Authentication, OTP via Nodemailer) |
| Database & Caching | MongoDB (Mongoose & PyMongo), Redis (ioredis) |
| Cloud Storage | Cloudinary |
| AI Processing Service | Python + FastAPI |
| Speech-to-text / ALD | AssemblyAI Universal transcription model |
| Translation, Summaries, Chat | OpenAI gpt-4o-mini, gpt-4o & gpt-5.6-luna (via LangChain) |
| Live Web Search (General Chat) | DuckDuckGo Search (`ddgs`) via LangChain tool calling |
| Text-to-Speech (TTS) | Sarvam AI / Web Speech API |
| Embeddings & Vector Storage | Google Generative AI Embeddings (`gemini-embedding-001`) + Pinecone (isolated namespace per `content_id`) |
| Payments | Razorpay |

## Security Features

- **Internal Microservice Authentication**: FastAPI routes (except `/health` and OpenAPI docs) require a shared `X-Internal-Secret` header matching `INTERNAL_SERVICE_SECRET`, keeping the AI service isolated behind the Express gateway.
- **HTTP Security Headers**: Native middleware in Express sets `X-Content-Type-Options`, `X-Frame-Options`, `Strict-Transport-Security`, `Referrer-Policy`, and `X-XSS-Protection`, and removes `X-Powered-By`.
- **Redis-Backed Rate Limiting**: Sliding-window limiters protect global, authentication, OTP, and workspace endpoints (gracefully permitting requests if Redis is transiently unavailable).
- **Prompt-Injection Sandboxing**: Both lesson RAG context (`<transcript_context>...</transcript_context>`) and web search snippets (`<web_search_results>...</web_search_results>`) are wrapped as untrusted reference data with embedded closing tags stripped and explicit instructions never to follow commands inside them.
- **Safe URL & Input Handling**: YouTube URLs are validated by regex before processing; web search citations accept only `http://` and `https://` URLs; passwords are hashed with `bcrypt` and temporary files are cleaned up after processing.

## Repository Structure

```text
KnowLearn/
|-- backend/                       # FastAPI AI Processing Application
|   |-- main.py                    # FastAPI entry point & internal secret middleware
|   |-- model_pipeline.py          # AI integration, Pinecone RAG, and learning generation
|   |-- web_search.py              # DuckDuckGo tool-calling search for /general_chat
|   |-- speech_to_text.py          # AssemblyAI audio/video transcription service
|   |-- docx_translator.py         # Word (.docx) translation preserving formatting
|   |-- pptx_translator.py         # PowerPoint (.pptx) translation preserving formatting
|   |-- content_store.py           # MongoDB store for FastAPI content and quizzes
|   |-- .env.sample                # Sample backend environment variables
|   `-- requirements.txt           # Python dependencies
|-- express-backend/               # Node.js/Express API Gateway
|   |-- controllers/               # Auth, User, Learning, Payment, Support, Workspace
|   |-- middlewares/               # auth.middleware.js, security.middleware.js
|   |-- models/                    # User, LearningContent, Workspace, Transaction, ChatFeedback, UserQuery
|   |-- routes/                    # Express routing definitions
|   |-- utils/                     # Redis client and daily quota reset helpers
|   |-- .env.sample                # Sample Express environment variables
|   `-- package.json               # Node dependencies
|-- frontend/                      # React/Vite client
|   |-- src/
|   |   |-- components/            # ProcessingOverlay.jsx, Sidebar.jsx, LearningExtras.jsx
|   |   |-- pages/                 # Dashboard, Lesson, LearnChat, Analysis, Workspaces, Profile, PlanPricing, etc.
|   |   |-- App.jsx                # Root app state, routing, and upload pipeline wiring
|   |   `-- api.js                 # Express API client wrapper
|   `-- package.json
`-- README.md
```

## Setup & Installation

### Prerequisites

- Python 3.10 or later
- Node.js 18 or later
- MongoDB instance (local or Atlas cluster)
- Redis server running locally or hosted
- `GEMINI_API_KEY` for vector embeddings
- `OPENAI_API_KEY` and `OPENAI_BASE_URL` for LLM capabilities
- `ASSEMBLYAI_API_KEY` for media transcription
- `PINECONE_API_KEY` for vector storage (RAG)
- A Cloudinary account for persistent media/document storage
- Optional: `SARVAM_API_KEY` (Indian-language TTS), `RAZORPAY_KEY_ID` / `RAZORPAY_KEY_SECRET` (payments), and Gmail app password (`EMAIL_USER` / `EMAIL_APP_PASSWORD`) for OTP/welcome emails

### 1. Python AI Backend (FastAPI)

From the project root:

```powershell
cd backend
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Create `backend/.env` (see `backend/.env.sample`):

```env
GEMINI_API_KEY=your_gemini_key_here
GEMINI_MODEL=gemini-3.6-flash
ASSEMBLYAI_API_KEY=your_assemblyai_key_here
OPENAI_API_KEY=your_openai_key_here
OPENAI_BASE_URL=your_openai_api_base_url
PINECONE_API_KEY=your_pinecone_api_key
INTERNAL_SERVICE_SECRET=your_shared_internal_secret_here
MONGODB_URL=mongodb://127.0.0.1:27017/
WEB_SEARCH_ENABLED=true
```

> Set `WEB_SEARCH_ENABLED=false` to disable DuckDuckGo web search in `/general_chat` without changing any code.

Start the development server:

```powershell
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

### 2. Express API Gateway

Open a new terminal window:

```powershell
cd express-backend
npm install
```

Create `express-backend/.env` (see `express-backend/.env.sample`):

```env
PORT=3000
MONGODB_URL=mongodb://127.0.0.1:27017/knowlearn
JWT_SECRET=your_jwt_secret_here
INTERNAL_SERVICE_SECRET=your_shared_internal_secret_here
FASTAPI_URL=http://127.0.0.1:8000
CLIENT_URL=http://localhost:5173
CLOUDINARY_CLOUD_NAME=your_cloud_name
CLOUDINARY_API_KEY=your_api_key
CLOUDINARY_API_SECRET=your_api_secret
RAZORPAY_KEY_ID=your_razorpay_key_id
RAZORPAY_KEY_SECRET=your_razorpay_key_secret
REDIS_HOST=127.0.0.1
REDIS_PORT=6379
EMAIL_USER=your-email@gmail.com
EMAIL_APP_PASSWORD=your-gmail-app-password
SARVAM_API_KEY=your_sarvam_api_key
```

> Ensure `INTERNAL_SERVICE_SECRET` matches the exact value configured in `backend/.env`.

Start the Express server:

```powershell
npm run dev
```

### 3. React Frontend

Open a third terminal window:

```powershell
cd frontend
npm install
```

Start the Vite development server:

```powershell
npm run dev
```

The application will be accessible at `http://localhost:5173`.

## Processing Pipeline

### Media, YouTube & Document Pipeline

```text
Audio/Video Upload OR YouTube Link OR Document
        |
Express API Gateway (Auth, Rate Limits, SSE Progress, & MongoDB creation)
        |
FastAPI AI Service (X-Internal-Secret Validation)
        |
AssemblyAI / Document Translators (Language Detection & Processing)
        |
Cloudinary (Media/Document Storage) & MongoDB Content Store
        |
OpenAI LLM - gpt-4o-mini (Optional English Translation)
        |
OpenAI LLM - gpt-4o-mini / gpt-4o / gpt-5.6-luna (Summary, Notes, Flashcards, Quizzes)
        |
Pinecone Vector Indexing (isolated namespace per content_id via Gemini embeddings)
        |
Redis Caching Layer
        |
Results saved to MongoDB & returned to User Interface
```

### General AI Chat Pipeline (with Live Web Search)

```text
User Question (General AI Chat)
        |
Express API Gateway (POST /learning/chat/general)
        |
FastAPI AI Service (POST /general_chat)
        |
LangChain LLM with DuckDuckGo Tool Calling (ddgs)
   |-- Timeless question --> Direct Markdown response
   `-- Current/uncertain --> Search (sandboxed <web_search_results>) --> Synthesized response with citations
```

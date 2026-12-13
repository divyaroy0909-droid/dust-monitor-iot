# 🌫️ Dust Monitor — Intelligent IoT Air Quality Monitoring & Compliance System

**An AI-powered IoT platform for real-time environmental monitoring, pollution analysis, and automated compliance reporting.**

Dust Monitor is an integrated hardware and software solution designed to monitor dust and air-quality indicators using an ESP32-based sensor device. The platform collects environmental readings, visualizes them through a web dashboard, analyzes compliance-related conditions, and uses AI to generate actionable recommendations and reports.

The system combines **Embedded Systems, IoT, Artificial Intelligence, Retrieval-Augmented Generation (RAG), and Cloud Technologies** into one unified platform.

---

## 🚀 Project Overview

Dust Monitor consists of three major components:

1. **IoT Hardware Device:** An ESP32-based monitoring unit equipped with environmental sensors.
2. **Web Application:** A dashboard for device management, real-time monitoring, analytics, and reports.
3. **AI Intelligence Layer:** An AI-powered compliance assistant using Sarvam LLM and Pinecone-based RAG.

### Key Features

- Real-time environmental sensor monitoring.
- ESP32-based data acquisition.
- USB-based device communication.
- Live sensor visualization and historical analytics.
- AI-powered environmental compliance assistance.
- RAG-based retrieval of environmental guidelines and regulatory documents.
- AI chatbot for answering user questions.
- Automated daily compliance reports in PDF format.
- Email delivery of reports to authorized recipients.
- Multi-device and customer management architecture.

---

## 🔌 Hardware Architecture

The Dust Monitor hardware unit is designed around an ESP32 microcontroller.

### Hardware Components

| Component | Purpose |
|---|---|
| ESP32 | Main microcontroller and communication unit |
| GP2Y Dust Sensor | Dust concentration-related measurement |
| DHT22 | Temperature and humidity measurement |
| MQ137 | Gas/ammonia-sensitive air-quality measurement |
| Power Supply | Device power management |

### Hardware Workflow

1. Sensors collect environmental measurements.
2. ESP32 reads and processes sensor signals.
3. Firmware prepares structured sensor data.
4. Data is transmitted to the host application.
5. The backend processes and stores readings.
6. The dashboard visualizes the collected information.

**Note:** Sensor readings require appropriate calibration and validation. Prototype sensor outputs should not automatically be treated as certified regulatory measurements.

---

## 🏗️ System Architecture

```mermaid
flowchart TD
    A[Environmental Sensors] --> B[ESP32]
    B --> C[USB / Serial Communication]
    C --> D[Desktop / Web Application]
    D --> E[Node.js Backend]
    E --> F[(MongoDB)]
    E --> G[Python AI Service]
    G --> H[Sarvam LLM API]
    G --> I[Pinecone Vector Database]
    I --> G
    E --> J[Compliance Engine]
    J --> G
    E --> K[PDF Report Generator]
    K --> L[Email Notification Service]
    E --> M[React Dashboard]
```

### Technology Stack

| Layer | Technology |
|---|---|
| Microcontroller | ESP32 |
| Firmware | Arduino Framework / PlatformIO |
| Frontend | React.js, Vite |
| Backend | Node.js, Express.js |
| Main Database | MongoDB |
| AI Microservice | Python, FastAPI |
| LLM | Sarvam API |
| Vector Database | Pinecone |
| RAG Architecture | Retrieval-Augmented Generation |
| Communication | USB Serial / Web Serial API |
| Visualization | Recharts |
| PDF Reports | HTML-based PDF generation |
| Notifications | Nodemailer |
| Containerization | Docker |

---

## 🧠 AI & RAG Architecture

Dust Monitor integrates an AI-powered intelligence layer to provide environmental insights and compliance assistance.

### 1. Sarvam LLM Integration

The Sarvam LLM API powers:

- Environmental monitoring chatbot.
- Natural-language explanations of sensor readings.
- Compliance-related assistance.
- Actionable recommendations.
- Daily report summaries.

### 2. Retrieval-Augmented Generation (RAG)

Pinecone is used as the vector database for storing and retrieving document embeddings.

The RAG pipeline:

1. Collect environmental regulations, standards, manuals, and guidelines.
2. Extract and preprocess documents.
3. Split documents into meaningful chunks.
4. Generate vector embeddings.
5. Store embeddings and metadata in Pinecone.
6. Retrieve relevant document chunks when a user asks a question.
7. Provide retrieved context to the Sarvam LLM.
8. Generate grounded responses with supporting references.

### 3. Database Separation

**MongoDB**
- User accounts and authentication.
- Device information.
- Sensor readings.
- Compliance events.
- Reports and recipient information.
- Chat history.

**Pinecone**
- Environmental guideline embeddings.
- Regulatory document embeddings.
- Technical document embeddings.
- Vector search metadata.

MongoDB remains the primary application database, while Pinecone handles semantic retrieval.

### 4. Compliance Intelligence

The compliance engine evaluates sensor readings against configured rules and applicable standards.

The AI layer explains detected conditions and provides recommendations based on retrieved documentation.

Regulatory decisions must use validated measurement methods, appropriate averaging periods, and applicable jurisdiction-specific standards. The LLM is an explanatory assistant, not the authority for determining legal compliance.

---

## 📁 Repository Structure

```text
dust-monitor-iot/
│
├── firmware/
│   ├── include/
│   │   ├── config.h
│   │   └── pins.h
│   ├── src/
│   │   └── main.cpp
│   └── platformio.ini
│
├── frontend/
│   ├── public/
│   ├── src/
│   │   ├── assets/
│   │   ├── components/
│   │   ├── pages/
│   │   ├── services/
│   │   ├── hooks/
│   │   ├── App.jsx
│   │   ├── App.css
│   │   └── index.css
│   ├── index.html
│   └── package.json
│
├── backend/
│   ├── src/
│   │   ├── config/
│   │   │   └── database.js
│   │   ├── controllers/
│   │   ├── models/
│   │   ├── routes/
│   │   ├── middleware/
│   │   ├── services/
│   │   └── server.js
│   └── package.json
│
├── ai-service/
│   ├── app/
│   │   ├── config.py
│   │   ├── main.py
│   │   ├── rag/
│   │   ├── embeddings/
│   │   └── services/
│   └── requirements.txt
│
├── shared/
│   └── protocols/
│       ├── sensor-reading.schema.json
│       └── serial-message.schema.json
│
├── reports/
│   └── templates/
│       └── daily_report.html
│
├── docs/
├── hardware/
├── tests/
├── docker-compose.yml
├── .env.example
├── .gitignore
└── README.md
```

---

## ⚙️ Installation & Setup

### Prerequisites

Install the following:

- Node.js and npm
- Python 3.11+
- Git
- MongoDB
- PlatformIO or Arduino IDE
- ESP32 development board

A Pinecone account and Sarvam API credentials are required for AI functionality.

### 1. Clone the Repository

```bash
git clone https://github.com/divyaroy0909-droid/dust-monitor-iot.git

cd dust-monitor-iot
```

### 2. Frontend Setup

```bash
cd frontend

npm install

npm run dev
```

Frontend development server:

```text
http://localhost:5173
```

### 3. Backend Setup

Open another terminal:

```bash
cd backend

npm install

npm run dev
```

Configure MongoDB connection details through environment variables.

### 4. AI Service Setup

```bash
cd ai-service

python -m venv venv
```

Activate the environment on Windows:

```powershell
.\venv\Scripts\Activate.ps1
```

Install dependencies:

```bash
pip install -r requirements.txt
```

Start the FastAPI service:

```bash
uvicorn app.main:app --reload --port 8000
```

### 5. Firmware Setup

Open the `firmware` directory using PlatformIO.

Configure:
- ESP32 board.
- Sensor GPIO connections.
- Serial communication settings.

Compile and upload the firmware to the ESP32.

---

## 🔐 Environment Variables

Create environment configuration files based on `.env.example`.

Typical configuration:

```env
# Backend
PORT=5000
MONGODB_URI=mongodb://localhost:27017/dust_monitor
JWT_SECRET=your_jwt_secret

# AI Service
AI_SERVICE_URL=http://localhost:8000
SARVAM_API_KEY=your_sarvam_api_key

# Pinecone
PINECONE_API_KEY=your_pinecone_api_key
PINECONE_INDEX=your_pinecone_index

# Email
SMTP_HOST=your_smtp_host
SMTP_PORT=587
SMTP_USER=your_email
SMTP_PASSWORD=your_email_password
```

Never commit real API keys, passwords, or secret credentials to GitHub.

---

## 📊 Development Roadmap

- [x] Initial monorepo architecture.
- [x] GitHub repository initialization.
- [x] React + Vite frontend initialization.
- [ ] ESP32 sensor integration.
- [ ] Firmware data acquisition.
- [ ] USB serial communication.
- [ ] Backend API implementation.
- [ ] MongoDB integration.
- [ ] User authentication and device management.
- [ ] Real-time sensor dashboard.
- [ ] Historical data analytics.
- [ ] AI service integration.
- [ ] Sarvam LLM integration.
- [ ] Pinecone vector database integration.
- [ ] RAG document ingestion and retrieval.
- [ ] Compliance monitoring engine.
- [ ] AI chatbot.
- [ ] Automated PDF report generation.
- [ ] Email notification system.
- [ ] End-to-end testing and deployment.

---

## 👨‍💻 Project Contributors

**Dust Monitor Development Team**

An interdisciplinary engineering project combining:

- Electronics and Communication Engineering.
- Computer Science and Software Engineering.
- Embedded Systems and IoT.
- Artificial Intelligence and Machine Learning.
- Full-Stack Web Development.

---

## 🎯 Project Vision

Our vision is to make environmental monitoring more accessible, intelligent, and actionable.

Dust Monitor aims to transform raw environmental sensor data into meaningful insights through connected IoT hardware, AI-powered analysis, and automated reporting.

**Monitor. Analyze. Understand. Act.**

---

## 📜 License

License and usage terms will be defined before public distribution.

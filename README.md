# 🎤 AI Voice Interview Simulator (Sarvam AI Edition)

A voice-enabled mock interview simulator configured to run **100% on Sarvam AI** with a **local SQLite database** — no Groq, Lemonfox, n8n, or Supabase accounts required.

## What's Configured

| Feature | Provider / Engine |
|---|---|
| Adaptive Interviewer LLM | Sarvam AI Chat Completions (`sarvam-105b-conversations` / `sarvam-105b`) |
| Answer Scoring & Emotion Analysis | Sarvam AI Chat Completions |
| Voice Output (TTS) | Sarvam AI Bulbul (`bulbul:v4-flash`, MP3) |
| Voice Input (STT) | Sarvam AI Saaras (`saaras:v4`, auto-chunks answers > 28s) |
| Session History Database | Local SQLite (`interview_history.db` — free, stored on your PC) |
| Resume Parsing | `pdfplumber` (local PDF upload) |
| Frontend | Streamlit (`interview_app.py`) |

## Quick Start on Windows

1. **Install Python 3.10+** (if not already installed): download from [python.org/downloads](https://www.python.org/downloads/) and check **"Add python.exe to PATH"**.
2. **Add your Sarvam AI API key** in one of two ways:
   - Edit `.streamlit\secrets.toml` and replace `your_sarvam_api_key_here` with your key from [dashboard.sarvam.ai](https://dashboard.sarvam.ai), **or**
   - Paste your key directly into the **Sarvam AI API Key** box in the app's sidebar.
3. **Run the app**:
   - Double-click `run_app.bat`, **or** run in PowerShell:
     ```powershell
     cd C:\Users\Admin\Documents\ai-interview-simulator
     python -m venv venv
     .\venv\Scripts\Activate.ps1
     pip install -r requirements.txt
     streamlit run interview_app.py
     ```
4. **Optional API check**:
   ```powershell
   python test_sarvam.py
   ```

"""Sarvam AI client wrapper for Chat Completion, Text-to-Speech (Bulbul v4), and Speech-to-Text (Saaras v4)."""

from __future__ import annotations

import io
import json
import os
import re
import wave
from typing import Any

import requests

SARVAM_BASE_URL = "https://api.sarvam.ai"
DEFAULT_CHAT_MODEL = os.getenv("SARVAM_CHAT_MODEL", "sarvam-105b-conversations")
DEFAULT_TTS_MODEL = os.getenv("SARVAM_TTS_MODEL", "bulbul:v4-flash")
DEFAULT_TTS_SPEAKER = os.getenv("SARVAM_TTS_SPEAKER", "simran_en_customer")
DEFAULT_STT_MODEL = os.getenv("SARVAM_STT_MODEL", "saaras:v4")

# Sarvam REST STT caps each request at 30 seconds; chunk longer WAV recordings safely.
MAX_STT_CHUNK_SECONDS = 28


def _headers(api_key: str, json_content: bool = True) -> dict[str, str]:
    headers = {"api-subscription-key": api_key.strip()}
    if json_content:
        headers["Content-Type"] = "application/json"
    return headers


def _extract_json_object(raw_text: str) -> dict[str, Any]:
    cleaned = raw_text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        match = re.search(r"\{[\s\S]*\}", cleaned)
        if match:
            return json.loads(match.group(0))
        raise


def chat_completion(
    messages: list[dict[str, str]],
    api_key: str,
    model: str = DEFAULT_CHAT_MODEL,
    temperature: float = 0.6,
    max_tokens: int = 300,
    timeout: int = 30,
) -> str:
    """Call Sarvam AI Chat Completions API and return the assistant's text."""
    if not api_key or api_key.strip() in ("", "your_sarvam_api_key_here"):
        raise ValueError("Sarvam AI API key is missing. Add SARVAM_API_KEY in .streamlit/secrets.toml or the sidebar.")

    payload: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    response = requests.post(
        f"{SARVAM_BASE_URL}/v1/chat/completions",
        headers=_headers(api_key, json_content=True),
        json=payload,
        timeout=timeout,
    )
    if response.status_code != 200:
        raise RuntimeError(f"Sarvam Chat API error ({response.status_code}): {response.text}")

    data = response.json()
    return data["choices"][0]["message"]["content"].strip()


def generate_interview_question(
    user_answer: str,
    history: str,
    question_count: int,
    max_questions: int,
    industry: str,
    difficulty: str,
    resume_text: str,
    api_key: str,
    model: str = DEFAULT_CHAT_MODEL,
) -> str:
    """Generate the next adaptive interview question using Sarvam AI."""
    system_prompt = (
        "You are a strict professional job interviewer. Follow these rules without exception:\n"
        "1. Ask ONLY ONE question per response. Never ask two questions.\n"
        "2. Keep every question under 25 words.\n"
        f"3. After exactly {max_questions} questions say only: Thank you, the interview is now complete.\n"
        "4. Never repeat a question already asked in the conversation history.\n"
        "5. Never give feedback, encouragement, or commentary. Only ask questions.\n"
        "6. Do not use any placeholders, brackets, or variables like [industry], [company], [position], or [field]. "
        "Always write the full question directly.\n"
        "7. Do not start your response with labels like 'Interviewer:' or 'Q:'. Just ask the question directly.\n"
        "8. Adapt questions based on the industry, difficulty level, and candidate resume provided.\n"
        "9. Ask natural, specific, real interview questions as a human interviewer would."
    )

    user_prompt = (
        f"Industry: {industry}\n"
        f"Difficulty: {difficulty}\n"
        f"Resume: {resume_text.strip() if resume_text.strip() else 'Not provided'}\n"
        f"Questions asked so far: {question_count}/{max_questions}\n\n"
        f"Conversation so far:\n{history if history else 'No history yet'}\n\n"
        f"Candidate said: {user_answer}\n\n"
        "Ask the next interview question:"
    )

    raw = chat_completion(
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        api_key=api_key,
        model=model,
        temperature=0.7,
        max_tokens=150,
    )
    cleaned = re.sub(r"^[=\s]+", "", raw)
    cleaned = re.sub(r"^(?:Interviewer|Question|Q\d*)\s*:\s*", "", cleaned, flags=re.IGNORECASE)
    return cleaned.strip()


def score_answer(
    question: str,
    answer: str,
    api_key: str,
    model: str = DEFAULT_CHAT_MODEL,
) -> dict[str, Any]:
    """Score a candidate's answer on clarity, confidence, and relevance (1-10)."""
    system_prompt = (
        "You are an expert interview coach. Evaluate the candidate's answer. "
        "Respond with ONLY a valid JSON object, no extra text and no markdown: "
        '{"clarity": 7, "confidence": 6, "relevance": 8, "feedback": "one concise actionable sentence of feedback here"} '
        "All scores must be integers from 1 to 10."
    )
    q_clean = re.sub(r"[\r\n]+", " ", question).strip()
    a_clean = re.sub(r"[\r\n]+", " ", answer).strip()

    try:
        raw = chat_completion(
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": f"Question: {q_clean} | Answer: {a_clean}"},
            ],
            api_key=api_key,
            model=model,
            temperature=0.3,
            max_tokens=220,
        )
        parsed = _extract_json_object(raw)
        return {
            "clarity": max(1, min(10, int(parsed.get("clarity", 5)))),
            "confidence": max(1, min(10, int(parsed.get("confidence", 5)))),
            "relevance": max(1, min(10, int(parsed.get("relevance", 5)))),
            "feedback": str(parsed.get("feedback", "Good effort. Try adding a concrete example.")).strip(),
        }
    except Exception as e:
        return {
            "clarity": 5,
            "confidence": 5,
            "relevance": 5,
            "feedback": f"Could not score answer automatically: {e}",
        }


def analyse_emotion(
    answer_text: str,
    api_key: str,
    model: str = DEFAULT_CHAT_MODEL,
) -> dict[str, Any]:
    """Analyse emotional signals in a candidate's answer using Sarvam AI."""
    valid_emotions = {"confident", "nervous", "hesitant", "enthusiastic", "calm", "neutral"}
    system_prompt = (
        "You are an expert speech coach analysing interview answers for emotional signals. "
        "Respond ONLY with valid JSON, no extra text, no markdown: "
        '{"emotion": "confident", "energy": 7, "nervousness": 3, "suggestion": "one sentence coaching tip here"} '
        "emotion must be exactly one of: confident, nervous, hesitant, enthusiastic, calm, neutral. "
        "energy and nervousness must be integers from 1 to 10."
    )
    try:
        raw = chat_completion(
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": f"Analyse this interview answer for emotional signals: {answer_text}"},
            ],
            api_key=api_key,
            model=model,
            temperature=0.3,
            max_tokens=180,
        )
        parsed = _extract_json_object(raw)
        emotion = str(parsed.get("emotion", "neutral")).lower().strip()
        if emotion not in valid_emotions:
            emotion = "neutral"
        return {
            "emotion": emotion,
            "energy": max(1, min(10, int(parsed.get("energy", 5)))),
            "nervousness": max(1, min(10, int(parsed.get("nervousness", 5)))),
            "suggestion": str(parsed.get("suggestion", "Keep practising to improve your delivery.")).strip(),
        }
    except Exception:
        return {
            "emotion": "neutral",
            "energy": 5,
            "nervousness": 5,
            "suggestion": "Keep practising to improve your communication!",
        }


def text_to_speech(
    text: str,
    api_key: str,
    language_code: str = "en-IN",
    speaker: str = DEFAULT_TTS_SPEAKER,
    model: str = DEFAULT_TTS_MODEL,
    pace: float = 1.0,
) -> str:
    """Convert text to speech via Sarvam Bulbul TTS and return base64-encoded MP3 audio."""
    if not api_key or api_key.strip() in ("", "your_sarvam_api_key_here"):
        raise ValueError("Sarvam AI API key is missing.")

    payload = {
        "text": text[:2500],
        "language_code": language_code,
        "model": model,
        "speaker": speaker,
        "pace": pace,
        "output_audio_codec": "mp3",
    }
    response = requests.post(
        f"{SARVAM_BASE_URL}/text-to-speech",
        headers=_headers(api_key, json_content=True),
        json=payload,
        timeout=30,
    )
    if response.status_code != 200:
        raise RuntimeError(f"Sarvam TTS error ({response.status_code}): {response.text}")

    audios = response.json().get("audios", [])
    if not audios:
        raise RuntimeError("Sarvam TTS returned no audio data.")
    return audios[0]


def _split_wav_bytes(audio_bytes: bytes, max_chunk_seconds: int = MAX_STT_CHUNK_SECONDS) -> list[bytes]:
    """Split a WAV recording into <= max_chunk_seconds chunks so long answers work with REST STT."""
    try:
        with wave.open(io.BytesIO(audio_bytes), "rb") as wf:
            frame_rate = wf.getframerate()
            n_frames = wf.getnframes()
            if frame_rate <= 0 or n_frames <= 0:
                return [audio_bytes]

            duration = n_frames / float(frame_rate)
            if duration <= max_chunk_seconds:
                return [audio_bytes]

            params = wf.getparams()
            frames_per_chunk = int(frame_rate * max_chunk_seconds)
            chunks: list[bytes] = []

            while True:
                frames = wf.readframes(frames_per_chunk)
                if not frames:
                    break
                buf = io.BytesIO()
                with wave.open(buf, "wb") as out_wf:
                    out_wf.setparams(params)
                    out_wf.writeframes(frames)
                chunks.append(buf.getvalue())

            return chunks or [audio_bytes]
    except wave.Error:
        return [audio_bytes]


def speech_to_text(
    audio_bytes: bytes,
    api_key: str,
    model: str = DEFAULT_STT_MODEL,
    mode: str = "transcribe",
) -> str:
    """Transcribe recorded WAV audio using Sarvam Saaras v4 STT (auto-chunks recordings > 28s)."""
    if not api_key or api_key.strip() in ("", "your_sarvam_api_key_here"):
        raise ValueError("Sarvam AI API key is missing.")

    chunks = _split_wav_bytes(audio_bytes)
    transcripts: list[str] = []

    for idx, chunk in enumerate(chunks):
        response = requests.post(
            f"{SARVAM_BASE_URL}/speech-to-text",
            headers=_headers(api_key, json_content=False),
            files={"file": (f"answer_{idx}.wav", chunk, "audio/wav")},
            data={"model": model, "mode": mode},
            timeout=45,
        )
        if response.status_code != 200:
            raise RuntimeError(f"Sarvam STT error ({response.status_code}): {response.text}")

        part = response.json().get("transcript", "").strip()
        if part:
            transcripts.append(part)

    return " ".join(transcripts).strip()

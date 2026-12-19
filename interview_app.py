import os
import pdfplumber
import streamlit as st
from dotenv import load_dotenv

from database import (
    complete_session,
    create_session,
    get_or_create_user,
    get_session_qa,
    get_user_history,
    save_final_scores,
    save_qa,
)
from sarvam_client import (
    DEFAULT_CHAT_MODEL,
    DEFAULT_TTS_SPEAKER,
    analyse_emotion,
    generate_interview_question,
    score_answer,
    speech_to_text,
    text_to_speech,
)

load_dotenv()

st.set_page_config(
    page_title="AI Interview Simulator (Sarvam AI)",
    page_icon="🎤",
    layout="wide",
)


def get_sarvam_api_key() -> str:
    """Resolve SARVAM_API_KEY from sidebar session state, Streamlit secrets, or .env / environment."""
    if st.session_state.get("sarvam_api_key_input"):
        return st.session_state["sarvam_api_key_input"].strip()
    try:
        secret_key = st.secrets.get("SARVAM_API_KEY", "")
        if secret_key and secret_key != "your_sarvam_api_key_here":
            return str(secret_key).strip()
    except Exception:
        pass
    env_key = os.getenv("SARVAM_API_KEY", "").strip()
    if env_key and env_key != "your_sarvam_api_key_here":
        return env_key
    return ""


# ── Session State Init ──────────────────────────────────
for key, val in {
    "user_id": None,
    "user_name": None,
    "session_id": None,
    "started": False,
    "history": [],
    "finished": False,
    "q_count": 0,
    "scores": [],
    "resume_text": "",
    "scores_saved": False,
    "current_audio": None,
    "sarvam_api_key_input": "",
}.items():
    if key not in st.session_state:
        st.session_state[key] = val


# ── User Login Screen ───────────────────────────────────
if not st.session_state.user_id:
    st.title("🎤 AI Interview Simulator")
    st.caption("Powered 100% by Sarvam AI (Chat + Bulbul TTS + Saaras STT) with local SQLite history")
    st.subheader("Enter your details to begin")

    col1, col2 = st.columns(2)
    with col1:
        name = st.text_input("Your Name")
    with col2:
        email = st.text_input("Your Email")

    if st.button("Continue →", type="primary"):
        if name.strip() and email.strip():
            user_id = get_or_create_user(name, email)
            st.session_state.user_id = user_id
            st.session_state.user_name = name.strip()
            st.rerun()
        else:
            st.warning("Please enter both name and email.")
    st.stop()


# ── Sidebar ─────────────────────────────────────────────
with st.sidebar:
    st.title("⚙️ Interview Setup")
    st.caption(f"👤 {st.session_state.user_name}")

    saved_key = get_sarvam_api_key()
    if not saved_key:
        st.warning("Add your Sarvam AI API key below or in `.streamlit/secrets.toml`.")
    api_key_entry = st.text_input(
        "Sarvam AI API Key",
        value=st.session_state.sarvam_api_key_input,
        type="password",
        placeholder="Paste key here (or set in secrets.toml)",
        help="Free API key from dashboard.sarvam.ai",
    )
    if api_key_entry != st.session_state.sarvam_api_key_input:
        st.session_state.sarvam_api_key_input = api_key_entry

    SARVAM_API_KEY = get_sarvam_api_key()
    if SARVAM_API_KEY:
        st.success("🔑 Sarvam AI key configured")

    st.divider()

    industry = st.selectbox(
        "Select Industry",
        ["General", "Tech / Software", "HR / People Ops", "Sales / Business Dev"],
    )

    difficulty = st.selectbox(
        "Difficulty Level",
        ["Entry Level", "Mid Level", "Senior Level"],
    )

    max_questions = st.slider("Number of Questions", min_value=3, max_value=10, value=5)

    chat_model = st.selectbox(
        "Sarvam Chat Model",
        ["sarvam-105b-conversations", "sarvam-105b"],
        index=0 if DEFAULT_CHAT_MODEL == "sarvam-105b-conversations" else 1,
        help="sarvam-105b-conversations is fastest for live interviews.",
    )

    resume_file = st.file_uploader("Upload Your Resume (PDF)", type=["pdf"])
    if resume_file:
        resume_text = ""
        with pdfplumber.open(resume_file) as pdf:
            for page in pdf.pages:
                resume_text += (page.extract_text() or "") + "\n"
        st.session_state.resume_text = resume_text.strip()
        st.success("✅ Resume loaded!")
        with st.expander("Preview extracted text"):
            st.write(st.session_state.resume_text[:500] + ("..." if len(st.session_state.resume_text) > 500 else ""))

    voice_enabled = st.toggle("🔊 Voice Output (Sarvam Bulbul TTS)", value=True)
    tts_language = st.selectbox(
        "Voice Language",
        ["en-IN", "hi-IN"],
        index=0,
        disabled=not voice_enabled,
    )

    if st.button("🔄 Reset Interview"):
        for key in [
            "started",
            "history",
            "finished",
            "q_count",
            "scores",
            "session_id",
            "resume_text",
            "scores_saved",
            "current_audio",
        ]:
            st.session_state[key] = (
                []
                if key in ["history", "scores"]
                else False
                if key in ["started", "finished", "scores_saved"]
                else 0
                if key == "q_count"
                else None
                if key in ["current_audio", "session_id"]
                else ""
            )
        st.rerun()

    if st.button("🚪 Logout"):
        for key in list(st.session_state.keys()):
            del st.session_state[key]
        st.rerun()


# ── Helpers ─────────────────────────────────────────────
def speak_question(text: str):
    try:
        audio_b64 = text_to_speech(
            text=text,
            api_key=SARVAM_API_KEY,
            language_code=tts_language,
            speaker=DEFAULT_TTS_SPEAKER,
        )
        st.session_state.current_audio = audio_b64
    except Exception as e:
        st.warning(f"Voice unavailable: {e}")


def display_audio():
    if st.session_state.current_audio:
        audio_b64 = st.session_state.current_audio
        autoplay_html = f"""
        <audio id="qAudio" controls style="width:100%; margin:8px 0;">
            <source src="data:audio/mp3;base64,{audio_b64}" type="audio/mp3">
        </audio>
        <script>
            (function() {{
                var audio = document.getElementById('qAudio');
                if (audio) {{
                    audio.play().catch(function() {{}});
                }}
            }})();
        </script>
        """
        st.markdown("🔊 **Question Audio** (auto-plays, or click ▶):")
        st.markdown(autoplay_html, unsafe_allow_html=True)


def build_history_string() -> str:
    lines = []
    q_num = 1
    for item in st.session_state.history:
        if item["role"] == "Q":
            lines.append(f"Interviewer Q{q_num}: {item['text']}")
        else:
            lines.append(f"Candidate A{q_num}: {item['text']}")
            q_num += 1
    return "\n".join(lines)


def get_next_question(user_answer: str) -> str:
    try:
        return generate_interview_question(
            user_answer=user_answer,
            history=build_history_string(),
            question_count=st.session_state.q_count,
            max_questions=max_questions,
            industry=industry,
            difficulty=difficulty,
            resume_text=st.session_state.resume_text[:1500],
            api_key=SARVAM_API_KEY,
            model=chat_model,
        )
    except Exception as e:
        return f"❌ Error: {e}"


def process_answer(user_input: str):
    if not SARVAM_API_KEY:
        st.error("Please enter your Sarvam AI API key in the sidebar or `.streamlit/secrets.toml`.")
        return

    st.session_state.current_audio = None
    st.session_state.history.append({"role": "A", "text": user_input})

    if len(st.session_state.history) >= 2:
        last_q = st.session_state.history[-2]["text"]
        with st.spinner("Analysing your answer with Sarvam AI..."):
            score = score_answer(last_q, user_input, api_key=SARVAM_API_KEY, model=chat_model)
            emotion_data = analyse_emotion(user_input, api_key=SARVAM_API_KEY, model=chat_model)

        score["emotion"] = emotion_data.get("emotion", "neutral")
        score["energy"] = emotion_data.get("energy", 5)
        score["nervousness"] = emotion_data.get("nervousness", 5)
        score["suggestion"] = emotion_data.get("suggestion", "")
        st.session_state.scores.append(score)

        if st.session_state.session_id:
            save_qa(
                session_id=st.session_state.session_id,
                question_number=st.session_state.q_count,
                question=last_q,
                answer=user_input,
                clarity=score["clarity"],
                confidence=score["confidence"],
                relevance=score["relevance"],
                feedback=score["feedback"],
                emotion=score["emotion"],
            )

    if st.session_state.q_count >= max_questions:
        st.session_state.finished = True
        st.rerun()

    with st.spinner("Interviewer is thinking..."):
        next_q = get_next_question(user_input)
        if "interview is now complete" not in next_q.lower() and not next_q.startswith("❌"):
            if voice_enabled:
                speak_question(next_q)

    if "interview is now complete" in next_q.lower():
        st.session_state.finished = True
    else:
        st.session_state.history.append({"role": "Q", "text": next_q})
        st.session_state.q_count += 1
    st.rerun()


# ── Main Tabs ───────────────────────────────────────────
tab1, tab2 = st.tabs(["🎤 Interview", "📊 My History"])

# ════════════════════════════════════════════════════════
# TAB 1 — INTERVIEW
# ════════════════════════════════════════════════════════
with tab1:
    col1, col2 = st.columns([2, 1])

    with col1:
        st.title("🎤 AI Interview Simulator")
        st.caption(f"Mode: **{industry}** | Level: **{difficulty}** | Engine: **Sarvam AI**")

        for item in st.session_state.history:
            if item["role"] == "Q":
                with st.chat_message("assistant"):
                    st.write(item["text"])
            else:
                with st.chat_message("user"):
                    st.write(item["text"])

        display_audio()

        # Screen 1: Not started
        if not st.session_state.started:
            st.info("Configure your interview in the sidebar, then click Start.")
            if st.button("🚀 Start Interview", type="primary", disabled=not bool(SARVAM_API_KEY)):
                session_id = create_session(st.session_state.user_id, industry, difficulty)
                st.session_state.session_id = session_id

                with st.spinner("Preparing your interview with Sarvam AI..."):
                    first_q = get_next_question("Start the interview now.")
                    if voice_enabled and not first_q.startswith("❌"):
                        speak_question(first_q)

                if first_q.startswith("❌"):
                    st.error(first_q)
                else:
                    st.session_state.started = True
                    st.session_state.history.append({"role": "Q", "text": first_q})
                    st.session_state.q_count = 1
                    st.rerun()

        # Screen 2: Finished
        elif st.session_state.finished:
            st.success("✅ Interview Complete!")
            st.balloons()
            st.session_state.current_audio = None

            if st.session_state.scores and not st.session_state.scores_saved:
                if st.session_state.session_id:
                    save_final_scores(st.session_state.session_id, st.session_state.scores)
                    complete_session(st.session_state.session_id)
                st.session_state.scores_saved = True

            st.subheader("📋 Interview Summary")
            q_num = 1
            for item in st.session_state.history:
                if item["role"] == "Q":
                    st.markdown(f"**Q{q_num}:** {item['text']}")
                else:
                    st.markdown(f"**Your answer:** {item['text']}")
                    q_num += 1

        # Screen 3: In progress
        else:
            progress = min(1.0, st.session_state.q_count / max_questions)
            st.progress(progress, text=f"Question {st.session_state.q_count} of {max_questions}")

            input_method = st.radio(
                "Answer method:",
                ["⌨️ Type", "🎤 Speak"],
                horizontal=True,
                key="input_method",
            )

            if input_method == "⌨️ Type":
                user_input = st.chat_input("Type your answer and press Enter...")
                if user_input:
                    process_answer(user_input)
            else:
                audio_key = f"audio_input_q{st.session_state.q_count}"
                audio_input = st.audio_input("Click microphone to record your answer", key=audio_key)

                if audio_input is not None:
                    st.audio(audio_input)
                    if st.button("✅ Transcribe and Submit", type="primary", key=f"submit_q{st.session_state.q_count}"):
                        with st.spinner("🔄 Transcribing with Sarvam AI (Saaras v4)..."):
                            try:
                                audio_bytes = audio_input.read()
                                transcribed = speech_to_text(audio_bytes, api_key=SARVAM_API_KEY)
                            except Exception as e:
                                transcribed = f"❌ Transcription error: {e}"

                        if transcribed and not transcribed.startswith("❌"):
                            st.success(f"✅ You said: **{transcribed}**")
                            process_answer(transcribed)
                        else:
                            st.error(f"Could not transcribe: {transcribed or 'Empty transcript'}")

    # ── Score Dashboard ─────────────────────────────────
    with col2:
        st.subheader("📊 Live Scores")
        if st.session_state.scores:
            for i, score in enumerate(st.session_state.scores):
                with st.expander(
                    f"Answer {i + 1} Scores",
                    expanded=(i == len(st.session_state.scores) - 1),
                ):
                    st.metric("Clarity", f"{score.get('clarity', 5)}/10")
                    st.metric("Confidence", f"{score.get('confidence', 5)}/10")
                    st.metric("Relevance", f"{score.get('relevance', 5)}/10")
                    st.caption(f"💬 {score.get('feedback', '')}")

                    if score.get("emotion"):
                        st.divider()
                        emotion = score.get("emotion", "neutral")
                        emotion_emoji = {
                            "confident": "💪",
                            "nervous": "😰",
                            "hesitant": "🤔",
                            "enthusiastic": "🔥",
                            "calm": "😌",
                            "neutral": "😐",
                        }.get(emotion, "😐")
                        st.markdown(f"**Emotion:** {emotion_emoji} {emotion.title()}")
                        st.metric("Energy", f"{score.get('energy', 5)}/10")
                        st.metric("Nervousness", f"{score.get('nervousness', 5)}/10")
                        if score.get("suggestion"):
                            st.info(f"💡 {score.get('suggestion')}")

            if st.session_state.finished:
                n = len(st.session_state.scores)
                avg_c = sum(s.get("clarity", 5) for s in st.session_state.scores) / n
                avg_conf = sum(s.get("confidence", 5) for s in st.session_state.scores) / n
                avg_r = sum(s.get("relevance", 5) for s in st.session_state.scores) / n
                avg_e = sum(s.get("energy", 5) for s in st.session_state.scores) / n
                avg_n = sum(s.get("nervousness", 5) for s in st.session_state.scores) / n
                st.divider()
                st.subheader("🏆 Final Scores")
                st.metric("Avg Clarity", f"{avg_c:.1f}/10")
                st.metric("Avg Confidence", f"{avg_conf:.1f}/10")
                st.metric("Avg Relevance", f"{avg_r:.1f}/10")
                st.metric("Avg Energy", f"{avg_e:.1f}/10")
                st.metric("Avg Nervousness", f"{avg_n:.1f}/10")
        else:
            st.info("Scores will appear here as you answer questions.")


# ════════════════════════════════════════════════════════
# TAB 2 — HISTORY
# ════════════════════════════════════════════════════════
with tab2:
    st.subheader(f"📊 {st.session_state.user_name}'s Interview History")
    history = get_user_history(st.session_state.user_id)

    if not history:
        st.info("No interviews yet. Complete your first interview!")
    else:
        total = len(history)
        completed = [h for h in history if h.get("session_scores")]
        scores_list = [h["session_scores"][0].get("overall_score", 0) for h in completed if h.get("session_scores")]
        avg_overall = sum(scores_list) / len(scores_list) if scores_list else 0

        c1, c2, c3 = st.columns(3)
        c1.metric("Total Sessions", total)
        c2.metric("Completed", len(completed))
        c3.metric("Avg Overall Score", f"{avg_overall:.1f}/10")
        st.divider()

        for session in history:
            scores = session.get("session_scores", [])
            score_data = scores[0] if scores else {}
            overall = score_data.get("overall_score", "N/A")
            date = session["created_at"][:10]
            ind = session.get("industry", "General")
            diff = session.get("difficulty", "Entry Level")

            with st.expander(f"📅 {date} | {ind} | {diff} | Score: {overall}/10"):
                if score_data:
                    c1, c2, c3 = st.columns(3)
                    c1.metric("Clarity", f"{score_data.get('avg_clarity', 0):.1f}/10")
                    c2.metric("Confidence", f"{score_data.get('avg_confidence', 0):.1f}/10")
                    c3.metric("Relevance", f"{score_data.get('avg_relevance', 0):.1f}/10")

                qa_list = get_session_qa(session["id"])
                if qa_list:
                    st.divider()
                    for qa in qa_list:
                        st.markdown(f"**Q{qa['question_number']}:** {qa['question_text']}")
                        st.markdown(f"**Answer:** {qa['answer_text']}")
                        c1, c2, c3 = st.columns(3)
                        c1.metric("Clarity", qa.get("clarity_score", "-"))
                        c2.metric("Confidence", qa.get("confidence_score", "-"))
                        c3.metric("Relevance", qa.get("relevance_score", "-"))
                        st.caption(f"💬 {qa.get('feedback', '')}")
                        st.caption(f"🎭 Emotion: {qa.get('emotion', 'neutral')}")
                        st.divider()

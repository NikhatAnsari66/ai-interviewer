"""Privacy, terms, and consent information rendered in the app."""

import streamlit as st


def render_policy_page(policy):
    """Render one legal page with a clear back option."""
    st.title("Privacy policy" if policy == "privacy" else "Terms of service")
    if policy == "privacy":
        st.write(
            "AI Interviewer processes the name, role, resume text, and interview answers you provide to create practice questions and feedback. "
            "Resume text is sent to Groq and, for video interviews, the transcript is processed by Beyond Presence."
        )
        st.subheader("What is stored")
        st.write("Account email, name, securely hashed password, and recent scorecards may be stored. Resume text and free-form answers are not included in interview history.")
        st.subheader("Choices")
        st.write("Use text mode to avoid a live video session. Signed-in users may delete their account and associated interview history from the account controls.")
        st.subheader("Retention")
        st.write("Interview session details remain temporary. Account and scorecard retention is controlled by the deployment operator and must be configured to match your published retention period.")
    else:
        st.write("AI Interviewer is a practice tool and does not guarantee employment, interview success, or the accuracy of AI-generated feedback.")
        st.subheader("Acceptable use")
        st.write("Do not upload confidential third-party information, attempt to bypass usage controls, or use the service for unlawful purposes.")
        st.subheader("AI limitations")
        st.write("Scores and suggestions are automated estimates. Users should independently verify technical feedback and project recommendations.")
    if st.button("Back to the app"):
        st.query_params.clear()
        st.rerun()

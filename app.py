import streamlit as st
from bot_logic import chatbot_reply

# Page config
st.set_page_config(page_title="AI Assistant", page_icon="🤖", layout="centered")

st.title("🤖 AI Assistant (Chat + PDF + Calendar)")

# Session state for chat history
if "messages" not in st.session_state:
    st.session_state["messages"] = []

# Chat container
chat_container = st.container()

with chat_container:
    for msg in st.session_state["messages"]:
        if msg["role"] == "user":
            st.markdown(f"**You:** {msg['content']}")
        elif msg["role"] == "assistant":
            st.markdown(f"**🤖 Bot:** {msg['content']}")

# Input box fixed at bottom
user_input = st.chat_input("Type your message...")

if user_input:
    # Add user message
    st.session_state["messages"].append({"role": "user", "content": user_input})

    # Get bot reply
    reply = chatbot_reply(user_input)

    # Add bot reply
    st.session_state["messages"].append({"role": "assistant", "content": reply})

    # Rerun to update chat
    st.rerun()

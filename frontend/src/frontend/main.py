"""
Streamlit UI for RAG Documentation Chat System - Clean Version
"""

import os
import re
from urllib.parse import urlparse

import requests
import streamlit as st

# Configuration
API_BASE_URL = os.getenv("API_BASE_URL", "http://localhost:8000/api/v1")

# Page configuration
st.set_page_config(
    page_title="RAG Documentation Chat",
    page_icon="🤖",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Custom CSS for sources and chat
st.markdown(
    """
<style>
    .source-box {
        background-color: #f0f2f6;
        padding: 1rem;
        border-radius: 0.5rem;
        margin-top: 0.5rem;
        border-left: 3px solid #1f77b4;
    }
    .stChatMessage {
        padding: 1rem;
        border-radius: 0.5rem;
        margin-bottom: 1rem;
    }
</style>
""",
    unsafe_allow_html=True,
)

# Initialize session state
if "agents" not in st.session_state:
    st.session_state.agents = []
if "current_agent" not in st.session_state:
    st.session_state.current_agent = None
if "conversation_id" not in st.session_state:
    st.session_state.conversation_id = None
if "messages" not in st.session_state:
    st.session_state.messages = []

# ============================================================================
# Helper Functions
# ============================================================================


def is_valid_url(url: str) -> bool:
    """Validate URL has proper scheme and hostname."""
    try:
        parsed = urlparse(url.strip())
        return parsed.scheme in ("http", "https") and bool(parsed.netloc)
    except Exception:
        return False


def render_content_with_assets(content: str, assets: list):  # noqa: C901
    """
    Render content with inline asset replacement.

    Replaces tags like [IMAGE-id alt] and [VIDEO-id alt] with actual
    rendered images/videos in their original positions.

    Args:
        content: Text content with asset tags
        assets: List of asset dicts with type, id, url, alt_text
    """
    if not assets:
        st.markdown(content)
        return

    asset_lookup = {asset["tag"]: asset for asset in assets}
    pattern = r"\[(IMAGE|VIDEO)-([a-zA-Z0-9\-]+)\s+([^\]]*)\]"
    matches = list(re.finditer(pattern, content))

    if not matches:
        st.markdown(content)
        return

    last_pos = 0
    for match in matches:
        tag_full = match.group(0)
        text_before = content[last_pos : match.start()]
        if text_before.strip():
            st.markdown(text_before)

        asset = asset_lookup.get(tag_full)
        if asset and asset["type"] == "image":
            st.image(asset["url"], caption=asset["alt_text"], use_container_width=True)
        elif not asset:
            st.markdown(f"_{tag_full}_")

        last_pos = match.end()

    text_after = content[last_pos:]
    if text_after.strip():
        st.markdown(text_after)


# ============================================================================
# API Functions
# ============================================================================


def create_agent(name: str, description: str, source_url: str) -> dict:
    """Create a new agent via API"""
    try:
        response = requests.post(
            f"{API_BASE_URL}/agents",
            json={
                "name": name,
                "description": description,
                "source_url": source_url.strip(),
            },
        )
        response.raise_for_status()
        return response.json()
    except Exception as e:
        st.error(f"Error creating agent: {e!s}")
        return None


def delete_agent(agent_id: str) -> bool:
    """Delete an agent"""
    try:
        response = requests.delete(f"{API_BASE_URL}/agents/{agent_id}")
        response.raise_for_status()
    except Exception as e:
        st.error(f"Error deleting agent: {e!s}")
        return False
    else:
        return True


def send_message(agent_id: str, message: str, conversation_id: str | None = None) -> dict:
    """Send a message to an agent"""
    try:
        response = requests.post(
            f"{API_BASE_URL}/agents/{agent_id}/chat",
            json={
                "message": message,
                "conversation_id": conversation_id,
                "stream": False,
            },
        )
        response.raise_for_status()
        return response.json()
    except Exception as e:
        st.error(f"Error sending message: {e!s}")
        return None


def get_analytics(agent_id: str) -> dict:
    """Get analytics for an agent"""
    try:
        response = requests.get(f"{API_BASE_URL}/agents/{agent_id}/analytics")
        response.raise_for_status()
        return response.json()
    except Exception:
        return None


@st.cache_data(ttl=30)  # Cache for 30 seconds
def get_all_agents() -> list:
    """Fetch all agents from the API"""
    try:
        response = requests.get(f"{API_BASE_URL}/agents", timeout=5)
        response.raise_for_status()
        return response.json()
    except Exception as e:
        st.error(f"Error fetching agents: {e!s}")
        return []


# ============================================================================
# UI Components
# ============================================================================


def _render_create_agent_form():
    """Render the create agent form."""
    with st.expander("+ Create New Agent", expanded=False), st.form("create_agent_form"):
        agent_name = st.text_input("Agent Name", placeholder="My Documentation Bot")
        agent_desc = st.text_area("Description", placeholder="Answers questions about...")
        source_url = st.text_input(
            "Source URL",
            placeholder="https://docs.example.com or http://mocksite/",
            help=("💡 Use http://mocksite/ when running with Docker; for local dev use http://localhost:8081/"),
        )

        if st.form_submit_button("Create Agent") and agent_name and source_url:
            if not is_valid_url(source_url):
                st.error(
                    "❌ Invalid URL. Please provide a valid http:// or https:// URL with a hostname (e.g., http://example.com)"
                )
            else:
                with st.spinner("Creating agent and crawling..."):
                    if create_agent(agent_name, agent_desc, source_url):
                        st.success("✅ Agent created!")
                        get_all_agents.clear()
                        st.rerun()


def _render_agent_selector(agents: list) -> None:
    """Render agent selection UI."""
    st.subheader("Select Agent")
    if not agents:
        return

    # Filter for many agents
    if len(agents) > 10:
        search = st.text_input("🔍 Search agents", "")
        filtered_agents = [a for a in agents if search.lower() in a["name"].lower()]
    else:
        filtered_agents = agents

    agent_names = [a["name"] for a in filtered_agents]
    agent_by_name = {a["name"]: a for a in filtered_agents}

    if agent_names:
        selected = st.selectbox("Choose an agent", options=agent_names)
        selected_agent = agent_by_name.get(selected)

        if selected_agent and (
            not st.session_state.current_agent or st.session_state.current_agent["id"] != selected_agent["id"]
        ):
            st.session_state.current_agent = selected_agent
            st.session_state.conversation_id = None
            st.session_state.messages = []
            st.rerun()


def _render_agent_info_and_actions(agent: dict) -> None:
    """Render current agent info, analytics, and action buttons."""
    st.divider()
    st.subheader("Current Agent")
    st.write(f"**Name:** {agent['name']}")
    st.write(f"**Source:** {agent['source_url']}")
    if agent.get("description"):
        st.write(f"**Description:** {agent['description']}")

    # Analytics
    analytics = get_analytics(agent["id"])
    if analytics and analytics.get("success"):
        data = analytics["data"]
        col1, col2 = st.columns(2)
        with col1:
            st.metric("Documents", data.get("document_count", 0))
            st.metric("Chunks", data.get("chunk_count", 0))
        with col2:
            st.metric("Conversations", data["conversation_count"])
            st.metric("Avg Confidence", f"{data['average_confidence']:.0%}")

    # Actions
    col1, col2 = st.columns(2)
    with col1:
        if st.button("🔄 New Chat", use_container_width=True):
            st.session_state.conversation_id = None
            st.session_state.messages = []
            st.rerun()

    with col2:
        if st.button("🗑️ Delete Agent", type="secondary", use_container_width=True) and delete_agent(agent["id"]):
            st.success("Agent deleted!")
            st.session_state.current_agent = None
            st.session_state.conversation_id = None
            st.session_state.messages = []
            get_all_agents.clear()
            st.rerun()


def render_sidebar():
    """Render sidebar with agent management"""
    with st.sidebar:
        st.title("🤖 RAG Chat")

        # Refresh button
        st.button("🔄 Refresh", on_click=lambda: get_all_agents.clear())

        # Show total agent count
        agents = get_all_agents()
        st.caption(f"📊 {len(agents)} agent(s) available")

        # Create New Agent
        _render_create_agent_form()

        # Select Agent
        _render_agent_selector(agents)

        # Current Agent Info & Stats
        if st.session_state.current_agent:
            _render_agent_info_and_actions(st.session_state.current_agent)


def _display_chat_history():
    """Display chat message history."""
    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])


def _handle_user_input(prompt: str, agent_id: str):
    """Handle user input and get assistant response."""
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"), st.spinner("Thinking..."):
        response = send_message(agent_id, prompt, st.session_state.conversation_id)
        if response and response.get("success"):
            data = response["data"]
            if not st.session_state.conversation_id:
                st.session_state.conversation_id = data["conversation_id"]
            st.markdown(data["answer"])
            st.session_state.messages.append({"role": "assistant", "content": data["answer"]})
        else:
            st.error("Failed to get response from agent")


def render_chat():
    """Render main chat interface"""
    if not st.session_state.current_agent:
        st.info("👈 Please select or create an agent from the sidebar to start chatting")
        return

    agent = st.session_state.current_agent
    st.title(f"💬 Chat with {agent['name']}")
    _display_chat_history()

    if prompt := st.chat_input("Ask a question..."):
        _handle_user_input(prompt, agent["id"])


def main():
    """Main application"""
    render_sidebar()
    render_chat()


if __name__ == "__main__":
    main()

import uuid

import streamlit as st

from app.agent import SupportAgent
from app.observability import build_trace
from app.session import SessionStore


st.set_page_config(
    page_title="Aster & Row | Support",
    page_icon="💬",
    layout="wide",
    initial_sidebar_state="expanded",
)


st.markdown(
    """
    <style>
        .stApp {
            background: #f8fafc;
        }

        [data-testid="stHeader"] {
            background: #f8fafc;
            z-index: 999;
        }


        .main .block-container {
            max-width: 1120px;
            padding-top: 1.1rem;
            padding-bottom: 6.5rem;
        }

        /* Sidebar */
        [data-testid="stSidebar"] {
            background: #172b4d;
            border-right: 1px solid #0f1f38;
        }

        [data-testid="stSidebar"] > div:first-child {
            padding: 1.5rem 1.15rem;
        }

        [data-testid="stSidebar"] * {
            color: #f8fafc;
        }

        [data-testid="stSidebar"] .stButton > button {
            width: 100%;
            min-height: 45px;
            padding: 9px 12px;
            margin: 4px 0;
            border: 1px solid rgba(255, 255, 255, 0.16);
            border-radius: 10px;
            background: rgba(255, 255, 255, 0.08);
            color: #dbeafe;
            font-size: 0.82rem;
            font-weight: 550;
            text-align: left;
            white-space: normal;
            line-height: 1.3;
        }

        [data-testid="stSidebar"] .stButton > button:hover {
            color: #ffffff;
            background: rgba(96, 165, 250, 0.22);
            border-color: rgba(147, 197, 253, 0.5);
        }

        [data-testid="stSidebar"] [data-testid="stCheckbox"] label,
        [data-testid="stSidebar"] [data-testid="stToggle"] label {
            color: #f8fafc !important;
        }

        /* Sidebar brand */
        .brand {
            display: flex;
            align-items: center;
            gap: 11px;
            margin-bottom: 2.2rem;
        }

        .brand-icon {
            display: flex;
            align-items: center;
            justify-content: center;
            width: 41px;
            height: 41px;
            border-radius: 12px;
            background: linear-gradient(135deg, #3b82f6, #60a5fa);
            color: white;
            font-size: 21px;
            box-shadow: 0 7px 18px rgba(0, 0, 0, 0.2);
        }

        .brand-name {
            color: white;
            font-size: 1.04rem;
            font-weight: 700;
        }

        .brand-subtitle {
            color: #bfdbfe;
            font-size: 0.72rem;
            margin-top: 2px;
        }

        .side-label {
            color: #93c5fd;
            font-size: 0.68rem;
            font-weight: 700;
            letter-spacing: 0.1em;
            text-transform: uppercase;
            margin: 1.25rem 0 0.7rem 0;
        }

        /* Main header */
        .hero {
            background: #ffffff;
            border: 1px solid #e2e8f0;
            border-radius: 18px;
            padding: 24px 28px 22px;
            margin-bottom: 18px;
            box-shadow: 0 7px 24px rgba(15, 23, 42, 0.045);
        }

        .hero-top {
            display: flex;
            align-items: flex-start;
            justify-content: space-between;
            gap: 20px;
        }

        .hero-title {
            color: #172033;
            font-size: 1.75rem;
            font-weight: 750;
            letter-spacing: -0.035em;
            margin: 0;
        }

        .hero-text {
            color: #64748b;
            font-size: 0.92rem;
            margin-top: 7px;
        }

        .online-pill {
            flex-shrink: 0;
            color: #15803d;
            background: #f0fdf4;
            border: 1px solid #bbf7d0;
            border-radius: 999px;
            padding: 7px 11px;
            font-size: 0.73rem;
            font-weight: 650;
        }

        /* Empty-chat welcome */
        .welcome {
            text-align: center;
            padding: 35px 20px 26px;
            color: #64748b;
        }

        .welcome-icon {
            display: inline-flex;
            align-items: center;
            justify-content: center;
            width: 54px;
            height: 54px;
            border-radius: 17px;
            background: #eff6ff;
            color: #2563eb;
            font-size: 26px;
            margin-bottom: 12px;
        }

        .welcome-title {
            color: #172033;
            font-size: 1.12rem;
            font-weight: 700;
            margin-bottom: 5px;
        }

        .welcome-text {
            font-size: 0.87rem;
        }

        /* Chat */
        [data-testid="stChatMessage"] {
            border-radius: 15px;
            border: 1px solid #e2e8f0;
            margin-bottom: 11px;
            padding: 5px 8px;
            background: #ffffff;
            box-shadow: 0 3px 14px rgba(15, 23, 42, 0.035);
        }

        /* Source cards */
        .sources-label {
            color: #64748b;
            font-size: 0.69rem;
            font-weight: 750;
            letter-spacing: 0.08em;
            margin-top: 12px;
            margin-bottom: 6px;
        }

        .source-item {
            background: #eff6ff;
            border: 1px solid #dbeafe;
            border-radius: 8px;
            color: #1e40af;
            padding: 7px 10px;
            margin: 4px 0;
            font-size: 0.79rem;
        }

        .source-item code {
            background: transparent;
            color: #1d4ed8;
            padding: 0;
        }

        /* Chat input */
        [data-testid="stChatInput"] {
            bottom: 1.2rem;
        }

        [data-testid="stChatInput"] > div {
            background: #ffffff;
            border: 1px solid #cbd5e1;
            border-radius: 15px;
            box-shadow: 0 8px 26px rgba(15, 23, 42, 0.12);
        }

        [data-testid="stChatInput"] textarea {
            color: #172033 !important;
            background: #ffffff !important;
            font-size: 0.91rem;
        }

        [data-testid="stChatInput"] textarea::placeholder {
            color: #94a3b8 !important;
        }

        [data-testid="stChatInput"] > div:focus-within {
            border-color: #2563eb;
            box-shadow: 0 0 0 3px rgba(37, 99, 235, 0.12),
                        0 8px 26px rgba(15, 23, 42, 0.12);
        }

        [data-testid="stAlert"] {
            border-radius: 10px;
            font-size: 0.82rem;
        }

        @media (max-width: 800px) {
            .hero-top {
                display: block;
            }

            .online-pill {
                display: inline-block;
                margin-top: 14px;
            }

            .hero {
                padding: 20px;
            }

            .hero-title {
                font-size: 1.45rem;
            }
        }
    </style>
    """,
    unsafe_allow_html=True,
)


if "session_id" not in st.session_state:
    st.session_state.session_id = str(uuid.uuid4())

if "store" not in st.session_state:
    st.session_state.store = SessionStore()

if "agent" not in st.session_state:
    st.session_state.agent = SupportAgent()

if "chat_messages" not in st.session_state:
    st.session_state.chat_messages = []

if "last_trace" not in st.session_state:
    st.session_state.last_trace = None

if "pending_question" not in st.session_state:
    st.session_state.pending_question = None


def reset_conversation():
    st.session_state.store.clear(st.session_state.session_id)
    st.session_state.session_id = str(uuid.uuid4())
    st.session_state.chat_messages = []
    st.session_state.last_trace = None
    st.session_state.pending_question = None


with st.sidebar:
    st.markdown(
        """
        <div class="brand">
            <div class="brand-icon">✦</div>
            <div>
                <div class="brand-name">Aster & Row</div>
                <div class="brand-subtitle">Customer support workspace</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.markdown('<div class="side-label">Workspace</div>', unsafe_allow_html=True)

    debug_enabled = st.toggle(
        "Show debug trace",
        value=False,
        help="Shows safe retrieval metadata and sanitized tool results.",
    )

    if st.button("＋  New conversation", use_container_width=True):
        reset_conversation()
        st.rerun()

    st.markdown(
        '<div class="side-label">Suggested questions</div>',
        unsafe_allow_html=True,
    )

    suggestion_queries = {
        "Return window for backpacks":
            "How long do I have to return an unused backpack?",
        "Track order ORD-1007":
            "Where is ORD-1007 and when should it arrive?",
        "International shipping":
            "Do you ship internationally?",
        "Canada delivery and duties":
            "What about Canada, and how long does it take?",
        "Breeze Tumbler care":
            "Can I put the entire Breeze Tumbler in the dishwasher?",
    }

    for index, (label, full_question) in enumerate(suggestion_queries.items()):
        if st.button(
            label,
            key=f"suggestion_{index}",
            use_container_width=True,
        ):
            st.session_state.pending_question = full_question
            st.rerun()


st.markdown(
    """
    <div class="hero">
        <div class="hero-top">
            <div>
                <div class="hero-title">Aster & Row Support</div>
                <div class="hero-text">
                    Grounded policy answers, safe order lookup, and transparent handoffs.
                </div>
            </div>
            <div class="online-pill">● Agent online</div>
        </div>
    </div>
    """,
    unsafe_allow_html=True,
)


if not st.session_state.chat_messages:
    st.markdown(
        """
        <div class="welcome">
            <div class="welcome-icon">✦</div>
            <div class="welcome-title">How can we help today?</div>
            <div class="welcome-text">
                Ask about returns, delivery, product care, warranties, or an order.
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


for message in st.session_state.chat_messages:
    role = message["role"]

    with st.chat_message(role):
        st.markdown(message["content"])

        if role == "assistant":
            sources = message.get("sources", [])

            if sources:
                st.markdown(
                    '<div class="sources-label">SOURCES</div>',
                    unsafe_allow_html=True,
                )

                for source in sources:
                    st.markdown(
                        f"""
                        <div class="source-item">
                            <code>{source['filename']}</code>
                            &nbsp;—&nbsp; {source['heading']}
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )

            if message.get("handoff_recommended"):
                st.warning("Human assistance recommended for this request.")
            else:
                st.success("No human handoff needed.")


typed_message = st.chat_input(
    "Ask about returns, shipping, product care, or an order..."
)

user_message = typed_message or st.session_state.pending_question

if user_message:
    st.session_state.pending_question = None

    st.session_state.chat_messages.append(
        {
            "role": "user",
            "content": user_message,
        }
    )

    session = st.session_state.store.get(st.session_state.session_id)
    response = st.session_state.agent.respond(user_message, session)

    st.session_state.chat_messages.append(
        {
            "role": "assistant",
            "content": response.answer,
            "sources": [
                {
                    "filename": source.filename,
                    "heading": source.heading,
                }
                for source in response.sources
            ],
            "handoff_recommended": response.handoff_recommended,
        }
    )

    if debug_enabled:
        st.session_state.last_trace = build_trace(
            session_id=session.session_id,
            user_message=user_message,
            history=session.messages,
            response=response,
        )

    st.rerun()


if debug_enabled and st.session_state.last_trace:
    with st.expander("Developer trace", expanded=False):
        st.json(st.session_state.last_trace)
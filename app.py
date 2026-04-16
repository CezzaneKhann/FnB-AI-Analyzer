import streamlit as st

st.set_page_config(
    page_title="F&B AI Intelligence Platform | V2",
    page_icon="assets/logo.png" if False else "🍽️",
    layout="wide",
    initial_sidebar_state="expanded"
)

with open("assets/style.css") as f:
    st.markdown(f"<style>{f.read()}</style>", unsafe_allow_html=True)

# ── SIDEBAR ──
with st.sidebar:
    st.markdown("<h1 style='color: white;'>F&B AI Platform</h1>", unsafe_allow_html=True)
    st.caption("Intelligence for Modern F&B Brands")
    st.divider()

    st.subheader("Quick Guide")
    st.info("""
    🚀 **Modern Operations Intelligence**
    1. Select a module from the top tabs.
    2. Upload data or paste text.
    3. Get AI-powered decisions instantly.
    """)

    st.divider()

    with st.expander("Module Descriptions"):
        st.markdown("""
        **1. Reviews & NPS**
        Trends, sentiment, and score analysis.
        
        **2. Complaints**
        Auto-categorization & urgency routing.
        
        **3. Refund Engine**
        Vision-verified, policy-driven decisions.
        """)

    st.divider()
    st.caption("Powered by Groq · Llama 4 Scout · Llama 3.3")
    st.caption("Version 2.0 | Testriq QA Lab")

# ── MAIN HEADER ──
st.markdown("<div class='main-header'>FnB AI Intelligence Platform</div>", unsafe_allow_html=True)
st.markdown("""
<div style='color: #94a3b8; font-size: 1.1rem; margin-bottom: 2rem;'>
    End-to-end operations intelligence powered by multimodal LLMs. 
    Analyze reviews, manage complaints, and make deterministic refund decisions.
</div>
""", unsafe_allow_html=True)

# ── TABS ──
tab1, tab2, tab3 = st.tabs([
    "Reviews and NPS Intelligence",
    "Complaints Intelligence",
    "Refund Decision Engine"
])

with tab1:
    from module1_reviews import show_module1
    show_module1()

with tab2:
    from module2_complaints import show_module2
    show_module2()

with tab3:
    from module3_refund import show_module3
    show_module3()
import streamlit as st

st.set_page_config(
    page_title="FnB AI Intelligence Platform | V2",
    page_icon="assets/logo.png" if False else "🍽️",
    layout="wide",
    initial_sidebar_state="expanded"
)

# ── SIDEBAR ──
with st.sidebar:
    st.title("FnB AI Platform")
    st.caption("Built by Testriq QA Lab")
    st.divider()

    st.subheader("About")
    st.write("""
    This platform uses Large Language Models to automate 
    FnB operations intelligence — from customer review 
    analysis to AI-powered refund decisions.
    """)

    st.divider()

    st.subheader("Modules")
    st.markdown("""
    **Module 1 — Reviews & NPS**
    Analyze customer reviews, calculate NPS score, 
    identify low rated items and weekly trends.
    
    **Module 2 — Complaints Intelligence**
    Categorize complaints, assign to responsible teams, 
    and get AI urgency analysis.
    
    **Module 3 — Refund Decision Engine**
    AI reads complaints and customer evidence to 
    recommend fair refund decisions instantly.
    """)

    st.divider()

    st.subheader("How to Use")
    st.markdown("""
    1. Select a module from the tabs above
    2. Choose Single or Bulk mode
    3. Upload your Excel file or paste text
    4. Click Analyze to get AI results
    5. Download results as Excel
    """)

    st.divider()
    st.caption("Powered by Groq + Llama 4 Scout (Vision) + Llama 3.3 70B")
    st.caption("Version 2.0 | Testriq QA Lab")
    st.divider()
    st.caption("🔍 V2 changes: Real image verification via Llama 4 Scout · Deterministic refund policy layer · Latency tracking")

# ── MAIN HEADER ──
st.title("FnB AI Intelligence Platform")
st.write(
    "AI powered operations intelligence for FnB brands — "
    "analyze reviews, manage complaints, and make smarter refund decisions."
)
st.divider()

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
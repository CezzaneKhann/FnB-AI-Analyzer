"""
module3_refund.py — F&B AI Analyzer V2
Refund Decision Engine (upgraded)

V2 Pipeline (per complaint):
  1. VISION  : Llama 4 Scout (Groq) reads actual image content → evidence verdict
  2. POLICY  : Deterministic rule table → refund tier + amount (no LLM required)
  3. LLM     : Llama 3.3 70B → reasoning text + suggested reply only
  4. LATENCY : End-to-end milliseconds logged per call

Critical bugs fixed vs V1:
  ✅ Image verification is now real (vision model reads the image, not a text flag)
  ✅ Refund tier is now deterministic (same category + evidence → always same outcome)
  ✅ Escalation keywords trigger human review, not auto-refund
"""

import time
import json
import io
import os

import streamlit as st
import pandas as pd
import plotly.express as px
from groq import Groq
from dotenv import load_dotenv

from vision_verifier import verify_image
from refund_policy import get_refund_decision, list_policy_table

load_dotenv()
client = Groq(api_key=os.getenv("GROQ_API_KEY"))

# ─── Category normaliser (unchanged from V1) ──────────────────────────────────
def clean_category(category: str) -> str:
    cat = str(category).strip().upper()
    if any(x in cat for x in ["QUALITY", "CONTAMIN", "BURNT", "STALE", "COLD", "UNCOOKED"]):
        return "Quality Issues"
    elif any(x in cat for x in ["MISSING", "WRONG"]):
        return "Missing / Wrong Items"
    elif any(x in cat for x in ["PACKAGING", "SPILLAGE", "SPILL"]):
        return "Packaging / Spillage Issues"
    elif "QUANTITY" in cat:
        return "Quantity Issues"
    elif any(x in cat for x in ["DELAY", "LATE"]):
        return "Order Delayed"
    elif "STOCK" in cat:
        return "Out of Stock"
    else:
        return "Other"


# ─── V2 Core Analysis Function ────────────────────────────────────────────────
def analyze_refund_v2(
    complaint_text: str,
    category: str,
    item_names: str,
    refund_demanded: float,
    image_url: str | None = None,
) -> dict:
    """
    Full V2 pipeline:  vision → policy → LLM (reasoning only) → result
    Returns a unified dict with all decision fields + latency_ms.
    """
    t0 = time.perf_counter()

    # ── Step 1: Vision verification ───────────────────────────────────────────
    vision = verify_image(image_url, complaint_text)
    evidence_verdict  = vision["verdict"]
    evidence_quality  = vision["evidence_quality"]
    vision_reasoning  = vision["vision_reasoning"]

    t1 = time.perf_counter()

    # ── Step 2: Deterministic policy lookup ───────────────────────────────────
    policy = get_refund_decision(
        category=category,
        evidence_verdict=evidence_verdict,
        refund_demanded=refund_demanded,
        complaint_text=complaint_text,
    )
    refund_tier    = policy["refund_tier"]
    refund_amount  = policy["refund_amount"]
    pct_applied    = policy["percentage_applied"]
    policy_key     = policy["policy_key"]
    escalate       = policy["escalate"]
    escalation_reason = policy["escalation_reason"]

    # ── Step 3: LLM — reasoning + suggested reply ONLY ───────────────────────
    # The tier is already decided; we only ask the LLM to explain and reply.
    if escalate:
        reasoning = f"Escalated to human review. {escalation_reason}"
        suggested_reply = (
            "Thank you for contacting us. Your complaint has been flagged for review "
            "by our team. A representative will reach you within 24 hours."
        )
        llm_confidence = "N/A"
    else:
        llm_prompt = f"""You are a senior FnB operations manager writing the explanation for a refund decision that has ALREADY been made by our policy engine.

Complaint: "{complaint_text}"
Category: {category}
Items: {item_names}
Refund Demanded: ₹{refund_demanded}
Image Evidence: {vision_reasoning}
Decision Already Made: {refund_tier} — ₹{refund_amount} ({pct_applied}% of demanded amount)
Policy Rule Applied: {policy_key}

Your task:
1. Write a 2–3 sentence reasoning that explains WHY this decision was reached, referencing the evidence and category.
2. Write a professional, empathetic reply to send to the customer (max 3 sentences).
3. Rate your confidence in the evidence assessment: "High", "Medium", or "Low"

Return ONLY this JSON (no extra text):
{{
    "reasoning": "...",
    "suggested_reply": "...",
    "confidence": "High" | "Medium" | "Low"
}}"""

        try:
            llm_resp = client.chat.completions.create(
                model="llama-3.3-70b-versatile",
                messages=[{"role": "user", "content": llm_prompt}],
                temperature=0,
                max_tokens=512,
            )
            raw = llm_resp.choices[0].message.content.strip()
            if raw.startswith("```"):
                raw = raw.split("```")[1]
                if raw.startswith("json"):
                    raw = raw[4:]
                raw = raw.strip()
            llm_data = json.loads(raw)
            reasoning       = llm_data.get("reasoning", "See policy decision above.")
            suggested_reply = llm_data.get("suggested_reply", "We have reviewed your complaint and processed your refund accordingly.")
            llm_confidence  = llm_data.get("confidence", "Medium")
        except Exception:
            reasoning       = f"Policy applied: {policy_key}. Decision is based on complaint category and evidence quality."
            suggested_reply = "Thank you for reaching out. Your complaint has been reviewed and a decision has been made as per our refund policy."
            llm_confidence  = "Medium"

    t2 = time.perf_counter()

    return {
        # Vision layer output
        "vision_verdict":       evidence_verdict,
        "evidence_quality":     evidence_quality,
        "vision_reasoning":     vision_reasoning,

        # Policy layer output (deterministic)
        "refund_decision":      refund_tier,
        "refund_amount":        refund_amount,
        "percentage_applied":   pct_applied,
        "policy_applied":       policy_key,
        "escalate":             escalate,
        "escalation_reason":    escalation_reason,

        # LLM layer output (reasoning only)
        "confidence":           llm_confidence,
        "reasoning":            reasoning,
        "suggested_reply":      suggested_reply,

        # Latency breakdown
        "latency_vision_ms":    round((t1 - t0) * 1000),
        "latency_llm_ms":       round((t2 - t1) * 1000),
        "latency_total_ms":     round((t2 - t0) * 1000),
    }


# ─── Verdict badge styling ────────────────────────────────────────────────────
_VERDICT_STYLE = {
    "SUPPORTS_COMPLAINT": ("✅", "green",  "Image supports the complaint"),
    "IRRELEVANT":         ("🚫", "red",    "Image is unrelated to the complaint"),
    "UNCLEAR":            ("⚠️", "orange", "Image is ambiguous / low quality"),
    "NO_IMAGE":           ("📷", "grey",   "No image provided"),
    "UNVERIFIABLE":       ("❓", "grey",   "Image could not be accessed"),
}

_TIER_STYLE = {
    "Full Refund":    "🟢",
    "Partial Refund": "🟡",
    "No Refund":      "🔴",
    "Escalate":       "🔵",
}


# ─── Streamlit Page ───────────────────────────────────────────────────────────
def show_module3():
    st.header("AI Refund Decision Engine")
    st.caption("V2 — Vision-verified · Policy-driven · Explainable")

    st.divider()

    mode = st.radio(
        "Choose Mode",
        ["Single Complaint", "Bulk File Analysis"],
        horizontal=True,
        key="refund_mode_v2",
    )


    # ── SINGLE COMPLAINT ──────────────────────────────────────────────────────
    if mode == "Single Complaint":
        st.subheader("Single Complaint Decision")

        complaint_text = st.text_area(
            "Customer Complaint",
            placeholder="e.g. My order arrived completely cold and the packaging was broken.",
            height=150,
            key="refund_complaint_v2",
        )

        col1, col2 = st.columns(2)
        with col1:
            category = st.selectbox(
                "Complaint Category",
                ["Quality Issues", "Missing / Wrong Items", "Packaging / Spillage Issues",
                 "Quantity Issues", "Order Delayed", "Out of Stock", "Other"],
                key="refund_category_v2",
            )
            refund_demanded = st.number_input(
                "Refund Demanded by Customer (₹)",
                min_value=0, value=500, step=50,
                key="refund_amount_v2",
            )
        with col2:
            item_names = st.text_input(
                "Items Involved",
                placeholder="e.g. Chicken Burger, Fries",
                key="refund_items_v2",
            )
            image_url = st.text_input(
                "Customer Image URL (if available)",
                placeholder="https://...",
                key="refund_image_v2",
            )

        if image_url and str(image_url).startswith("http"):
            try:
                st.image(image_url, caption="Customer Evidence", width=300)
            except Exception:
                st.warning("Could not preview image in browser.")

        if st.button("Get Refund Decision", type="primary", key="single_refund_btn_v2"):
            if not complaint_text.strip():
                st.warning("Please enter a complaint first.")
            else:
                with st.spinner("Step 1 of 3: Verifying image evidence with Llama 4 Scout..."):
                    result = analyze_refund_v2(
                        complaint_text, category, item_names, refund_demanded, image_url
                    )

                # ── Vision badge ──────────────────────────────────────────────
                verdict = result["vision_verdict"]
                emoji, color, label = _VERDICT_STYLE.get(verdict, ("❓", "grey", verdict))
                tier_emoji = _TIER_STYLE.get(result["refund_decision"], "")

                st.success("Decision Ready")

                # Main metrics
                c1, c2, c3, c4 = st.columns(4)
                c1.metric("Refund Tier", f"{tier_emoji} {result['refund_decision']}")
                c2.metric("Recommended Amount", f"₹ {result['refund_amount']:,}")
                c3.metric("AI Confidence", result["confidence"])
                c4.metric("Total Latency", f"{result['latency_total_ms']} ms")

                savings = refund_demanded - result["refund_amount"]
                if savings > 0 and not result["escalate"]:
                    st.info(f"Savings vs full auto-refund: ₹ {savings:,}")

                # Main Metrics in Cards
                st.markdown(f"""
                <div class="glass-card">
                    <div style="display: flex; justify-content: space-between; align-items: center;">
                        <div>
                            <div style="color: #64748b; font-size: 0.8rem; text-transform: uppercase;">Refund Tier</div>
                            <div style="font-size: 1.8rem; font-weight: 800;">{tier_emoji} {result['refund_decision']}</div>
                        </div>
                        <div>
                            <div style="color: #64748b; font-size: 0.8rem; text-transform: uppercase;">Recommended</div>
                            <div style="font-size: 1.8rem; font-weight: 800; color: #00CC96;">₹{result['refund_amount']:,}</div>
                        </div>
                        <div>
                            <div style="color: #64748b; font-size: 0.8rem; text-transform: uppercase;">Confidence</div>
                            <div style="font-size: 1.8rem; font-weight: 800;">{result['confidence']}</div>
                        </div>
                    </div>
                </div>
                """, unsafe_allow_html=True)

                # Reasoning and Reply
                col_r1, col_r2 = st.columns(2)
                with col_r1:
                    st.markdown("<div class='glass-card' style='height: 100%;'>", unsafe_allow_html=True)
                    st.subheader("🤖 AI Reasoning")
                    st.write(result["reasoning"])
                    st.markdown("</div>", unsafe_allow_html=True)
                
                with col_r2:
                    st.markdown("<div class='glass-card' style='height: 100%;'>", unsafe_allow_html=True)
                    st.subheader("✍️ Suggested Reply")
                    st.write(result["suggested_reply"])
                    st.markdown("</div>", unsafe_allow_html=True)

                # Internal Technical Trace (Hidden by default)
                with st.expander("🛠️ Internal Technical Trace (Audit Log)"):
                    st.info(f"Policy Rule Applied: `{result['policy_applied']}`")
                    
                    tc1, tc2 = st.columns(2)
                    with tc1:
                        st.markdown("**Vision Analysis (Llama 4 Scout)**")
                        st.markdown(f"Verdict: `{verdict}`")
                        st.write(result["vision_reasoning"])
                    
                    with tc2:
                         st.markdown("**Performance Metrics**")
                         st.write(f"Vision Latency: `{result['latency_vision_ms']} ms`")
                         st.write(f"LLM Latency: `{result['latency_llm_ms']} ms`")
                         st.write(f"Total Latency: `{result['latency_total_ms']} ms`")
                    
                    if result["escalate"]:
                        st.error(f"ESCALATION TRIGGERED: {result['escalation_reason']}")

                    savings = refund_demanded - result["refund_amount"]
                    if savings > 0 and not result["escalate"]:
                        st.success(f"Efficiency Gain: ₹{savings:,} saved vs automated full refund.")

        return

    # ── BULK FILE ANALYSIS ────────────────────────────────────────────────────
    st.subheader("Bulk Complaint Analysis")
    st.write("Upload your complaints file and get AI refund decisions for all complaints at once.")

    uploaded_file = st.file_uploader(
        "Upload Complaints Excel File",
        type=["xlsx"],
        key="refund_uploader_v2",
    )

    if uploaded_file is not None:
        df_raw = pd.read_excel(uploaded_file)
        st.success(f"Loaded {len(df_raw):,} complaints!")

        with st.expander("Map Your Columns", expanded=True):
            all_cols = ["-- Select --"] + df_raw.columns.tolist()
            col1, col2 = st.columns(2)
            with col1:
                map_complaint = st.selectbox(
                    "Complaint Text Column", all_cols,
                    index=all_cols.index("Complaint") if "Complaint" in all_cols else 0,
                    key="rmap_complaint",
                )
                map_category = st.selectbox(
                    "Category Column", all_cols,
                    index=all_cols.index("Complaint_Category") if "Complaint_Category" in all_cols else 0,
                    key="rmap_category",
                )
                map_item = st.selectbox(
                    "Items Column", all_cols,
                    index=all_cols.index("complaint_item_names") if "complaint_item_names" in all_cols else 0,
                    key="rmap_item",
                )
            with col2:
                map_refund = st.selectbox(
                    "Refund Amount Column", all_cols,
                    index=all_cols.index("requested_refund_amount") if "requested_refund_amount" in all_cols else 0,
                    key="rmap_refund",
                )
                map_image = st.selectbox(
                    "Image URL Column (optional)", all_cols,
                    index=all_cols.index("Complaint_Media") if "Complaint_Media" in all_cols else 0,
                    key="rmap_image",
                )

            if st.button("Confirm Mapping", key="confirm_bulk_mapping_v2"):
                df_mapped = df_raw.rename(columns={
                    map_complaint: "Complaint",
                    map_category:  "Complaint_Category",
                    map_item:      "complaint_item_names",
                    map_refund:    "requested_refund_amount",
                    map_image:     "Complaint_Media",
                })
                df_mapped["Complaint_Category"] = df_mapped["Complaint_Category"].apply(clean_category)
                st.session_state["refund_df_v2"] = df_mapped
                st.success("Mapping confirmed and categories cleaned!")

    if "refund_df_v2" in st.session_state:
        df = st.session_state["refund_df_v2"]

        st.subheader("Overview")
        c1, c2, c3 = st.columns(3)
        c1.metric("Total Complaints", len(df))
        c2.metric("Total Refund Demanded", f"₹ {df['requested_refund_amount'].sum():,.0f}")
        c3.metric("With Image Evidence", df["Complaint_Media"].notna().sum())

        cat_counts = df["Complaint_Category"].value_counts().reset_index()
        cat_counts.columns = ["Category", "Count"]
        fig = px.pie(values=cat_counts["Count"], names=cat_counts["Category"],
                     title="Complaints by Category")
        st.plotly_chart(fig, use_container_width=True)

        st.subheader("Run AI Refund Decisions (V2)")
        max_rows = st.slider(
            "How many complaints to analyse?",
            min_value=5, max_value=min(50, len(df)), value=20, step=5,
            key="refund_slider_v2",
        )

        if st.button("Run AI Analysis (V2)", type="primary", key="run_refund_v2"):
            sample = df.head(max_rows).copy()
            results = []
            progress = st.progress(0)
            status_text = st.empty()

            for i, (_, row) in enumerate(sample.iterrows()):
                status_text.text(
                    f"Analysing complaint {i + 1} of {max_rows} "
                    f"(vision + policy + LLM)..."
                )
                img = str(row.get("Complaint_Media", ""))
                analysis = analyze_refund_v2(
                    str(row["Complaint"]),
                    str(row["Complaint_Category"]),
                    str(row["complaint_item_names"]),
                    float(row["requested_refund_amount"]),
                    img if img.startswith("http") else None,
                )
                results.append({
                    "Complaint":               row["Complaint"],
                    "Category":                row["Complaint_Category"],
                    "Refund Demanded (₹)":     row["requested_refund_amount"],
                    "Image":                   "Yes" if img.startswith("http") else "No",
                    "Vision Verdict":          analysis["vision_verdict"],
                    "Policy Applied":          analysis["policy_applied"],
                    "AI Decision":             analysis["refund_decision"],
                    "AI Amount (₹)":           analysis["refund_amount"],
                    "% of Demanded":           f"{analysis['percentage_applied']}%",
                    "Escalated":               "Yes" if analysis["escalate"] else "No",
                    "Confidence":              analysis["confidence"],
                    "Total Latency (ms)":      analysis["latency_total_ms"],
                    "Reasoning":               analysis["reasoning"],
                    "Suggested Reply":         analysis["suggested_reply"],
                })
                progress.progress((i + 1) / max_rows)

            status_text.text("Analysis complete!")
            results_df = pd.DataFrame(results)
            st.session_state["refund_results_v2"] = results_df

        if "refund_results_v2" in st.session_state:
            results_df = st.session_state["refund_results_v2"]

            st.subheader("Results Summary")
            dc = results_df["AI Decision"].value_counts()
            c1, c2, c3, c4, c5 = st.columns(5)
            c1.metric("Full Refund",    dc.get("Full Refund", 0))
            c2.metric("Partial Refund", dc.get("Partial Refund", 0))
            c3.metric("No Refund",      dc.get("No Refund", 0))
            c4.metric("Escalated",      dc.get("Escalate", 0))
            savings = results_df["Refund Demanded (₹)"].sum() - results_df["AI Amount (₹)"].sum()
            c5.metric("Total Savings",  f"₹ {savings:,.0f}")

            st.info(f"⚡ Average end-to-end latency: **{avg_latency:.0f} ms** per complaint")

            # Vision verdict breakdown
            vc = results_df["Vision Verdict"].value_counts().reset_index()
            vc.columns = ["Verdict", "Count"]
            fig_v = px.bar(vc, x="Verdict", y="Count", title="Image Evidence Verdicts (Llama 4 Scout)",
                           color="Verdict",
                           color_discrete_map={
                               "SUPPORTS_COMPLAINT": "#00CC96",
                               "IRRELEVANT":         "#EF553B",
                               "UNCLEAR":            "#FFA15A",
                               "NO_IMAGE":           "#636EFA",
                               "UNVERIFIABLE":       "#AB63FA",
                           })
            st.plotly_chart(fig_v, use_container_width=True)

            fig2 = px.pie(
                values=dc.values, names=dc.index,
                title="AI Refund Decision Breakdown",
                color_discrete_map={
                    "Full Refund":    "#EF553B",
                    "Partial Refund": "#FFA15A",
                    "No Refund":      "#00CC96",
                    "Escalate":       "#636EFA",
                },
            )
            st.plotly_chart(fig2, use_container_width=True)

            st.subheader("Detailed Results")
            st.dataframe(results_df, use_container_width=True)

            output = io.BytesIO()
            with pd.ExcelWriter(output, engine="openpyxl") as writer:
                results_df.to_excel(writer, index=False, sheet_name="Refund Decisions V2")
            st.download_button(
                label="Download Refund Decisions Excel (V2)",
                data=output.getvalue(),
                file_name="refund_decisions_v2.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
import streamlit as st
import pandas as pd
import plotly.express as px
from groq import Groq
from dotenv import load_dotenv
import os
import io
import json
import requests

load_dotenv()
client = Groq(api_key=os.getenv("GROQ_API_KEY"))

def clean_category(category):
    category = str(category).strip().upper()
    if any(x in category for x in ['QUALITY', 'CONTAMIN', 'BURNT', 'STALE', 'COLD', 'UNCOOKED']):
        return 'Quality Issues'
    elif any(x in category for x in ['MISSING', 'WRONG']):
        return 'Missing / Wrong Items'
    elif any(x in category for x in ['PACKAGING', 'SPILLAGE', 'SPILL']):
        return 'Packaging / Spillage Issues'
    elif any(x in category for x in ['QUANTITY']):
        return 'Quantity Issues'
    elif any(x in category for x in ['DELAY', 'LATE']):
        return 'Order Delayed'
    elif any(x in category for x in ['STOCK']):
        return 'Out of Stock'
    else:
        return 'Other'

def analyze_refund(complaint_text, category, item_names,
                   refund_demanded, image_url=None):
    image_context = ""
    if image_url and str(image_url).startswith('http'):
        image_context = "Customer has provided an image as evidence."
    else:
        image_context = "No image provided by customer."

    prompt = f"""You are a senior FnB operations manager making refund decisions.
Analyze this complaint carefully and make a fair refund decision.

Complaint: "{complaint_text}"
Category: {category}
Items Involved: {item_names}
Refund Demanded by Customer: Rs {refund_demanded}
Image Evidence: {image_context}

Return ONLY this JSON with no other text:
{{
    "refund_decision": "Full Refund" or "Partial Refund" or "No Refund",
    "refund_amount": number between 0 and {refund_demanded},
    "confidence": "High" or "Medium" or "Low",
    "reasoning": "2-3 sentence explanation of the decision",
    "evidence_assessment": "one line assessment of complaint credibility",
    "suggested_reply": "professional reply to send to customer under 3 sentences"
}}

Decision rules:
- Full Refund: Contaminated food, foreign object, completely wrong order, food safety risk
- Partial Refund: Cold food, packaging issue, minor quality issue, partially missing items
- No Refund: Subjective taste complaint, delivery delay by platform, no credible evidence
Always be fair but protect the restaurant from fraudulent claims."""

    response = client.chat.completions.create(
        model="llama-3.3-70b-versatile",
        messages=[{"role": "user", "content": prompt}],
        temperature=0
    )
    try:
        result = json.loads(response.choices[0].message.content)
        return result
    except:
        return {
            "refund_decision": "Partial Refund",
            "refund_amount": round(refund_demanded * 0.5),
            "confidence": "Low",
            "reasoning": "Could not fully analyze. Manual review recommended.",
            "evidence_assessment": "Unable to assess automatically.",
            "suggested_reply": "Thank you for reaching out. We are reviewing your complaint and will respond shortly."
        }

def show_module3():
    st.header("AI Refund Decision Engine")
    st.write("AI analyzes customer complaints and recommends fair refund decisions.")

    mode = st.radio(
        "Choose Mode",
        ["Single Complaint", "Bulk File Analysis"],
        horizontal=True,
        key="refund_mode"
    )

    # ════════════════════════════════════
    # SINGLE COMPLAINT MODE
    # ════════════════════════════════════
    if mode == "Single Complaint":
        st.subheader("Single Complaint Decision")

        complaint_text = st.text_area(
            "Customer Complaint",
            placeholder="e.g. My order arrived completely cold and the packaging was broken.",
            height=150,
            key="refund_complaint"
        )

        col1, col2 = st.columns(2)
        with col1:
            category = st.selectbox(
                "Complaint Category",
                ["Quality Issues", "Missing / Wrong Items",
                 "Packaging / Spillage Issues",
                 "Quantity Issues", "Order Delayed"],
                key="refund_category"
            )
            refund_demanded = st.number_input(
                "Refund Demanded by Customer (Rs)",
                min_value=0, value=500, step=50,
                key="refund_amount_input"
            )
        with col2:
            item_names = st.text_input(
                "Items Involved",
                placeholder="e.g. Chicken Burger, Fries",
                key="refund_items"
            )
            image_url = st.text_input(
                "Customer Image URL (if available)",
                placeholder="https://...",
                key="refund_image_url"
            )

        if image_url and str(image_url).startswith('http'):
            try:
                st.image(image_url, caption="Customer Evidence", width=300)
            except:
                st.warning("Could not preview image.")

        if st.button("Get Refund Decision", type="primary", key="single_refund_btn"):
            if complaint_text.strip() == "":
                st.warning("Please enter a complaint first.")
            else:
                with st.spinner("Analyzing complaint..."):
                    result = analyze_refund(
                        complaint_text, category,
                        item_names, refund_demanded, image_url
                    )

                st.success("Decision Ready")
                col1, col2, col3 = st.columns(3)
                col1.metric("Refund Decision", result['refund_decision'])
                col2.metric("Recommended Amount", f"Rs {result['refund_amount']:,}")
                col3.metric("AI Confidence", result['confidence'])

                savings = refund_demanded - result['refund_amount']
                if savings > 0:
                    st.info(f"Saving vs full auto-refund: Rs {savings:,}")

                st.subheader("AI Reasoning")
                st.write(result['reasoning'])
                st.subheader("Evidence Assessment")
                st.write(result['evidence_assessment'])
                st.subheader("Suggested Reply to Customer")
                st.write(result['suggested_reply'])
        return

    # ════════════════════════════════════
    # BULK FILE ANALYSIS MODE
    # ════════════════════════════════════
    st.subheader("Bulk Complaint Analysis")
    st.write("Upload your complaints file and get AI refund decisions for all complaints at once.")

    uploaded_file = st.file_uploader(
        "Upload Complaints Excel File",
        type=["xlsx"],
        key="refund_uploader"
    )

    if uploaded_file is not None:
        df_raw = pd.read_excel(uploaded_file)
        st.success(f"Loaded {len(df_raw):,} complaints!")

        with st.expander("Map Your Columns", expanded=True):
            all_cols = ['-- Select --'] + df_raw.columns.tolist()
            col1, col2 = st.columns(2)
            with col1:
                map_complaint = st.selectbox("Complaint Text Column", all_cols,
                    index=all_cols.index('Complaint') if 'Complaint' in all_cols else 0)
                map_category = st.selectbox("Category Column", all_cols,
                    index=all_cols.index('Complaint_Category') if 'Complaint_Category' in all_cols else 0)
                map_item = st.selectbox("Items Column", all_cols,
                    index=all_cols.index('complaint_item_names') if 'complaint_item_names' in all_cols else 0)
            with col2:
                map_refund = st.selectbox("Refund Amount Column", all_cols,
                    index=all_cols.index('requested_refund_amount') if 'requested_refund_amount' in all_cols else 0)
                map_image = st.selectbox("Image URL Column (optional)", all_cols,
                    index=all_cols.index('Complaint_Media') if 'Complaint_Media' in all_cols else 0)

            if st.button("Confirm Mapping", key="confirm_refund_mapping"):
                df_mapped = df_raw.rename(columns={
                    map_complaint: 'Complaint',
                    map_category: 'Complaint_Category',
                    map_item: 'complaint_item_names',
                    map_refund: 'requested_refund_amount',
                    map_image: 'Complaint_Media'
                })
                df_mapped['Complaint_Category'] = df_mapped['Complaint_Category'].apply(clean_category)
                st.session_state['refund_df'] = df_mapped
                st.success("Mapping confirmed and categories cleaned!")

    if 'refund_df' in st.session_state:
        df = st.session_state['refund_df']

        st.subheader("Overview")
        col1, col2, col3 = st.columns(3)
        col1.metric("Total Complaints", len(df))
        col2.metric("Total Refund Demanded", f"Rs {df['requested_refund_amount'].sum():,.0f}")
        col3.metric("With Image Evidence", df['Complaint_Media'].notna().sum())

        cat_counts = df['Complaint_Category'].value_counts().reset_index()
        cat_counts.columns = ['Category', 'Count']
        fig = px.pie(
            values=cat_counts['Count'],
            names=cat_counts['Category'],
            title='Complaints by Category'
        )
        st.plotly_chart(fig, use_container_width=True)

        st.subheader("Run AI Refund Decisions")
        max_rows = st.slider(
            "How many complaints to analyze?",
            min_value=5,
            max_value=min(50, len(df)),
            value=20,
            step=5,
            key="refund_slider"
        )

        if st.button("Run AI Analysis", type="primary", key="run_refund_ai"):
            sample = df.head(max_rows).copy()
            results = []
            progress = st.progress(0)
            status_text = st.empty()

            for i, (idx, row) in enumerate(sample.iterrows()):
                status_text.text(f"Analyzing complaint {i+1} of {max_rows}...")
                analysis = analyze_refund(
                    str(row['Complaint']),
                    str(row['Complaint_Category']),
                    str(row['complaint_item_names']),
                    row['requested_refund_amount'],
                    str(row.get('Complaint_Media', ''))
                )
                results.append({
                    'Complaint': row['Complaint'],
                    'Category': row['Complaint_Category'],
                    'Items': row['complaint_item_names'].split('|')[-1].strip() if '|' in str(row['complaint_item_names']) else row['complaint_item_names'],
                    'Refund Demanded (Rs)': row['requested_refund_amount'],
                    'Has Image': 'Yes' if str(row.get('Complaint_Media', '')).startswith('http') else 'No',
                    'AI Decision': analysis['refund_decision'],
                    'AI Recommended Amount (Rs)': analysis['refund_amount'],
                    'Confidence': analysis['confidence'],
                    'Reasoning': analysis['reasoning'],
                    'Suggested Reply': analysis['suggested_reply']
                })
                progress.progress((i + 1) / max_rows)

            status_text.text("Analysis complete!")
            results_df = pd.DataFrame(results)
            st.session_state['refund_results'] = results_df

        if 'refund_results' in st.session_state:
            results_df = st.session_state['refund_results']

            st.subheader("Results Summary")
            col1, col2, col3, col4 = st.columns(4)
            decision_counts = results_df['AI Decision'].value_counts()
            col1.metric("Full Refund", decision_counts.get('Full Refund', 0))
            col2.metric("Partial Refund", decision_counts.get('Partial Refund', 0))
            col3.metric("No Refund", decision_counts.get('No Refund', 0))
            savings = results_df['Refund Demanded (Rs)'].sum() - results_df['AI Recommended Amount (Rs)'].sum()
            col4.metric("Total Savings", f"Rs {savings:,.0f}")

            fig2 = px.pie(
                values=decision_counts.values,
                names=decision_counts.index,
                title='AI Refund Decision Breakdown',
                color_discrete_map={
                    'Full Refund': '#EF553B',
                    'Partial Refund': '#FFA15A',
                    'No Refund': '#00CC96'
                }
            )
            st.plotly_chart(fig2, use_container_width=True)

            st.subheader("Detailed Results")
            st.dataframe(results_df, use_container_width=True)

            output = io.BytesIO()
            with pd.ExcelWriter(output, engine='openpyxl') as writer:
                results_df.to_excel(writer, index=False, sheet_name='Refund Decisions')
            st.download_button(
                label="Download Refund Decisions Excel",
                data=output.getvalue(),
                file_name="refund_decisions.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            )
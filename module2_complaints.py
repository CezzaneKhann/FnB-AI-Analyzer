import streamlit as st
import pandas as pd
import plotly.express as px
from groq import Groq
from dotenv import load_dotenv
import os
import io
import json

load_dotenv()
client = Groq(api_key=os.getenv("GROQ_API_KEY"))

def analyze_complaint(complaint_text, category, item_names, refund_amount):
    prompt = f"""You are an FnB operations analyst. Analyze this customer complaint.

Complaint: "{complaint_text}"
Category: {category}
Items Involved: {item_names}
Refund Demanded: Rs {refund_amount}

Return ONLY this JSON with no other text:
{{
    "urgency": "Critical" or "Moderate" or "Low",
    "responsible_team": one of ["Kitchen Team", "FOH Team", "Delivery Team", "Management"],
    "action_required": "one line specific action the responsible team should take",
    "escalate_to_management": "Yes" or "No",
    "summary": "one line summary"
}}

Rules:
- Kitchen Team: Quality Issues, Taste Issues, Quantity Issues, Contamination
- FOH Team: Missing Items, Wrong Items, Packaging Issues
- Delivery Team: Order Delayed, Spillage during delivery
- Management: Any Critical urgency, repeated issues, high refund amount above 1000
- Critical: food safety, contamination, foreign object, severe quality failure
- Moderate: missing item, wrong item, packaging issue, cold food
- Low: minor delay, slight quantity issue"""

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
            "urgency": "Moderate",
            "responsible_team": "FOH Team",
            "action_required": "Review complaint manually",
            "escalate_to_management": "No",
            "summary": complaint_text[:100]
        }

def show_module2():
    st.header("Complaints Intelligence")
    st.write("Upload your Complaints Excel file to get category breakdown, team escalation reports, and AI analysis.")

    # Mode selector
    mode = st.radio(
        "Choose Mode",
        ["Single Complaint Analysis", "Bulk File Analysis"],
        horizontal=True,
        key="complaints_mode"
    )

    # ════════════════════════════════════
    # SINGLE COMPLAINT MODE
    # ════════════════════════════════════
    if mode == "Single Complaint Analysis":
        st.subheader("Paste a Single Complaint")

        complaint_text = st.text_area(
            "Customer Complaint",
            placeholder="e.g. I received a burnt croissant and the coffee was completely cold. This is unacceptable.",
            height=150,
            key="single_complaint"
        )

        col1, col2 = st.columns(2)
        with col1:
            complaint_category = st.selectbox(
                "Complaint Category (if known)",
                ["Not Sure", "Quality Issues", "Missing/Wrong", 
                 "Packaging/Spillage Issues", "Quantity Issues", "Order delayed"]
            )
        with col2:
            refund_amount = st.number_input(
                "Refund Amount Demanded (Rs)",
                min_value=0,
                value=0,
                step=50
            )

        item_names = st.text_input(
            "Items Involved (optional)",
            placeholder="e.g. Croissant, Cappuccino"
        )

        if st.button("Analyze Complaint", type="primary", key="analyze_single_complaint"):
            if complaint_text.strip() == "":
                st.warning("Please paste a complaint first.")
            else:
                with st.spinner("Analyzing..."):
                    result = analyze_complaint(
                        complaint_text,
                        complaint_category,
                        item_names or "Not specified",
                        refund_amount
                    )

                st.success("Analysis Complete")

                col1, col2, col3 = st.columns(3)
                urgency_icon = {"Critical": "🔴", "Moderate": "🟡", "Low": "🟢"}
                col1.metric("Urgency", f"{urgency_icon.get(result['urgency'], '')} {result['urgency']}")
                col2.metric("Responsible Team", result['responsible_team'])
                col3.metric("Escalate to Management", result['escalate_to_management'])

                if result['escalate_to_management'] == "Yes":
                    st.error(f"Action Required: {result['action_required']}")
                else:
                    st.warning(f"Action Required: {result['action_required']}")

                st.write(f"**Summary:** {result['summary']}")
        return

    # ════════════════════════════════════
    # BULK FILE ANALYSIS MODE
    # ════════════════════════════════════
    st.write("Upload your Complaints Excel file.")

    uploaded_file = st.file_uploader(
        "Upload Complaints Excel File",
        type=["xlsx"],
        key="complaints_uploader"
    )

    if uploaded_file:
        df_raw = pd.read_excel(uploaded_file)
        st.success(f"Loaded {len(df_raw):,} complaints successfully!")

        # Column mapping
        with st.expander("Map Your Columns", expanded=True):
            all_cols = ['-- Select --'] + df_raw.columns.tolist()
            col1, col2 = st.columns(2)
            with col1:
                map_complaint = st.selectbox("Complaint Text Column", all_cols,
                    index=all_cols.index('Complaint') if 'Complaint' in all_cols else 0)
                map_category = st.selectbox("Category Column", all_cols,
                    index=all_cols.index('Complaint_Category') if 'Complaint_Category' in all_cols else 0)
                map_item = st.selectbox("Item Names Column", all_cols,
                    index=all_cols.index('complaint_item_names') if 'complaint_item_names' in all_cols else 0)
            with col2:
                map_refund = st.selectbox("Refund Amount Column", all_cols,
                    index=all_cols.index('requested_refund_amount') if 'requested_refund_amount' in all_cols else 0)
                map_brand = st.selectbox("Brand Column", all_cols,
                    index=all_cols.index('Brand_name') if 'Brand_name' in all_cols else 0)
                map_date = st.selectbox("Date Column", all_cols,
                    index=all_cols.index('complaint_created_at') if 'complaint_created_at' in all_cols else 0)

            if st.button("Confirm Column Mapping", key="confirm_complaints_mapping"):
                df = df_raw.rename(columns={
                    map_complaint: 'Complaint',
                    map_category: 'Complaint_Category',
                    map_item: 'complaint_item_names',
                    map_refund: 'requested_refund_amount',
                    map_brand: 'Brand_name',
                    map_date: 'complaint_created_at'
                })
                st.session_state['complaints_df'] = df
                st.success("Column mapping confirmed!")

    if 'complaints_df' in st.session_state:
        df = st.session_state['complaints_df']

        # ── SECTION 1: Overview Metrics ──
        st.subheader("Overview")
        col1, col2, col3, col4 = st.columns(4)
        col1.metric("Total Complaints", f"{len(df):,}")
        col2.metric("Total Refund Demanded", f"Rs {df['requested_refund_amount'].sum():,.0f}")
        col3.metric("Avg Refund Per Complaint", f"Rs {df['requested_refund_amount'].mean():,.0f}")
        col4.metric("Highest Refund", f"Rs {df['requested_refund_amount'].max():,.0f}")

        # ── SECTION 2: Category Breakdown ──
        st.subheader("Category Breakdown")
        cat_counts = df['Complaint_Category'].value_counts().reset_index()
        cat_counts.columns = ['Category', 'Count']

        col1, col2 = st.columns(2)
        with col1:
            fig1 = px.bar(
                cat_counts, x='Count', y='Category',
                orientation='h',
                title='Complaints by Category',
                color='Count',
                color_continuous_scale='Reds'
            )
            fig1.update_layout(yaxis={'categoryorder': 'total ascending'})
            st.plotly_chart(fig1, use_container_width=True)
        with col2:
            fig2 = px.pie(
                values=cat_counts['Count'],
                names=cat_counts['Category'],
                title='Category Distribution'
            )
            st.plotly_chart(fig2, use_container_width=True)

        # ── SECTION 3: Team Escalation Report ──
        st.subheader("Team Escalation Report")
        st.write("Each team sees only their relevant complaints.")

        team_mapping = {
            'Quality Issues': 'Kitchen Team',
            'Quantity Issues': 'Kitchen Team',
            'Missing/Wrong': 'FOH Team',
            'Packaging/Spillage Issues': 'FOH Team',
            'Order delayed': 'Delivery Team'
        }
        df['Responsible_Team'] = df['Complaint_Category'].map(team_mapping).fillna('Management')

        team_tab1, team_tab2, team_tab3 = st.tabs([
            "Kitchen Team", "FOH Team", "Delivery Team"
        ])

        with team_tab1:
            kitchen_df = df[df['Responsible_Team'] == 'Kitchen Team']
            st.metric("Kitchen Complaints", len(kitchen_df))
            if len(kitchen_df) > 0:
                # Most complained items
                items = kitchen_df['complaint_item_names'].dropna().apply(
                    lambda x: x.split('|')[-1].strip() if '|' in str(x) else str(x).strip()
                )
                item_counts = items.value_counts().head(10).reset_index()
                item_counts.columns = ['Item', 'Count']
                fig = px.bar(item_counts, x='Count', y='Item',
                    orientation='h', title='Most Complained Items - Kitchen',
                    color='Count', color_continuous_scale='Oranges')
                fig.update_layout(yaxis={'categoryorder': 'total ascending'})
                st.plotly_chart(fig, use_container_width=True)
                st.dataframe(kitchen_df[['Brand_name', 'Complaint_Category',
                    'Complaint', 'complaint_item_names',
                    'requested_refund_amount']].reset_index(drop=True),
                    use_container_width=True)

        with team_tab2:
            foh_df = df[df['Responsible_Team'] == 'FOH Team']
            st.metric("FOH Complaints", len(foh_df))
            if len(foh_df) > 0:
                items = foh_df['complaint_item_names'].dropna().apply(
                    lambda x: x.split('|')[-1].strip() if '|' in str(x) else str(x).strip()
                )
                item_counts = items.value_counts().head(10).reset_index()
                item_counts.columns = ['Item', 'Count']
                fig = px.bar(item_counts, x='Count', y='Item',
                    orientation='h', title='Most Complained Items - FOH',
                    color='Count', color_continuous_scale='Blues')
                fig.update_layout(yaxis={'categoryorder': 'total ascending'})
                st.plotly_chart(fig, use_container_width=True)
                st.dataframe(foh_df[['Brand_name', 'Complaint_Category',
                    'Complaint', 'complaint_item_names',
                    'requested_refund_amount']].reset_index(drop=True),
                    use_container_width=True)

        with team_tab3:
            delivery_df = df[df['Responsible_Team'] == 'Delivery Team']
            st.metric("Delivery Complaints", len(delivery_df))
            if len(delivery_df) > 0:
                st.dataframe(delivery_df[['Brand_name', 'Complaint_Category',
                    'Complaint', 'complaint_item_names',
                    'requested_refund_amount']].reset_index(drop=True),
                    use_container_width=True)

        # ── SECTION 4: Monthly Trend ──
        st.subheader("Monthly Complaint Trend")
        df['complaint_created_at'] = pd.to_datetime(
            df['complaint_created_at'], errors='coerce'
        )
        df['Month'] = df['complaint_created_at'].dt.to_period('M').astype(str)
        monthly = df.groupby(['Month', 'Complaint_Category']).size().reset_index(name='Count')
        fig3 = px.line(
            monthly, x='Month', y='Count',
            color='Complaint_Category',
            title='Monthly Complaint Trend by Category',
            markers=True
        )
        st.plotly_chart(fig3, use_container_width=True)

        # ── SECTION 5: Refund Analysis ──
        st.subheader("Refund Analysis by Category")
        refund_by_cat = df.groupby('Complaint_Category')['requested_refund_amount'].agg(
            ['sum', 'mean', 'count']
        ).round(0).reset_index()
        refund_by_cat.columns = ['Category', 'Total Refund (Rs)', 'Avg Refund (Rs)', 'Count']
        st.dataframe(refund_by_cat, use_container_width=True)

        # ── SECTION 6: AI Analysis ──
        st.subheader("AI Deep Analysis")
        st.write("Run AI analysis on complaints to get urgency, team assignment, and action items.")

        max_complaints = st.slider(
            "How many complaints to analyze?",
            min_value=10,
            max_value=min(100, len(df)),
            value=30,
            step=10,
            key="complaints_slider"
        )

        if st.button("Run AI Analysis", type="primary", key="run_complaints_ai"):
            sample = df.head(max_complaints).copy()
            results = []
            progress = st.progress(0)
            status = st.empty()

            for i, (idx, row) in enumerate(sample.iterrows()):
                status.text(f"Analyzing complaint {i+1} of {max_complaints}...")
                analysis = analyze_complaint(
                    str(row['Complaint']),
                    str(row['Complaint_Category']),
                    str(row['complaint_item_names']),
                    row['requested_refund_amount']
                )
                results.append({
                    'Brand': row['Brand_name'],
                    'Category': row['Complaint_Category'],
                    'Complaint': row['Complaint'],
                    'Items': row['complaint_item_names'],
                    'Refund Demanded': row['requested_refund_amount'],
                    'AI Urgency': analysis['urgency'],
                    'Responsible Team': analysis['responsible_team'],
                    'Action Required': analysis['action_required'],
                    'Escalate to Management': analysis['escalate_to_management'],
                    'Summary': analysis['summary']
                })
                progress.progress((i + 1) / max_complaints)

            status.text("Analysis complete!")
            results_df = pd.DataFrame(results)
            st.session_state['complaint_results'] = results_df

        if 'complaint_results' in st.session_state:
            results_df = st.session_state['complaint_results']

            col1, col2, col3 = st.columns(3)
            urgency_counts = results_df['AI Urgency'].value_counts()
            col1.metric("Critical", urgency_counts.get('Critical', 0))
            col2.metric("Moderate", urgency_counts.get('Moderate', 0))
            col3.metric("Low", urgency_counts.get('Low', 0))

            escalations = results_df[results_df['Escalate to Management'] == 'Yes']
            if len(escalations) > 0:
                st.error(f"{len(escalations)} complaints flagged for Management escalation")
                st.dataframe(escalations, use_container_width=True)

            st.subheader("Full AI Analysis Results")
            st.dataframe(results_df, use_container_width=True)

            # Download
            output = io.BytesIO()
            with pd.ExcelWriter(output, engine='openpyxl') as writer:
                results_df.to_excel(writer, index=False, sheet_name='Complaints AI Analysis')
            st.download_button(
                label="Download Full Analysis Excel",
                data=output.getvalue(),
                file_name="complaints_analysis_results.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            )
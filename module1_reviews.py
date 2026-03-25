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

def calculate_nps(ratings):
    total = len(ratings)
    promoters = len(ratings[ratings >= 4])
    detractors = len(ratings[ratings <= 2])
    nps = ((promoters - detractors) / total) * 100
    return round(nps, 1)

def analyze_review(review_text, rating):
    prompt = f"""Analyze this FnB customer review and return ONLY a JSON object.

Review: "{review_text}"
Star Rating: {rating}/5

Return exactly this JSON format with no other text:
{{
    "sentiment": "Positive" or "Neutral" or "Negative",
    "category": one of ["Quality Issue", "Taste Issue", "Quantity Issue", "Packaging Issue", "Delay Issue", "Missing Item", "Wrong Item", "General Feedback", "Compliment"],
    "urgency": "Critical" or "Moderate" or "Low",
    "summary": "one line summary of the review"
}}"""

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
            "sentiment": "Neutral",
            "category": "General Feedback", 
            "urgency": "Low",
            "summary": review_text[:100]
        }

def show_module1():
    st.header("Reviews & NPS Intelligence")

# MODE SELECTOR
    mode = st.radio(
        "Choose Mode",
        ["Single Review Analysis", "Bulk File Analysis"],
        horizontal=True
    )


    # SINGLE REVIEW MODE

    if mode == "✍️ Single Review Analysis":
        st.subheader("Paste a Single Review")
        st.write("Paste any customer review and get instant AI analysis — no file needed.")

        single_review = st.text_area(
            "Customer Review",
            placeholder="e.g. The food was cold and the packaging was broken. Very disappointing experience.",
            height=150
        )

        with st.expander("Add star rating (optional — improves accuracy)"):
            has_rating = st.checkbox("I have the star rating")
            single_rating = None
            if has_rating:
                single_rating = st.selectbox(
                    "Star Rating",
                    options=[1, 2, 3, 4, 5],
                    index=4
                )

        if st.button("Analyze Review", type="primary"):
            if single_review.strip() == "":
                st.warning("Please paste a review first.")
            else:
                with st.spinner("Analyzing..."):
                    # Build prompt based on whether rating is available
                    rating_context = f"Star Rating: {single_rating}/5" if single_rating else "Star Rating: Not provided — infer from text"

                    prompt = f"""You are an FnB operations analyst. Analyze this customer review.

Review: "{single_review}"
{rating_context}

Return ONLY this JSON with no other text:
{{
    "category": one of ["Quality Issue", "Taste Issue", "Quantity Issue", "Packaging Issue", "Delay Issue", "Missing Item", "Wrong Item", "Compliment", "General Feedback"],
    "urgency": "Critical" or "Moderate" or "Low",
    "escalate": "Yes" or "No",
    "escalate_to": one of ["Kitchen Team", "FOH Team", "Delivery Team", "Management", "No Escalation"],
    "reason": "one line explanation of why this urgency and escalation",
    "summary": "one line summary of the review"
}}

Rules for urgency:
- Critical: food safety issue, foreign object, severe illness, extremely rude staff
- Moderate: wrong item, missing item, packaging issue, cold food
- Low: minor delay, general feedback, compliment

Rules for escalation:
- Kitchen Team: Quality, Taste, Quantity issues
- FOH Team: Missing, Wrong items, Packaging
- Delivery Team: Delay issues
- Management: Critical urgency always goes to management
- No Escalation: Compliments and general positive feedback"""

                    response = client.chat.completions.create(
                        model="llama-3.3-70b-versatile",
                        messages=[{"role": "user", "content": prompt}],
                        temperature=0
                    )

                    try:
                        import json
                        result = json.loads(response.choices[0].message.content)
                    except:
                        result = {
                            "category": "General Feedback",
                            "urgency": "Low",
                            "escalate": "No",
                            "escalate_to": "No Escalation",
                            "reason": "Could not parse review",
                            "summary": single_review[:100]
                        }

                # Display results cleanly
                st.success("Analysis Complete")

                col1, col2, col3 = st.columns(3)

                urgency_color = {
                    "Critical": "🔴",
                    "Moderate": "🟡",
                    "Low": "🟢"
                }
                escalate_color = "🔴 YES" if result['escalate'] == "Yes" else "🟢 NO"

                col1.metric(
                    "Issue Category",
                    result['category']
                )
                col2.metric(
                    "Urgency Level",
                    f"{urgency_color.get(result['urgency'], '')} {result['urgency']}"
                )
                col3.metric(
                    "Escalate?",
                    escalate_color
                )

                if result['escalate'] == "Yes":
                    st.error(
                        f"Escalate to: **{result['escalate_to']}**\n\n"
                        f"Reason: {result['reason']}"
                    )
                else:
                    st.info(f"Reason: {result['reason']}")

                st.write(f"**Summary:** {result['summary']}")

                # Suggested reply
                with st.spinner("Generating suggested reply..."):
                    reply_prompt = f"""You are a professional FnB brand manager.
Write a short, empathetic, professional reply to this customer review.
Review: "{single_review}"
Category: {result['category']}
Keep it under 3 sentences. Be genuine, not robotic."""

                    reply_response = client.chat.completions.create(
                        model="llama-3.3-70b-versatile",
                        messages=[{"role": "user", "content": reply_prompt}],
                        temperature=0.7
                    )

                st.subheader("Suggested Reply to Customer")
                st.write(reply_response.choices[0].message.content)
        return


    # BULK FILE ANALYSIS MODE  

    st.write("Upload your Reviews Excel file to analyze customer sentiment, NPS score, and trends.")

    uploaded_file = st.file_uploader(
        "Upload Reviews Excel File",
        type=["xlsx"],
        key="reviews_uploader"
    )

    if uploaded_file:
        df_raw = pd.read_excel(uploaded_file)
        st.success(f"✅ File loaded — {len(df_raw):,} rows, {len(df_raw.columns)} columns detected")

        # ── COLUMN MAPPING ──
        with st.expander("⚙️ Map Your Columns (click to expand)", expanded=True):
            st.write("Tell us which columns in your file match each field:")
            all_cols = ['-- Select --'] + df_raw.columns.tolist()

            col1, col2 = st.columns(2)
            with col1:
                map_rating = st.selectbox("⭐ Rating Column", all_cols,
                    index=all_cols.index('Rating') if 'Rating' in all_cols else 0)
                map_review = st.selectbox("💬 Review/Text Column", all_cols,
                    index=all_cols.index('Review') if 'Review' in all_cols else 0)
                map_date = st.selectbox("📅 Date Column", all_cols,
                    index=all_cols.index('Review_date') if 'Review_date' in all_cols else 0)
            with col2:
                map_item = st.selectbox("🍽️ Item Names Column", all_cols,
                    index=all_cols.index('item_names') if 'item_names' in all_cols else 0)
                map_brand = st.selectbox("🏷️ Brand Column", all_cols,
                    index=all_cols.index('Brand_name') if 'Brand_name' in all_cols else 0)
                map_platform = st.selectbox("📱 Platform Column", all_cols,
                    index=all_cols.index('platform') if 'platform' in all_cols else 0)

            confirm_mapping = st.button("✅ Confirm Column Mapping")

        if confirm_mapping:
            if '-- Select --' in [map_rating, map_review, map_date]:
                st.error("Please map at least Rating, Review, and Date columns.")
            else:
                df = df_raw.rename(columns={
                    map_rating: 'Rating',
                    map_review: 'Review',
                    map_date: 'Review_date',
                    map_item: 'item_names',
                    map_brand: 'Brand_name',
                    map_platform: 'platform'
                })
                st.session_state['reviews_df'] = df
                st.success("✅ Column mapping confirmed! Scroll down to view analysis.")

    if uploaded_file:
        df = pd.read_excel(uploaded_file)
        
        # Basic validation
        required_cols = ['Rating', 'Review', 'Review_date', 'item_names', 'Brand_name']
        if not all(col in df.columns for col in required_cols):
            st.error("File missing required columns. Please upload the correct Reviews file.")
            return

        st.success(f"✅ Loaded {len(df):,} records successfully!")

        # ── SECTION 1: NPS Score ──
        st.subheader("🎯 NPS Score Overview")
        
        nps = calculate_nps(df['Rating'])
        total = len(df)
        promoters = len(df[df['Rating'] >= 4])
        detractors = len(df[df['Rating'] <= 2])
        passives = total - promoters - detractors

        col1, col2, col3, col4 = st.columns(4)
        col1.metric("NPS Score", f"{nps}")
        col2.metric("Promoters (4-5 ⭐)", f"{promoters:,}")
        col3.metric("Passives (3 ⭐)", f"{passives:,}")
        col4.metric("Detractors (1-2 ⭐)", f"{detractors:,}")

        # Rating distribution chart
        rating_counts = df['Rating'].value_counts().sort_index().reset_index()
        rating_counts.columns = ['Rating', 'Count']
        fig = px.bar(
            rating_counts, x='Rating', y='Count',
            title='Rating Distribution',
            color='Count',
            color_continuous_scale='RdYlGn'
        )
        st.plotly_chart(fig, use_container_width=True)

        # ── SECTION 2: Weekly NPS Trend ──
        st.subheader("📈 Weekly NPS Trend")
        df['Review_date'] = pd.to_datetime(df['Review_date'], dayfirst=True, errors='coerce')
        df['Week'] = df['Review_date'].dt.to_period('W').astype(str)
        
        weekly_nps = df.groupby('Week').apply(
            lambda x: calculate_nps(x['Rating'])
        ).reset_index()
        weekly_nps.columns = ['Week', 'NPS']
        
        fig2 = px.line(
            weekly_nps, x='Week', y='NPS',
            title='Weekly NPS Trend',
            markers=True
        )
        fig2.add_hline(y=0, line_dash="dash", line_color="red")
        st.plotly_chart(fig2, use_container_width=True)

        # ── SECTION 3: Low Rated Items ──
        st.subheader("⚠️ Low Rated Items (1-2 Stars)")
        low_rated = df[df['Rating'] <= 2].copy()
        
        if len(low_rated) > 0 and low_rated['item_names'].notna().sum() > 0:
            items_series = low_rated['item_names'].dropna().str.split(',').explode().str.strip()
            item_counts = items_series.value_counts().head(15).reset_index()
            item_counts.columns = ['Item', 'Count']
            
            fig3 = px.bar(
                item_counts, x='Count', y='Item',
                orientation='h',
                title='Most Frequently Low Rated Items',
                color='Count',
                color_continuous_scale='Reds'
            )
            fig3.update_layout(yaxis={'categoryorder': 'total ascending'})
            st.plotly_chart(fig3, use_container_width=True)
        else:
            st.info("No item data available for low rated orders.")

        # ── SECTION 4: AI Review Analysis ──
        st.subheader("🤖 AI Sentiment Analysis")
        st.write("Analyze reviews with written text using AI.")
        
        reviews_with_text = df[df['Review'].notna()].copy()
        st.info(f"Found {len(reviews_with_text):,} reviews with text out of {len(df):,} total ratings.")

        max_reviews = st.slider(
            "How many reviews to analyze?", 
            min_value=10, 
            max_value=min(200, len(reviews_with_text)), 
            value=50,
            step=10
        )

        if st.button("🚀 Run AI Analysis", type="primary"):
            sample = reviews_with_text.head(max_reviews).copy()
            
            results = []
            progress = st.progress(0)
            status = st.empty()
            
            for i, (idx, row) in enumerate(sample.iterrows()):
                status.text(f"Analyzing review {i+1} of {max_reviews}...")
                analysis = analyze_review(str(row['Review']), row['Rating'])
                results.append({
                    'Review_date': row['Review_date'],
                    'Brand': row['Brand_name'],
                    'Platform': row['platform'],
                    'Item': row['item_names'],
                    'Rating': row['Rating'],
                    'Review': row['Review'],
                    'Sentiment': analysis['sentiment'],
                    'Category': analysis['category'],
                    'Urgency': analysis['urgency'],
                    'Summary': analysis['summary']
                })
                progress.progress((i + 1) / max_reviews)
            
            status.text("✅ Analysis complete!")
            results_df = pd.DataFrame(results)
            st.session_state['review_results'] = results_df

        if 'review_results' in st.session_state:
            results_df = st.session_state['review_results']
            
            # Summary metrics
            col1, col2, col3 = st.columns(3)
            sentiment_counts = results_df['Sentiment'].value_counts()
            col1.metric("Positive Reviews", sentiment_counts.get('Positive', 0))
            col2.metric("Neutral Reviews", sentiment_counts.get('Neutral', 0))
            col3.metric("Negative Reviews", sentiment_counts.get('Negative', 0))

            # Sentiment chart
            fig4 = px.pie(
                values=sentiment_counts.values,
                names=sentiment_counts.index,
                title='Sentiment Distribution',
                color_discrete_map={
                    'Positive': '#00CC96',
                    'Neutral': '#FFA15A', 
                    'Negative': '#EF553B'
                }
            )
            st.plotly_chart(fig4, use_container_width=True)

            # Category chart
            cat_counts = results_df['Category'].value_counts().reset_index()
            cat_counts.columns = ['Category', 'Count']
            fig5 = px.bar(
                cat_counts, x='Category', y='Count',
                title='Review Categories',
                color='Count',
                color_continuous_scale='Blues'
            )
            st.plotly_chart(fig5, use_container_width=True)

            # Urgency breakdown
            urgency_counts = results_df['Urgency'].value_counts().reset_index()
            urgency_counts.columns = ['Urgency', 'Count']
            fig6 = px.pie(
                values=urgency_counts['Count'],
                names=urgency_counts['Urgency'],
                title='Urgency Distribution',
                color_discrete_map={
                    'Critical': '#EF553B',
                    'Moderate': '#FFA15A',
                    'Low': '#00CC96'
                }
            )
            st.plotly_chart(fig6, use_container_width=True)

            # Full results table
            st.subheader("📋 Detailed Results")
            st.dataframe(results_df, use_container_width=True)

            # Download button
            output = io.BytesIO()
            with pd.ExcelWriter(output, engine='openpyxl') as writer:
                results_df.to_excel(writer, index=False, sheet_name='AI Review Analysis')
            
            st.download_button(
                label="📥 Download Full Analysis Excel",
                data=output.getvalue(),
                file_name="review_analysis_results.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            )
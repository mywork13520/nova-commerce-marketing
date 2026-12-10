import streamlit as st
import pandas as pd
import altair as alt
import io
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib import colors

# =========================
# Page Config
# =========================
st.set_page_config(page_title="Nova Commerce Dashboard", layout="wide")

# =========================
# Load Data
# =========================
try:
    DEFAULT_URL = st.secrets["api"]["google_sheet_url"]
except Exception:
    DEFAULT_URL = None

@st.cache_data
def load_default_data():
    """Live data comes from the configured Google Sheet. When no sheet secret is
    configured (public demo deployments) fall back to the bundled sample set so
    every tab and the exports stay usable."""
    if DEFAULT_URL:
        return pd.read_csv(DEFAULT_URL)
    from pathlib import Path
    return pd.read_csv(Path(__file__).with_name("data") / "nova_marketing_sample.csv")

@st.cache_data
def load_file(file):
    if file.name.endswith(".csv"):
        return pd.read_csv(file)
    elif file.name.endswith(".xlsx"):
        return pd.read_excel(file)
    else:
        st.error("Only CSV/XLSX supported")
        return pd.DataFrame()

uploaded_file = st.sidebar.file_uploader("Upload Data File", type=["csv","xlsx"])
df = load_file(uploaded_file) if uploaded_file else load_default_data()

# Ensure numeric
for col in ["Impressions","Clicks","Conversions","Total_Spend","Revenue_Generated"]:
    if col in df.columns:
        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0)

# Detect date
date_col = next((c for c in df.columns if "date" in c.lower()), None)
if date_col:
    df[date_col] = pd.to_datetime(df[date_col], errors="coerce")

# =========================
# Sidebar Filters
# =========================
st.sidebar.title("Filters")

def checkbox_filter(column):
    selected = []
    if column in df.columns:
        with st.sidebar.expander(column, expanded=True):
            for val in sorted(df[column].dropna().astype(str).unique()):
                if st.checkbox(val, value=True, key=f"{column}_{val}"):
                    selected.append(val)
    return selected

selected_channels = checkbox_filter("Marketing_Channel")
selected_ages = checkbox_filter("Age_Group")
selected_genders = checkbox_filter("Gender")
selected_locations = checkbox_filter("Location")

# Date Range
if date_col:
    valid_dates = df[date_col].dropna()
    if not valid_dates.empty:
        date_range = st.sidebar.date_input("Date Range", [valid_dates.min(), valid_dates.max()])
        
    else:
        date_range = []
else:
    date_range = []

# Search
search = st.sidebar.text_input("Search Campaign")

# =========================
# Apply Filters
# =========================
df_filtered = df.copy()

if "Marketing_Channel" in df.columns and selected_channels:
    df_filtered = df_filtered[df_filtered["Marketing_Channel"].astype(str).isin(selected_channels)]

if "Age_Group" in df.columns and selected_ages:
    df_filtered = df_filtered[df_filtered["Age_Group"].astype(str).isin(selected_ages)]

if "Gender" in df.columns and selected_genders:
    df_filtered = df_filtered[df_filtered["Gender"].astype(str).isin(selected_genders)]

if "Location" in df.columns and selected_locations:
    df_filtered = df_filtered[df_filtered["Location"].astype(str).isin(selected_locations)]

if date_col and len(date_range) == 2:
    df_filtered = df_filtered[df_filtered[date_col].between(pd.to_datetime(date_range[0]), pd.to_datetime(date_range[1]))]

if search and "Campaign_Name" in df.columns:
    df_filtered = df_filtered[df_filtered["Campaign_Name"].astype(str).str.contains(search, case=False, na=False)]

# =========================
# Metrics Calculation
# =========================
def safe_div(n, d):
    return n / d if d and d != 0 else 0

def compute_metrics(_df):
    total_impr = _df["Impressions"].sum()
    total_clicks = _df["Clicks"].sum()
    total_conv = _df["Conversions"].sum()
    total_spend = _df["Total_Spend"].sum()
    total_rev = _df["Revenue_Generated"].sum()

    return {
        "Impressions": total_impr,
        "Clicks": total_clicks,
        "Conversions": total_conv,
        "Spend": total_spend,
        "Revenue": total_rev,
        "CTR": safe_div(total_clicks, total_impr),
        "Conversion_Rate": safe_div(total_conv, total_clicks),
        "CPC": safe_div(total_spend, total_clicks),
        "CPA": safe_div(total_spend, total_conv),
        "ROAS": safe_div(total_rev, total_spend),
    }

metrics = compute_metrics(df_filtered)

# =========================
# Tabs Layout
# =========================
tab1, tab2, tab3, tab4, tab5 = st.tabs(
    ["Overview", "Channels", "Demographics", "Time Trends", "Reports"]
)

# ------------------------- Overview -------------------------
with tab1:
    st.header("KPIs Summary")
    if not df_filtered.empty:
        cols = st.columns(5)
        cols[0].metric("Impressions", f"{metrics['Impressions']:,}")
        cols[1].metric("Clicks", f"{metrics['Clicks']:,}")
        cols[2].metric("Conversions", f"{metrics['Conversions']:,}")
        cols[3].metric("CTR", f"{metrics['CTR']:.2%}")
        cols[4].metric("Conversion Rate", f"{metrics['Conversion_Rate']:.2%}")

        cols2 = st.columns(5)
        cols2[0].metric("Spend ($)", f"{metrics['Spend']:.2f}")
        cols2[1].metric("Revenue ($)", f"{metrics['Revenue']:.2f}")
        cols2[2].metric("CPC ($)", f"{metrics['CPC']:.2f}")
        cols2[3].metric("CPA ($)", f"{metrics['CPA']:.2f}")
        cols2[4].metric("ROAS", f"{metrics['ROAS']:.2f}")
    else:
        st.warning("No data available after filters.")

# ------------------------- Channels -------------------------
with tab2:
    st.header("Channel Comparison")
    if not df_filtered.empty and "Marketing_Channel" in df_filtered.columns:
        df_ch = df_filtered.groupby("Marketing_Channel").agg(
            Impressions=("Impressions", "sum"),
            Clicks=("Clicks", "sum"),
            Conversions=("Conversions", "sum"),
            Total_Spend=("Total_Spend", "sum"),
            Revenue_Generated=("Revenue_Generated", "sum"),
        ).reset_index()

        # KPIs after aggregation (like your snippet)
        df_ch["CTR"] = df_ch["Clicks"] / df_ch["Impressions"]
        df_ch["Conversion_Rate"] = df_ch["Conversions"] / df_ch["Clicks"]
        df_ch["CPC"] = df_ch["Total_Spend"] / df_ch["Clicks"]
        df_ch["CPA"] = df_ch["Total_Spend"] / df_ch["Conversions"]
        df_ch["ROAS"] = df_ch["Revenue_Generated"] / df_ch["Total_Spend"]

        st.dataframe(df_ch)

        # Bar chart: ROAS by Channel
        chart = alt.Chart(df_ch).mark_bar().encode(
            x="Marketing_Channel", y="ROAS", tooltip=["CTR","Conversion_Rate","CPC","CPA","ROAS"]
        )
        st.altair_chart(chart, use_container_width=True)

        # Pie chart: Spend distribution
        pie = alt.Chart(df_ch).mark_arc().encode(
            theta="Total_Spend", color="Marketing_Channel", tooltip=["Marketing_Channel","Total_Spend"]
        )
        st.altair_chart(pie, use_container_width=True)

        # Budget Recommendations
        st.subheader("Budget Recommendations (Channels)")
        recs = []
        for _, row in df_ch.iterrows():
            if row["ROAS"] >= 1.5:
                action = "Increase Budget"
            elif row["ROAS"] < 0.8:
                action = "Reduce Budget"
            else:
                action = "Maintain"
            recs.append([row["Marketing_Channel"], f"{row['ROAS']:.2f}", action])
        st.table(pd.DataFrame(recs, columns=["Channel", "ROAS", "Recommendation"]))
    else:
        st.warning("No channel data.")

# ------------------------- Demographics -------------------------
with tab3:
    st.header("Demographic Insights")
    if not df_filtered.empty:
        for col in ["Age_Group", "Gender", "Location"]:
            if col in df_filtered.columns:
                summary = df_filtered.groupby(col).agg(
                    Conversions=("Conversions", "sum"),
                    Revenue=("Revenue_Generated", "sum"),
                    Spend=("Total_Spend","sum")
                ).reset_index()
                summary["ROAS"] = summary["Revenue"] / summary["Spend"]

                chart = alt.Chart(summary).mark_bar().encode(
                    x=col, y="Conversions", color=col,
                    tooltip=[col, "Conversions", "Revenue", "ROAS"]
                )
                st.subheader(f"Conversions by {col}")
                st.altair_chart(chart, use_container_width=True)

                recs = []
                for _, r in summary.iterrows():
                    if r["ROAS"] >= 1.5:
                        action = "Increase Budget"
                    elif r["ROAS"] < 0.8:
                        action = "Reduce Budget"
                    else:
                        action = "Maintain"
                    recs.append([r[col], f"{r['ROAS']:.2f}", action])
                st.table(pd.DataFrame(recs, columns=[col, "ROAS", "Recommendation"]))
    else:
        st.warning("No demographic data.")

# ------------------------- Time Trends -------------------------
# with tab4:
#     st.header("Time-Based Analysis")
#     if not df_filtered.empty and date_col:
#         df_time = df_filtered.copy()
#         df_time["Month"] = df_time[date_col].dt.to_period("M").astype(str)
#         monthly = df_time.groupby("Month").agg(
#             Impressions=("Impressions","sum"),
#             Clicks=("Clicks","sum"),
#             Conversions=("Conversions","sum"),
#             Revenue=("Revenue_Generated","sum")
#         ).reset_index()

#         chart = alt.Chart(monthly).mark_line(point=True).encode(
#             x="Month", y="Conversions", tooltip=["Impressions","Clicks","Conversions","Revenue"]
#         )
#         st.altair_chart(chart, use_container_width=True)
#     else:
#         st.warning("No time data.")
with tab4:
    st.header("Performance Over Time")
    try:
        if not df_filtered.empty and date_col:
            df_filtered["Month"] = df_filtered[date_col].dt.to_period("M")
            df_time = df_filtered.groupby("Month").agg({
                "Impressions":"sum","Clicks":"sum","Conversions":"sum","Revenue_Generated":"sum"
            }).reset_index()
            df_time["Month"]=df_time["Month"].astype(str)

            chart1 = alt.Chart(df_time).mark_line(point=True).encode(x="Month",y="Impressions",tooltip=["Month","Impressions"])
            st.altair_chart(chart1,use_container_width=True)
            chart2 = alt.Chart(df_time).mark_line(point=True).encode(x="Month",y="Revenue_Generated",tooltip=["Month","Revenue_Generated"])
            st.altair_chart(chart2,use_container_width=True)
        else: st.warning("No time data.")
    except Exception as e:
        st.error(f"Error in Time Trends tab: {e}")

# ------------------------- Reports -------------------------
with tab5:
    st.header("Reports Export")
    if not df_filtered.empty:
        csv = df_filtered.to_csv(index=False).encode("utf-8")
        st.download_button("Download CSV", csv, "report.csv", "text/csv")

        with io.BytesIO() as xbuf:
            with pd.ExcelWriter(xbuf, engine="openpyxl") as writer:
                df_filtered.to_excel(writer, index=False)
            xbuf.seek(0)
            st.download_button("Download Excel", xbuf.getvalue(), "report.xlsx",
                               "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

        # PDF export with metrics summary
        def generate_pdf(df_):
            buf = io.BytesIO()
            doc = SimpleDocTemplate(buf, pagesize=A4)
            styles = getSampleStyleSheet()
            story = [Paragraph("Nova Commerce Dashboard Report", styles["Title"]), Spacer(1,12)]
            data = [["Metric","Value"]]
            for k, v in compute_metrics(df_).items():
                val = f"{v:,.2f}" if isinstance(v, (float,int)) else v
                if k in ["CTR","Conversion_Rate"]:
                    val = f"{v:.2%}"
                data.append([k, val])
            table = Table(data, hAlign="LEFT")
            table.setStyle(TableStyle([
                ("BACKGROUND",(0,0),(-1,0),colors.lightblue),
                ("TEXTCOLOR",(0,0),(-1,0),colors.whitesmoke),
                ("ALIGN",(0,0),(-1,-1),"LEFT"),
                ("GRID",(0,0),(-1,-1),1,colors.grey),
            ]))
            story.append(table)
            doc.build(story)
            buf.seek(0)
            return buf

        pdf_buf = generate_pdf(df_filtered)
        st.download_button("Download PDF", pdf_buf, "report.pdf", "application/pdf")
    else:
        st.warning("No data to export.")

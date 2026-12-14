"""Employee Performance Analytics: attendance and performance dashboard."""
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

ROOT = Path(__file__).parent
BLUE = "#2a78d6"
RATINGS = ["PIP", "Needs Improvement", "Fully Meets", "Exceeds"]
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
DAYS = {2: "Mon", 3: "Tue", 4: "Wed", 5: "Thu", 6: "Fri"}


def find_csv(prefix):
    """Find a dataset anywhere in the project folder, so its location does not matter."""
    for path in sorted(ROOT.rglob("*")):
        name = path.name.lower()
        if name.startswith(prefix.lower()) and ".csv" in name:
            return path
    st.error(f"Dataset missing: upload the CSV file whose name starts with '{prefix}'.")
    st.stop()


# ---------- Preprocessing ----------
@st.cache_data
def load_hr():
    """Employee records: performance, engagement, absences, late days."""
    raw = pd.read_csv(find_csv("HRDataset"))
    keep = ["EmpID", "Department", "Position", "ManagerName", "EmploymentStatus",
            "DateofHire", "PerformanceScore", "EngagementSurvey", "EmpSatisfaction",
            "SpecialProjectsCount", "DaysLateLast30", "Absences"]
    df = raw[keep].copy()  # drops names and personal attributes not needed here
    for col in ["Department", "Position", "ManagerName", "EmploymentStatus"]:
        df[col] = df[col].str.strip()
    df = df.drop_duplicates("EmpID")
    df["HireYear"] = pd.to_datetime(df["DateofHire"], format="%m/%d/%Y").dt.year
    df["PerformanceScore"] = pd.Categorical(df["PerformanceScore"], RATINGS, ordered=True)
    df["AbsenceBand"] = pd.cut(df["Absences"], [-1, 5, 10, 15, 100],
                               labels=["0-5", "6-10", "11-15", "16+"])
    return df


@st.cache_data
def load_attendance():
    """Absence events from a courier company (UCI), used for time trends."""
    df = pd.read_csv(find_csv("Absenteeism"))
    df.columns = df.columns.str.strip()
    rows_before = len(df)
    df = df.drop_duplicates()
    # Month 0 is invalid; 0 hours means no absence actually happened.
    df = df[(df["Month of absence"] > 0) & (df["Absenteeism time in hours"] > 0)].copy()
    df["Month"] = pd.Categorical([MONTHS[m - 1] for m in df["Month of absence"]], MONTHS, ordered=True)
    df["Day"] = pd.Categorical(df["Day of the week"].map(DAYS), list(DAYS.values()), ordered=True)
    return df, rows_before


# ---------- Chart helpers ----------
LABELS = {"PerformanceScore": "Performance rating", "EngagementSurvey": "Engagement (out of 5)",
          "DaysLateLast30": "Late days", "Absences": "Absences", "HireYear": "Hiring year",
          "SpecialProjectsCount": "Special projects", "count": "Employees",
          "Absenteeism time in hours": "Absence hours", "Hit target": "Target achieved (%)"}
def show(fig):
    fig.for_each_xaxis(lambda a: a.update(title_text=LABELS.get(a.title.text, a.title.text)))
    fig.for_each_yaxis(lambda a: a.update(title_text=LABELS.get(a.title.text, a.title.text)))
    fig.update_traces(marker_color=BLUE, selector=dict(type="bar"))
    fig.update_layout(margin=dict(l=10, r=10, t=50, b=10), height=360)
    st.plotly_chart(fig, width="stretch")


def bar(data, x, y, title, labels=None, horizontal=False):
    args = dict(x=y, y=x, orientation="h") if horizontal else dict(x=x, y=y)
    show(px.bar(data, title=title, labels=labels, text_auto=True, **args))


def group_mean(df, by, col):
    return df.groupby(by, observed=True)[col].mean().round(2).reset_index()


# ---------- App ----------
st.set_page_config(page_title="Employee Performance Analytics", layout="wide")
st.title("Employee Performance Analytics")

hr = load_hr()
att, att_rows_before = load_attendance()

st.sidebar.header("Filters (employee data)")
depts = st.sidebar.multiselect("Department", sorted(hr["Department"].unique()))
statuses = st.sidebar.multiselect("Employment status", sorted(hr["EmploymentStatus"].unique()))
view = hr
if depts:
    view = view[view["Department"].isin(depts)]
if statuses:
    view = view[view["EmploymentStatus"].isin(statuses)]
if view.empty:
    st.warning("No employees match these filters.")
    st.stop()

overview, perf, attend, trends, insights, data = st.tabs(
    ["Overview", "Performance", "Attendance", "Monthly trends", "Insights", "Data"])

with overview:
    high = view["PerformanceScore"].isin(["Fully Meets", "Exceeds"]).mean()
    c = st.columns(4)
    c[0].metric("Employees", len(view))
    c[1].metric("Meeting or exceeding", f"{high:.0%}")
    c[2].metric("Avg absences", f"{view['Absences'].mean():.1f}")
    c[3].metric("Avg late days (last 30)", f"{view['DaysLateLast30'].mean():.2f}")
    left, right = st.columns(2)
    with left:
        counts = view["PerformanceScore"].value_counts(sort=False).reset_index()
        bar(counts, "PerformanceScore", "count", "Performance rating distribution")
    with right:
        heads = view["Department"].value_counts(ascending=True).reset_index()
        bar(heads, "Department", "count", "Employees by department", horizontal=True)

with perf:
    left, right = st.columns(2)
    with left:
        bar(group_mean(view, "PerformanceScore", "EngagementSurvey"),
            "PerformanceScore", "EngagementSurvey", "Average engagement by rating")
        d = view.assign(High=view["PerformanceScore"].isin(["Fully Meets", "Exceeds"]) * 100)
        bar(group_mean(d, "Department", "High"), "Department", "High",
            "Meeting or exceeding, by department (%)", {"High": "%"}, horizontal=True)
    with right:
        show(px.line(group_mean(view, "HireYear", "EngagementSurvey"), x="HireYear",
                     y="EngagementSurvey", markers=True, title="Engagement by hiring year"))
        bar(group_mean(view, "SpecialProjectsCount", "EngagementSurvey"),
            "SpecialProjectsCount", "EngagementSurvey", "Engagement by special projects")

with attend:
    left, right = st.columns(2)
    with left:
        bar(group_mean(view, "PerformanceScore", "DaysLateLast30"),
            "PerformanceScore", "DaysLateLast30", "Average late days (last 30) by rating")
        bar(group_mean(view, "Department", "Absences"), "Department", "Absences",
            "Average absences by department", horizontal=True)
    with right:
        bar(group_mean(view, "PerformanceScore", "Absences"),
            "PerformanceScore", "Absences", "Average absences by rating")
        show(px.histogram(view, x="Absences", nbins=21, title="Distribution of absences"))
    st.subheader("Employees to follow up with")
    st.caption("4 or more late days in the last 30, or rated PIP. Current employees only.")
    risk = view[(view["EmploymentStatus"] == "Active")
                & ((view["DaysLateLast30"] >= 4) | (view["PerformanceScore"] == "PIP"))]
    st.dataframe(risk[["EmpID", "Department", "PerformanceScore", "DaysLateLast30",
                       "Absences", "EngagementSurvey"]], hide_index=True, width="stretch")

with trends:
    st.caption("Separate dataset (courier company, UCI, 2007-2010). Department filters do not "
               "apply. Months are combined across years.")
    hours = "Absenteeism time in hours"
    monthly = att.groupby("Month", observed=True)[hours].sum().reset_index()
    show(px.line(monthly, x="Month", y=hours, markers=True, title="Total absence hours by month",
                 range_y=[0, monthly[hours].max() * 1.1]))
    left, right = st.columns(2)
    with left:
        bar(att.groupby("Day", observed=True)[hours].sum().reset_index(),
            "Day", hours, "Absence hours by weekday")
    with right:
        show(px.line(group_mean(att, "Month", "Hit target"), x="Month", y="Hit target",
                     markers=True, title="Average target achieved by month (%)"))

with insights:
    by_rating = view.groupby("PerformanceScore", observed=True)
    late = by_rating["DaysLateLast30"].mean()
    st.subheader("Employee data (follows the filters)")
    st.write(f"- **{high:.0%}** of the {len(view)} employees meet or exceed expectations.")
    for rating, value in late.items():
        st.write(f"- **{rating}**: {value:.2f} late days, "
                 f"{by_rating['Absences'].mean()[rating]:.1f} absences, "
                 f"{by_rating['EngagementSurvey'].mean()[rating]:.2f} engagement "
                 f"({by_rating.size()[rating]} employees)")
    if len(view) > 2 and view["Absences"].nunique() > 1:
        r = view["Absences"].corr(view["EngagementSurvey"])
        st.write(f"- Correlation between absences and engagement: **{r:.2f}** "
                 "(near 0 means no clear link).")
    st.subheader("Attendance trends (courier data)")
    peak = monthly.loc[monthly[hours].idxmax()]
    low = monthly.loc[monthly[hours].idxmin()]
    day = att.groupby("Day", observed=True)[hours].sum()
    st.write(f"- Most absence hours: **{peak['Month']}** ({peak[hours]:.0f}); "
             f"fewest: **{low['Month']}** ({low[hours]:.0f}).")
    st.write(f"- **{day.idxmax()}** has the most absence hours ({day.max():.0f}); "
             f"**{day.idxmin()}** the fewest ({day.min():.0f}).")
    st.info("These are associations in small sample datasets, not proof of cause.")

with data:
    st.subheader("Preprocessing steps")
    st.markdown(f"""
**Employee data** (HRDataset_v14, fictitious company, {len(hr)} records)
- Kept only the columns needed; names and personal attributes are dropped
- Trimmed extra spaces in text fields and checked duplicate IDs
- Converted hire date to hiring year; ordered the four rating levels
- Added an absence band column

**Attendance data** (UCI Absenteeism at Work)
- Trimmed column names and removed duplicate rows
- Removed invalid month (0) and zero-hour rows: {att_rows_before} rows became {len(att)}
- Converted month and weekday codes into labels
""")
    st.dataframe(view, hide_index=True, width="stretch")
    st.download_button("Download cleaned employee data", view.to_csv(index=False),
                       "employees_clean.csv", "text/csv")

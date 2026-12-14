import datetime
import io
import json
import urllib.request
from zoneinfo import ZoneInfo
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st
import streamlit.components.v1 as components
import textwrap
import requests
import re

EASTERN_TZ = ZoneInfo("America/New_York")


def get_eastern_time_str():
    return datetime.datetime.now(EASTERN_TZ).strftime("%H:%M:%S")


def get_eastern_now():
    return datetime.datetime.now(EASTERN_TZ)


def format_date_clean(val):
    if val is None or pd.isna(val):
        return ""

    # Convert to string and strip whitespace
    val_str = str(val).strip()

    # Handle ISO datetime strings like '2026-09-30 11:29:14' or '2026-09-30T11:29:14'
    if " " in val_str:
        val_str = val_str.split(" ")[0]
    elif "T" in val_str:
        val_str = val_str.split("T")[0]

    # Attempt parsing with pandas for flexible date formats
    try:
        dt = pd.to_datetime(val_str)
        return dt.strftime("%Y-%m-%d")
    except Exception:
        # Fallback: return trimmed string if parsing fails
        return val_str

def clean_metric_name(metric_raw):
    """
    Strips attached numbers, indices, and timestamps from metric strings.
    Example: 'Turnovers111:29:14' -> 'Turnovers'
             'Not Crashing011:29:48' -> 'Not Crashing'
    """
    s = str(metric_raw).strip()
    
    # List of expected canonical metric names
    valid_metrics = [
        "Turnovers",
        "Not Crashing",
        "No Box Outs",
        "Not Calling Back",
        "Fouls",
    ]
    
    # 1. Match against known metric names first
    for vm in valid_metrics:
        if s.lower().startswith(vm.lower()):
            return vm
            
    # 2. Fallback: Strip trailing timestamp patterns (e.g., 11:29:14) and any appended numbers
    s = re.sub(r'\d{1,2}:\d{2}:\d{2}.*$', '', s)
    s = re.sub(r'\d+$', '', s)
    return s.strip()


def make_track_key(week, date, athlete, metric):
    try:
        wk_str = pd.to_datetime(week).strftime("%Y-%m-%d")
    except Exception:
        wk_str = str(week).strip()

    try:
        dt_str = pd.to_datetime(date).strftime("%Y-%m-%d")
    except Exception:
        dt_str = str(date).strip()

    clean_met = clean_metric_name(metric)
    clean_ath = str(athlete).strip()

    return f"{wk_str}|{dt_str}|{clean_ath}|{clean_met}"

# -----------------------------------------------------------------------------
# 1. PAGE CONFIGURATION & STYLING (FIXED PRINT ENGINE)
# -----------------------------------------------------------------------------
st.set_page_config(
    page_title="Lady Vols Basketball | Performance Console",
    page_icon="🏀",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
        .stApp { background-color: #F8FAFC; color: #0F172A; }
        section[data-testid="stSidebar"] { background-color: #FFFFFF !important; border-right: 1px solid #E2E8F0; }
        
        .console-header {
            background: linear-gradient(90deg, #FF8200 0%, #D96B00 100%);
            padding: 12px 20px;
            border-radius: 8px;
            color: #FFFFFF;
            font-weight: 800;
            font-size: 1.4rem;
            letter-spacing: 0.5px;
            margin-bottom: 20px;
            display: flex;
            justify-content: space-between;
            align-items: center;
            box-shadow: 0 2px 4px rgba(0,0,0,0.05);
        }

        .athlete-card {
            background-color: #FFFFFF;
            border: 1px solid #CBD5E1;
            border-radius: 12px;
            padding: 16px 20px;
            display: flex;
            align-items: center;
            gap: 20px;
            margin-bottom: 20px;
            box-shadow: 0 1px 3px rgba(0, 0, 0, 0.05);
        }
        .athlete-avatar {
            width: 75px;
            height: 75px;
            border-radius: 50%;
            border: 3px solid #FF8200;
            object-fit: cover;
            background-color: #F1F5F9;
        }

        .vball-section-title {
            background-color: #38BDF8; color: #0F172A; font-weight: 700; font-size: 1.05rem;
            padding: 8px 16px; border-radius: 6px; text-align: center;
            margin-bottom: 15px; text-transform: uppercase; letter-spacing: 0.5px;
        }

        .vball-table {
            width: 100%; border-collapse: collapse; background-color: #FFFFFF;
            border-radius: 8px; overflow: hidden; border: 1px solid #E2E8F0;
            font-size: 0.88rem; box-shadow: 0 1px 3px rgba(0,0,0,0.03); margin-bottom: 12px;
            margin-left: auto; margin-right: auto;
        }
        .vball-table th {
            background-color: #F1F5F9; color: #475569; font-weight: 700; text-align: center !important;
            padding: 8px 12px; border-bottom: 2px solid #E2E8F0; text-transform: uppercase; font-size: 0.72rem;
        }
        .vball-table td { 
            padding: 8px 12px; border-bottom: 1px solid #F1F5F9; color: #0F172A; text-align: center !important; 
        }
        .vball-table tr:last-child td { border-bottom: none; }
        .grade-badge { font-weight: 700; padding: 2px 8px; border-radius: 4px; display: inline-block; }

        .compliance-subcard {
            background: #FFFFFF; border: 1px solid #E2E8F0; border-radius: 10px;
            padding: 14px; box-shadow: 0 1px 3px rgba(0,0,0,0.02); height: 100%;
        }
        .compliance-metric-card {
            background-color: #F8FAFC; border: 1px solid #E2E8F0; border-radius: 8px;
            padding: 8px 6px; text-align: center;
        }
        .compliance-metric-label { font-size: 0.68rem; font-weight: 700; color: #64748B; text-transform: uppercase; margin-bottom: 2px; }
        .compliance-metric-value { font-size: 1.05rem; font-weight: 800; color: #0F172A; }
        .compliance-metric-sub { font-size: 0.68rem; color: #94A3B8; margin-top: 2px; }

        .rec-grid-card {
            background: #FFFFFF;
            border: 1px solid #CBD5E1;
            border-radius: 12px;
            padding: 16px;
            margin-bottom: 12px;
            box-shadow: 0 2px 6px rgba(0,0,0,0.03);
        }

        [data-testid="stDataFrame"] div[role="columnheader"] {
            justify-content: center !important;
            text-align: center !important;
        }
        [data-testid="stDataFrame"] div[role="columnheader"] span {
            text-align: center !important;
            width: 100% !important;
        }
        [data-testid="stDataFrame"] div[role="gridcell"] {
            justify-content: center !important;
            text-align: center !important;
        }

        @media print {
            @page {
                size: portrait;
                margin: 0.35in;
            }

            section[data-testid="stSidebar"],
            header[data-testid="stHeader"],
            footer,
            .stButton,
            .no-print,
            .console-header,
            div[data-baseweb="tab-list"],
            div[data-baseweb="tab-border"],
            div[data-testid="stSelectbox"],
            div[data-testid="stDateInput"] {
                display: none !important;
            }

            html, body, .stApp, .main,
            div[data-testid="stAppViewContainer"],
            div[data-testid="stAppViewBlockContainer"],
            div[data-testid="stMainBlockContainer"],
            div[data-testid="stVerticalBlock"],
            div[data-testid="stTabs"],
            div[data-baseweb="tab-panel"] {
                overflow: visible !important;
                height: auto !important;
                min-height: 100% !important;
                background-color: #FFFFFF !important;
                display: block !important;
            }

            .main .block-container {
                max-width: 100% !important;
                padding: 0 !important;
                margin: 0 !important;
            }

            .practice-score-card {
                padding: 10px 14px !important;
                margin-bottom: 12px !important;
                border: 1px solid #CBD5E1 !important;
                box-shadow: none !important;
                break-inside: avoid !important;
                page-break-inside: avoid !important;
            }

            .practice-score-card .vball-table th,
            .practice-score-card .vball-table td {
                padding: 3px 6px !important;
                font-size: 0.72rem !important;
            }

            .practice-score-card .vball-section-title {
                font-size: 0.78rem !important;
                padding: 3px 8px !important;
                margin-bottom: 6px !important;
            }

            .practice-score-card:nth-of-type(2n) {
                page-break-after: always !important;
                break-after: page !important;
            }
        }
    </style>
    """,
    unsafe_allow_html=True,
)

# -----------------------------------------------------------------------------
# 2. PASSWORD PROTECTION (ROLE-BASED LOGIN)
# -----------------------------------------------------------------------------
def check_password():
    if "authenticated" not in st.session_state:
        st.session_state["authenticated"] = False
        st.session_state["user_role"] = None

    if not st.session_state["authenticated"]:
        st.markdown(
            '<div class="console-header">LADY VOLS PERFORMANCE CONSOLE - LOGIN</div>',
            unsafe_allow_html=True,
        )
        
        st.markdown(
            """
            <style>
                div[data-testid="stVerticalBlock"]:has(button[key="login_submit_btn"]) button,
                div[data-testid="stButton"]:has(button[key="login_submit_btn"]) button {
                    background-color: #38BDF8 !important;
                    color: #0F172A !important;
                    border: 1px solid #0284C7 !important;
                    font-weight: 700 !important;
                }
                div[data-testid="stVerticalBlock"]:has(button[key="login_submit_btn"]) button:hover,
                div[data-testid="stButton"]:has(button[key="login_submit_btn"]) button:hover {
                    background-color: #0EA5E9 !important;
                    color: #0F172A !important;
                    border-color: #0369A1 !important;
                }
            </style>
            """,
            unsafe_allow_html=True,
        )

        pwd = st.text_input("Enter Dashboard Password:", type="password")
        if st.button("Login", key="login_submit_btn", use_container_width=True):
            admin_pwd = st.secrets.get("dashboard_password", "ladyvols")
            rec_pwd = st.secrets.get("recovery_password", "ladyvolsrecovery")

            if pwd == admin_pwd:
                st.session_state["authenticated"] = True
                st.session_state["user_role"] = "admin"
                st.rerun()
            elif pwd == rec_pwd:
                st.session_state["authenticated"] = True
                st.session_state["user_role"] = "recovery_only"
                st.rerun()
            else:
                st.error("Incorrect password.")
        return False
    return True


if not check_password():
    st.stop()


# -----------------------------------------------------------------------------
# 3. DATA LOADING VIA SECRETS & DYNAMIC LIVE FETCH
# -----------------------------------------------------------------------------
@st.cache_data(ttl=300)
def load_sheet_data():
    def fetch_csv(secret_key):
        if "sheets" not in st.secrets or secret_key not in st.secrets["sheets"]:
            return pd.DataFrame()
        url = st.secrets["sheets"][secret_key]
        req = urllib.request.Request(
            url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
        )
        with urllib.request.urlopen(req, timeout=10) as response:
            content = response.read().decode("utf-8")
            return pd.read_csv(
                io.StringIO(content), on_bad_lines="skip", engine="python"
            )

    try:
        vol_df = fetch_csv("volume_url")
        int_df = fetch_csv("intensity_url")
        comp_df = fetch_csv("compliance_url")
        weekly_df = fetch_csv("weekly_url")
        cmj_df = fetch_csv("cmj_url")
        roster_df = fetch_csv("roster_url")

        nordic_df = fetch_csv("nordic_url")
        belt_squat_df = fetch_csv("belt_squat_url")
        ankle_df = fetch_csv("ankle_url")
        knee_df = fetch_csv("knee_url")
        hip_df = fetch_csv("hip_url")

        for df in [
            vol_df,
            int_df,
            comp_df,
            weekly_df,
            cmj_df,
            nordic_df,
            belt_squat_df,
            ankle_df,
            knee_df,
            hip_df,
        ]:
            if df.empty:
                continue
            date_col = [c for c in df.columns if "date" in c.lower()]
            if date_col:
                df["Date"] = pd.to_datetime(df[date_col[0]], errors="coerce")
                df["Date_Str"] = df["Date"].dt.strftime("%Y-%m-%d")

                # Detect session name using the Type column
                type_c = next((c for c in df.columns if "type" in c.lower()), None)
                p_c = "Player" if "Player" in df.columns else ("Name" if "Name" in df.columns else None)

                if type_c:
                    # Clean type name (e.g., 'Practice', 'Shootaround')
                    df["Base_Type"] = df[type_c].fillna("Session").astype(str).str.strip()
                    df["Base_Type"] = df["Base_Type"].replace({"": "Session", "nan": "Session"})
                    
                    if p_c:
                        # Count duplicate types on the same date for the athlete
                        type_counts = df.groupby(["Date_Str", p_c, "Base_Type"])["Base_Type"].transform("count")
                        cum_idx = df.groupby(["Date_Str", p_c, "Base_Type"]).cumcount() + 1
                        df["Session_Label"] = np.where(
                            type_counts > 1,
                            df["Base_Type"] + " " + cum_idx.astype(str),
                            df["Base_Type"]
                        )
                    else:
                        df["Session_Label"] = df["Base_Type"]
                elif p_c:
                    cum_idx = df.groupby(["Date_Str", p_c]).cumcount() + 1
                    df["Session_Label"] = "Session " + cum_idx.astype(str)
                else:
                    df["Session_Label"] = "Session 1"

        return (
            vol_df,
            int_df,
            comp_df,
            weekly_df,
            cmj_df,
            roster_df,
            nordic_df,
            belt_squat_df,
            ankle_df,
            knee_df,
            hip_df,
        )
    except Exception as e:
        st.error(f"Error loading data from Google Sheets secrets: {e}")
        st.stop()


(
    vol_raw,
    int_raw,
    comp_raw,
    weekly_raw,
    cmj_raw,
    roster_raw,
    nordic_raw,
    belt_squat_raw,
    ankle_raw,
    knee_raw,
    hip_raw,
) = load_sheet_data()


def fetch_live_recovery_sheet():
    macro_url = (
        st.secrets.get("MACRO_URL")
        or st.secrets.get("Live Track")
        or st.secrets.get("sheets", {}).get("live_track_url")
    )

    if macro_url:
        try:
            res = requests.get(
                f"{macro_url}?sheet=Logs&t={datetime.datetime.now().timestamp()}",
                headers={"User-Agent": "Mozilla/5.0"},
                timeout=8,
            )
            if res.status_code == 200:
                data = res.json()
                if isinstance(data, list) and len(data) > 0:
                    df_json = pd.DataFrame(data)
                    for col in ["Week_Starting", "Athlete", "Station", "Day", "Duration_Minutes"]:
                        if col in df_json.columns:
                            df_json[col] = df_json[col].astype(str).str.strip()
                    return df_json
        except Exception as e:
            print(f"Apps Script GET fallback: {e}")

    return pd.DataFrame(
        columns=[
            "Week_Starting",
            "Athlete",
            "Station",
            "Day",
            "Timestamp",
            "Duration_Minutes",
        ]
    )


# ==========================================
# DATA FETCHING & SESSION INITIALIZATION
# ==========================================
def fetch_live_tracking_sheet():
    macro_url = (
        st.secrets.get("MACRO_URL")
        or st.secrets.get("Live Track")
        or st.secrets.get("sheets", {}).get("live_track_url")
    )

    if macro_url:
        try:
            fetch_url = f"{macro_url}?sheet=Tracking_Logs&t={datetime.datetime.now().timestamp()}"
            res = requests.get(
                fetch_url, headers={"User-Agent": "Mozilla/5.0"}, timeout=5
            )
            if res.status_code == 200 and res.text.strip():
                data = res.json()
                if isinstance(data, list) and len(data) > 0:
                    df = pd.DataFrame(data)
                    df.columns = [str(c).strip() for c in df.columns]
                    return df
        except Exception as e:
            print(f"Error fetching live tracking sheet: {e}")

    return pd.DataFrame()


if (
    "tracking_data" not in st.session_state
    or not st.session_state.get("tracking_data_initialized", False)
):
    st.session_state.tracking_data = {}
    live_track_df = fetch_live_tracking_sheet()

    if not live_track_df.empty:
        cols_lower = {str(c).lower().strip(): c for c in live_track_df.columns}
        wk_col = cols_lower.get("week_starting", "Week_Starting")
        dt_col = cols_lower.get("date", "Date")
        ath_col = cols_lower.get("athlete", "Athlete")
        met_col = cols_lower.get("metric", "Metric")
        cnt_col = cols_lower.get("count", "Count")
        ts_col = cols_lower.get("timestamp", "Timestamp")

        # Convert count column STRICTLY to numeric integers to prevent "2" + "1" = "21" string concatenation
        live_track_df[cnt_col] = pd.to_numeric(
            live_track_df[cnt_col], errors="coerce"
        ).fillna(0)

        # Sort by timestamp so the most recent logged value comes last
        if ts_col in live_track_df.columns:
            live_track_df[ts_col] = pd.to_datetime(
                live_track_df[ts_col], errors="coerce"
            )
            live_track_df = live_track_df.sort_values(
                by=ts_col, ascending=True
            )

        # KEEP ONLY THE LATEST ROW per athlete, metric, and date
        deduped_df = live_track_df.groupby(
            [wk_col, dt_col, ath_col, met_col], as_index=False
        ).last()

        for _, row in deduped_df.iterrows():
            raw_wk = row.get(wk_col, "")
            raw_dt = row.get(dt_col, "")
            ath = str(row.get(ath_col, "")).strip()
            met = str(row.get(met_col, "")).strip()
            cnt = int(row.get(cnt_col, 0))

            if ath and met:
                key = make_track_key(raw_wk, raw_dt, ath, met)
                st.session_state.tracking_data[key] = cnt

    st.session_state.tracking_data_initialized = True
    
# -----------------------------------------------------------------------------
# 4. HELPER FUNCTIONS
# -----------------------------------------------------------------------------
def filter_by_season(df, season_name):
    if df.empty:
        return df

    # In-Season date cutoff rule starting September 21, 2026
    norm_name = (
        season_name.lower().replace("-", "").replace(" ", "").replace("_", "")
    )
    if norm_name == "inseason":
        in_season_start = pd.to_datetime("2026-09-21")
        if "Date" in df.columns:
            filtered_df = df[df["Date"] >= in_season_start]
            if not filtered_df.empty:
                return filtered_df

    season_col = next(
        (c for c in df.columns if c.lower() in ["season", "phase"]), None
    )
    if season_col:
        series_norm = (
            df[season_col]
            .astype(str)
            .str.lower()
            .str.replace("-", "")
            .str.replace(" ", "")
            .str.replace("_", "")
        )
        filtered = df[series_norm == norm_name]
        return filtered if not filtered.empty else pd.DataFrame(columns=df.columns)
    return df


def get_vball_color(score):
    if score is None or pd.isna(score):
        return "#E2E8F0", "#475569"
    if score < 50:
        return "#BBF7D0", "#166534"
    elif score < 75:
        return "#FEF08A", "#854D0E"
    else:
        return "#FFD6D6", "#991B1B"


def render_vball_table(df):
    if df.empty:
        return (
            "<p style='color:#64748B; font-style:italic;'>No data available for this season.</p>"
        )
    df_clean = df.copy()
    if "Date" in df_clean.columns:
        df_clean["Date"] = df_clean["Date"].apply(format_date_clean)

    html = '<table class="vball-table"><thead><tr>'
    for col in df_clean.columns:
        html += f"<th>{col}</th>"
    html += "</tr></thead><tbody>"
    for _, row in df_clean.iterrows():
        html += "<tr>"
        for col in df_clean.columns:
            val = row[col]
            if col == "Grade":
                bg_c, fg_c = get_vball_color(val)
                html += f'<td><span class="grade-badge" style="background-color:{bg_c}; color:{fg_c};">{val}</span></td>'
            elif isinstance(val, float):
                html += f"<td>{val:.2f}</td>"
            else:
                html += f"<td>{val}</td>"
        html += "</tr>"
    html += "</tbody></table>"
    return html


def create_clean_bar_chart(x_vals, y_vals, title_text, bar_color="#38BDF8"):
    fig = px.bar(x=x_vals, y=y_vals, title=title_text)
    fig.update_traces(marker_color=bar_color)
    fig.update_layout(
        title_font=dict(size=14, color="#0F172A"),
        height=240,
        margin=dict(l=0, r=0, t=35, b=0),
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
        xaxis_title=None,
        yaxis_title=None,
    )
    return fig


def compute_practice_tables(
    player_name, session_date_str, v_source, i_source, session_select="Combined"
):
    v_player_raw = v_source[
        (v_source["Player"] == player_name)
        & (v_source["Date_Str"] == str(session_date_str))
    ].copy()
    i_player_raw = i_source[
        (i_source["Player"] == player_name)
        & (i_source["Date_Str"] == str(session_date_str))
    ].copy()

    # Determine if we need single-session or daily combined logic
    is_combined = (session_select == "Combined")

    if not is_combined:
        v_player = v_player_raw[v_player_raw["Session_Label"] == session_select] if "Session_Label" in v_player_raw.columns else v_player_raw
        i_player = i_player_raw[i_player_raw["Session_Label"] == session_select] if "Session_Label" in i_player_raw.columns else i_player_raw
    else:
        # Sum volume metrics across all sessions today
        if not v_player_raw.empty:
            num_v = v_player_raw.select_dtypes(include=[np.number]).sum()
            first_v = v_player_raw.iloc[0].to_dict()
            for col in num_v.index:
                first_v[col] = num_v[col]
            first_v["Session_Label"] = "Combined"
            v_player = pd.DataFrame([first_v])
        else:
            v_player = pd.DataFrame()

        # Aggregate intensity metrics across all sessions today
        if not i_player_raw.empty:
            num_i = {}
            for c in i_player_raw.select_dtypes(include=[np.number]).columns:
                num_i[c] = (
                    i_player_raw[c].max()
                    if "speed (max" in str(c).lower() or "intensity" in str(c).lower()
                    else i_player_raw[c].sum()
                )
            first_i = i_player_raw.iloc[0].to_dict()
            for col, val in num_i.items():
                first_i[col] = val
            first_i["Session_Label"] = "Combined"
            i_player = pd.DataFrame([first_i])
        else:
            i_player = pd.DataFrame()

    # Historical window (30-day baseline)
    current_dt = pd.to_datetime(session_date_str, errors="coerce")
    v_all = v_source[v_source["Player"] == player_name].sort_values("Date").copy() if not v_source.empty else pd.DataFrame()
    i_all = i_source[i_source["Player"] == player_name].sort_values("Date").copy() if not i_source.empty else pd.DataFrame()

    if pd.notna(current_dt):
        window_start = current_dt - pd.Timedelta(days=30)
        v_base_raw = v_all[(v_all["Date"] >= window_start) & (v_all["Date"] <= current_dt)] if not v_all.empty and "Date" in v_all.columns else v_all
        i_base_raw = i_all[(i_all["Date"] >= window_start) & (i_all["Date"] <= current_dt)] if not i_all.empty and "Date" in i_all.columns else i_all
    else:
        v_base_raw = v_all
        i_base_raw = i_all

    if is_combined and not v_base_raw.empty:
        v_base = v_base_raw.groupby("Date_Str").sum(numeric_only=True).reset_index()
    else:
        v_base = v_base_raw

    if is_combined and not i_base_raw.empty:
        i_agg_dict = {
            c: ("max" if "speed (max" in str(c).lower() or "intensity" in str(c).lower() else "sum")
            for c in i_base_raw.select_dtypes(include=[np.number]).columns
        }
        i_base = i_base_raw.groupby("Date_Str").agg(i_agg_dict).reset_index()
    else:
        i_base = i_base_raw

    vol_metrics = [
        "Distance (mi)",
        "Accels",
        "Decels",
        "FCTs",
        "Physio Load",
        "Mechanical Load",
        "Jump Load (J)",
    ]
    int_metrics = [
        "Physio Intensity",
        "High Acceleration",
        "High Speed Distance (mi)",
        "Speed (max.) (mph)",
        "Sprints",
        "Exertions",
        "High Metabolic Power Distance (m)",
    ]

    vol_rows, int_rows = [], []

    for m in vol_metrics:
        curr = v_player[m].values[0] if not v_player.empty and m in v_player else 0.0
        mx = v_base[m].max() if not v_base.empty and m in v_base else curr
        grade = min(100.0, round((curr / mx * 100), 0)) if mx > 0 else 0
        vol_rows.append({"Metric": m, "Current": curr, "Max": mx, "Grade": grade})

    for m in int_metrics:
        curr = i_player[m].values[0] if not i_player.empty and m in i_player else 0.0
        mx = i_base[m].max() if not i_base.empty and m in i_base else curr
        grade = min(100.0, round((curr / mx * 100), 0)) if mx > 0 else 0
        int_rows.append({"Metric": m, "Current": curr, "Max": mx, "Grade": grade})

    vol_df_out = pd.DataFrame(vol_rows)
    int_df_out = pd.DataFrame(int_rows)

    # Strictly bounded 0 to 100
    vol_score = min(100, max(0, int(vol_df_out["Grade"].mean()))) if not vol_df_out.empty else 0
    int_score = min(100, max(0, int(int_df_out["Grade"].mean()))) if not int_df_out.empty else 0
    comb_score = min(100, max(0, int(round((vol_score + int_score) / 2))))

    minutes = v_player["Minutes"].values[0] if not v_player.empty and "Minutes" in v_player else "--"
    week_num = v_player["Week"].values[0] if not v_player.empty and "Week" in v_player else "--"
    day_num = v_player["Day"].values[0] if not v_player.empty and "Day" in v_player else "--"

    if is_combined:
        # Check raw session labels/types logged on this day
        raw_types = []
        if not v_player_raw.empty:
            type_src = "Base_Type" if "Base_Type" in v_player_raw.columns else "Session_Label"
            if type_src in v_player_raw.columns:
                raw_types.extend(v_player_raw[type_src].dropna().astype(str).tolist())
        if not i_player_raw.empty:
            type_src = "Base_Type" if "Base_Type" in i_player_raw.columns else "Session_Label"
            if type_src in i_player_raw.columns:
                raw_types.extend(i_player_raw[type_src].dropna().astype(str).tolist())

        unique_types_lower = {t.strip().lower() for t in raw_types if t.strip()}

        # Specifically set "Skill + Practice" if both occur, or join distinct types
        if "skill" in unique_types_lower and "practice" in unique_types_lower:
            session_type = "Skill + Practice"
        elif len(unique_types_lower) > 1:
            session_type = " + ".join(sorted({t.strip().title() for t in raw_types if t.strip()}))
        else:
            session_type = "Skill + Practice"
    else:
        type_col = next((c for c in v_player.columns if "type" in c.lower()), None) if not v_player.empty else None
        session_type = (
            v_player[type_col].values[0]
            if type_col and pd.notna(v_player[type_col].values[0]) and str(v_player[type_col].values[0]).strip() != ""
            else session_select
        )

    return (
        vol_df_out,
        int_df_out,
        vol_score,
        int_score,
        comb_score,
        minutes,
        week_num,
        day_num,
        session_type,
    )

def create_team_bar_athlete_line_chart(
    weeks,
    team_avg_vals,
    athlete_vals,
    title_text,
    athlete_name,
    bar_color="#38BDF8",
):
    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            x=weeks, y=team_avg_vals, name="Team Average", marker_color=bar_color
        )
    )
    fig.add_trace(
        go.Scatter(
            x=weeks,
            y=athlete_vals,
            name=f"{athlete_name} Output",
            mode="markers",
            marker=dict(
                symbol="line-ew", size=24, line=dict(width=3, color="black")
            ),
        )
    )
    fig.update_layout(
        title=title_text,
        title_font=dict(size=14, color="#0F172A"),
        height=250,
        margin=dict(l=0, r=0, t=35, b=0),
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
        showlegend=True,
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="right",
            x=1,
        ),
    )
    return fig


def render_metric_subcard_html(p_comp_season, p_comp_all, col_name, display_title, unit):
    if p_comp_season.empty or col_name not in p_comp_season.columns:
        return ""

    comp_season_clean = p_comp_season.copy()
    comp_season_clean[col_name] = pd.to_numeric(comp_season_clean[col_name], errors="coerce")
    valid_season_df = comp_season_clean[comp_season_clean[col_name] > 0]

    if valid_season_df.empty:
        return ""

    comp_all_clean = p_comp_all.copy() if not p_comp_all.empty and col_name in p_comp_all.columns else comp_season_clean
    comp_all_clean[col_name] = pd.to_numeric(comp_all_clean[col_name], errors="coerce")
    valid_all_df = comp_all_clean[comp_all_clean[col_name] > 0]

    all_time_max = valid_all_df[col_name].max() if not valid_all_df.empty else valid_season_df[col_name].max()
    max_row = valid_all_df[valid_all_df[col_name] == all_time_max].iloc[-1]
    max_date = format_date_clean(max_row["Date_Str"])

    recent_row = valid_season_df.iloc[-1]
    recent_val = recent_row[col_name]
    recent_date = format_date_clean(recent_row["Date_Str"])

    pct_max = (
        f"{(recent_val / all_time_max * 100):.1f}%"
        if all_time_max > 0
        else "-- %"
    )

    # Calendar days elapsed between the peak output date and the recent session date (including all off days)
    recent_dt = pd.to_datetime(recent_date, errors="coerce")
    max_dt = pd.to_datetime(max_date, errors="coerce")

    if pd.notna(recent_dt) and pd.notna(max_dt):
        days_gap = abs((recent_dt - max_dt).days)
    else:
        days_gap = 0

    badge_bg = "#BBF7D0" if days_gap <= 7 else "#FFD6D6"
    badge_fg = "#166534" if days_gap <= 7 else "#991B1B"

    val_str = (
        f"{recent_val:.1f}{(' ' + unit) if unit else ''}"
        if isinstance(recent_val, (int, float))
        else str(recent_val)
    )
    max_str = (
        f"{all_time_max:.1f}{(' ' + unit) if unit else ''}"
        if isinstance(all_time_max, (int, float))
        else str(all_time_max)
    )

    return f"""
    <div class="compliance-subcard">
        <div style="display: flex; align-items: center; justify-content: space-between; margin-bottom: 10px;">
            <h5 style="margin:0; font-size:0.95rem; color:#0F172A; font-weight:700;">{display_title}</h5>
            <div style="background-color:{badge_bg}; color:{badge_fg}; font-weight:700; padding:2px 8px; border-radius:10px; font-size:0.7rem;">
                {days_gap} Days
            </div>
        </div>
        <div style="display: grid; grid-template-columns: repeat(2, 1fr); gap: 6px;">
            <div class="compliance-metric-card">
                <div class="compliance-metric-label">Recent</div>
                <div class="compliance-metric-value">{val_str}</div>
                <div class="compliance-metric-sub">{recent_date}</div>
            </div>
            <div class="compliance-metric-card">
                <div class="compliance-metric-label">Overall Max</div>
                <div class="compliance-metric-value">{max_str}</div>
                <div class="compliance-metric-sub">{max_date}</div>
            </div>
            <div class="compliance-metric-card">
                <div class="compliance-metric-label">% Peak Output</div>
                <div class="compliance-metric-value" style="color:#FF8200;">{pct_max}</div>
                <div class="compliance-metric-sub">Recent vs. Peak</div>
            </div>
            <div class="compliance-metric-card">
                <div class="compliance-metric-label">Recency Status</div>
                <div class="compliance-metric-value">{days_gap} Days</div>
                <div class="compliance-metric-sub">Elapsed Threshold</div>
            </div>
        </div>
    </div>
    """
    
def render_cmj_tscore_standards(player_name, cmj_all_df, target_date_str=None, active_season_label=None, widget_key_suffix=""):
    if cmj_all_df.empty or "Name" not in cmj_all_df.columns:
        st.info("No Countermovement Jump (CMJ) dataset available.")
        return

    df = cmj_all_df.copy()
    p_all_jumps = df[df["Name"] == player_name].sort_values("Date")
    if p_all_jumps.empty:
        st.info(f"No CMJ records found for {player_name}.")
        return

    if active_season_label:
        p_season_jumps = filter_by_season(p_all_jumps, active_season_label)
    else:
        p_season_jumps = p_all_jumps

    if p_season_jumps.empty:
        st.info(f"No Countermovement Jump (CMJ) records found for {player_name} in {active_season_label or 'this season'}.")
        return

    if target_date_str and target_date_str != "Latest":
        jump_row_df = p_season_jumps[p_season_jumps["Date_Str"] == target_date_str]
        if not jump_row_df.empty:
            active_jump = jump_row_df.iloc[-1]
        else:
            prior_jumps = p_season_jumps[p_season_jumps["Date_Str"] <= target_date_str]
            active_jump = prior_jumps.iloc[-1] if not prior_jumps.empty else p_season_jumps.iloc[-1]
    else:
        active_jump = p_season_jumps.iloc[-1]

    active_date_str = format_date_clean(active_jump.get("Date"))

    metric_configs = [
        ("Jump Height", ["Jump Height (cm)", "Jump Height", "Height"]),
        ("Jump Momentum", ["Take-off Momentum [kg m/s]", "Take-off Momentum", "Jump Momentum"]),
        ("Peak Velocity", ["Concentric Peak Velocity [m/s]", "Peak Velocity", "Concentric Peak Velocity"]),
        ("Mean Con Force", ["Concentric Mean Force [N]", "Concentric Mean Force", "Mean Force"]),
        ("Force @ 0 Velocity", ["Force at Zero Velocity [N]", "Force at Zero Velocity", "Force @ 0 Velocity"]),
        ("Positive Impulse", ["Positive Impulse [N s]", "Positive Impulse"]),
        ("P1 Con Impulse", ["P1 Concentric Impulse [N s]", "P1 Concentric Impulse"]),
        ("P2 Con Impulse", ["P2 Concentric Impulse [N s]", "P2 Concentric Impulse"]),
        ("CM Depth", ["Countermovement Depth [cm]", "CM Depth", "Depth"]),
        ("Time to Takeoff", ["Time to Takeoff [s]", "Time to Take-off [s]", "Time to Takeoff", "Time to Take-off"]),
    ]

    resolved_metrics = []
    for label, col_candidates in metric_configs:
        found_col = next((c for c in df.columns for cand in col_candidates if cand.lower() == c.lower().strip()), None)
        if not found_col:
            found_col = next((c for c in df.columns for cand in col_candidates if cand.lower() in c.lower()), None)
        if found_col:
            df[found_col] = pd.to_numeric(
                df[found_col].astype(str).str.replace(r"[^0-9.-]", "", regex=True),
                errors="coerce",
            )
            resolved_metrics.append((label, found_col))

    if not resolved_metrics:
        st.info("CMJ metric columns not detected in the dataset.")
        return

    labels, t_scores, text_labels = [], [], []

    for label, col in resolved_metrics:
        pop_mean = df[col].mean()
        pop_std = df[col].std()
        val = active_jump[col]

        if pd.notna(val) and pd.notna(pop_mean) and pd.notna(pop_std) and pop_std > 0:
            t_score = 50.0 + 10.0 * ((val - pop_mean) / pop_std)
            t_score = max(0.0, min(100.0, t_score))
        else:
            t_score = 50.0

        labels.append(label)
        t_scores.append(round(t_score, 1))
        text_labels.append(f"{t_score:.1f}")

    fig = go.Figure()

    bands = [
        (0, 20, "#8B0000"),
        (20, 30, "#E50000"),
        (30, 40, "#F25454"),
        (40, 45, "#FCA5A5"),
        (45, 55, "#FFFFFF"),
        (55, 60, "#BBF7D0"),
        (60, 70, "#86EFAC"),
        (70, 80, "#22C55E"),
        (80, 100, "#15803D"),
    ]

    for y0, y1, color in bands:
        fig.add_shape(
            type="rect",
            xref="paper",
            x0=0,
            x1=1,
            yref="y",
            y0=y0,
            y1=y1,
            fillcolor=color,
            layer="below",
            line_width=0,
        )

    fig.add_trace(
        go.Bar(
            x=labels,
            y=t_scores,
            text=text_labels,
            textposition="inside",
            insidetextanchor="middle",
            textfont=dict(color="#FFFFFF", size=11, family="Arial Black, sans-serif"),
            marker=dict(
                color="#2C3238",
                line=dict(color="#0F172A", width=1.5),
            ),
            width=0.55,
            hovertemplate="<b>%{x}</b><br>T-Score: %{y:.1f}<extra></extra>",
        )
    )

    fig.update_layout(
        height=420,
        margin=dict(l=50, r=20, t=20, b=50),
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
        showlegend=False,
        xaxis=dict(
            tickmode="array",
            tickvals=labels,
            tickfont=dict(color="#0F172A", size=10, family="Arial, sans-serif"),
            showline=True,
            linewidth=2,
            linecolor="#0F172A",
            showgrid=False,
            fixedrange=True,
        ),
        yaxis=dict(
            title="Individual T-Score Performance Rating",
            title_font=dict(size=11, color="#0F172A"),
            range=[0, 100],
            dtick=10,
            showgrid=False,
            showline=True,
            linewidth=2,
            linecolor="#0F172A",
            tickfont=dict(color="#475569", size=10),
            fixedrange=True,
        ),
    )

    col_graph, col_legend = st.columns([3.8, 1.2])

    with col_graph:
        st.markdown(
            f"""
            <div style="border-bottom: 2px solid #FF8200; padding-bottom: 4px; margin-bottom: 8px;">
                <span style="color:#0284C7; font-size:1.15rem; font-weight:900; letter-spacing:0.5px; text-transform:uppercase;">
                    COUNTERMOVEMENT JUMP PERFORMANCE STANDARDS
                </span>
                <span style="color:#64748B; font-size:0.85rem; font-weight:600; margin-left:12px;">
                    (Session Date: {active_date_str})
                </span>
            </div>
            """,
            unsafe_allow_html=True,
        )
        st.plotly_chart(fig, use_container_width=True, key=f"cmj_tscore_fig_{player_name.replace(' ','_')}_{widget_key_suffix}")

        st.markdown(
            """
            <div style="display: flex; gap: 8px; width: 100%; margin-top: -30px; margin-bottom: 15px; padding-left: 45px;">
                <div style="flex: 3; background: #FEE2E2; color: #991B1B; text-align: center; padding: 4px 0; font-weight: 700; font-size: 0.75rem; border-radius: 4px;">Speed</div>
                <div style="flex: 3; background: #ECFCCB; color: #3F6212; text-align: center; padding: 4px 0; font-weight: 700; font-size: 0.75rem; border-radius: 4px;">Strength</div>
                <div style="flex: 2; background: #E0F2FE; color: #0369A1; text-align: center; padding: 4px 0; font-weight: 700; font-size: 0.75rem; border-radius: 4px;">Power</div>
                <div style="flex: 2; background: #F3E8FF; color: #6B21A8; text-align: center; padding: 4px 0; font-weight: 700; font-size: 0.75rem; border-radius: 4px;">Jump Strategy</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with col_legend:
        legend_table_html = """
        <div style="background: #FFFFFF; border: 1px solid #E2E8F0; border-radius: 10px; overflow: hidden; box-shadow: 0 2px 6px rgba(0,0,0,0.04); margin-top: 15px;">
            <div style="background: #0284C7; color: #FFFFFF; text-align: center; padding: 10px 8px; font-weight: 800; font-size: 0.85rem; line-height: 1.2;">
                Performance Bands<br><span style="font-size: 0.72rem; font-weight: 600; opacity: 0.9;">T-Score Rating</span>
            </div>
            <table style="width: 100%; border-collapse: collapse; font-size: 0.75rem; font-weight: 700; text-align: center;">
                <tr style="background: #15803D; color: #FFFFFF;"><td style="padding: 6px;">Excellent</td><td style="padding: 6px;">&gt; 80</td></tr>
                <tr style="background: #22C55E; color: #FFFFFF;"><td style="padding: 6px;">Very Good</td><td style="padding: 6px;">70 - 80</td></tr>
                <tr style="background: #86EFAC; color: #0F172A;"><td style="padding: 6px;">Good</td><td style="padding: 6px;">60 - 70</td></tr>
                <tr style="background: #BBF7D0; color: #0F172A;"><td style="padding: 6px;">Above Avg.</td><td style="padding: 6px;">55 - 60</td></tr>
                <tr style="background: #FFFFFF; color: #0F172A; border-top: 1px solid #E2E8F0; border-bottom: 1px solid #E2E8F0;"><td style="padding: 6px;">Average</td><td style="padding: 6px;">45 - 55</td></tr>
                <tr style="background: #FCA5A5; color: #0F172A;"><td style="padding: 6px;">Below Avg.</td><td style="padding: 6px;">40 - 45</td></tr>
                <tr style="background: #F25454; color: #FFFFFF;"><td style="padding: 6px;">Poor</td><td style="padding: 6px;">30 - 40</td></tr>
                <tr style="background: #E50000; color: #FFFFFF;"><td style="padding: 6px;">Very Poor</td><td style="padding: 6px;">20 - 30</td></tr>
                <tr style="background: #8B0000; color: #FFFFFF;"><td style="padding: 6px;">Extremely Poor</td><td style="padding: 6px;">&lt; 20</td></tr>
            </table>
        </div>
        """
        st.markdown(legend_table_html, unsafe_allow_html=True)


def get_season_mondays(season_df):
    if not season_df.empty and "Date" in season_df.columns:
        valid_dates = pd.to_datetime(season_df["Date"], errors="coerce").dropna()
        if not valid_dates.empty:
            mondays = (
                (valid_dates - pd.to_timedelta(valid_dates.dt.weekday, unit="D"))
                .dt.date
                .unique()
                .tolist()
            )
            return sorted(mondays, reverse=True)
            
    # Fallback so In-Season can track live before files are uploaded
    today = get_eastern_now().date()
    cur_mon = today - datetime.timedelta(days=today.weekday())
    return [cur_mon - datetime.timedelta(weeks=w) for w in range(4)]


def get_season_default_monday(season_data_df, default_monday):
    mondays = get_season_mondays(season_data_df)
    return mondays[0] if mondays else default_monday

def get_acwr_badge(ratio):
    try:
        r = float(ratio)
        if pd.isna(r) or r == 0:
            return "#64748B", "#F1F5F9", "No Baseline"
        elif r < 0.80:
            return "#D97706", "#FEF3C7", "Underloaded"
        elif 0.80 <= r <= 1.30:
            return "#137333", "#E6F4EA", "Optimal Spot"
        elif 1.30 < r <= 1.50:
            return "#D97706", "#FEF3C7", "Elevated Risk"
        else:
            return "#D93025", "#FCE8E6", "High Spike"
    except Exception:
        return "#64748B", "#F1F5F9", "N/A"


def compute_bball_ewma_calendar(v_df, i_df, ath_name, vol_metrics, int_metrics, end_date=None):
    """
    Calculates Uncoupled Acute:Chronic Workload Ratio across continuous calendar days
    (including off days) using 7-day Acute daily average vs. prior 21-day (Days -28 to -8)
    Chronic daily average, plus EWMA smoothing. Uses top-driver weighting so low-variance
    or unlogged metrics do not dilute genuine fatigue spikes.
    """
    all_metrics = list(dict.fromkeys(vol_metrics + int_metrics))
    cumulative_int_metrics = [
        m for m in int_metrics
        if "speed (max" not in m.lower()
    ]

    v_ath = (
        v_df[v_df["Player"].astype(str).str.strip().str.lower() == str(ath_name).strip().lower()].copy()
        if not v_df.empty and "Player" in v_df.columns
        else pd.DataFrame()
    )
    i_ath = (
        i_df[i_df["Player"].astype(str).str.strip().str.lower() == str(ath_name).strip().lower()].copy()
        if not i_df.empty and "Player" in i_df.columns
        else pd.DataFrame()
    )

    if v_ath.empty and i_ath.empty:
        return pd.DataFrame()

    for df_sub in [v_ath, i_ath]:
        if not df_sub.empty and "Date" in df_sub.columns:
            df_sub["Date"] = pd.to_datetime(df_sub["Date"], errors="coerce").dt.normalize()
            df_sub.dropna(subset=["Date"], inplace=True)

    for m in all_metrics:
        if not v_ath.empty and m in v_ath.columns:
            v_ath[m] = pd.to_numeric(
                v_ath[m].astype(str).str.replace(r"[^0-9.]", "", regex=True), errors="coerce"
            ).fillna(0.0)
        if not i_ath.empty and m in i_ath.columns:
            i_ath[m] = pd.to_numeric(
                i_ath[m].astype(str).str.replace(r"[^0-9.]", "", regex=True), errors="coerce"
            ).fillna(0.0)

    v_daily = v_ath.groupby("Date").sum(numeric_only=True) if not v_ath.empty else pd.DataFrame()
    if not i_ath.empty:
        i_agg = {}
        for c in i_ath.select_dtypes(include=[np.number]).columns:
            c_low = str(c).lower()
            if "speed (max" in c_low:
                i_agg[c] = "max"
            elif "physio intensity" in c_low:
                i_agg[c] = "mean"
            else:
                i_agg[c] = "sum"
        i_daily = i_ath.groupby("Date").agg(i_agg)
    else:
        i_daily = pd.DataFrame()

    overlap_cols = [c for c in i_daily.columns if c in v_daily.columns]
    if overlap_cols:
        i_daily = i_daily.drop(columns=overlap_cols)

    daily_combined = pd.merge(v_daily, i_daily, left_index=True, right_index=True, how="outer").fillna(0.0).sort_index()
    if daily_combined.empty:
        return pd.DataFrame()

    # Expand to full continuous calendar including all off days
    min_date = daily_combined.index.min()
    max_date = daily_combined.index.max()
    if end_date is not None and pd.notna(pd.to_datetime(end_date, errors="coerce")):
        target_end = pd.to_datetime(end_date).normalize()
        if target_end > max_date:
            max_date = target_end

    full_idx = pd.date_range(start=min_date, end=max_date, freq="D")
    active_dates = set(daily_combined.index)

    cal = daily_combined.reindex(full_idx).fillna(0.0).reset_index()
    cal.rename(columns={"index": "Date"}, inplace=True)
    cal["Is_Off_Day"] = ~cal["Date"].isin(active_dates)

    # Uncoupled 7-Day Acute vs. Prior 21-Day Chronic (Days -28 to -8) across calendar days
    # Both windows include off-days symmetrically so rest days don't create a false 25% drop
    for m in all_metrics:
        if m not in cal.columns:
            cal[m] = 0.0

        acute_7d = cal[m].rolling(window=7, min_periods=1).mean()
        # Shift by 7 calendar days so the 21-day chronic window is strictly prior to the current week
        chronic_21d = cal[m].shift(7).rolling(window=21, min_periods=1).mean()
        # Fallback for the first 7 days of tracking before a prior week exists
        chronic_21d = chronic_21d.fillna(cal[m].expanding().mean() * 0.85)

        cal[f"{m}_Acute"] = acute_7d
        cal[f"{m}_Chronic"] = chronic_21d
        cal[f"{m}_ACWR"] = np.where(
            chronic_21d > 0,
            acute_7d / chronic_21d,
            np.nan,
        )

    # Composite Volume & Intensity ACWR: average top 3 highest-stress metrics per category
    # so secondary/low-variance metrics don't mask real spikes
    def top_driver_mean(df_sub, cols, top_n=3):
        valid_cols = [c for c in cols if c in df_sub.columns]
        if not valid_cols:
            return pd.Series(0.0, index=df_sub.index)
        vals = df_sub[valid_cols].to_numpy(dtype=float)
        # Sort each row ascending, ignore NaNs, and average top_n largest values
        sorted_vals = np.sort(np.where(np.isnan(vals), -np.inf, vals), axis=1)[:, -top_n:]
        sorted_vals = np.where(sorted_vals == -np.inf, np.nan, sorted_vals)
        with np.errstate(all="ignore"):
            res = np.nanmean(sorted_vals, axis=1)
        return pd.Series(np.nan_to_num(res, nan=0.0), index=df_sub.index)

    vol_acwr_cols = [f"{m}_ACWR" for m in vol_metrics]
    int_acwr_cols = [f"{m}_ACWR" for m in cumulative_int_metrics]

    cal["Volume_ACWR"] = top_driver_mean(cal, vol_acwr_cols, top_n=3)
    cal["Intensity_ACWR"] = top_driver_mean(cal, int_acwr_cols, top_n=3)
    cal["Combined_ACWR"] = (cal["Volume_ACWR"] + cal["Intensity_ACWR"]) / 2.0

    for m in all_metrics:
        cal[f"{m}_ACWR"] = cal[f"{m}_ACWR"].fillna(0.0)

    return cal

def parse_asym_val(raw_val):
    if pd.isna(raw_val): return 0.0, "Balanced"
    s = str(raw_val).strip().upper()
    num_part = re.findall(r"[-+]?(?:\d*\.\d+|\d+)", s)
    val = float(num_part[0]) if num_part else 0.0
    if "L" in s: return -abs(val), "Left"
    elif "R" in s: return abs(val), "Right"
    else: return (val, ("Right" if val > 0 else ("Left" if val < 0 else "Balanced")))

def resolve_col_val(row, primary_col, alt_cols=[]):
    candidates = [primary_col] + alt_cols
    for col in candidates:
        if (col in row and pd.notna(row[col]) and str(row[col]).strip() != ""):
            return row[col]
    row_keys_norm = {re.sub(r"[^a-zA-Z0-9]", "", str(k)).lower(): k for k in row.index}
    for col in candidates:
        norm = re.sub(r"[^a-zA-Z0-9]", "", str(col)).lower()
        if norm in row_keys_norm:
            matched_key = row_keys_norm[norm]
            if (pd.notna(row[matched_key]) and str(row[matched_key]).strip() != ""):
                return row[matched_key]
    return None

def extract_joint_subtests(df_sub, joint_type="ankle"):
    """
    Splits ankle_data or hip_data into sub-tests based on Direction/Test columns
    and returns a list of (display_label, filtered_df) tuples that actually contain data.
    """
    if df_sub.empty:
        return []

    dir_col = next((c for c in df_sub.columns if "direction" in c.lower() or "test" in c.lower()), None)
    results = []

    if joint_type == "ankle":
        if dir_col:
            s = df_sub[dir_col].astype(str)
            pf_df = df_sub[s.str.contains(r"plantar|pf", case=False, na=False)]
            inv_df = df_sub[s.str.contains(r"inversion|\binv\b", case=False, na=False)]
            ev_df = df_sub[s.str.contains(r"eversion|\bev\b", case=False, na=False)]

            if not pf_df.empty:
                results.append(("Ankle Plantar Flexion", pf_df))
            if not inv_df.empty:
                results.append(("Ankle Inversion", inv_df))
            if not ev_df.empty:
                results.append(("Ankle Eversion", ev_df))

            # Fallback if existing rows didn't have a specific movement label
            if not results:
                results.append(("Ankle Plantar Flexion", df_sub))
        else:
            results.append(("Ankle Plantar Flexion", df_sub))

    elif joint_type == "hip":
        if dir_col:
            s = df_sub[dir_col].astype(str)
            ad_df = df_sub[s.str.contains(r"\bad\b|adduction", case=False, na=False)]
            ab_df = df_sub[s.str.contains(r"\bab\b|abduction", case=False, na=False)]
            ir_df = df_sub[s.str.contains(r"internal|\bir\b", case=False, na=False)]
            er_df = df_sub[s.str.contains(r"external|\ber\b", case=False, na=False)]

            if not ad_df.empty:
                results.append(("Hip Adduction", ad_df))
            if not ab_df.empty:
                results.append(("Hip Abduction", ab_df))
            if not ir_df.empty:
                results.append(("Hip Internal Rotation", ir_df))
            if not er_df.empty:
                results.append(("Hip External Rotation", er_df))

            if not results:
                results.append(("Hip Adduction", df_sub))
        else:
            results.append(("Hip Adduction", df_sub))

    return results
    
# -----------------------------------------------------------------------------
# 5. SIDEBAR NAVIGATION (DYNAMIC ROLES)
# -----------------------------------------------------------------------------
st.sidebar.markdown("### LADY VOLS BASKETBALL")

if st.session_state.get("user_role") == "recovery_only":
    available_views = ["Recovery"]
else:
    available_views = [
        "Individual Profile",
        "Practice Score",
        "Compliance",
        "Weekly Data",
        "Cumulative Load",
        "Workload & ACWR",
        "Testing",
        "Recovery",
        "Tracking",
    ]

main_tab = st.sidebar.radio(
    "Console View:",
    options=available_views,
    index=0,
)

st.sidebar.divider()
st.sidebar.markdown("### DATA MANAGEMENT")

if st.sidebar.button("Refresh Google Sheets Data", use_container_width=True):
    st.cache_data.clear()
    if "recovery_local_state" in st.session_state:
        del st.session_state["recovery_local_state"]
    if "tracking_data" in st.session_state:
        del st.session_state["tracking_data"]
    if "tracking_data_initialized" in st.session_state:
        del st.session_state["tracking_data_initialized"]
    st.sidebar.success("Data reloaded!")
    st.rerun()

if st.sidebar.button("Logout", use_container_width=True):
    st.session_state["authenticated"] = False
    st.session_state["user_role"] = None
    st.rerun()


# -----------------------------------------------------------------------------
# 6. TOP HEADER & DIRECT DOM PRINT TRIGGER
# -----------------------------------------------------------------------------
col_header_title, col_header_btn = st.columns([5, 1.2])

with col_header_title:
    st.markdown(
        """
        <div class="console-header" style="margin-bottom: 0;">
            <span>LADY VOLS BASKETBALL ANALYTICS</span>
            <span style="font-size: 0.9rem; font-weight: 600; background: rgba(255,255,255,0.2); padding: 4px 12px; border-radius: 4px;">PERFORMANCE CONSOLE</span>
        </div>
        """,
        unsafe_allow_html=True,
    )

with col_header_btn:
    st.button("Print Page", key="global_print_btn", use_container_width=True)

components.html(
    """
    <script>
    const parentDoc = window.parent.document;
    function attachPrintListener() {
        const btns = parentDoc.querySelectorAll('button');
        btns.forEach(b => {
            if (b.innerText.includes('Print Page') && !b.getAttribute('data-print-bound')) {
                b.setAttribute('data-print-bound', 'true');
                b.addEventListener('click', (e) => {
                    e.preventDefault();
                    e.stopPropagation();
                    window.parent.print();
                });
            }
        });
    }
    attachPrintListener();
    setInterval(attachPrintListener, 1000);
    </script>
    """,
    height=0,
    width=0,
)

st.markdown("<br>", unsafe_allow_html=True)

# -----------------------------------------------------------------------------
# SEASON NAVIGATION & DYNAMIC DEFAULT SELECTION
# -----------------------------------------------------------------------------
tabs_list = [
    "Summer",
    "Pre-Season",
    "In-Season",
    "Combined Seasons",
    "Team Wellness",
]
detected_season_idx = 0

# Check latest session dates and phase
if not vol_raw.empty and "Date" in vol_raw.columns:
    latest_row = vol_raw.dropna(subset=["Date"]).sort_values("Date").iloc[-1]
    latest_dt = latest_row["Date"]
    s_col = next(
        (c for c in vol_raw.columns if c.lower() in ["season", "phase"]), None
    )
    latest_val = (
        str(latest_row[s_col])
        .lower()
        .replace("-", "")
        .replace(" ", "")
        .replace("_", "")
        if s_col
        else ""
    )

    if latest_dt >= pd.to_datetime("2026-09-21") or "in" in latest_val:
        detected_season_idx = 2
    elif "pre" in latest_val:
        detected_season_idx = 1
    elif "summer" in latest_val:
        detected_season_idx = 0

# Initialize default season in session state using auto-detected value
if "active_season_tab" not in st.session_state:
    st.session_state["active_season_tab"] = tabs_list[detected_season_idx]

# Render modern segmented control pills across the top
active_season = st.segmented_control(
    "Select Season",
    options=tabs_list,
    key="active_season_tab",
    selection_mode="single",
    label_visibility="collapsed",
)

# Map selections to boolean variables
season_tab_summer = active_season == "Summer"
season_tab_preseason = active_season == "Pre-Season"
season_tab_inseason = active_season == "In-Season"
season_tab_combined = active_season == "Combined Seasons"
season_tab_wellness = active_season == "Team Wellness"


# -----------------------------------------------------------------------------
# 7. DASHBOARD RENDER ENGINE PER SEASON
# -----------------------------------------------------------------------------
def render_dashboard_content(season_label, season_key):
    st.markdown(f"<div style='font-weight:700; color:#64748B; margin-bottom:12px; font-size:0.9rem;'>CURRENT ACTIVE SEASON: <span style='color:#FF8200;'>{season_label.upper()}</span></div>", unsafe_allow_html=True)
    
    vol_data = filter_by_season(vol_raw, season_label)
    int_data = filter_by_season(int_raw, season_label)
    comp_data = filter_by_season(comp_raw, season_label)
    weekly_data = filter_by_season(weekly_raw, season_label)
    cmj_data = filter_by_season(cmj_raw, season_label)
    nordic_data = filter_by_season(nordic_raw, season_label)
    belt_squat_data = filter_by_season(belt_squat_raw, season_label)
    ankle_data = filter_by_season(ankle_raw, season_label)
    knee_data = filter_by_season(knee_raw, season_label)
    hip_data = filter_by_season(hip_raw, season_label)

    roster_players = (
        roster_raw["Name"].tolist()
        if not roster_raw.empty
        else (vol_data["Player"].unique().tolist() if not vol_data.empty else [])
    )

    compliance_metrics = [
        ("Speed (MPH)", "Max Speed", "mph"),
        ("Distance (mi)", "Distance", "mi"),
        ("High Metabolic Power Distance (m)", "High Metabolic Power", "m"),
        ("Accels", "Accels", ""),
        ("Decels", "Decels", ""),
        ("Sprints", "Sprints", "cnt"),
        ("MCTs", "MCTs", "cnt"),
        ("FCTs", "FCTs", "cnt"),
    ]

   # TAB 1: INDIVIDUAL PROFILE
    if main_tab == "Individual Profile":
        c_sel, c_dt_top, c_sess_top = st.columns([2, 1.5, 1.5])
        with c_sel:
            selected_player = st.selectbox(
                "Select Athlete Profile:", roster_players, key=f"sel_player_{season_key}"
            )

        ath_p_dates = (
            vol_data[vol_data["Player"] == selected_player]
            .sort_values("Date", ascending=False)["Date_Str"]  # Add this sort_values line
            .dropna().unique().tolist()
            if not vol_data.empty
            else []
        )
        ath_cmj_dates = (
            cmj_data[cmj_data["Name"] == selected_player]["Date_Str"].dropna().unique().tolist()
            if not cmj_data.empty and "Name" in cmj_data.columns
            else []
        )
        combined_ath_dates = sorted(list(set(ath_p_dates + ath_cmj_dates)), reverse=True)

        with c_dt_top:
            selected_ind_date = st.selectbox(
                f"Select Session Date ({season_label}):",
                options=combined_ath_dates if combined_ath_dates else ["No dates found"],
                format_func=format_date_clean,
                key=f"sel_ind_top_date_{season_key}",
            )

        with c_sess_top:
            ath_day_v = (
                vol_data[
                    (vol_data["Player"] == selected_player)
                    & (vol_data["Date_Str"] == str(selected_ind_date))
                ]
                if not vol_data.empty
                else pd.DataFrame()
            )
            ath_sessions = (
                [s for s in ath_day_v["Session_Label"].dropna().unique().tolist() if str(s).strip() != ""]
                if not ath_day_v.empty and "Session_Label" in ath_day_v.columns
                else []
            )

            if len(ath_sessions) > 1:
                selected_ind_session = st.selectbox(
                    "Select Session Type:",
                    options=["Combined"] + sorted(ath_sessions),
                    key=f"sel_ind_session_{season_key}",
                )
            else:
                selected_ind_session = ath_sessions[0] if ath_sessions else "Combined"
                st.markdown(
                    f"<div style='padding-top: 28px; font-weight: 700; color: #64748B; font-size: 0.88rem;'>Type: <span style='color:#0F172A;'>{selected_ind_session}</span></div>",
                    unsafe_allow_html=True,
                )
        p_row = (
            roster_raw[roster_raw["Name"] == selected_player]
            if not roster_raw.empty
            else pd.DataFrame()
        )
        p_pos = (
            p_row["Position"].values[0]
            if not p_row.empty
            else "Guard / Forward | #00"
        )
        p_img = (
            p_row["Picture"].values[0]
            if not p_row.empty
            else "https://via.placeholder.com/80"
        )

        st.markdown(
            f"""
                <div class="athlete-card">
                    <img src="{p_img}" class="athlete-avatar">
                    <div class="athlete-info">
                        <h2 style="margin:0; font-size:1.4rem; font-weight:700; color:#0F172A;">{selected_player}</h2>
                        <p style="margin:2px 0 0 0; color:#64748B; font-size:0.88rem;">{p_pos}</p>
                    </div>
                </div>
            """,
            unsafe_allow_html=True,
        )

        # 1. Workload Exposure & Compliance Grid
        st.markdown(
            '<div class="vball-section-title">1. Workload Exposure & Compliance Grid</div>',
            unsafe_allow_html=True,
        )

        p_comp_season = (
            comp_data[comp_data["Player"] == selected_player].sort_values("Date")
            if not comp_data.empty
            else pd.DataFrame()
        )
        p_comp_all = (
            comp_raw[comp_raw["Player"] == selected_player].sort_values("Date")
            if not comp_raw.empty
            else pd.DataFrame()
        )

        if not p_comp_season.empty:
            for row_idx in range(0, len(compliance_metrics), 2):
                col1, col2 = st.columns(2)
                cols = [col1, col2]
                for j in range(2):
                    metric_idx = row_idx + j
                    if metric_idx < len(compliance_metrics):
                        col_name, display_title, unit = compliance_metrics[metric_idx]
                        subcard_html = render_metric_subcard_html(p_comp_season, p_comp_all, col_name, display_title, unit)
                        with cols[j]:
                            st.markdown(subcard_html, unsafe_allow_html=True)
        else:
            st.info(f"No compliance and workload data recorded for {selected_player} in {season_label}.")

        st.divider()

        # 2. Practice Performance & Score Trends
        st.markdown(
            '<div class="vball-section-title">2. Practice Performance & Score Trends</div>',
            unsafe_allow_html=True,
        )
        col_g1, col_g2 = st.columns(2)

        with col_g1:
            st.markdown("#### Practice Score History")
            v_p = (
                vol_data[vol_data["Player"] == selected_player].sort_values("Date")
                if not vol_data.empty
                else pd.DataFrame()
            )

            if not v_p.empty:
                score_history = []
                for d_str in v_p["Date_Str"].unique():
                    _, _, v_sc, i_sc, c_sc, *_ = compute_practice_tables(
                        selected_player, d_str, vol_raw, int_raw
                    )
                    score_history.append(
                        {
                            "Date": format_date_clean(d_str),
                            "Volume Score": v_sc,
                            "Intensity Score": i_sc,
                            "Combined Score": c_sc,
                        }
                    )

                df_score_trend = pd.DataFrame(score_history)

                fig1 = px.line(
                    df_score_trend,
                    x="Date",
                    y=["Volume Score", "Intensity Score", "Combined Score"],
                    markers=True,
                    color_discrete_sequence=["#FF8200", "#38BDF8", "#58595B"],
                )
                fig1.update_layout(
                    margin=dict(l=0, r=0, t=10, b=0),
                    height=230,
                    plot_bgcolor="rgba(0,0,0,0)",
                    paper_bgcolor="rgba(0,0,0,0)",
                    xaxis=dict(
                        type="category",
                        tickfont=dict(color="#64748B", size=11),
                    ),
                    legend=dict(
                        orientation="h",
                        yanchor="bottom",
                        y=1.02,
                        xanchor="right",
                        x=1,
                        title=None,
                    ),
                )
                st.plotly_chart(
                    fig1,
                    use_container_width=True,
                    key=f"chart_trend_{season_key}",
                )
            else:
                st.info(f"No practice scores recorded for {selected_player} in {season_label}.")

        active_p_date = (
            selected_ind_date
            if selected_ind_date in ath_p_dates
            else (ath_p_dates[0] if ath_p_dates else None)
        )

        if active_p_date:
            (
                vol_df,
                int_df,
                vol_score,
                int_score,
                comb_score,
                mins,
                wk,
                dy,
                sess_type,
            ) = compute_practice_tables(
                selected_player,
                active_p_date,
                vol_raw,
                int_raw,
                session_select=selected_ind_session,
            )

            wk_str = str(wk).replace("Week ", "")
            dy_str = str(dy).replace("Day ", "")
            clean_date = format_date_clean(active_p_date)

            with col_g2:
                st.markdown(
                    f"#### Practice Metrics ({clean_date} &bull; {selected_ind_session})"
                )
                st.markdown(
                    f"""
                        <div style="margin-bottom: 12px; display: flex; gap: 10px; align-items: center;">
                            <span style="background:#F1F5F9; border:1px solid #E2E8F0; color:#475569; padding:4px 10px; border-radius:6px; font-weight:600; font-size:0.8rem;">Minutes: {mins}</span>
                            <span style="background:#F1F5F9; border:1px solid #E2E8F0; color:#475569; padding:4px 10px; border-radius:6px; font-weight:600; font-size:0.8rem;">Week {wk_str}</span>
                            <span style="background:#F1F5F9; border:1px solid #E2E8F0; color:#475569; padding:4px 10px; border-radius:6px; font-weight:600; font-size:0.8rem;">Day {dy_str}</span>
                            <span style="background:#EFF6FF; border:1px solid #BFDBFE; color:#1D4ED8; padding:4px 10px; border-radius:6px; font-weight:700; font-size:0.8rem;">{sess_type}</span>
                        </div>
                    """,
                    unsafe_allow_html=True,
                )

                col_v_sc, col_i_sc, col_c_sc = st.columns(3)
                v_bg, v_fg = get_vball_color(vol_score)
                i_bg, i_fg = get_vball_color(int_score)
                c_bg, c_fg = get_vball_color(comb_score)

                with col_v_sc:
                    st.markdown(
                        f"""
                            <div style="background:#FFFFFF; border:1px solid #E2E8F0; border-radius:8px; padding:10px; text-align:center;">
                                <div style="font-weight: 700; color: #64748B; font-size: 0.85rem;">VOLUME SCORE</div>
                                <div style="font-size: 1.8rem; font-weight: 800; padding: 4px 0; border-radius: 6px; background-color: {v_bg}; color: {v_fg}; margin-top: 4px;">{vol_score}</div>
                            </div>
                        """,
                        unsafe_allow_html=True,
                    )
                with col_i_sc:
                    st.markdown(
                        f"""
                            <div style="background:#FFFFFF; border:1px solid #E2E8F0; border-radius:8px; padding:10px; text-align:center;">
                                <div style="font-weight: 700; color: #64748B; font-size: 0.85rem;">INTENSITY SCORE</div>
                                <div style="font-size: 1.8rem; font-weight: 800; padding: 4px 0; border-radius: 6px; background-color: {i_bg}; color: {i_fg}; margin-top: 4px;">{int_score}</div>
                            </div>
                        """,
                        unsafe_allow_html=True,
                    )
                with col_c_sc:
                    st.markdown(
                        f"""
                            <div style="background:#FFFFFF; border:1px solid #E2E8F0; border-radius:8px; padding:10px; text-align:center;">
                                <div style="font-weight: 700; color: #58595B; font-size: 0.85rem;">COMBINED SCORE</div>
                                <div style="font-size: 1.8rem; font-weight: 800; padding: 4px 0; border-radius: 6px; background-color: {c_bg}; color: {c_fg}; margin-top: 4px;">{comb_score}</div>
                            </div>
                        """,
                        unsafe_allow_html=True,
                    )

            col_v_tbl, col_i_tbl = st.columns(2)
            with col_v_tbl:
                st.markdown('<div style="font-weight:700; font-size:0.9rem; margin: 10px 0 5px 0;">Volume Breakdown</div>', unsafe_allow_html=True)
                st.markdown(render_vball_table(vol_df), unsafe_allow_html=True)
            with col_i_tbl:
                st.markdown('<div style="font-weight:700; font-size:0.9rem; margin: 10px 0 5px 0;">Intensity Breakdown</div>', unsafe_allow_html=True)
                st.markdown(render_vball_table(int_df), unsafe_allow_html=True)

        st.divider()

        # SECTION 3: CMJ
        st.markdown(
            '<div class="vball-section-title">3. Jump Performance & RSI Tracking</div>',
            unsafe_allow_html=True,
        )

        render_cmj_tscore_standards(
            selected_player,
            cmj_raw,
            target_date_str=selected_ind_date,
            widget_key_suffix=f"ind_{season_key}"
        )
        st.markdown("<br>", unsafe_allow_html=True)

        st.divider()

        # SECTION 4: WEEKLY DATA
        st.markdown(
            '<div class="vball-section-title">4. Weekly Output vs. Team Averages</div>',
            unsafe_allow_html=True,
        )

        p_weekly = (
            weekly_data[weekly_data["Player"] == selected_player]
            if not weekly_data.empty
            else pd.DataFrame()
        )
        t_weekly_avg = (
            (
                weekly_data.groupby("Week")
                .agg({
                    "Distance (mi)": "mean",
                    "High Speed Distance (mi)": "mean",
                    "Accels": "mean",
                    "Decels": "mean",
                })
                .reset_index()
            )
            if not weekly_data.empty
            else pd.DataFrame(
                columns=["Week", "Distance (mi)", "High Speed Distance (mi)", "Accels", "Decels"]
            )
        )

        all_weeks = t_weekly_avg["Week"].tolist() if not t_weekly_avg.empty else []

        col_p1, col_p2 = st.columns(2)
        with col_p1:
            fig_ind_td = create_team_bar_athlete_line_chart(
                all_weeks,
                t_weekly_avg.get("Distance (mi)", []),
                p_weekly.get("Distance (mi)", []),
                f"Total Distance (mi) — {selected_player}",
                selected_player,
                "#FF8200",
            )
            st.plotly_chart(fig_ind_td, use_container_width=True, key=f"td_chart_{season_key}")

            fig_ind_aal = create_team_bar_athlete_line_chart(
                all_weeks,
                t_weekly_avg.get("Accels", []),
                p_weekly.get("Accels", []),
                f"AAL — {selected_player}",
                selected_player,
                "#38BDF8",
            )
            st.plotly_chart(fig_ind_aal, use_container_width=True, key=f"aal_chart_{season_key}")

        with col_p2:
            fig_ind_hsd = create_team_bar_athlete_line_chart(
                all_weeks,
                t_weekly_avg.get("High Speed Distance (mi)", []),
                p_weekly.get("High Speed Distance (mi)", []),
                f"High Speed Distance (mi) — {selected_player}",
                selected_player,
                "#FF8200",
            )
            st.plotly_chart(fig_ind_hsd, use_container_width=True, key=f"hsd_chart_{season_key}")

            fig_ind_dl = create_team_bar_athlete_line_chart(
                all_weeks,
                t_weekly_avg.get("Decels", []),
                p_weekly.get("Decels", []),
                f"Decels — {selected_player}",
                selected_player,
                "#38BDF8",
            )
            st.plotly_chart(fig_ind_dl, use_container_width=True, key=f"dl_chart_{season_key}")

        st.divider()

        # SECTION 5: ATHLETE RECOVERY LOG
        st.markdown(
            '<div class="vball-section-title">5. Athlete Recovery Log & Duration Summary</div>',
            unsafe_allow_html=True,
        )

        local_now_rec_p = get_eastern_now()
        today_rec_p = local_now_rec_p.date()
        current_mon_rec_p = today_rec_p - datetime.timedelta(days=today_rec_p.weekday())

        initial_rec_mon = get_season_default_monday(vol_data, current_mon_rec_p)

        c_rec_prof_wk, _ = st.columns([1, 2])
        with c_rec_prof_wk:
            sel_rec_prof_mon = st.date_input(
                f"Select Recovery Week Starting ({season_label}):",
                value=initial_rec_mon,
                key=f"ind_prof_rec_week_picker_{season_key}",
            )
            if sel_rec_prof_mon.weekday() != 0:
                sel_rec_prof_mon = sel_rec_prof_mon - datetime.timedelta(days=sel_rec_prof_mon.weekday())
            sel_rec_prof_mon_str = sel_rec_prof_mon.strftime("%Y-%m-%d")

        p_rec_rows = []
        if "recovery_local_state" in st.session_state and isinstance(st.session_state.recovery_local_state, dict):
            for r_key, dur_str in st.session_state.recovery_local_state.items():
                parts = r_key.split("|")
                if len(parts) == 4:
                    r_wk, r_ath, r_stn, r_day = parts[0], parts[1], parts[2], parts[3]
                    if r_ath.strip() == selected_player.strip() and r_wk.strip() == sel_rec_prof_mon_str:
                        dur_clean = pd.to_numeric(dur_str, errors="coerce")
                        dur_val = int(dur_clean) if pd.notna(dur_clean) else 0
                        p_rec_rows.append({
                            "Week_Starting": r_wk,
                            "Athlete": r_ath,
                            "Station": r_stn,
                            "Day": r_day,
                            "Duration_Minutes": dur_val,
                        })

        p_rec_df = pd.DataFrame(p_rec_rows) if p_rec_rows else pd.DataFrame(columns=["Week_Starting", "Athlete", "Station", "Day", "Duration_Minutes"])

        p_rec_count = len(p_rec_df)
        p_rec_duration = int(p_rec_df["Duration_Minutes"].sum()) if not p_rec_df.empty else 0
        p_top_stn = p_rec_df["Station"].value_counts().idxmax() if not p_rec_df.empty else "N/A"

        hrs_p = p_rec_duration // 60
        mins_p = p_rec_duration % 60
        p_time_str = f"{hrs_p}h {mins_p}m" if hrs_p > 0 else f"{mins_p}m"

        r_col1, r_col2, r_col3 = st.columns(3)
        with r_col1:
            st.metric("Total Stations Used", p_rec_count)
        with r_col2:
            st.metric("Total Recovery Duration", p_time_str, help=f"{p_rec_duration} minutes total")
        with r_col3:
            st.metric("Top Station", p_top_stn)

        days_order = [
            ("Monday", "Mon"),
            ("Tuesday", "Tue"),
            ("Wednesday", "Wed"),
            ("Thursday", "Thu"),
            ("Friday", "Fri"),
            ("Saturday", "Sat"),
            ("Sunday", "Sun"),
        ]

        if not p_rec_df.empty:
            day_stations_map = {}
            for _, row in p_rec_df.iterrows():
                raw_day = str(row.get("Day", ""))
                stn = str(row.get("Station", ""))
                dur = row.get("Duration_Minutes", 0)
                stn_display = f"{stn} ({dur}m)" if dur > 0 else stn
                day_key = next(
                    (full for full, _ in days_order if full in raw_day),
                    raw_day,
                )
                if day_key not in day_stations_map:
                    day_stations_map[day_key] = []
                day_stations_map[day_key].append(stn_display)

            days_grid_html = ""
            for full_day, short_day in days_order:
                stations_list = day_stations_map.get(full_day, [])

                if stations_list:
                    stations_html = "".join([
                        f'<div style="background:#FFFFFF; border:1px solid #E2E8F0; border-left:3px solid #FF8200; border-radius:4px; padding:4px 8px; margin-top:4px; font-weight:700; color:#0F172A; font-size:0.78rem; text-align:center;">{stn}</div>'
                        for stn in stations_list
                    ])
                    card_style = "background:#FFFFFF; border:1px solid #CBD5E1; border-radius:8px; padding:10px; flex:1; min-width:0;"
                    header_color = "#FF8200"
                else:
                    stations_html = '<div style="color:#94A3B8; font-size:0.75rem; text-align:center; margin-top:8px; font-style:italic;">—</div>'
                    card_style = "background:#F8FAFC; border:1px solid #E2E8F0; border-radius:8px; padding:10px; flex:1; min-width:0;"
                    header_color = "#64748B"

                days_grid_html += (
                    f'<div style="{card_style}">'
                    f'<div style="font-weight:700; color:{header_color}; font-size:0.8rem; text-align:center; border-bottom:1px solid #E2E8F0; padding-bottom:4px; text-transform:uppercase;">{short_day}</div>'
                    f"{stations_html}"
                    "</div>"
                )

            ind_rec_card_html = (
                f'<div style="background:#FFFFFF; border:1px solid #E2E8F0; border-radius:10px; padding:16px; margin-top:14px; margin-bottom:16px; box-shadow:0 1px 3px rgba(0,0,0,0.02);">'
                f'<div style="display:flex; gap:10px; width:100%;">{days_grid_html}</div>'
                f'</div>'
            )
            st.markdown(ind_rec_card_html, unsafe_allow_html=True)
        else:
            st.info(f"No recovery stations logged for {selected_player} during the week of {sel_rec_prof_mon_str}.")

        st.divider()

        # ==========================================
        # SECTION 6: INDIVIDUAL PROFILE LIVE SUMMARY
        # ==========================================
        st.markdown(
            '<div class="vball-section-title">6. In-Practice Live Tracking Summary</div>',
            unsafe_allow_html=True,
        )

        TRACKED_METRICS = [
            "Turnovers",
            "Not Crashing",
            "No Box Outs",
            "Not Calling Back",
            "Fouls",
        ]

        # 1. Parse logged tracking rows from session state & CLEAN METRIC NAMES
        ind_track_rows = []
        for k, v in st.session_state.get("tracking_data", {}).items():
            parts = k.split("|")
            if len(parts) == 4:
                try:
                    val_num = int(pd.to_numeric(v, errors="coerce"))
                except Exception:
                    val_num = 0

                if val_num > 0:
                    raw_wk = parts[0].strip()
                    raw_dt = parts[1].strip()
                    raw_met = parts[3].strip()

                    # Normalize dates
                    try:
                        wk_clean = pd.to_datetime(raw_wk).strftime("%Y-%m-%d")
                    except Exception:
                        wk_clean = raw_wk

                    try:
                        dt_clean = pd.to_datetime(raw_dt).strftime("%Y-%m-%d")
                    except Exception:
                        dt_clean = raw_dt

                    # Strip any timestamps that leaked into the metric string
                    clean_met = re.sub(r'\d{1,2}:\d{2}:\d{2}.*$', '', raw_met).strip()
                    for tm in TRACKED_METRICS:
                        if clean_met.lower().startswith(tm.lower()):
                            clean_met = tm
                            break

                    ind_track_rows.append({
                        "Week_Starting": wk_clean,
                        "Date": dt_clean,
                        "Athlete": parts[2].strip(),
                        "Metric": clean_met,
                        "Count": val_num,
                    })

        ind_track_df = (
            pd.DataFrame(ind_track_rows)
            if ind_track_rows
            else pd.DataFrame(
                columns=["Week_Starting", "Date", "Athlete", "Metric", "Count"]
            )
        )

        # 2. CONSOLIDATE & SUM DUPLICATE METRIC ENTRIES
        if not ind_track_df.empty:
            ind_track_df["Count"] = pd.to_numeric(
                ind_track_df["Count"], errors="coerce"
            ).fillna(0).astype(int)
            
            ind_track_df = ind_track_df.groupby(
                ["Week_Starting", "Date", "Athlete", "Metric"], as_index=False
            )["Count"].sum()

        p_ind_track = (
            ind_track_df[
                ind_track_df["Athlete"].astype(str).str.strip().str.lower()
                == str(selected_player).strip().lower()
            ]
            if not ind_track_df.empty
            else pd.DataFrame(
                columns=["Week_Starting", "Date", "Athlete", "Metric", "Count"]
            )
        )

        # 3. Week Selection
        today = pd.Timestamp.now().date()
        current_monday = today - pd.Timedelta(days=today.weekday())

        existing_mondays = (
            get_season_mondays(vol_data)
            if "vol_data" in locals() and vol_data is not None
            else []
        )

        all_mondays = sorted(
            list(set(existing_mondays + [current_monday])),
            reverse=True,
        )

        c_tr_wk, _ = st.columns([1, 2])
        with c_tr_wk:
            sel_ind_mon = st.selectbox(
                f"Select Week Starting ({season_label}):",
                options=all_mondays,
                index=0,
                format_func=lambda d: (
                    f"{d.strftime('%Y-%m-%d')} (Current Week)"
                    if d == current_monday
                    else d.strftime("%Y-%m-%d (Monday)")
                ),
                key=f"ind_prof_track_week_picker_{season_key}",
            )
            sel_ind_mon_str = sel_ind_mon.strftime("%Y-%m-%d")

        # 4. Filter entries for chosen week
        p_ind_track_wk = (
            p_ind_track[p_ind_track["Week_Starting"] == sel_ind_mon_str].copy()
            if not p_ind_track.empty
            else pd.DataFrame(
                columns=["Week_Starting", "Date", "Athlete", "Metric", "Count"]
            )
        )

        def get_count(metric_patterns):
            if p_ind_track_wk.empty:
                return 0
            lowered = [p.lower() for p in metric_patterns]
            filtered = p_ind_track_wk[
                p_ind_track_wk["Metric"]
                .astype(str)
                .str.strip()
                .str.lower()
                .isin(lowered)
            ]
            return int(pd.to_numeric(filtered["Count"], errors="coerce").fillna(0).sum())

        metric_counts = {
            "Turnovers": get_count(["turnover", "turnovers"]),
            "Not Crashing": get_count(["not crashing"]),
            "No Box Outs": get_count(["no box out", "no box outs"]),
            "Not Calling Back": get_count(["not calling back"]),
            "Fouls": get_count(["foul", "fouls", "personal foul"]),
        }

        # 5. Vertical Card Summary
        st.markdown("##### Weekly Totals")
        summary_col, _ = st.columns([1, 1])
        with summary_col:
            for label, val in metric_counts.items():
                val_badge_color = "#FF8200" if val > 0 else "#94A3B8"
                st.markdown(
                    f"""
                    <div style="display: flex; justify-content: space-between; align-items: center; 
                                padding: 8px 14px; margin-bottom: 6px; background-color: #F8FAFC; 
                                border: 1px solid #E2E8F0; border-radius: 8px;">
                        <span style="font-weight: 600; color: #1E293B; font-size: 14px;">{label}</span>
                        <span style="background-color: {val_badge_color}; color: #FFFFFF; font-weight: 700; 
                                     padding: 2px 10px; border-radius: 999px; font-size: 13px;">{val}</span>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

        # 6. Daily Breakdown Table
        st.markdown(f"#### Daily Breakdown for Week of {sel_ind_mon_str}")

        if not p_ind_track_wk.empty:
            p_ind_track_wk["Count"] = pd.to_numeric(
                p_ind_track_wk["Count"], errors="coerce"
            ).fillna(0).astype(int)

            pivot_ind_track = p_ind_track_wk.pivot_table(
                index="Metric",
                columns="Date",
                values="Count",
                aggfunc="sum",
                fill_value=0,
            )

            all_indices = list(
                dict.fromkeys(TRACKED_METRICS + list(pivot_ind_track.index))
            )
            pivot_ind_track = pivot_ind_track.reindex(index=all_indices, fill_value=0)
            pivot_ind_track["Total"] = pivot_ind_track.sum(axis=1).astype(int)

            formatted_cols = {}
            for col in pivot_ind_track.columns:
                if col != "Total":
                    try:
                        formatted_cols[col] = pd.to_datetime(col).strftime("%a (%m/%d)")
                    except Exception:
                        formatted_cols[col] = str(col)
                else:
                    formatted_cols[col] = "Total"

            pivot_display = pivot_ind_track.rename(columns=formatted_cols).reset_index()

            html_table = '<table class="vball-table" style="margin-top: 10px; width: 100%;"><thead><tr>'
            for col in pivot_display.columns:
                bg_style = (
                    "background-color: #FF8200; color: #FFFFFF;"
                    if col == "Total"
                    else "background-color: #F1F5F9; color: #475569;"
                )
                html_table += f'<th style="{bg_style}">{col}</th>'
            html_table += "</tr></thead><tbody>"

            for _, row in pivot_display.iterrows():
                html_table += "<tr>"
                for col in pivot_display.columns:
                    raw_val = row[col]
                    if col == "Metric" or col == "index":
                        html_table += f'<td style="font-weight: 700; text-align: left !important; padding-left: 16px;">{raw_val}</td>'
                    else:
                        try:
                            val = int(pd.to_numeric(raw_val, errors="coerce"))
                        except Exception:
                            val = 0

                        if col == "Total":
                            html_table += f'<td><span style="background-color: #FF8200; color: #FFFFFF; font-weight: 800; padding: 2px 10px; border-radius: 6px;">{val}</span></td>'
                        else:
                            val_display = (
                                f'<span style="font-weight: 600; color: #0F172A;">{val}</span>'
                                if val > 0
                                else '<span style="color: #94A3B8;">0</span>'
                            )
                            html_table += f"<td>{val_display}</td>"
                html_table += "</tr>"
            html_table += "</tbody></table>"

            st.markdown(html_table, unsafe_allow_html=True)
        else:
            st.info(
                f"No in-practice tracking metrics logged for {selected_player} during the week of {sel_ind_mon_str}."
            )

        st.divider()

        # SECTION 7: ASSESSMENT RECORDS
        st.markdown(
            '<div class="vball-section-title">7. Additional Assessment Records</div>',
            unsafe_allow_html=True,
        )

        ind_records = []

        def get_formatted_peak(df_sub):
            if df_sub.empty:
                return None, None
            
            l_col = next((c for c in df_sub.columns if "l max force" in c.lower() or "left max" in c.lower()), None)
            r_col = next((c for c in df_sub.columns if "r max force" in c.lower() or "right max" in c.lower()), None)
            
            if l_col and r_col:
                df_sub["Peak_Val"] = df_sub[[l_col, r_col]].apply(pd.to_numeric, errors="coerce").max(axis=1)
                valid_rows = df_sub.dropna(subset=["Peak_Val"])
                if valid_rows.empty:
                    return None, None
                
                best_row = valid_rows.sort_values("Peak_Val", ascending=False).iloc[0]
                l_val = pd.to_numeric(best_row[l_col], errors="coerce")
                r_val = pd.to_numeric(best_row[r_col], errors="coerce")
                
                l_str = f"{l_val:.1f} N" if pd.notna(l_val) else "N/A"
                r_str = f"{r_val:.1f} N" if pd.notna(r_val) else "N/A"
                
                return f"{l_str} / {r_str}", format_date_clean(best_row.get("Date"))
            else:
                return None, None

        # 1. Knee
        p_knee_ind = knee_data[knee_data["Name"] == selected_player].copy() if not knee_data.empty and "Name" in knee_data.columns else pd.DataFrame()
        if not p_knee_ind.empty:
            dir_col = next((c for c in p_knee_ind.columns if "direction" in c.lower() or "test" in c.lower()), None)
            ke_df = p_knee_ind[p_knee_ind[dir_col].astype(str).str.contains("Extension", case=False, na=False)] if dir_col else p_knee_ind
            kf_df = p_knee_ind[p_knee_ind[dir_col].astype(str).str.contains("Flexion", case=False, na=False)] if dir_col else pd.DataFrame()

            val, dt = get_formatted_peak(ke_df)
            if val:
                ind_records.append({"Assessment": "Knee Extension (L/R)", "Peak Value": val, "Date": dt})

            val, dt = get_formatted_peak(kf_df)
            if val:
                ind_records.append({"Assessment": "Knee Flexion (L/R)", "Peak Value": val, "Date": dt})

        # 2. Hip (Adduction, Abduction, Internal Rotation, External Rotation)
        p_hip_ind = hip_data[hip_data["Name"] == selected_player].copy() if not hip_data.empty and "Name" in hip_data.columns else pd.DataFrame()
        for hip_lbl, sub_df in extract_joint_subtests(p_hip_ind, joint_type="hip"):
            val, dt = get_formatted_peak(sub_df)
            if val:
                ind_records.append({"Assessment": f"{hip_lbl} (L/R)", "Peak Value": val, "Date": dt})

        # 5. Ankle (Plantar Flexion, Inversion, Eversion)
        p_ank_ind = ankle_data[ankle_data["Name"] == selected_player].copy() if not ankle_data.empty and "Name" in ankle_data.columns else pd.DataFrame()
        for ank_lbl, sub_df in extract_joint_subtests(p_ank_ind, joint_type="ankle"):
            val, dt = get_formatted_peak(sub_df)
            if val:
                ind_records.append({"Assessment": f"{ank_lbl} (L/R)", "Peak Value": val, "Date": dt})
                
        # 3. NordBord
        p_nord_ind = nordic_data[nordic_data["Name"] == selected_player].copy() if not nordic_data.empty and "Name" in nordic_data.columns else pd.DataFrame()
        if not p_nord_ind.empty:
            t_c = next((c for c in p_nord_ind.columns if "test" in c.lower()), None)
            if t_c:
                for test_type_val in p_nord_ind[t_c].dropna().unique():
                    sub_df = p_nord_ind[p_nord_ind[t_c] == test_type_val]
                    val, dt = get_formatted_peak(sub_df)
                    if val:
                        ind_records.append({"Assessment": f"NordBord ({test_type_val}) (L/R)", "Peak Value": val, "Date": dt})
            else:
                val, dt = get_formatted_peak(p_nord_ind)
                if val:
                    ind_records.append({"Assessment": "NordBord Hamstring (L/R)", "Peak Value": val, "Date": dt})

        # 4. Harness Belt Squat
        p_bs_ind = belt_squat_data[belt_squat_data["Name"] == selected_player].copy() if not belt_squat_data.empty and "Name" in belt_squat_data.columns else pd.DataFrame()
        if not p_bs_ind.empty:
            f_c = next((c for c in p_bs_ind.columns if "peak vertical force" in c.lower() or "force" in c.lower()), None)
            if f_c:
                p_bs_ind["PVF"] = pd.to_numeric(p_bs_ind[f_c].astype(str).str.replace(r"[^0-9.]", "", regex=True), errors="coerce")
                valid_bs = p_bs_ind.dropna(subset=["PVF"])
                if not valid_bs.empty:
                    best_bs = valid_bs.sort_values("PVF", ascending=False).iloc[0]
                    ind_records.append({"Assessment": "Harness Belt Squat", "Peak Value": f"{best_bs['PVF']:.1f} N", "Date": format_date_clean(best_bs.get("Date"))})

        # 5. Ankle
        p_ank_ind = ankle_data[ankle_data["Name"] == selected_player].copy() if not ankle_data.empty and "Name" in ankle_data.columns else pd.DataFrame()
        if not p_ank_ind.empty:
            val, dt = get_formatted_peak(p_ank_ind)
            if val:
                ind_records.append({"Assessment": "Ankle Plantar Flexion (L/R)", "Peak Value": val, "Date": dt})

        if ind_records:
            st.markdown(render_vball_table(pd.DataFrame(ind_records)), unsafe_allow_html=True)
        else:
            st.info(f"No additional assessment logs found for {selected_player} in {season_label}.")

    # TAB 2: PRACTICE SCORE
    elif main_tab == "Practice Score":
        c_d, c_sess = st.columns([2, 2])
        with c_d:
            available_dates = (
                vol_data["Date_Str"].sort_values(ascending=False).unique()
                if not vol_data.empty
                else []
            )
            session_date = st.selectbox(
                "Select Session Date:",
                available_dates,
                format_func=format_date_clean,
                key=f"sel_ps_date_{season_key}",
            )

        with c_sess:
            day_records = (
                vol_data[vol_data["Date_Str"] == str(session_date)]
                if not vol_data.empty
                else pd.DataFrame()
            )
            distinct_sessions = []
            if "Session_Label" in day_records.columns and not day_records.empty:
                distinct_sessions = [
                    s for s in day_records["Session_Label"].dropna().unique() if str(s).strip() != ""
                ]

            if len(distinct_sessions) > 1:
                session_options = ["Combined"] + sorted(distinct_sessions)
                selected_team_session = st.selectbox(
                    "Select Session Type:",
                    options=session_options,
                    key=f"sel_ps_session_{season_key}",
                )
            else:
                selected_team_session = distinct_sessions[0] if distinct_sessions else "Combined"
                st.markdown(
                    f"<div style='padding-top: 28px; font-weight: 700; color: #64748B; font-size: 0.88rem;'>Type: <span style='color:#0F172A;'>{selected_team_session}</span></div>",
                    unsafe_allow_html=True,
                )

        st.markdown("<br>", unsafe_allow_html=True)

        for player_name in roster_players:
            p_row = (
                roster_raw[roster_raw["Name"] == player_name]
                if not roster_raw.empty
                else pd.DataFrame()
            )
            p_pos = (
                p_row["Position"].values[0]
                if not p_row.empty
                else "Guard / Forward"
            )
            p_img = (
                p_row["Picture"].values[0]
                if not p_row.empty
                else "https://via.placeholder.com/70"
            )

            (
                vol_df,
                int_df,
                vol_score,
                int_score,
                comb_score,
                mins,
                wk,
                dy,
                sess_type,
            ) = compute_practice_tables(
                player_name,
                str(session_date),
                vol_raw,
                int_raw,
                session_select=selected_team_session,
            )

            vol_html_table = render_vball_table(vol_df)
            int_html_table = render_vball_table(int_df)

            v_bg, v_fg = get_vball_color(vol_score)
            i_bg, i_fg = get_vball_color(int_score)
            c_bg, c_fg = get_vball_color(comb_score)

            wk_str = str(wk).replace("Week ", "")
            dy_str = str(dy).replace("Day ", "")

            single_box_card_html = f"""
            <div class="practice-score-card" style="background-color: #FFFFFF; border: 1px solid #CBD5E1; border-radius: 12px; padding: 16px 20px; margin-bottom: 20px; box-shadow: 0 2px 6px rgba(0,0,0,0.04);">
                <div style="display: flex; align-items: center; justify-content: space-between; margin-bottom: 12px; border-bottom: 1px solid #E2E8F0; padding-bottom: 8px;">
                    <div style="display: flex; align-items: center; gap: 12px;">
                        <img src="{p_img}" style="width:50px; height:50px; border-radius:50%; border:3px solid #FF8200; object-fit:cover;">
                        <div>
                            <h3 style="margin:0; font-size:1.15rem; color:#0F172A; font-weight:700;">{player_name}</h3>
                            <span style="color:#64748B; font-size:0.8rem;">{p_pos}</span>
                        </div>
                    </div>
                    <div style="display: flex; gap: 6px; align-items: center;">
                        <span style="background:#F1F5F9; border:1px solid #E2E8F0; color:#475569; padding:3px 8px; border-radius:6px; font-weight:600; font-size:0.75rem;">Minutes: {mins}</span>
                        <span style="background:#F1F5F9; border:1px solid #E2E8F0; color:#475569; padding:3px 8px; border-radius:6px; font-weight:600; font-size:0.75rem;">Week {wk_str}</span>
                        <span style="background:#F1F5F9; border:1px solid #E2E8F0; color:#475569; padding:3px 8px; border-radius:6px; font-weight:600; font-size:0.75rem;">Day {dy_str}</span>
                        <span style="background:#EFF6FF; border:1px solid #BFDBFE; color:#1D4ED8; padding:3px 8px; border-radius:6px; font-weight:700; font-size:0.75rem;">{sess_type}</span>
                    </div>
                </div>
                <div style="display: flex; gap: 16px; width: 100%;">
                    <div style="flex: 1; min-width: 0;">
                        <div class="vball-section-title" style="background-color:#38BDF8; color:#0F172A; font-weight:700; font-size:0.85rem; padding:4px 8px; border-radius:6px; text-align:center; margin-bottom:8px; text-transform:uppercase;">Volume Metrics</div>
                        {vol_html_table}
                        <div style="background:#FFFFFF; border:1px solid #E2E8F0; border-radius:8px; padding:6px; text-align:center; margin-top:6px;">
                            <div style="font-weight:700; color:#64748B; font-size:0.75rem;">VOLUME SCORE</div>
                            <div style="font-size:1.4rem; font-weight:800; padding:2px 0; border-radius:6px; background-color:{v_bg}; color:{v_fg}; margin-top:2px;">{vol_score}</div>
                        </div>
                    </div>
                    <div style="flex: 1; min-width: 0;">
                        <div class="vball-section-title" style="background-color:#38BDF8; color:#0F172A; font-weight:700; font-size:0.85rem; padding:4px 8px; border-radius:6px; text-align:center; margin-bottom:8px; text-transform:uppercase;">Intensity Metrics</div>
                        {int_html_table}
                        <div style="background:#FFFFFF; border:1px solid #E2E8F0; border-radius:8px; padding:6px; text-align:center; margin-top:6px;">
                            <div style="font-weight:700; color:#64748B; font-size:0.75rem;">INTENSITY SCORE</div>
                            <div style="font-size:1.4rem; font-weight:800; padding:2px 0; border-radius:6px; background-color:{i_bg}; color:{i_fg}; margin-top:2px;">{int_score}</div>
                        </div>
                    </div>
                </div>
                <div style="background:#FFFFFF; border:1px solid #E2E8F0; border-radius:8px; padding:6px; text-align:center; margin-top:10px;">
                    <div style="font-weight:700; color:#58595B; font-size:0.75rem;">COMBINED PRACTICE SCORE</div>
                    <div style="font-size:1.4rem; font-weight:800; padding:2px 0; border-radius:6px; background-color:{c_bg}; color:{c_fg}; margin-top:2px; max-width: 200px; margin-left: auto; margin-right: auto;">{comb_score}</div>
                </div>
            </div>
            """
            st.markdown(single_box_card_html, unsafe_allow_html=True)

    # TAB 3: COMPLIANCE
    elif main_tab == "Compliance":
        st.markdown(
            '<div class="vball-section-title">Team Performance Compliance Matrix</div>',
            unsafe_allow_html=True,
        )

        selected_player_comp = st.selectbox(
            "Select Athlete Compliance Overview:", roster_players, key=f"sel_comp_player_{season_key}"
        )

        p_row = (
            roster_raw[roster_raw["Name"] == selected_player_comp]
            if not roster_raw.empty
            else pd.DataFrame()
        )
        p_pos = (
            p_row["Position"].values[0]
            if not p_row.empty
            else "Guard / Forward | #00"
        )
        p_img = (
            p_row["Picture"].values[0]
            if not p_row.empty
            else "https://via.placeholder.com/60"
        )

        p_comp = (
            comp_raw[comp_raw["Player"] == selected_player_comp].sort_values("Date")
            if not comp_raw.empty
            else pd.DataFrame()
        )

        st.markdown(
            f"""
            <div style="display: flex; align-items: center; gap: 15px; background: #FFFFFF; border: 1px solid #CBD5E1; border-radius: 10px; padding: 12px 16px; margin-bottom: 20px;">
                <img src="{p_img}" class="athlete-avatar" style="width:50px; height:50px;">
                <div>
                    <h3 style="margin:0; font-size:1.2rem; color:#0F172A; font-weight:700;">{selected_player_comp}</h3>
                    <span style="color:#64748B; font-size:0.85rem;">{p_pos}</span>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        for row_idx in range(0, len(compliance_metrics), 2):
            col1, col2 = st.columns(2)
            cols = [col1, col2]
            for j in range(2):
                metric_idx = row_idx + j
                if metric_idx < len(compliance_metrics):
                    col_name, display_title, unit = compliance_metrics[metric_idx]
                    subcard_html = render_metric_subcard_html(p_comp, p_comp, col_name, display_title, unit)
                    with cols[j]:
                        st.markdown(subcard_html, unsafe_allow_html=True)

    # TAB 4: WEEKLY DATA
    elif main_tab == "Weekly Data":
        st.markdown(
            '<div class="vball-section-title">1. Team Weekly Accumulation Overview</div>',
            unsafe_allow_html=True,
        )

        weekly_agg = (
            (
                weekly_data.groupby("Week")
                .agg({
                    "Distance (mi)": "sum",
                    "High Speed Distance (mi)": "sum",
                    "Accels": "sum",
                    "Decels": "sum",
                })
                .reset_index()
            )
            if not weekly_data.empty
            else pd.DataFrame(
                columns=["Week", "Distance (mi)", "High Speed Distance (mi)", "Accels", "Decels"]
            )
        )

        weeks = weekly_agg["Week"].tolist() if not weekly_agg.empty else []

        w1, w2 = st.columns(2)
        with w1:
            fig_td = create_clean_bar_chart(
                weeks,
                weekly_agg.get("Distance (mi)", []),
                "Total Distance (mi)",
                "#38BDF8",
            )
            st.plotly_chart(fig_td, use_container_width=True, key=f"wk_td_{season_key}")

            fig_aal = create_clean_bar_chart(
                weeks,
                weekly_agg.get("Accels", []),
                "Accels",
                "#FF8200",
            )
            st.plotly_chart(fig_aal, use_container_width=True, key=f"wk_aal_{season_key}")

        with w2:
            fig_hsd = create_clean_bar_chart(
                weeks,
                weekly_agg.get("High Speed Distance (mi)", []),
                "High Speed Distance (mi)",
                "#38BDF8",
            )
            st.plotly_chart(fig_hsd, use_container_width=True, key=f"wk_hsd_{season_key}")

            fig_dl = create_clean_bar_chart(
                weeks,
                weekly_agg.get("Decels", []),
                "Decels",
                "#FF8200",
            )
            st.plotly_chart(fig_dl, use_container_width=True, key=f"wk_dl_{season_key}")

        st.markdown("<br>", unsafe_allow_html=True)

        st.markdown(
            '<div class="vball-section-title">2. Individual Player Breakdown vs. Team Average</div>',
            unsafe_allow_html=True,
        )
        selected_player_w = st.selectbox("Select Athlete:", roster_players, key=f"sel_wk_player_{season_key}")

        p_weekly = (
            weekly_data[weekly_data["Player"] == selected_player_w]
            if not weekly_data.empty
            else pd.DataFrame()
        )
        t_weekly_avg = (
            (
                weekly_data.groupby("Week")
                .agg({
                    "Distance (mi)": "mean",
                    "High Speed Distance (mi)": "mean",
                    "Accels": "mean",
                    "Decels": "mean",
                })
                .reset_index()
            )
            if not weekly_data.empty
            else pd.DataFrame(
                columns=["Week", "Distance (mi)", "High Speed Distance (mi)", "Accels", "Decels"]
            )
        )

        all_weeks = t_weekly_avg["Week"].tolist() if not t_weekly_avg.empty else []

        col_p1, col_p2 = st.columns(2)
        with col_p1:
            fig_ind_td = create_team_bar_athlete_line_chart(
                all_weeks,
                t_weekly_avg.get("Distance (mi)", []),
                p_weekly.get("Distance (mi)", []),
                f"Total Distance (mi) — {selected_player_w}",
                selected_player_w,
                "#FF8200",
            )
            st.plotly_chart(fig_ind_td, use_container_width=True, key=f"ind_td_{season_key}")

            fig_ind_aal = create_team_bar_athlete_line_chart(
                all_weeks,
                t_weekly_avg.get("Accels", []),
                p_weekly.get("Accels", []),
                f"AAL — {selected_player_w}",
                selected_player_w,
                "#38BDF8",
            )
            st.plotly_chart(fig_ind_aal, use_container_width=True, key=f"ind_aal_{season_key}")

        with col_p2:
            fig_ind_hsd = create_team_bar_athlete_line_chart(
                all_weeks,
                t_weekly_avg.get("High Speed Distance (mi)", []),
                p_weekly.get("High Speed Distance (mi)", []),
                f"High Speed Distance (mi) — {selected_player_w}",
                selected_player_w,
                "#FF8200",
            )
            st.plotly_chart(fig_ind_hsd, use_container_width=True, key=f"ind_hsd_{season_key}")

            fig_ind_dl = create_team_bar_athlete_line_chart(
                all_weeks,
                t_weekly_avg.get("Decels", []),
                p_weekly.get("Decels", []),
                f"Decels — {selected_player_w}",
                selected_player_w,
                "#38BDF8",
            )
            st.plotly_chart(fig_ind_dl, use_container_width=True, key=f"ind_dl_{season_key}")
            
    elif main_tab == "Cumulative Load":
        render_cumulative_content(season_label=season_label, season_key=season_key)

    elif main_tab == "Workload & ACWR":
        st.markdown(
            f'<div class="vball-section-title">Basketball Acute:Chronic Workload Ratio (EWMA) — {season_label}</div>',
            unsafe_allow_html=True,
        )

        vol_acwr_metrics = [
            "Distance (mi)",
            "Accels",
            "Decels",
            "FCTs",
            "Physio Load",
            "Mechanical Load",
            "Jump Load (J)",
        ]
        int_acwr_metrics = [
            "Physio Intensity",
            "High Acceleration",
            "High Speed Distance (mi)",
            "Speed (max.) (mph)",
            "Sprints",
            "Exertions",
            "High Metabolic Power Distance (m)",
        ]
        all_acwr_metrics = vol_acwr_metrics + int_acwr_metrics

        metric_display_names = {
            "Distance (mi)": "Total Distance (mi)",
            "Accels": "Accels",
            "Decels": "Decels",
            "FCTs": "FCTs",
            "Physio Load": "Physio Load",
            "Mechanical Load": "Mechanical Load",
            "Jump Load (J)": "Jump Load (J)",
            "Physio Intensity": "Physio Intensity",
            "High Acceleration": "High Accels",
            "High Speed Distance (mi)": "High Speed Dist (mi)",
            "Speed (max.) (mph)": "Max Speed (mph)",
            "Sprints": "Sprints",
            "Exertions": "Exertions",
            "High Metabolic Power Distance (m)": "High Met Power Dist (m)",
        }

        acwr_subtabs = ["Team Workload Summary", "Individual Profile"]
        sel_acwr_subtab = st.radio(
            "ACWR Navigation:",
            acwr_subtabs,
            horizontal=True,
            key=f"acwr_subtab_radio_{season_key}",
            label_visibility="collapsed",
        )

        # Build continuous calendar date list (including off days between first and latest session)
        season_dates = set()
        if not vol_data.empty and "Date" in vol_data.columns:
            season_dates.update(vol_data["Date"].dropna().dt.date)
        if not int_data.empty and "Date" in int_data.columns:
            season_dates.update(int_data["Date"].dropna().dt.date)

        if not season_dates:
            st.info(f"No dated basketball volume or intensity records found for {season_label} to compute ACWR.")
        else:
            min_s_dt = min(season_dates)
            max_s_dt = max(season_dates)
            full_cal_dates = pd.date_range(start=min_s_dt, end=max_s_dt, freq="D").date
            valid_acwr_dates_str = [d.strftime("%Y-%m-%d") for d in sorted(full_cal_dates, reverse=True)]
            active_session_date_strs = {d.strftime("%Y-%m-%d") for d in season_dates}

            def format_acwr_date_option(d_str):
                clean_d = format_date_clean(d_str)
                return f"{clean_d} (Off Day)" if d_str not in active_session_date_strs else clean_d

            # -----------------------------------------------------------------
            # SUBTAB 1: TEAM WORKLOAD SUMMARY
            # -----------------------------------------------------------------
            if sel_acwr_subtab == "Team Workload Summary":
                c_top1, c_top2 = st.columns(2)
                with c_top1:
                    sel_eval_date_str = st.selectbox(
                        "Evaluation Date (Includes Off Days):",
                        valid_acwr_dates_str,
                        index=0,
                        format_func=format_acwr_date_option,
                        key=f"team_acwr_eval_date_{season_key}",
                    )
                with c_top2:
                    pos_opts = ["All Positions"]
                    if not roster_raw.empty and "Position" in roster_raw.columns:
                        pos_opts += sorted([p for p in roster_raw["Position"].dropna().unique() if p != "N/A"])
                    sel_pos_filter = st.selectbox(
                        "Position Filter:", pos_opts, key=f"team_acwr_pos_filter_{season_key}"
                    )

                hide_inactive_last_week = st.checkbox(
                    "Hide athletes inactive in the past 7 days",
                    value=True,
                    key=f"team_acwr_hide_inactive_{season_key}",
                )

                eval_date_obj = pd.to_datetime(sel_eval_date_str).normalize()
                week_start_window = eval_date_obj - datetime.timedelta(days=6)
                team_summary_rows = []

                for ath in roster_players:
                    p_meta = (
                        roster_raw[roster_raw["Name"] == ath]
                        if not roster_raw.empty and "Name" in roster_raw.columns
                        else pd.DataFrame()
                    )
                    pos_str = p_meta["Position"].iloc[0] if not p_meta.empty and "Position" in p_meta.columns else "Athlete"
                    p_img = (
                        p_meta["Picture"].iloc[0]
                        if not p_meta.empty and "Picture" in p_meta.columns and pd.notna(p_meta["Picture"].iloc[0])
                        else "https://via.placeholder.com/40"
                    )

                    if sel_pos_filter != "All Positions" and pos_str != sel_pos_filter:
                        continue

                    if hide_inactive_last_week:
                        v_sub = vol_data[(vol_data["Player"] == ath) & (vol_data["Date"] >= week_start_window) & (vol_data["Date"] <= eval_date_obj)] if not vol_data.empty else pd.DataFrame()
                        i_sub = int_data[(int_data["Player"] == ath) & (int_data["Date"] >= week_start_window) & (int_data["Date"] <= eval_date_obj)] if not int_data.empty else pd.DataFrame()
                        if v_sub.empty and i_sub.empty:
                            continue

                    ath_cal = compute_bball_ewma_calendar(
                        vol_raw, int_raw, ath, vol_acwr_metrics, int_acwr_metrics, end_date=eval_date_obj
                    )
                    if ath_cal.empty:
                        continue

                    cal_point = ath_cal[ath_cal["Date"] == eval_date_obj]
                    if cal_point.empty:
                        continue

                    target_row = cal_point.iloc[-1]
                    vol_acwr = float(target_row.get("Volume_ACWR", 0.0))
                    int_acwr = float(target_row.get("Intensity_ACWR", 0.0))
                    comb_acwr = float(target_row.get("Combined_ACWR", 0.0))
                    b_color, b_bg, b_status = get_acwr_badge(comb_acwr)

                    row_dict = {
                        "Athlete": ath,
                        "PhotoURL": p_img,
                        "Position": pos_str,
                        "Volume ACWR": vol_acwr,
                        "Intensity ACWR": int_acwr,
                        "Combined ACWR": comb_acwr,
                        "Status": b_status,
                        "Status_Color": b_color,
                        "Status_Bg": b_bg,
                    }
                    for m in all_acwr_metrics:
                        row_dict[m] = target_row.get(f"{m}_ACWR", 0.0)
                    team_summary_rows.append(row_dict)

                if team_summary_rows:
                    team_summary_df = pd.DataFrame(team_summary_rows).sort_values("Combined ACWR", ascending=False)
                    sweet_count = sum(1 for r in team_summary_rows if 0.80 <= r["Combined ACWR"] <= 1.30)
                    spike_count = sum(1 for r in team_summary_rows if r["Combined ACWR"] > 1.50)
                    under_count = sum(1 for r in team_summary_rows if 0 < r["Combined ACWR"] < 0.80)

                    st.markdown(
                        f"""
                        <div style="display: grid; grid-template-columns: repeat(4, 1fr); gap: 14px; margin-top: 10px; margin-bottom: 20px;">
                            <div style="background: #FFFFFF; border: 1px solid #E2E8F0; border-left: 5px solid #FF8200; border-radius: 10px; padding: 14px; text-align: center; box-shadow: 0 1px 3px rgba(0,0,0,0.02);">
                                <div style="font-size: 0.72rem; font-weight: 700; color: #64748B; text-transform: uppercase;">Athletes Evaluated</div>
                                <div style="font-size: 1.8rem; font-weight: 800; color: #0F172A; margin-top: 4px;">{len(team_summary_rows)}</div>
                                <div style="font-size: 0.68rem; color: #94A3B8;">Off Days Included in Decay</div>
                            </div>
                            <div style="background: #FFFFFF; border: 1px solid #E2E8F0; border-left: 5px solid #22C55E; border-radius: 10px; padding: 14px; text-align: center; box-shadow: 0 1px 3px rgba(0,0,0,0.02);">
                                <div style="font-size: 0.72rem; font-weight: 700; color: #64748B; text-transform: uppercase;">Optimal (0.80 - 1.30)</div>
                                <div style="font-size: 1.8rem; font-weight: 800; color: #166534; margin-top: 4px;">{sweet_count}</div>
                                <div style="font-size: 0.68rem; color: #94A3B8;">Sweet Spot Combined ACWR</div>
                            </div>
                            <div style="background: #FFFFFF; border: 1px solid #E2E8F0; border-left: 5px solid #EAB308; border-radius: 10px; padding: 14px; text-align: center; box-shadow: 0 1px 3px rgba(0,0,0,0.02);">
                                <div style="font-size: 0.72rem; font-weight: 700; color: #64748B; text-transform: uppercase;">Underloaded (&lt; 0.80)</div>
                                <div style="font-size: 1.8rem; font-weight: 800; color: #854D0E; margin-top: 4px;">{under_count}</div>
                                <div style="font-size: 0.68rem; color: #94A3B8;">Building Chronic Capacity</div>
                            </div>
                            <div style="background: #FFFFFF; border: 1px solid #E2E8F0; border-left: 5px solid #EF4444; border-radius: 10px; padding: 14px; text-align: center; box-shadow: 0 1px 3px rgba(0,0,0,0.02);">
                                <div style="font-size: 0.72rem; font-weight: 700; color: #64748B; text-transform: uppercase;">High Spikes (&gt; 1.50)</div>
                                <div style="font-size: 1.8rem; font-weight: 800; color: #991B1B; margin-top: 4px;">{spike_count}</div>
                                <div style="font-size: 0.68rem; color: #94A3B8;">Elevated Fatigue / Injury Risk</div>
                            </div>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )

                    st.markdown(f"#### Team Workload Ratios on {format_acwr_date_option(sel_eval_date_str)}")

                    def render_team_acwr_matrix(df_rows, metrics_subset, table_id):
                        header_cells = "".join([f"<th>{metric_display_names.get(m, m)}</th>" for m in metrics_subset])
                        rows_html = []

                        for _, r in df_rows.iterrows():
                            v_col, v_bg, _ = get_acwr_badge(r["Volume ACWR"])
                            i_col, i_bg, _ = get_acwr_badge(r["Intensity ACWR"])
                            c_col = r["Status_Color"]
                            c_bg = r["Status_Bg"]
                            c_stat = r["Status"]

                            metric_tds = "".join([
                                f"<td style='color:{get_acwr_badge(r[m])[0]}; font-weight:700;'>{r[m]:.2f}</td>"
                                for m in metrics_subset
                            ])

                            rows_html.append(
                                f"<tr>"
                                f"<td style='padding:6px;'><img src='{r['PhotoURL']}' style='width:36px; height:36px; border-radius:50%; object-fit:cover; border:2px solid #FF8200;'></td>"
                                f"<td style='font-weight:800; text-align:left !important; padding-left:14px; color:#0F172A; white-space:nowrap;'>{r['Athlete']}</td>"
                                f"<td style='color:#64748B; font-weight:600;'>{r['Position']}</td>"
                                f"<td><span style='background-color:{v_bg}; color:{v_col}; font-weight:800; padding:3px 9px; border-radius:6px; font-size:0.9rem;'>{r['Volume ACWR']:.2f}</span></td>"
                                f"<td><span style='background-color:{i_bg}; color:{i_col}; font-weight:800; padding:3px 9px; border-radius:6px; font-size:0.9rem;'>{r['Intensity ACWR']:.2f}</span></td>"
                                f"<td style='font-weight:900; font-size:1.0rem; color:{c_col};'>{r['Combined ACWR']:.2f}</td>"
                                f"<td><span style='background-color:{c_bg}; color:{c_col}; font-weight:700; padding:2px 8px; border-radius:4px; font-size:0.75rem; white-space:nowrap;'>{c_stat}</span></td>"
                                f"{metric_tds}"
                                f"</tr>"
                            )

                        return textwrap.dedent(f"""
                        <div style="width:100%; overflow-x:auto; margin-top:8px; border:1px solid #E2E8F0; border-radius:8px; background:#FFFFFF;">
                            <table class="vball-table" style="width:100%; border-collapse:collapse; margin-bottom:0;">
                                <thead>
                                    <tr style="background:#F1F5F9; color:#475569;">
                                        <th style="width:45px;">Photo</th>
                                        <th style="text-align:left !important; padding-left:14px;">Athlete</th>
                                        <th>Position</th>
                                        <th style="background:#FFF7ED; color:#C2410C;">Volume ACWR</th>
                                        <th style="background:#F0F9FF; color:#0369A1;">Intensity ACWR</th>
                                        <th>Combined ACWR</th>
                                        <th>Workload Zone</th>
                                        {header_cells}
                                    </tr>
                                </thead>
                                <tbody>{"".join(rows_html)}</tbody>
                            </table>
                        </div>
                        """)

                    tab_vol_acwr, tab_int_acwr = st.tabs(["Volume ACWR Breakdown", "Intensity ACWR Breakdown"])
                    with tab_vol_acwr:
                        st.markdown(render_team_acwr_matrix(team_summary_df, vol_acwr_metrics, "vol"), unsafe_allow_html=True)
                    with tab_int_acwr:
                        st.markdown(render_team_acwr_matrix(team_summary_df, int_acwr_metrics, "int"), unsafe_allow_html=True)

                else:
                    st.info(f"No active athlete practice records found in the 7 days prior to {format_date_clean(sel_eval_date_str)}.")

            # -----------------------------------------------------------------
            # SUBTAB 2: INDIVIDUAL PROFILE
            # -----------------------------------------------------------------
            elif sel_acwr_subtab == "Individual Profile":
                c_ind1, c_ind2, c_ind3, c_ind4 = st.columns([1.4, 1.1, 1.5, 1.4])
                with c_ind1:
                    sel_ind_ath = st.selectbox(
                        "Select Athlete:", roster_players, key=f"ind_acwr_ath_sel_{season_key}"
                    )
                with c_ind2:
                    sel_ind_cat = st.selectbox(
                        "Metric Category:",
                        ["Volume", "Intensity"],
                        key=f"ind_acwr_cat_sel_{season_key}",
                    )
                with c_ind3:
                    cat_metric_options = vol_acwr_metrics if sel_ind_cat == "Volume" else int_acwr_metrics
                    sel_ind_metric = st.selectbox(
                        f"Select {sel_ind_cat} Metric:",
                        cat_metric_options,
                        index=0,
                        format_func=lambda m: metric_display_names.get(m, m),
                        key=f"ind_acwr_metric_sel_{season_key}",
                    )
                with c_ind4:
                    sel_ind_snap_date = st.selectbox(
                        "Snapshot Date (Includes Off Days):",
                        valid_acwr_dates_str,
                        index=0,
                        format_func=format_acwr_date_option,
                        key=f"ind_acwr_snap_date_{season_key}",
                    )

                p_meta = (
                    roster_raw[roster_raw["Name"] == sel_ind_ath]
                    if not roster_raw.empty and "Name" in roster_raw.columns
                    else pd.DataFrame()
                )
                pos_str = p_meta["Position"].iloc[0] if not p_meta.empty and "Position" in p_meta.columns else "Athlete"
                p_img = (
                    p_meta["Picture"].iloc[0]
                    if not p_meta.empty and "Picture" in p_meta.columns and pd.notna(p_meta["Picture"].iloc[0])
                    else "https://via.placeholder.com/75"
                )

                snap_dt_obj = pd.to_datetime(sel_ind_snap_date).normalize()
                ath_cal = compute_bball_ewma_calendar(
                    vol_raw, int_raw, sel_ind_ath, vol_acwr_metrics, int_acwr_metrics, end_date=snap_dt_obj
                )

                if ath_cal.empty or ath_cal[ath_cal["Date"] == snap_dt_obj].empty:
                    st.info(f"No practice history found for {sel_ind_ath} on or before {format_date_clean(sel_ind_snap_date)}.")
                else:
                    target_row = ath_cal[ath_cal["Date"] == snap_dt_obj].iloc[0]
                    is_off_day = bool(target_row.get("Is_Off_Day", False))
                    day_tag = "OFF DAY (0 Load Decay)" if is_off_day else "ACTIVE SESSION"

                    vol_acwr_val = float(target_row.get("Volume_ACWR", 0.0))
                    int_acwr_val = float(target_row.get("Intensity_ACWR", 0.0))
                    comb_acwr_val = float(target_row.get("Combined_ACWR", 0.0))

                    v_col, v_bg, v_stat = get_acwr_badge(vol_acwr_val)
                    i_col, i_bg, i_stat = get_acwr_badge(int_acwr_val)
                    c_col, c_bg, c_stat = get_acwr_badge(comb_acwr_val)

                    cur_acute = target_row[f"{sel_ind_metric}_Acute"]
                    cur_chronic = target_row[f"{sel_ind_metric}_Chronic"]
                    cur_metric_acwr = target_row[f"{sel_ind_metric}_ACWR"]

                    st.markdown(
                        f"""
                        <div class="athlete-card" style="margin-top: 14px;">
                            <img src="{p_img}" class="athlete-avatar">
                            <div class="athlete-info">
                                <h2 style="margin:0; font-size:1.35rem; font-weight:800; color:#0F172A;">{sel_ind_ath}</h2>
                                <p style="margin:2px 0 0 0; color:#64748B; font-size:0.88rem; font-weight:600;">
                                    {pos_str} &bull; {format_date_clean(sel_ind_snap_date)} &bull; 
                                    <span style="color:{'#D97706' if is_off_day else '#166534'}; font-weight:800;">{day_tag}</span>
                                </p>
                            </div>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )

                    # Top Split ACWR Score Cards (Volume ACWR, Intensity ACWR, Combined ACWR)
                    sc1, sc2, sc3 = st.columns(3)
                    with sc1:
                        st.markdown(
                            f"""
                            <div style="background:{v_bg}; border:1px solid #E2E8F0; border-left:5px solid #FF8200; border-radius:10px; padding:10px 14px; text-align:center;">
                                <div style="font-size:0.72rem; font-weight:800; color:#475569; text-transform:uppercase;">VOLUME ACWR SCORE</div>
                                <div style="font-size:1.75rem; font-weight:900; color:{v_col}; line-height:1.15; margin-top:2px;">{vol_acwr_val:.2f}</div>
                                <div style="font-size:0.75rem; font-weight:700; color:{v_col}; margin-top:2px;">{v_stat}</div>
                            </div>
                            """,
                            unsafe_allow_html=True,
                        )
                    with sc2:
                        st.markdown(
                            f"""
                            <div style="background:{i_bg}; border:1px solid #E2E8F0; border-left:5px solid #38BDF8; border-radius:10px; padding:10px 14px; text-align:center;">
                                <div style="font-size:0.72rem; font-weight:800; color:#475569; text-transform:uppercase;">INTENSITY ACWR SCORE</div>
                                <div style="font-size:1.75rem; font-weight:900; color:{i_col}; line-height:1.15; margin-top:2px;">{int_acwr_val:.2f}</div>
                                <div style="font-size:0.75rem; font-weight:700; color:{i_col}; margin-top:2px;">{i_stat}</div>
                            </div>
                            """,
                            unsafe_allow_html=True,
                        )
                    with sc3:
                        st.markdown(
                            f"""
                            <div style="background:{c_bg}; border:1px solid #E2E8F0; border-left:5px solid #58595B; border-radius:10px; padding:10px 14px; text-align:center;">
                                <div style="font-size:0.72rem; font-weight:800; color:#475569; text-transform:uppercase;">COMBINED ACWR RATIO</div>
                                <div style="font-size:1.75rem; font-weight:900; color:{c_col}; line-height:1.15; margin-top:2px;">{comb_acwr_val:.2f}</div>
                                <div style="font-size:0.75rem; font-weight:700; color:{c_col}; margin-top:2px;">{c_stat}</div>
                            </div>
                            """,
                            unsafe_allow_html=True,
                        )

                    st.markdown("<br>", unsafe_allow_html=True)

                    # Metric-specific Acute vs Chronic readout
                    k1, k2, k3, k4 = st.columns(4)
                    k1.metric(f"Day {metric_display_names.get(sel_ind_metric, sel_ind_metric)}", f"{target_row.get(sel_ind_metric, 0.0):.1f}")
                    k2.metric("Acute Load (7d EWMA)", f"{cur_acute:.1f}")
                    k3.metric("Chronic Load (28d EWMA)", f"{cur_chronic:.1f}")
                    k4.metric("Selected Metric ACWR", f"{cur_metric_acwr:.2f}")

                    # Dual-trace chart showing Volume ACWR vs Intensity ACWR across all calendar days
                    fig_acwr = make_subplots(specs=[[{"secondary_y": True}]])
                    fig_acwr.add_hrect(
                        y0=0.80,
                        y1=1.30,
                        fillcolor="#22C55E",
                        opacity=0.12,
                        line_width=0,
                        secondary_y=False,
                        annotation_text="Optimal Spot (0.80 - 1.30)",
                        annotation_position="top left",
                        annotation_font_size=10,
                        annotation_font_color="#166534",
                    )
                    fig_acwr.add_hline(
                        y=1.50,
                        line_dash="dash",
                        line_color="#EF4444",
                        line_width=1.5,
                        secondary_y=False,
                        annotation_text="Spike Threshold (1.50)",
                        annotation_position="bottom right",
                        annotation_font_size=10,
                        annotation_font_color="#991B1B",
                    )
                    fig_acwr.add_trace(
                        go.Scatter(
                            x=ath_cal["Date"],
                            y=ath_cal["Volume_ACWR"],
                            name="Volume ACWR",
                            mode="lines+markers",
                            line=dict(color="#FF8200", width=3),
                            marker=dict(size=4, color="#FF8200"),
                        ),
                        secondary_y=False,
                    )
                    fig_acwr.add_trace(
                        go.Scatter(
                            x=ath_cal["Date"],
                            y=ath_cal["Intensity_ACWR"],
                            name="Intensity ACWR",
                            mode="lines+markers",
                            line=dict(color="#38BDF8", width=3),
                            marker=dict(size=4, color="#38BDF8"),
                        ),
                        secondary_y=False,
                    )
                    fig_acwr.add_trace(
                        go.Scatter(
                            x=ath_cal["Date"],
                            y=ath_cal[f"{sel_ind_metric}_Acute"],
                            name=f"{metric_display_names.get(sel_ind_metric, sel_ind_metric)} (7d)",
                            mode="lines",
                            line=dict(color="#94A3B8", width=1.8, dash="dot"),
                        ),
                        secondary_y=True,
                    )
                    fig_acwr.add_vline(
                        x=snap_dt_obj, line_dash="dash", line_color="#0F172A", opacity=0.4
                    )

                    max_y_ratio = max(
                        2.0,
                        float(ath_cal["Volume_ACWR"].max()) * 1.15,
                        float(ath_cal["Intensity_ACWR"].max()) * 1.15,
                    )
                    fig_acwr.update_layout(
                        height=380,
                        margin=dict(l=20, r=20, t=40, b=20),
                        plot_bgcolor="rgba(0,0,0,0)",
                        paper_bgcolor="rgba(0,0,0,0)",
                        legend=dict(
                            orientation="h",
                            yanchor="bottom",
                            y=1.04,
                            xanchor="right",
                            x=1,
                            font=dict(size=11, color="#0F172A"),
                        ),
                        xaxis=dict(title=None, tickformat="%b %d", showgrid=False),
                    )
                    fig_acwr.update_yaxes(
                        title_text="ACWR Ratio (Volume vs. Intensity)",
                        secondary_y=False,
                        rangemode="tozero",
                        range=[0, max_y_ratio],
                    )
                    fig_acwr.update_yaxes(
                        title_text=f"7d Acute {metric_display_names.get(sel_ind_metric, sel_ind_metric)}",
                        secondary_y=True,
                        showgrid=False,
                    )
                    st.plotly_chart(fig_acwr, use_container_width=True, key=f"ind_acwr_fig_{season_key}")

                    # Split Breakdown Tables: Volume Metrics & Intensity Metrics
                    # Split Breakdown Tables: Volume Metrics & Intensity Metrics (With ACWR Color Badges)
                    def build_ind_acwr_table(metrics_list):
                        rows_html = []
                        for m in metrics_list:
                            day_val = target_row.get(m, 0.0)
                            a_val = target_row[f"{m}_Acute"]
                            c_val = target_row[f"{m}_Chronic"]
                            r_val = target_row[f"{m}_ACWR"]
                            b_col, b_bg, stat_lbl = get_acwr_badge(r_val)

                            rows_html.append(
                                f"<tr>"
                                f"<td style='font-weight:700; text-align:left !important; padding-left:14px; color:#0F172A;'>{metric_display_names.get(m, m)}</td>"
                                f"<td>{day_val:.1f}</td>"
                                f"<td>{a_val:.1f}</td>"
                                f"<td>{c_val:.1f}</td>"
                                f"<td style='color:{b_col}; font-weight:800;'>{r_val:.2f}</td>"
                                f"<td><span style='background-color:{b_bg}; color:{b_col}; font-weight:700; padding:2px 8px; border-radius:4px; font-size:0.75rem; white-space:nowrap;'>{stat_lbl}</span></td>"
                                f"</tr>"
                            )

                        return textwrap.dedent(f"""
                        <table class="vball-table" style="width:100%; border-collapse:collapse;">
                            <thead>
                                <tr>
                                    <th style="text-align:left !important; padding-left:14px;">Metric</th>
                                    <th>Day Total</th>
                                    <th>Acute (7d)</th>
                                    <th>Chronic (28d)</th>
                                    <th>ACWR Ratio</th>
                                    <th>Workload Zone</th>
                                </tr>
                            </thead>
                            <tbody>{"".join(rows_html)}</tbody>
                        </table>
                        """)

                    col_v_acwr, col_i_acwr = st.columns(2)
                    with col_v_acwr:
                        st.markdown(f"#### Volume Metrics EWMA ({format_date_clean(sel_ind_snap_date)})")
                        st.markdown(build_ind_acwr_table(vol_acwr_metrics), unsafe_allow_html=True)
                    with col_i_acwr:
                        st.markdown(f"#### Intensity Metrics EWMA ({format_date_clean(sel_ind_snap_date)})")
                        st.markdown(build_ind_acwr_table(int_acwr_metrics), unsafe_allow_html=True)
                    
        
    # TAB 5: TESTING (ALL SEASONS)
    elif main_tab == "Testing":
        testing_tab_intake, testing_tab_cmj, testing_tab_asym, testing_tab_overall = st.tabs(
            ["Intake Assessment", "CMJ", "Asymmetry & Favoring", "Overall Profile"]
        )

        # ---------------------------------------------------------------------
        # 5A: INTAKE ASSESSMENT (ALL SEASONS)
        # ---------------------------------------------------------------------
        with testing_tab_intake:
            st.markdown(
                "<h3 style='color:#1D1D1F; font-weight:900; text-transform:uppercase;'>Athlete Intake Assessment (All Seasons)</h3>",
                unsafe_allow_html=True,
            )
            c_int_ath, _ = st.columns([2, 2])
            with c_int_ath:
                selected_intake_athlete = st.selectbox(
                    "Select Athlete for Intake Assessment",
                    roster_players,
                    key=f"intake_ath_select_{season_key}",
                )

            calf_ath = ankle_raw[ankle_raw["Name"] == selected_intake_athlete].sort_values("Date") if not ankle_raw.empty and "Name" in ankle_raw.columns else pd.DataFrame()
            hip_ath = hip_raw[hip_raw["Name"] == selected_intake_athlete].sort_values("Date") if not hip_raw.empty and "Name" in hip_raw.columns else pd.DataFrame()
            sh_ath = knee_raw[knee_raw["Name"] == selected_intake_athlete].sort_values("Date") if not knee_raw.empty and "Name" in knee_raw.columns else pd.DataFrame()
            nord_ath = nordic_raw[nordic_raw["Name"] == selected_intake_athlete].sort_values("Date") if not nordic_raw.empty and "Name" in nordic_raw.columns else pd.DataFrame()
            bs_ath = belt_squat_raw[belt_squat_raw["Name"] == selected_intake_athlete].sort_values("Date") if not belt_squat_raw.empty and "Name" in belt_squat_raw.columns else pd.DataFrame()

            has_data = not (calf_ath.empty and hip_ath.empty and sh_ath.empty and nord_ath.empty and bs_ath.empty)

            def render_val_with_arrow(current, initial, fmt="{:.1f}", unit=""):
                if initial == 0:
                    return f"{fmt.format(current)}{unit}"
                diff = current - initial
                pct = (diff / initial) * 100
                arrow = "↑" if diff >= 0 else "↓"
                color = "#28a745" if diff >= 0 else "#dc3545"
                return f"{fmt.format(current)}{unit} <span style='color:{color}; font-size:11px; font-weight:bold;'>({arrow}{abs(pct):.1f}%)</span>"

            def get_peak_and_recent_row(df_sub, l_col, r_col):
                if df_sub.empty or not l_col or not r_col:
                    return (0.0, 0.0), (0.0, 0.0), (0.0, 0.0)
                
                df_calc = df_sub.copy()
                df_calc["L_Val"] = pd.to_numeric(df_calc[l_col], errors="coerce").fillna(0.0)
                df_calc["R_Val"] = pd.to_numeric(df_calc[r_col], errors="coerce").fillna(0.0)
                df_calc["Max_Val"] = df_calc[["L_Val", "R_Val"]].max(axis=1)
                
                valid_rows = df_calc[df_calc["Max_Val"] > 0]
                if valid_rows.empty:
                    return (0.0, 0.0), (0.0, 0.0), (0.0, 0.0)
                
                peak_row = valid_rows.sort_values("Max_Val", ascending=False).iloc[0]
                max_L, max_R = peak_row["L_Val"], peak_row["R_Val"]
                
                recent_row = valid_rows.sort_values("Date", ascending=True).iloc[-1]
                rec_L, rec_R = recent_row["L_Val"], recent_row["R_Val"]
                
                init_row = valid_rows.sort_values("Date", ascending=True).iloc[0]
                init_L, init_R = init_row["L_Val"], init_row["R_Val"]
                
                return (max_L, max_R), (rec_L, rec_R), (init_L, init_R)

            hud_col1, hud_col2 = st.columns([1.2, 1.8])

            with hud_col1:
                hud_svg_html = """
                <div style="background:#FFFFFF; border-radius:16px; padding:16px; border:1px solid #E5E5E7; box-shadow:0 4px 12px rgba(0,0,0,0.03);">
                    <div style="color:#1D1D1F; font-weight:800; font-size:13px; letter-spacing:1px; text-transform:uppercase; border-bottom:2px solid #FF8200; padding-bottom:6px; margin-bottom:12px;">ANATOMY LOCATION MAP</div>
                    <div style="position:relative; width:100%; height:460px; background:#FAFDFD; border-radius:12px; border:1px solid #D5E5E8; display:flex; align-items:center; justify-content:center; overflow:hidden;">
                        <svg viewBox="0 0 160 220" preserveAspectRatio="xMidYMid meet" xmlns="http://www.w3.org/2000/svg" style="width:100%; height:100%;">
                            <defs>
                                <linearGradient id="anatomicalBodyGrad" x1="0%" y1="0%" x2="100%" y2="0%">
                                    <stop offset="0%" stop-color="#C5CACC" />
                                    <stop offset="25%" stop-color="#E8ECEE" />
                                    <stop offset="50%" stop-color="#F2F5F7" />
                                    <stop offset="75%" stop-color="#D0D5D8" />
                                    <stop offset="100%" stop-color="#9AA0A6" />
                                </linearGradient>
                            </defs>
                            <ellipse cx="68" cy="214" rx="20" ry="3.5" fill="#000000" opacity="0.12" />
                            <g stroke="#2C3036" stroke-width="1.2" stroke-linecap="round" stroke-linejoin="round">
                                <ellipse cx="68" cy="17" rx="7" ry="9" fill="url(#anatomicalBodyGrad)" />
                                <path d="M 65 25 L 63 33 M 71 25 L 73 33" stroke-width="1.2" />
                                <path d="M 63 33 C 58 33, 48 36, 42 40 C 37 43, 36 50, 39 56 L 43 56 C 47 52, 49 46, 52 44 M 73 33 C 78 33, 88 36, 94 40 C 99 43, 100 50, 97 56 L 93 56 C 89 52, 87 46, 84 44" fill="url(#anatomicalBodyGrad)" />
                                <path d="M 42 40 C 37 43, 35 52, 33 64 C 31 74, 29 82, 27 92 C 25 96, 23 100, 22 104 C 21 106, 23 107, 25 106 C 27 104, 28 98, 30 92 C 33 82, 36 74, 38 64 C 40 54, 42 48, 43 56 Z" fill="url(#anatomicalBodyGrad)" />
                                <path d="M 22 104 C 20 106, 18 108, 17 110 M 23 105 C 21 108, 20 110, 19 112 M 24 105 C 23 108, 22 110, 21 112 M 25 104 C 25 107, 24 109, 23 111" fill="none" stroke-width="0.8" />
                                <path d="M 94 40 C 99 43, 101 52, 103 64 C 105 74, 107 82, 109 92 C 111 96, 113 100, 114 104 C 115 106, 113 107, 111 106 C 109 104, 108 98, 106 92 C 103 82, 100 74, 98 64 C 96 54, 94 48, 93 56 Z" fill="url(#anatomicalBodyGrad)" />
                                <path d="M 114 104 C 116 106, 118 108, 119 110 M 113 105 C 115 108, 116 110, 117 112 M 112 105 C 113 108, 114 110, 115 112 M 111 104 C 111 107, 112 109, 113 111" fill="none" stroke-width="0.8" />
                                <path d="M 52 44 L 54 75 L 52 92 L 68 106 L 84 92 L 82 75 L 84 44 Z" fill="url(#anatomicalBodyGrad)" />
                                <path d="M 52 92 C 50 105, 49 122, 53 138 C 55 144, 55 152, 54 162 C 52 175, 52 192, 54 205 L 48 210 L 58 210 L 59 203 C 60 190, 60 175, 60 162 C 60 152, 60 144, 62 138 C 66 122, 66 105, 68 106 Z" fill="url(#anatomicalBodyGrad)" />
                                <path d="M 84 92 C 86 105, 87 122, 83 138 C 81 144, 81 152, 82 162 C 84 175, 84 192, 82 205 L 88 210 L 78 210 L 77 203 C 76 190, 76 175, 76 162 C 76 152, 76 144, 74 138 C 70 122, 70 105, 68 106 Z" fill="url(#anatomicalBodyGrad)" />
                                <line x1="68" y1="8" x2="68" y2="211" stroke="#FF8200" stroke-width="1.3" />
                                <line x1="51" y1="116" x2="85" y2="116" stroke="#D32F2F" stroke-width="1.1" />
                                <line x1="55" y1="168" x2="81" y2="168" stroke="#D32F2F" stroke-width="1.1" />
                            </g>
                            <line x1="82" y1="58" x2="112" y2="58" stroke="#FF8200" stroke-width="2" stroke-dasharray="2 2" />
                            <circle cx="82" cy="58" r="4" fill="#FF8200" stroke="#FFFFFF" stroke-width="1.2" />
                            <rect x="112" y="50" width="16" height="16" rx="4" fill="#FF8200" />
                            <text x="120" y="62" font-size="10" font-weight="900" fill="#FFFFFF" text-anchor="middle">1</text>
                            <line x1="58" y1="116" x2="24" y2="116" stroke="#4895DB" stroke-width="2" stroke-dasharray="2 2" />
                            <circle cx="58" cy="116" r="4" fill="#4895DB" stroke="#FFFFFF" stroke-width="1.2" />
                            <rect x="8" y="108" width="16" height="16" rx="4" fill="#4895DB" />
                            <text x="16" y="120" font-size="10" font-weight="900" fill="#FFFFFF" text-anchor="middle">2</text>
                            <line x1="74" y1="172" x2="112" y2="172" stroke="#4895DB" stroke-width="2" stroke-dasharray="2 2" />
                            <circle cx="74" cy="172" r="4" fill="#4895DB" stroke="#FFFFFF" stroke-width="1.2" />
                            <rect x="112" y="164" width="16" height="16" rx="4" fill="#4895DB" />
                            <text x="120" y="176" font-size="10" font-weight="900" fill="#FFFFFF" text-anchor="middle">3</text>
                            <line x1="60" y1="140" x2="24" y2="140" stroke="#FF8200" stroke-width="2" stroke-dasharray="2 2" />
                            <circle cx="60" cy="140" r="4" fill="#FF8200" stroke="#FFFFFF" stroke-width="1.2" />
                            <rect x="8" y="132" width="16" height="16" rx="4" fill="#FF8200" />
                            <text x="16" y="144" font-size="10" font-weight="900" fill="#FFFFFF" text-anchor="middle">4</text>
                            <line x1="68" y1="84" x2="112" y2="84" stroke="#4895DB" stroke-width="2" stroke-dasharray="2 2" />
                            <circle cx="68" cy="84" r="4" fill="#4895DB" stroke="#FFFFFF" stroke-width="1.2" />
                            <rect x="112" y="76" width="16" height="16" rx="4" fill="#4895DB" />
                            <text x="120" y="88" font-size="10" font-weight="900" fill="#FFFFFF" text-anchor="middle">5</text>
                        </svg>
                    </div>
                </div>
                """
                components.html(hud_svg_html, height=520)

            with hud_col2:
                st.markdown(
                    """
                    <style>
                    .hud-details-card { background: #FFFFFF; border-radius: 16px; padding: 20px; border: 1px solid #E5E5E7; box-shadow: 0 4px 12px rgba(0,0,0,0.03); }
                    .hud-header-title-light { color: #1D1D1F; font-weight: 800; font-size: 13px; letter-spacing: 1px; text-transform: uppercase; border-bottom: 2px solid #FF8200; padding-bottom: 6px; margin-bottom: 16px; }
                    .hud-metric-row-light { background: #F8F9FA; border-left: 4px solid #FF8200; border-radius: 8px; padding: 10px 14px; margin-bottom: 10px; color: #1D1D1F; border: 1px solid #E5E5E7; border-left: 4px solid #FF8200; }
                    .hud-metric-row-light-blue { background: #F8F9FA; border-left: 4px solid #4895DB; border-radius: 8px; padding: 10px 14px; margin-bottom: 10px; color: #1D1D1F; border: 1px solid #E5E5E7; border-left: 4px solid #4895DB; }
                    .node-badge-orange { display: inline-block; width: 20px; height: 20px; background: #FF8200; color: #FFFFFF; font-weight: 900; font-size: 11px; border-radius: 4px; text-align: center; line-height: 20px; margin-right: 8px; }
                    .node-badge-blue { display: inline-block; width: 20px; height: 20px; background: #4895DB; color: #FFFFFF; font-weight: 900; font-size: 11px; border-radius: 4px; text-align: center; line-height: 20px; margin-right: 8px; }
                    </style>
                    <div class="hud-details-card">
                        <div class="hud-header-title-light">Location Assessment (All Seasons)</div>
                    """,
                    unsafe_allow_html=True,
                )

                if has_data:
                    if not sh_ath.empty:
                        l_col = next((c for c in sh_ath.columns if "l max force" in c.lower() or "left max" in c.lower()), None)
                        r_col = next((c for c in sh_ath.columns if "r max force" in c.lower() or "right max" in c.lower()), None)
                        dir_c = next((c for c in sh_ath.columns if "direction" in c.lower() or "test" in c.lower()), None)
                        knee_ext = sh_ath[sh_ath[dir_c].astype(str).str.contains("Extension", case=False, na=False)] if dir_c else sh_ath
                        knee_flx = sh_ath[sh_ath[dir_c].astype(str).str.contains("Flexion", case=False, na=False)] if dir_c else sh_ath

                        (ke_maxL, ke_maxR), (ke_recL, ke_recR), (ke_initL, ke_initR) = get_peak_and_recent_row(knee_ext, l_col, r_col)
                        (kf_maxL, kf_maxR), (kf_recL, kf_recR), (kf_initL, kf_initR) = get_peak_and_recent_row(knee_flx, l_col, r_col)
                        latest_date_str = format_date_clean(knee_ext.sort_values("Date").iloc[-1].get("Date")) if not knee_ext.empty else "N/A"

                        st.markdown(
                            f"""
                            <div class="hud-metric-row-light">
                                <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:4px;">
                                    <span style="font-weight:800; font-size:12px; color:#1D1D1F;"><span class="node-badge-orange">1</span>KNEE EXTENSION & FLEXION</span>
                                    <span style="font-size:10px; color:#6E6E73; font-weight:600;">Latest: {latest_date_str}</span>
                                </div>
                                <div style="font-size:11px; line-height:1.4; color:#1D1D1F;">
                                    <b>Extension:</b> Max L {ke_maxL:.1f}N | R {ke_maxR:.1f}N &nbsp;→&nbsp; <b>Recent:</b> L {render_val_with_arrow(ke_recL, ke_initL, '{:.1f}', 'N')} | R {render_val_with_arrow(ke_recR, ke_initR, '{:.1f}', 'N')}<br>
                                    <b>Flexion:</b> Max L {kf_maxL:.1f}N | R {kf_maxR:.1f}N &nbsp;→&nbsp; <b>Recent:</b> L {render_val_with_arrow(kf_recL, kf_initL, '{:.1f}', 'N')} | R {render_val_with_arrow(kf_recR, kf_initR, '{:.1f}', 'N')}
                                </div>
                            </div>
                            """,
                            unsafe_allow_html=True,
                        )

                    if not hip_ath.empty:
                        l_col = next((c for c in hip_ath.columns if "l max force" in c.lower() or "left max" in c.lower()), None)
                        r_col = next((c for c in hip_ath.columns if "r max force" in c.lower() or "right max" in c.lower()), None)
                        hip_subtests = extract_joint_subtests(hip_ath, joint_type="hip")
                        date_str = format_date_clean(hip_ath.sort_values("Date").iloc[-1].get("Date"))

                        hip_lines_html = ""
                        for hip_lbl, sub_df in hip_subtests:
                            (h_maxL, h_maxR), (h_recL, h_recR), (h_initL, h_initR) = get_peak_and_recent_row(sub_df, l_col, r_col)
                            if h_maxL > 0 or h_maxR > 0:
                                short_lbl = hip_lbl.replace("Hip ", "")
                                hip_lines_html += (
                                    f"<b>{short_lbl}:</b> Max L {h_maxL:.1f}N | R {h_maxR:.1f}N &nbsp;→&nbsp; "
                                    f"<b>Recent:</b> L {render_val_with_arrow(h_recL, h_initL, '{:.1f}', 'N')} | "
                                    f"R {render_val_with_arrow(h_recR, h_initR, '{:.1f}', 'N')}<br>"
                                )

                        if hip_lines_html:
                            st.markdown(
                                f"""
                                <div class="hud-metric-row-light-blue">
                                    <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:4px;">
                                        <span style="font-weight:800; font-size:12px; color:#1D1D1F;"><span class="node-badge-blue">2</span>HIP STRENGTH & ROTATION</span>
                                        <span style="font-size:10px; color:#6E6E73; font-weight:600;">Latest: {date_str}</span>
                                    </div>
                                    <div style="font-size:11px; line-height:1.4; color:#1D1D1F;">
                                        {hip_lines_html}
                                    </div>
                                </div>
                                """,
                                unsafe_allow_html=True,
                            )

                    if not calf_ath.empty:
                        l_col = next((c for c in calf_ath.columns if "l max force" in c.lower() or "left max" in c.lower()), None)
                        r_col = next((c for c in calf_ath.columns if "r max force" in c.lower() or "right max" in c.lower()), None)
                        ank_subtests = extract_joint_subtests(calf_ath, joint_type="ankle")
                        date_str = format_date_clean(calf_ath.sort_values("Date").iloc[-1].get("Date"))

                        ank_lines_html = ""
                        for ank_lbl, sub_df in ank_subtests:
                            (a_maxL, a_maxR), (a_recL, a_recR), (a_initL, a_initR) = get_peak_and_recent_row(sub_df, l_col, r_col)
                            if a_maxL > 0 or a_maxR > 0:
                                short_lbl = ank_lbl.replace("Ankle ", "")
                                ank_lines_html += (
                                    f"<b>{short_lbl}:</b> Max L {a_maxL:.1f}N | R {a_maxR:.1f}N &nbsp;→&nbsp; "
                                    f"<b>Recent:</b> L {render_val_with_arrow(a_recL, a_initL, '{:.1f}', 'N')} | "
                                    f"R {render_val_with_arrow(a_recR, a_initR, '{:.1f}', 'N')}<br>"
                                )

                        if ank_lines_html:
                            st.markdown(
                                f"""
                                <div class="hud-metric-row-light-blue">
                                    <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:4px;">
                                        <span style="font-weight:800; font-size:12px; color:#1D1D1F;"><span class="node-badge-blue">3</span>ANKLE PLANTAR FLEXION, INVERSION & EVERSION</span>
                                        <span style="font-size:10px; color:#6E6E73; font-weight:600;">Latest: {date_str}</span>
                                    </div>
                                    <div style="font-size:11px; line-height:1.4; color:#1D1D1F;">
                                        {ank_lines_html}
                                    </div>
                                </div>
                                """,
                                unsafe_allow_html=True,
                            )

                    if not nord_ath.empty:
                        l_col = next((c for c in nord_ath.columns if "l max force" in c.lower() or "left max" in c.lower()), None)
                        r_col = next((c for c in nord_ath.columns if "r max force" in c.lower() or "right max" in c.lower()), None)
                        (nord_maxL, nord_maxR), (nord_recL, nord_recR), (nord_initL, nord_initR) = get_peak_and_recent_row(nord_ath, l_col, r_col)
                        date_str = format_date_clean(nord_ath.sort_values("Date").iloc[-1].get("Date")) if not nord_ath.empty else "N/A"

                        st.markdown(
                            f"""
                            <div class="hud-metric-row-light">
                                <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:4px;">
                                    <span style="font-weight:800; font-size:12px; color:#1D1D1F;"><span class="node-badge-orange">4</span>NORDBORD HAMSTRING</span>
                                    <span style="font-size:10px; color:#6E6E73; font-weight:600;">Latest: {date_str}</span>
                                </div>
                                <div style="font-size:11px; line-height:1.4; color:#1D1D1F;">
                                    <b>Peak Force:</b> L {nord_maxL:.1f}N | R {nord_maxR:.1f}N &nbsp;→&nbsp; <b>Recent:</b> L {render_val_with_arrow(nord_recL, nord_initL, '{:.1f}', 'N')} | R {render_val_with_arrow(nord_recR, nord_initR, '{:.1f}', 'N')}
                                </div>
                            </div>
                            """,
                            unsafe_allow_html=True,
                        )

                    if not bs_ath.empty:
                        f_c = next((c for c in bs_ath.columns if "peak vertical force" in c.lower() or "force" in c.lower()), None)
                        if f_c:
                            bs_ath["PVF_Calc"] = pd.to_numeric(bs_ath[f_c].astype(str).str.replace(r"[^0-9.]", "", regex=True), errors="coerce").fillna(0.0)
                            peak_bs_val = bs_ath["PVF_Calc"].max()
                            rec_bs_val = bs_ath.sort_values("Date").iloc[-1]["PVF_Calc"]
                            init_bs_val = bs_ath.sort_values("Date").iloc[0]["PVF_Calc"]
                            date_str = format_date_clean(bs_ath.sort_values("Date").iloc[-1].get("Date"))

                            st.markdown(
                                f"""
                                <div class="hud-metric-row-light-blue">
                                    <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:4px;">
                                        <span style="font-weight:800; font-size:12px; color:#1D1D1F;"><span class="node-badge-blue">5</span>HARNESS BELT SQUAT</span>
                                        <span style="font-size:10px; color:#6E6E73; font-weight:600;">Latest: {date_str}</span>
                                    </div>
                                    <div style="font-size:11px; line-height:1.4; color:#1D1D1F;">
                                        <b>Peak Vertical Force:</b> Max {peak_bs_val:.1f}N &nbsp;→&nbsp; <b>Recent:</b> {render_val_with_arrow(rec_bs_val, init_bs_val, '{:.1f}', 'N')}
                                    </div>
                                </div>
                                """,
                                unsafe_allow_html=True,
                            )
                else:
                    st.info(f"No Intake Assessment records found for {selected_intake_athlete}.")

                st.markdown("</div>", unsafe_allow_html=True)

            st.divider()

            st.markdown(f"### Intake Assessment Raw Logs for {selected_intake_athlete} (All Seasons)")

            with st.expander("NordBord Test Log", expanded=False):
                if not nord_ath.empty:
                    disp_nord = [c for c in nord_ath.columns if c not in ["Name", "Date_Str"]]
                    st.markdown(render_vball_table(nord_ath[disp_nord]), unsafe_allow_html=True)
                else:
                    st.info(f"No NordBord records for {selected_intake_athlete}.")

            with st.expander("Harness Belt Squat Log", expanded=False):
                if not bs_ath.empty:
                    disp_bs = [c for c in bs_ath.columns if c not in ["Name", "Date_Str", "PVF_Calc"]]
                    st.markdown(render_vball_table(bs_ath[disp_bs]), unsafe_allow_html=True)
                else:
                    st.info(f"No Harness Belt Squat records for {selected_intake_athlete}.")

            with st.expander("Knee Extension / Flexion Log", expanded=False):
                if not sh_ath.empty:
                    disp_knee = [c for c in sh_ath.columns if c not in ["Name", "Date_Str"]]
                    st.markdown(render_vball_table(sh_ath[disp_knee]), unsafe_allow_html=True)
                else:
                    st.info(f"No Knee Assessment records for {selected_intake_athlete}.")

            with st.expander("Hip Assessment Log (Adduction / Abduction / IR / ER)", expanded=False):
                if not hip_ath.empty:
                    hip_display_df = hip_ath.copy()
                    dir_col = next((c for c in hip_display_df.columns if "direction" in c.lower() or "test" in c.lower()), None)
                    test_col = next((c for c in hip_display_df.columns if c.lower() == "test"), None)

                    def map_hip_label(x):
                        s = str(x)
                        if re.search(r"internal|\bir\b", s, re.I): return "Hip Internal Rotation"
                        if re.search(r"external|\ber\b", s, re.I): return "Hip External Rotation"
                        if re.search(r"\bad\b|adduction", s, re.I): return "Hip Adduction"
                        if re.search(r"\bab\b|abduction", s, re.I): return "Hip Abduction"
                        return s

                    if dir_col:
                        hip_display_df["Test"] = hip_display_df[dir_col].apply(map_hip_label)
                    
                    omit_cols = ["Name", "Date_Str"]
                    if dir_col and dir_col != "Test":
                        omit_cols.append(dir_col)
                    if test_col and test_col != "Test":
                        omit_cols.append(test_col)

                    all_cols = [c for c in hip_display_df.columns if c not in omit_cols]
                    final_cols = []
                    if "Date" in all_cols:
                        final_cols.append("Date")
                        all_cols.remove("Date")
                    if "Test" in all_cols:
                        final_cols.append("Test")
                        all_cols.remove("Test")
                    final_cols.extend(all_cols)

                    st.markdown(render_vball_table(hip_display_df[final_cols]), unsafe_allow_html=True)
                else:
                    st.info(f"No Hip Assessment records for {selected_intake_athlete}.")

            with st.expander("Ankle Assessment Log (Plantar Flexion / Inversion / Eversion)", expanded=False):
                if not calf_ath.empty:
                    disp_ankle = [c for c in calf_ath.columns if c not in ["Name", "Date_Str"]]
                    st.markdown(render_vball_table(calf_ath[disp_ankle]), unsafe_allow_html=True)
                else:
                    st.info(f"No Ankle Assessment records for {selected_intake_athlete}.")

        # ---------------------------------------------------------------------
        # 5B: CMJ TAB (ALL SEASONS)
        # ---------------------------------------------------------------------
        with testing_tab_cmj:
            st.markdown(
                '<div class="vball-section-title">CMJ Performance Standards & History (All Seasons)</div>',
                unsafe_allow_html=True,
            )

            c_filter, c_cmj_dt = st.columns(2)
            with c_filter:
                selected_player_t = st.selectbox(
                    "Select Athlete:", roster_players, key=f"cmj_player_select_{season_key}"
                )

            ath_all_jumps = (
                cmj_raw[cmj_raw["Name"] == selected_player_t].sort_values("Date")
                if not cmj_raw.empty and "Name" in cmj_raw.columns
                else pd.DataFrame()
            )
            avail_cmj_dates = ath_all_jumps["Date_Str"].dropna().unique().tolist()[::-1] if not ath_all_jumps.empty else []

            with c_cmj_dt:
                selected_cmj_test_date = st.selectbox(
                    "Select CMJ Test Date:",
                    options=avail_cmj_dates if avail_cmj_dates else ["No jumps recorded"],
                    format_func=format_date_clean,
                    key=f"cmj_test_top_date_sel_{season_key}",
                )

            render_cmj_tscore_standards(
                selected_player_t,
                cmj_raw,
                target_date_str=selected_cmj_test_date,
                widget_key_suffix=f"testing_{season_key}"
            )
            st.markdown("<br>", unsafe_allow_html=True)

            # Use cmj_raw so trend graph and log table show ALL seasons
            p_cmj = ath_all_jumps.copy()

            jump_cols = [c for c in p_cmj.columns if "jump" in c.lower() or "height" in c.lower()]
            j_col = jump_cols[0] if jump_cols else None
            rsi_cols = [c for c in p_cmj.columns if "rsi" in c.lower()]
            rsi_col = rsi_cols[0] if rsi_cols else None

            if not p_cmj.empty and j_col:
                p_cmj["Jump_Height_Clean"] = pd.to_numeric(
                    p_cmj[j_col].astype(str).str.replace(r"[^0-9.]", "", regex=True),
                    errors="coerce",
                )

                fig_jump_trend = go.Figure()
                fig_jump_trend.add_trace(
                    go.Scatter(
                        x=p_cmj["Date"],
                        y=p_cmj["Jump_Height_Clean"],
                        name="Jump Height",
                        mode="lines+markers",
                        connectgaps=True,
                        yaxis="y",
                        line=dict(color="#FF8200", width=4),
                        marker=dict(size=8, color="#FF8200"),
                    )
                )

                if rsi_col:
                    p_cmj["RSI_Clean"] = pd.to_numeric(
                        p_cmj[rsi_col].astype(str).str.replace(r"[^0-9.]", "", regex=True),
                        errors="coerce",
                    )
                    fig_jump_trend.add_trace(
                        go.Scatter(
                            x=p_cmj["Date"],
                            y=p_cmj["RSI_Clean"],
                            name="RSI Modified",
                            mode="lines+markers",
                            connectgaps=True,
                            yaxis="y2",
                            line=dict(color="#38BDF8", width=3, dash="dot"),
                            marker=dict(size=8, color="#38BDF8"),
                        )
                    )

                fig_jump_trend.update_layout(
                    height=320,
                    margin=dict(l=40, r=40, t=50, b=40),
                    plot_bgcolor="rgba(0,0,0,0)",
                    paper_bgcolor="rgba(0,0,0,0)",
                    legend=dict(
                        orientation="h",
                        yanchor="bottom",
                        y=1.08,
                        xanchor="left",
                        x=0.01,
                        font=dict(size=13, color="#0F172A"),
                    ),
                    xaxis=dict(
                        title=None,
                        type="date",
                        tickformat="%b %d\n%Y",
                        showgrid=False,
                        showline=True,
                        linewidth=1.5,
                        linecolor="#0F172A",
                        tickfont=dict(color="#64748B", size=12),
                    ),
                    yaxis=dict(
                        showgrid=False,
                        showline=True,
                        linewidth=1.5,
                        linecolor="#0F172A",
                        tickfont=dict(color="#64748B", size=12),
                        side="left",
                    ),
                    yaxis2=dict(
                        showgrid=False,
                        showline=True,
                        linewidth=1.5,
                        linecolor="#0F172A",
                        tickfont=dict(color="#64748B", size=12),
                        overlaying="y",
                        side="right",
                        anchor="x",
                    ),
                )
                st.plotly_chart(fig_jump_trend, use_container_width=True, key=f"cmj_trend_{season_key}")

                st.divider()

                display_cols = [
                    c for c in p_cmj.columns if c not in ["Name", "Date_Str", "Jump_Height_Clean", "RSI_Clean"]
                ]
                stiffness_col = next((c for c in display_cols if "stiffness" in c.lower()), None)
                if stiffness_col:
                    end_idx = display_cols.index(stiffness_col) + 1
                    display_cols = display_cols[:end_idx]

                st.markdown(f"### Jump History Logs for {selected_player_t} (All Seasons)")
                st.markdown(render_vball_table(p_cmj[display_cols]), unsafe_allow_html=True)
            else:
                st.info(f"No Countermovement Jump (CMJ) logs found for {selected_player_t}.")

        # SECTION 5C: ASYMMETRY & FAVORING TAB
        with testing_tab_asym:
            st.markdown(
                '<div class="vball-section-title">Bilateral CMJ Asymmetry & Performance Standards</div>',
                unsafe_allow_html=True,
            )

            asym_c1, asym_c_season, asym_c2, asym_c3 = st.columns(
                [1.3, 1.1, 1.1, 1.1]
            )
            with asym_c1:
                sel_asym_ath = st.selectbox(
                    "Select Athlete",
                    roster_players,
                    key=f"cmj_asym_ath_sel_{season_key}",
                )

            # Ensure 'Test Date' exists for safe processing
            cmj_asym_df = cmj_raw.copy()
            if not cmj_asym_df.empty:
                if "Date" in cmj_asym_df.columns:
                    cmj_asym_df["Test Date"] = pd.to_datetime(cmj_asym_df["Date"], errors="coerce")
                elif "Test Date" in cmj_asym_df.columns:
                    cmj_asym_df["Test Date"] = pd.to_datetime(cmj_asym_df["Test Date"], errors="coerce")

            ath_cmj_asym_base = cmj_asym_df[
                cmj_asym_df["Name"] == sel_asym_ath
            ].sort_values("Test Date") if not cmj_asym_df.empty and "Name" in cmj_asym_df.columns else pd.DataFrame()

            if ath_cmj_asym_base.empty:
                st.info(f"No CMJ test logs found for {sel_asym_ath}.")
            else:
                avail_seasons = ["All Seasons"] + [
                    s for s in ["In-Season", "Pre-Season", "Spring", "Summer"]
                    if "Season" in ath_cmj_asym_base.columns and s in ath_cmj_asym_base["Season"].unique()
                ]
                with asym_c_season:
                    sel_asym_season = st.selectbox(
                        "Season Filter",
                        avail_seasons,
                        index=0,
                        key=f"cmj_asym_season_filter_{season_key}",
                    )

                ath_cmj_asym = ath_cmj_asym_base.copy()
                if sel_asym_season != "All Seasons" and "Season" in ath_cmj_asym.columns:
                    ath_cmj_asym = ath_cmj_asym[
                        ath_cmj_asym["Season"] == sel_asym_season
                    ]

                if ath_cmj_asym.empty:
                    st.info(f"No CMJ test logs found for {sel_asym_ath} in {sel_asym_season}.")
                else:
                    asym_valid_dates = (
                        ath_cmj_asym["Test Date"]
                        .dropna()
                        .drop_duplicates()
                        .sort_values(ascending=False)
                        .dt.strftime("%m/%d/%y")
                        .tolist()
                    )
                    with asym_c2:
                        sel_asym_date_str = st.selectbox(
                            "Select Test Date",
                            asym_valid_dates,
                            index=0,
                            key=f"cmj_asym_date_sel_{season_key}",
                        )
                    with asym_c3:
                        known_injury_side = st.selectbox(
                            "Known Injured / Re-hab Side",
                            ["None / Unknown", "Left", "Right"],
                            key=f"cmj_asym_injured_side_{season_key}",
                        )

                    cur_asym_idx = ath_cmj_asym[
                        ath_cmj_asym["Test Date"].dt.strftime("%m/%d/%y") == sel_asym_date_str
                    ].index[-1]
                    cur_asym_row = ath_cmj_asym.loc[cur_asym_idx]

                    bw_kg = float(
                        cur_asym_row.get(
                            "BW [KG]",
                            cur_asym_row.get("Body Weight [kg]", 80.0),
                        )
                    )
                    bw_n = bw_kg * 9.81

                    asym_metric_list = [
                        {
                            "label": "Eccentric Braking RFD",
                            "raw_val_col": "Eccentric Braking RFD [N/s]",
                            "alt_raw": ["Eccentric Braking RFD", "Braking RFD [N/s]", "Braking RFD"],
                            "asym_col": "Eccentric Braking RFD % (Asym) (%)",
                            "alt_asym": [
                                "Eccentric Braking RFD (Asym) (%)",
                                "Eccentric Braking RFD Asymmetry (%)",
                                "Braking RFD (Asym) (%)",
                            ],
                            "phase": "Eccentric Braking RFD",
                            "unit": "N/s",
                            "fmt": "{:.0f}",
                            "target_min": 4000.0,
                            "target_max": 8000.0,
                            "target_label": "4,000 - 8,000 N/s",
                            "desc": "Rate of force development as the athlete decelerates downward.",
                        },
                        {
                            "label": "Force at Zero Velocity",
                            "raw_val_col": "Force at Zero Velocity [N]",
                            "alt_raw": ["Force at Zero Velocity", "Force @ 0 Velo", "Relative Force @ 0 Velo"],
                            "asym_col": "Force at Zero Velocity % (Asym) (%)",
                            "alt_asym": [
                                "Force at Zero Velocity (Asym) (%)",
                                "Force at Zero Velocity Asymmetry (%)",
                                "Force @ 0 Velo (Asym) (%)",
                            ],
                            "phase": "Force at Zero Velocity",
                            "unit": "N",
                            "fmt": "{:.0f}",
                            "target_min": round(bw_n * 2.2, 0),
                            "target_max": round(bw_n * 2.6, 0),
                            "target_label": f"{bw_n*2.2:.0f} - {bw_n*2.6:.0f} N (2.2-2.6x BW)",
                            "desc": "Vertical load absorbed at the absolute bottom of the dip (v = 0).",
                        },
                        {
                            "label": "Concentric Mean Force",
                            "raw_val_col": "Concentric Mean Force [N]",
                            "alt_raw": ["Concentric Mean Force", "Relative Mean Con Force", "Mean Concentric Force [N]"],
                            "asym_col": "Concentric Mean Force % (Asym) (%)",
                            "alt_asym": ["Concentric Mean Force (Asym) (%)", "Concentric Mean Force Asymmetry (%)"],
                            "phase": "Concentric Mean Force",
                            "unit": "N",
                            "fmt": "{:.0f}",
                            "target_min": round(bw_n * 1.6, 0),
                            "target_max": round(bw_n * 1.9, 0),
                            "target_label": f"{bw_n*1.6:.0f} - {bw_n*1.9:.0f} N (1.6-1.9x BW)",
                            "desc": "Average upward thrust produced across the propulsion phase.",
                        },
                        {
                            "label": "Takeoff Peak Force",
                            "raw_val_col": "Takeoff Peak Force [N]",
                            "alt_raw": [
                                "Takeoff Peak Force", "Take-off Peak Force [N]", "Take-off Peak Force",
                                "Peak Takeoff Force [N]", "Peak Takeoff Force", "Takeoff Force [N]",
                                "Takeoff Force", "Concentric Peak Force [N]", "Concentric Peak Force",
                            ],
                            "asym_col": "Takeoff Peak Force % (Asym) (%)",
                            "alt_asym": [
                                "Takeoff Peak Force (Asym) (%)", "Takeoff Peak Force [N] (Asym) (%)",
                                "Take-off Peak Force % (Asym) (%)", "Take-off Peak Force (Asym) (%)",
                                "Peak Takeoff Force % (Asym) (%)", "Takeoff Peak Force Asymmetry (%)",
                                "Concentric Peak Force % (Asym) (%)",
                            ],
                            "phase": "Takeoff Peak Force",
                            "unit": "N",
                            "fmt": "{:.0f}",
                            "target_min": round(bw_n * 2.0, 0),
                            "target_max": round(bw_n * 2.5, 0),
                            "target_label": f"{bw_n*2.0:.0f} - {bw_n*2.5:.0f} N (2.0-2.5x BW)",
                            "desc": "Maximum explosive force spike generated before leaving the plates.",
                        },
                    ]

                    parsed_records = []
                    for item in asym_metric_list:
                        raw_val_found = resolve_col_val(
                            cur_asym_row,
                            item["raw_val_col"],
                            item.get("alt_raw", []),
                        )
                        raw_num_val = None
                        if raw_val_found is not None:
                            try:
                                cleaned_num = float(re.sub(r"[^0-9.]", "", str(raw_val_found)))
                                if cleaned_num > 0:
                                    raw_num_val = cleaned_num
                            except:
                                raw_num_val = None

                        if raw_num_val is not None and raw_num_val > 0:
                            if raw_num_val >= item["target_min"]:
                                out_status = "Optimal" if raw_num_val <= item["target_max"] * 1.25 else "Elite"
                                out_color = "#137333"
                                out_bg = "#E6F4EA"
                            else:
                                out_status = "Below Norm"
                                out_color = "#D93025"
                                out_bg = "#FCE8E6"
                        else:
                            out_status = "No Data"
                            out_color = "#64748B"
                            out_bg = "#F1F5F9"

                        raw_asym_found = resolve_col_val(
                            cur_asym_row,
                            item["asym_col"],
                            item.get("alt_asym", []),
                        )
                        parsed_signed_val, side_favored = parse_asym_val(raw_asym_found)

                        asym_status = "Symmetric (<10%)"
                        if abs(parsed_signed_val) >= 15.0:
                            asym_status = f"High Bias ({abs(parsed_signed_val):.1f}%)"
                        elif abs(parsed_signed_val) >= 10.0:
                            asym_status = f"Moderate Bias ({abs(parsed_signed_val):.1f}%)"

                        parsed_records.append({
                            "Phase / Metric": item["label"],
                            "Phase": item["phase"],
                            "Description": item["desc"],
                            "Absolute_Val": raw_num_val,
                            "Formatted_Val": (
                                f"{item['fmt'].format(raw_num_val)} {item['unit']}"
                                if raw_num_val is not None else "—"
                            ),
                            "Target_Range": item["target_label"],
                            "Output_Status": out_status,
                            "Output_Color": out_color,
                            "Output_Bg": out_bg,
                            "Signed_Val": parsed_signed_val,
                            "Magnitude": abs(parsed_signed_val),
                            "Favored": side_favored,
                            "Raw_Asym": (
                                str(raw_asym_found)
                                if pd.notna(raw_asym_found) and str(raw_asym_found).strip() != ""
                                else "0.0"
                            ),
                            "Asym_Status": asym_status,
                        })

                    asym_table_df = pd.DataFrame(parsed_records)
                    max_imbalance_row = asym_table_df.loc[asym_table_df["Magnitude"].idxmax()]

                    r_count = sum(1 for r in parsed_records if r["Favored"] == "Right" and r["Magnitude"] >= 5.0)
                    l_count = sum(1 for r in parsed_records if r["Favored"] == "Left" and r["Magnitude"] >= 5.0)

                    primary_favoring = "Balanced"
                    if r_count > l_count:
                        primary_favoring = "Right Leg (Unloading Left)"
                    elif l_count > r_count:
                        primary_favoring = "Left Leg (Unloading Right)"

                    kpi_a1, kpi_a2 = st.columns(2)
                    kpi_a1.metric(
                        "Dominant Favoring",
                        primary_favoring,
                        help="Limb consistently generating higher force across jump phases.",
                    )
                    kpi_a2.metric(
                        "Peak Phase Imbalance",
                        f"{max_imbalance_row['Phase']} ({max_imbalance_row['Magnitude']:.1f}% {max_imbalance_row['Favored'][0]})",
                    )

                    if known_injury_side != "None / Unknown":
                        unloaded_side = (
                            "Left" if "Right" in primary_favoring
                            else ("Right" if "Left" in primary_favoring else "None")
                        )
                        if unloaded_side == known_injury_side:
                            diag_color = "#D93025"
                            diag_bg = "#FCE8E6"
                            diag_text = (
                                "<b>Compensatory Unloading Detected:</b> Athlete is meeting output standards overall but heavily offloading the injured"
                                f" <b>{known_injury_side}</b> side onto the healthy"
                                f" <b>{primary_favoring.split()[0]}</b> limb."
                            )
                        elif unloaded_side != "None":
                            diag_color = "#D97706"
                            diag_bg = "#FEF3C7"
                            diag_text = (
                                "<b>Observation:</b> Athlete is favoring the injured side"
                                f" (<b>{known_injury_side}</b>). Verify test mechanics or limb dominance compensation."
                            )
                        else:
                            diag_color = "#137333"
                            diag_bg = "#E6F4EA"
                            diag_text = "<b>Symmetric Strategy:</b> Jump mechanics show balanced loading across both limbs."

                        st.markdown(
                            f'<div style="background:{diag_bg}; border-left:5px solid {diag_color}; padding:10px 14px; border-radius:6px; margin: 15px 0; font-size:13px; color:#111827;">{diag_text}</div>',
                            unsafe_allow_html=True,
                        )

                    fig_asym = go.Figure()
                    fig_asym.add_vrect(
                        x0=-10, x1=10, fillcolor="#E2E8F0", opacity=0.4, line_width=0, layer="below",
                        annotation_text="Symmetric Zone (±10%)", annotation_position="top left",
                        annotation_font_size=10, annotation_font_color="#64748B",
                    )

                    bar_colors = ["#FF8200" if v > 0 else "#4895DB" for v in asym_table_df["Signed_Val"]]

                    fig_asym.add_trace(
                        go.Bar(
                            y=asym_table_df["Phase / Metric"],
                            x=asym_table_df["Signed_Val"],
                            orientation="h",
                            marker=dict(color=bar_colors, line=dict(color="#1E293B", width=1)),
                            text=[
                                f"<b>{r['Magnitude']:.1f}% {r['Favored'][0]}</b>" if r["Magnitude"] > 0 else "0%"
                                for _, r in asym_table_df.iterrows()
                            ],
                            textposition="outside",
                            cliponaxis=False,
                        )
                    )

                    max_range = max(30.0, asym_table_df["Magnitude"].max() * 1.35)
                    fig_asym.update_layout(
                        height=320,
                        template="simple_white",
                        title=dict(
                            text="<b>Current Test: Limb Loading Bias (← Left Favored | Right Favored →)</b>",
                            font=dict(size=13, color="#1D1D1F"),
                        ),
                        margin=dict(l=20, r=40, t=40, b=20),
                        xaxis=dict(
                            range=[-max_range, max_range], ticksuffix="%", zeroline=True,
                            zerolinewidth=2, zerolinecolor="#111827",
                        ),
                        yaxis=dict(autorange="reversed"),
                    )
                    st.plotly_chart(
                        fig_asym,
                        use_container_width=True,
                        config={"displayModeBar": False},
                        key=f"cmj_asym_horizontal_bar_{season_key}",
                    )

                    # =========================================================================
                    # --- LONGITUDINAL LIMB FAVORING HEATMAP ----------------------------------
                    # =========================================================================
                    st.markdown("<br>", unsafe_allow_html=True)
                    season_heatmap_label = f"({sel_asym_season})" if sel_asym_season != "All Seasons" else "(All Seasons)"
                    st.markdown(f"#### Longitudinal Limb Favoring Heatmap: {sel_asym_ath} {season_heatmap_label}")

                    trend_records = []
                    for _, test_row in ath_cmj_asym.iterrows():
                        t_date = test_row["Test Date"]
                        t_date_str = pd.to_datetime(t_date).strftime("%m/%d/%y")

                        for item in asym_metric_list:
                            raw_asym_val = resolve_col_val(test_row, item["asym_col"], item.get("alt_asym", []))
                            signed_v, fav_side = parse_asym_val(raw_asym_val)
                            trend_records.append({
                                "Date": t_date,
                                "Date_Str": t_date_str,
                                "Metric": item["label"],
                                "Signed_Asymmetry": signed_v,
                                "Magnitude": abs(signed_v),
                                "Favored": fav_side,
                            })

                    trend_df = pd.DataFrame(trend_records).sort_values("Date")

                    if not trend_df.empty:
                        metric_order = [m["label"] for m in asym_metric_list]
                        pivot_asym = (
                            trend_df.pivot_table(
                                index="Metric",
                                columns="Date_Str",
                                values="Signed_Asymmetry",
                                aggfunc="mean",
                            )
                            .reindex(metric_order)
                            .fillna(0.0)
                        )

                        diverging_scale = [
                            [0.00, "#1E40AF"],  # Dark Navy Blue (Heavy Left)
                            [0.30, "#60A5FA"],  # Light Blue (Moderate Left)
                            [0.45, "#F1F5F9"],  # Soft Neutral Gray (Balanced)
                            [0.55, "#F1F5F9"],  # Soft Neutral Gray (Balanced)
                            [0.70, "#FB923C"],  # Soft Orange (Moderate Right)
                            [1.00, "#C2410C"],  # Dark Orange (Heavy Right)
                        ]

                        fig_heat = go.Figure(
                            data=go.Heatmap(
                                z=pivot_asym.values,
                                x=list(pivot_asym.columns),
                                y=list(pivot_asym.index),
                                colorscale=diverging_scale,
                                zmid=0,
                                zmin=-25,
                                zmax=25,
                                xgap=5,
                                ygap=5,
                                hoverinfo="none",
                                colorbar=dict(
                                    title=dict(text="Limb Bias", font=dict(size=11, color="#64748B")),
                                    tickvals=[-20, -10, 0, 10, 20],
                                    ticktext=["Left (20%+)", "Left (10%)", "Balanced", "Right (10%)", "Right (20%+)"],
                                    len=0.9,
                                ),
                            )
                        )

                        fig_heat.update_layout(
                            height=300,
                            margin=dict(l=20, r=20, t=10, b=30),
                            # annotations line removed here
                            xaxis=dict(title=None, showgrid=False, tickfont=dict(size=12, color="#1D1D1F", weight="bold")),
                            yaxis=dict(autorange="reversed", showgrid=False, tickfont=dict(size=11, weight="bold", color="#1D1D1F")),
                            plot_bgcolor="white",
                            paper_bgcolor="white",
                        )
                        st.plotly_chart(
                            fig_heat,
                            use_container_width=True,
                            config={"displayModeBar": False},
                            key=f"asym_heatmap_{sel_asym_ath}_{sel_asym_season}_{season_key}",
                        )

                    st.markdown("<br>", unsafe_allow_html=True)
                    st.markdown("#### Combined Metric Values, Standards & Limb Asymmetry")
                    
                    # Note: Used vball-table here to conform with basketball's existing CSS styling
                    unified_tbl_html = """<table class="vball-table" style="width:100%; border:1px solid #E2E8F0; background:white;">
                        <thead>
                            <tr style="background:#4895DB; color:white;">
                                <th style="text-align:left !important; padding-left:14px; width:30%;">Phase Metric</th>
                                <th style="width:14%;">Actual Total</th>
                                <th style="width:18%;">D1 Standard Target</th>
                                <th style="width:12%;">Output Standard</th>
                                <th style="width:13%;">Favored Limb</th>
                                <th style="width:13%;">Asymmetry %</th>
                            </tr>
                        </thead>
                        <tbody>"""
                    for _, row in asym_table_df.iterrows():
                        asym_badge_color = (
                            "#137333" if "Symmetric" in row["Asym_Status"]
                            else ("#D97706" if "Moderate" in row["Asym_Status"] else "#D93025")
                        )
                        asym_badge_bg = (
                            "#E6F4EA" if "Symmetric" in row["Asym_Status"]
                            else ("#FEF3C7" if "Moderate" in row["Asym_Status"] else "#FCE8E6")
                        )
                        favored_text_color = (
                            "#FF8200" if row["Favored"] == "Right"
                            else ("#4895DB" if row["Favored"] == "Left" else "#64748B")
                        )

                        unified_tbl_html += f"""<tr>
                            <td style="text-align:left !important; padding-left:14px; padding-top:8px; padding-bottom:8px;">
                                <div style="font-weight:800; font-size:12px; color:#111827;">{row['Phase / Metric']}</div>
                                <div style="font-size:10px; color:#64748B; line-height:1.2;">{row['Description']}</div>
                            </td>
                            <td style="font-weight:800; font-size:13px; color:#0F172A;">{row['Formatted_Val']}</td>
                            <td style="color:#64748B; font-weight:600; font-size:11px;">{row['Target_Range']}</td>
                            <td><span style="background:{row['Output_Bg']}; color:{row['Output_Color']}; padding:3px 8px; border-radius:10px; font-weight:700; font-size:11px;">{row['Output_Status']}</span></td>
                            <td style="font-weight:800; color:{favored_text_color};">{row['Favored']}</td>
                            <td><span style="background:{asym_badge_bg}; color:{asym_badge_color}; padding:3px 8px; border-radius:10px; font-weight:800; font-size:11px;">{row['Raw_Asym']}</span></td>
                        </tr>"""
                    unified_tbl_html += "</tbody></table>"
                    st.markdown(unified_tbl_html, unsafe_allow_html=True)
                    
        # ---------------------------------------------------------------------
        # 5D: OVERALL PROFILE (ALL SEASONS)
        # ---------------------------------------------------------------------
        with testing_tab_overall:
            st.markdown(
                '<div class="vball-section-title">Master Athletic Performance Summary (All Seasons)</div>',
                unsafe_allow_html=True,
            )
            c_ov_ath, _ = st.columns([1, 2])
            with c_ov_ath:
                selected_ov_athlete = st.selectbox(
                    "Select Athlete for Master Profile:",
                    roster_players,
                    key=f"overall_ath_select_{season_key}",
                )

            records = []

            def get_formatted_peak_overall(df_sub):
                if df_sub.empty:
                    return None, None
                
                l_col = next((c for c in df_sub.columns if "l max force" in c.lower() or "left max" in c.lower()), None)
                r_col = next((c for c in df_sub.columns if "r max force" in c.lower() or "right max" in c.lower()), None)
                
                if l_col and r_col:
                    df_sub["Peak_Val"] = df_sub[[l_col, r_col]].apply(pd.to_numeric, errors="coerce").max(axis=1)
                    valid_rows = df_sub.dropna(subset=["Peak_Val"])
                    if valid_rows.empty:
                        return None, None
                    
                    best_row = valid_rows.sort_values("Peak_Val", ascending=False).iloc[0]
                    l_val = pd.to_numeric(best_row[l_col], errors="coerce")
                    r_val = pd.to_numeric(best_row[r_col], errors="coerce")
                    
                    l_str = f"{l_val:.1f} N" if pd.notna(l_val) else "N/A"
                    r_str = f"{r_val:.1f} N" if pd.notna(r_val) else "N/A"
                    
                    return f"{l_str} / {r_str}", format_date_clean(best_row.get("Date"))
                else:
                    return None, None

            p_cmj_ov = cmj_raw[cmj_raw["Name"] == selected_ov_athlete].copy() if not cmj_raw.empty and "Name" in cmj_raw.columns else pd.DataFrame()
            if not p_cmj_ov.empty:
                jh_c = next((c for c in p_cmj_ov.columns if "jump" in c.lower() or "height" in c.lower()), None)
                if jh_c:
                    p_cmj_ov["JH_Val"] = pd.to_numeric(p_cmj_ov[jh_c].astype(str).str.replace(r"[^0-9.]", "", regex=True), errors="coerce")
                    valid_cmj = p_cmj_ov.dropna(subset=["JH_Val"])
                    if not valid_cmj.empty:
                        best_cmj = valid_cmj.sort_values("JH_Val", ascending=False).iloc[0]
                        records.append({
                            "Category": "Countermovement Jump",
                            "Best Test Value": f"{best_cmj['JH_Val']:.2f} cm",
                            "Date Achieved": format_date_clean(best_cmj.get("Date"))
                        })

            p_nord_ov = nordic_raw[nordic_raw["Name"] == selected_ov_athlete].copy() if not nordic_raw.empty and "Name" in nordic_raw.columns else pd.DataFrame()
            if not p_nord_ov.empty:
                t_c = next((c for c in p_nord_ov.columns if "test" in c.lower()), None)
                if t_c:
                    for test_type_val in p_nord_ov[t_c].dropna().unique():
                        sub_df = p_nord_ov[p_nord_ov[t_c] == test_type_val]
                        val, dt = get_formatted_peak_overall(sub_df)
                        if val:
                            records.append({
                                "Category": f"NordBord - {test_type_val} (L/R)",
                                "Best Test Value": val,
                                "Date Achieved": dt
                            })
                else:
                    val, dt = get_formatted_peak_overall(p_nord_ov)
                    if val:
                        records.append({
                            "Category": "NordBord Hamstring (L/R)",
                            "Best Test Value": val,
                            "Date Achieved": dt
                        })

            p_bs_ov = belt_squat_raw[belt_squat_raw["Name"] == selected_ov_athlete].copy() if not belt_squat_raw.empty and "Name" in belt_squat_raw.columns else pd.DataFrame()
            if not p_bs_ov.empty:
                f_c = next((c for c in p_bs_ov.columns if "peak vertical force" in c.lower() or "force" in c.lower()), None)
                if f_c:
                    p_bs_ov["PVF"] = pd.to_numeric(p_bs_ov[f_c].astype(str).str.replace(r"[^0-9.]", "", regex=True), errors="coerce")
                    valid_bs = p_bs_ov.dropna(subset=["PVF"])
                    if not valid_bs.empty:
                        best_bs = valid_bs.sort_values("PVF", ascending=False).iloc[0]
                        records.append({
                            "Category": "Harness Belt Squat",
                            "Best Test Value": f"{best_bs['PVF']:.1f} N",
                            "Date Achieved": format_date_clean(best_bs.get("Date"))
                        })

            p_knee_ov = knee_raw[knee_raw["Name"] == selected_ov_athlete].copy() if not knee_raw.empty and "Name" in knee_raw.columns else pd.DataFrame()
            if not p_knee_ov.empty:
                dir_col = next((c for c in p_knee_ov.columns if "direction" in c.lower() or "test" in c.lower()), None)
                ke_df = p_knee_ov[p_knee_ov[dir_col].astype(str).str.contains("Extension", case=False, na=False)] if dir_col else p_knee_ov
                kf_df = p_knee_ov[p_knee_ov[dir_col].astype(str).str.contains("Flexion", case=False, na=False)] if dir_col else pd.DataFrame()

                val, dt = get_formatted_peak_overall(ke_df)
                if val:
                    records.append({"Category": "Knee Extension (L/R)", "Best Test Value": val, "Date Achieved": dt})

                val, dt = get_formatted_peak_overall(kf_df)
                if val:
                    records.append({"Category": "Knee Flexion (L/R)", "Best Test Value": val, "Date Achieved": dt})

            p_hip_ov = hip_raw[hip_raw["Name"] == selected_ov_athlete].copy() if not hip_raw.empty and "Name" in hip_raw.columns else pd.DataFrame()
            for hip_lbl, sub_df in extract_joint_subtests(p_hip_ov, joint_type="hip"):
                val, dt = get_formatted_peak_overall(sub_df)
                if val:
                    records.append({"Category": f"{hip_lbl} (L/R)", "Best Test Value": val, "Date Achieved": dt})

            p_ank_ov = ankle_raw[ankle_raw["Name"] == selected_ov_athlete].copy() if not ankle_raw.empty and "Name" in ankle_raw.columns else pd.DataFrame()
            for ank_lbl, sub_df in extract_joint_subtests(p_ank_ov, joint_type="ankle"):
                val, dt = get_formatted_peak_overall(sub_df)
                if val:
                    records.append({"Category": f"{ank_lbl} (L/R)", "Best Test Value": val, "Date Achieved": dt})

            if records:
                ov_df = pd.DataFrame(records)
                st.markdown(f"### Peak Performance Snapshot for {selected_ov_athlete} (All Seasons)")
                st.markdown(render_vball_table(ov_df), unsafe_allow_html=True)
            else:
                st.info(f"No testing records found across modules for {selected_ov_athlete}.")

    # TAB 6: RECOVERY
    elif main_tab == "Recovery":
        rec_tab_tracker, rec_tab_summary = st.tabs(
            ["Live Recovery Tracker", "Team Recovery Summary"]
        )

        local_now = get_eastern_now()
        today = local_now.date()
        current_monday = today - datetime.timedelta(days=today.weekday())

        season_default_monday = get_season_default_monday(vol_data, current_monday)
        live_rec_df = fetch_live_recovery_sheet()

        if "recovery_local_state" not in st.session_state:
            st.session_state.recovery_local_state = {}

        if not live_rec_df.empty:
            for _, row in live_rec_df.iterrows():
                wk_val = str(row.get("Week_Starting", "")).strip()
                ath_val = str(row.get("Athlete", "")).strip()
                stn_val = str(row.get("Station", "")).strip()
                dy_val = str(row.get("Day", "")).strip()
                dur_val = str(row.get("Duration_Minutes", "")).strip()
                if wk_val and ath_val and stn_val and dy_val:
                    key = f"{wk_val}|{ath_val}|{stn_val}|{dy_val}"
                    if key not in st.session_state.recovery_local_state:
                        st.session_state.recovery_local_state[key] = dur_val

        def send_recovery_update(
            ath_name, stn_label, wk_s, dy_s, action_val, duration=None
        ):
            time_val = get_eastern_time_str() if action_val == "add" else ""
            payload = {
                "Week_Starting": str(wk_s).strip(),
                "Athlete": str(ath_name).strip(),
                "Station": str(stn_label).strip(),
                "Day": str(dy_s).strip(),
                "Timestamp": time_val,
                "Action": action_val,
            }
            if duration is not None:
                payload["Duration_Minutes"] = duration

            try:
                macro_url = (
                    st.secrets.get("MACRO_URL")
                    or st.secrets.get("Live Track")
                    or st.secrets.get("sheets", {}).get("live_track_url")
                )
                if macro_url:
                    requests.post(
                        macro_url,
                        data=json.dumps(payload),
                        headers={"Content-Type": "text/plain;charset=utf-8"},
                        allow_redirects=True,
                        timeout=8,
                    )
            except Exception as ex:
                print(f"Recovery webhook POST failed: {ex}")

        @st.dialog("Log Recovery Duration")
        def log_duration_modal(ath_name, stn_label, state_key, wk_s, dy_s):
            st.markdown(f"Logging **{stn_label}** for **{ath_name}**")
            duration_val = st.number_input(
                "Duration (Minutes):",
                min_value=1,
                max_value=180,
                value=15,
                step=1,
                key=f"input_dur_{state_key}",
            )
            col_save, col_skip = st.columns(2)
            with col_save:
                if st.button(
                    "Save & Log", use_container_width=True, type="primary"
                ):
                    st.session_state.recovery_local_state[state_key] = str(
                        duration_val
                    )
                    send_recovery_update(
                        ath_name,
                        stn_label,
                        wk_s,
                        dy_s,
                        "add",
                        duration=duration_val,
                    )
                    st.rerun()
            with col_skip:
                if st.button("Skip Duration", use_container_width=True):
                    st.session_state.recovery_local_state[state_key] = ""
                    send_recovery_update(
                        ath_name, stn_label, wk_s, dy_s, "add", duration=""
                    )
                    st.rerun()

        def handle_recovery_check_change(
            ath_name, stn_label, key_name, wk_s, dy_s
        ):
            is_checked = st.session_state[key_name]
            state_key = f"{str(wk_s).strip()}|{str(ath_name).strip()}|{str(stn_label).strip()}|{str(dy_s).strip()}"

            if is_checked:
                log_duration_modal(ath_name, stn_label, state_key, wk_s, dy_s)
            else:
                if state_key in st.session_state.recovery_local_state:
                    del st.session_state.recovery_local_state[state_key]
                send_recovery_update(
                    ath_name, stn_label, wk_s, dy_s, "remove"
                )

        with rec_tab_tracker:
            st.markdown(
                '<div class="vball-section-title">Athlete Recovery Checkbox Grid</div>',
                unsafe_allow_html=True,
            )

            c_rec1, c_rec2 = st.columns(2)
            with c_rec1:
                selected_rec_monday = st.date_input(
                    f"Select Week Starting (Monday) — {season_label}:",
                    value=season_default_monday,
                    key=f"rec_week_picker_{season_key}",
                )
                if selected_rec_monday.weekday() != 0:
                    selected_rec_monday = (
                        selected_rec_monday
                        - datetime.timedelta(
                            days=selected_rec_monday.weekday()
                        )
                    )
                week_str = selected_rec_monday.strftime("%Y-%m-%d")

            with c_rec2:
                days_options = [
                    (selected_rec_monday + datetime.timedelta(days=i)).strftime(
                        "%A (%m/%d)"
                    )
                    for i in range(7)
                ]
                current_day_str = local_now.strftime("%A (%m/%d)")
                default_idx = (
                    days_options.index(current_day_str)
                    if current_day_str in days_options
                    else 0
                )
                selected_rec_day = st.selectbox(
                    "Select Day:",
                    days_options,
                    index=default_idx,
                    key=f"rec_day_picker_{season_key}",
                )

            st.markdown("<br>", unsafe_allow_html=True)

            stations = [
                "Normatec",
                "Tubs",
                "Firefly",
                "BFR",
                "Mobility",
                "Marc Pro",
                "Tempering",
                "Needling",
                "Manual Stretching",
            ]

            for i in range(0, len(roster_players), 2):
                grid_cols = st.columns(2)
                for j in range(2):
                    if i + j < len(roster_players):
                        player = roster_players[i + j]
                        p_row = (
                            roster_raw[roster_raw["Name"] == player]
                            if not roster_raw.empty
                            else pd.DataFrame()
                        )
                        p_pos = (
                            p_row["Position"].values[0]
                            if not p_row.empty
                            else "Athlete"
                        )
                        p_img = (
                            p_row["Picture"].values[0]
                            if not p_row.empty
                            else "https://via.placeholder.com/70"
                        )

                        with grid_cols[j]:
                            st.markdown(
                                f"""
                                <div class="rec-grid-card">
                                    <div style="display: flex; align-items: center; gap: 15px; margin-bottom: 8px;">
                                        <img src="{p_img}" class="athlete-avatar" style="width: 55px; height: 55px;">
                                        <div>
                                            <h4 style="margin: 0; color: #0F172A; font-weight: 700;">{player}</h4>
                                            <span style="color: #64748B; font-size: 0.85rem;">{p_pos}</span>
                                        </div>
                                    </div>
                                </div>
                                """,
                                unsafe_allow_html=True,
                            )

                            chk_cols = st.columns(3)
                            for s_idx, station_label in enumerate(stations):
                                state_key = f"{str(week_str).strip()}|{str(player).strip()}|{str(station_label).strip()}|{str(selected_rec_day).strip()}"
                                is_checked = (
                                    state_key
                                    in st.session_state.recovery_local_state
                                )

                                cb_key = f"rec_cb_{season_key}_{player.replace(' ', '_').replace(',', '')}_{station_label.replace(' ', '_').replace('(', '').replace(')', '')}_{week_str}_{selected_rec_day.replace(' ', '_')}"

                                with chk_cols[s_idx % 3]:
                                    st.checkbox(
                                        f"{station_label}",
                                        value=is_checked,
                                        key=cb_key,
                                        on_change=handle_recovery_check_change,
                                        args=(
                                            player,
                                            station_label,
                                            cb_key,
                                            week_str,
                                            selected_rec_day,
                                        ),
                                    )
                            st.markdown("<br>", unsafe_allow_html=True)

        with rec_tab_summary:
            st.markdown(
                '<div class="vball-section-title">Team Recovery Master Summary</div>',
                unsafe_allow_html=True,
            )

            c_sum_wk, _ = st.columns([1, 2])
            with c_sum_wk:
                summary_selected_monday = st.date_input(
                    f"Filter Summary by Week Starting (Monday) — {season_label}:",
                    value=season_default_monday,
                    key=f"rec_summary_week_picker_{season_key}",
                )
                if summary_selected_monday.weekday() != 0:
                    summary_selected_monday = (
                        summary_selected_monday
                        - datetime.timedelta(
                            days=summary_selected_monday.weekday()
                        )
                    )
                summary_week_str = summary_selected_monday.strftime("%Y-%m-%d")

            st.markdown("<br>", unsafe_allow_html=True)

            summary_rows = []
            for item, dur in st.session_state.recovery_local_state.items():
                parts = item.split("|")
                if len(parts) == 4:
                    dur_clean = pd.to_numeric(dur, errors="coerce")
                    dur_val = int(dur_clean) if pd.notna(dur_clean) else 0
                    summary_rows.append(
                        {
                            "Week_Starting": parts[0],
                            "Athlete": parts[1],
                            "Station": parts[2],
                            "Day": parts[3],
                            "Duration_Minutes": dur_val,
                        }
                    )

            all_summary_df = (
                pd.DataFrame(summary_rows)
                if summary_rows
                else pd.DataFrame(
                    columns=[
                        "Week_Starting",
                        "Athlete",
                        "Station",
                        "Day",
                        "Duration_Minutes",
                    ]
                )
            )

            summary_df = (
                all_summary_df[
                    all_summary_df["Week_Starting"] == summary_week_str
                ]
                if not all_summary_df.empty
                and "Week_Starting" in all_summary_df.columns
                else pd.DataFrame(
                    columns=[
                        "Week_Starting",
                        "Athlete",
                        "Station",
                        "Day",
                        "Duration_Minutes",
                    ]
                )
            )

            if not summary_df.empty and "Station" in summary_df.columns:
                total_completions = len(summary_df)
                total_duration_all = summary_df["Duration_Minutes"].sum()
                active_athletes = (
                    summary_df["Athlete"].nunique()
                    if "Athlete" in summary_df.columns
                    else 0
                )

                hrs = total_duration_all // 60
                mins = total_duration_all % 60
                total_time_str = (
                    f"{hrs}h {mins}m" if hrs > 0 else f"{mins}m"
                )

                kpi_html = (
                    '<div style="display: grid; grid-template-columns: repeat(3, 1fr); gap: 16px; margin-bottom: 24px;">'
                    '<div style="background: #FFFFFF; border: 1px solid #E2E8F0; border-left: 5px solid #FF8200; border-radius: 10px; padding: 16px; text-align: center; box-shadow: 0 2px 4px rgba(0,0,0,0.02);">'
                    '<div style="font-size: 0.75rem; font-weight: 700; color: #64748B; text-transform: uppercase; letter-spacing: 0.5px;">Total Recovery Duration</div>'
                    f'<div style="font-size: 1.8rem; font-weight: 800; color: #0F172A; margin-top: 4px;">{total_time_str}</div>'
                    f'<div style="font-size: 0.72rem; color: #94A3B8; margin-top: 2px;">{total_duration_all} Total Minutes Logged</div>'
                    "</div>"
                    '<div style="background: #FFFFFF; border: 1px solid #E2E8F0; border-left: 5px solid #38BDF8; border-radius: 10px; padding: 16px; text-align: center; box-shadow: 0 2px 4px rgba(0,0,0,0.02);">'
                    '<div style="font-size: 0.75rem; font-weight: 700; color: #64748B; text-transform: uppercase; letter-spacing: 0.5px;">Active Athletes Logged</div>'
                    f'<div style="font-size: 1.8rem; font-weight: 800; color: #0F172A; margin-top: 4px;">{active_athletes}</div>'
                    f'<div style="font-size: 0.72rem; color: #94A3B8; margin-top: 2px;">Logged Recovery This Week</div>'
                    "</div>"
                    '<div style="background: #FFFFFF; border: 1px solid #E2E8F0; border-left: 5px solid #58595B; border-radius: 10px; padding: 16px; text-align: center; box-shadow: 0 2px 4px rgba(0,0,0,0.02);">'
                    '<div style="font-size: 0.75rem; font-weight: 700; color: #64748B; text-transform: uppercase; letter-spacing: 0.5px;">Total Check-ins</div>'
                    f'<div style="font-size: 1.8rem; font-weight: 800; color: #0F172A; margin-top: 4px;">{total_completions}</div>'
                    f'<div style="font-size: 0.72rem; color: #94A3B8; margin-top: 2px;">Across All Stations</div>'
                    "</div>"
                    "</div>"
                )
                st.markdown(kpi_html, unsafe_allow_html=True)

                st.markdown(
                    f"<h4 style='color:#0F172A; font-size:1.05rem; font-weight:700; margin-bottom:12px;'>Station Usage & Duration Breakdown (Week of {summary_week_str})</h4>",
                    unsafe_allow_html=True,
                )

                stn_agg = (
                    summary_df.groupby("Station")
                    .agg(
                        Usages=("Station", "count"),
                        Total_Minutes=("Duration_Minutes", "sum"),
                    )
                    .reset_index()
                    .sort_values(by="Total_Minutes", ascending=False)
                )

                def format_mins_str(m):
                    if m <= 0:
                        return "--"
                    h = m // 60
                    rem = m % 60
                    return f"{h}h {rem}m" if h > 0 else f"{rem}m"

                stn_agg["Formatted_Duration"] = stn_agg["Total_Minutes"].apply(
                    format_mins_str
                )

                col_stn_chart, col_stn_tbl = st.columns([1.6, 1.2])

                with col_stn_chart:
                    fig_dur_bar = px.bar(
                        stn_agg,
                        x="Station",
                        y="Total_Minutes",
                        text="Formatted_Duration",
                        title="Total Duration (Minutes) by Station",
                    )
                    fig_dur_bar.update_traces(
                        marker_color="#FF8200",
                        marker_line_color="#D96B00",
                        marker_line_width=1.5,
                        textposition="outside",
                        hovertemplate="<b>%{x}</b><br>Total Time: %{text}<br>Minutes: %{y}m<extra></extra>",
                    )
                    fig_dur_bar.update_layout(
                        showlegend=False,
                        height=290,
                        margin=dict(l=10, r=10, t=35, b=10),
                        plot_bgcolor="rgba(0,0,0,0)",
                        paper_bgcolor="rgba(0,0,0,0)",
                        title_font=dict(size=13, color="#0F172A"),
                        xaxis=dict(
                            title=None,
                            showgrid=False,
                            tickfont=dict(
                                color="#475569", size=11, weight="bold"
                            ),
                        ),
                        yaxis=dict(
                            title="Minutes",
                            showgrid=True,
                            gridcolor="#F1F5F9",
                            zeroline=False,
                        ),
                    )
                    st.plotly_chart(
                        fig_dur_bar,
                        use_container_width=True,
                        key=f"dur_bar_{season_key}",
                    )

                with col_stn_tbl:
                    display_stn_df = stn_agg.rename(
                        columns={
                            "Station": "Station",
                            "Usages": "Total Logs",
                            "Formatted_Duration": "Total Time",
                            "Total_Minutes": "Minutes",
                        }
                    )[["Station", "Total Logs", "Total Time"]]

                    st.markdown(
                        f"""
                        <div style="font-weight:700; font-size:0.9rem; margin-bottom: 8px; color:#0F172A;">
                            Station Summary Table
                        </div>
                        {render_vball_table(display_stn_df)}
                        """,
                        unsafe_allow_html=True,
                    )

                st.divider()

                st.markdown(
                    f"<h4 style='color:#0F172A; font-size:1.05rem; font-weight:700; margin-bottom:12px;'>Weekly Athlete Recovery Timeline (Week of {summary_week_str})</h4>",
                    unsafe_allow_html=True,
                )
                if "Athlete" in summary_df.columns:
                    ath_grouped = summary_df.groupby("Athlete")
                    days_order = [
                        ("Monday", "Mon"),
                        ("Tuesday", "Tue"),
                        ("Wednesday", "Wed"),
                        ("Thursday", "Thu"),
                        ("Friday", "Fri"),
                        ("Saturday", "Sat"),
                        ("Sunday", "Sun"),
                    ]

                    for ath_name, group in ath_grouped:
                        day_stations_map = {}
                        for _, row in group.iterrows():
                            raw_day = str(row.get("Day", ""))
                            stn = str(row.get("Station", ""))
                            dur = row.get("Duration_Minutes", 0)
                            stn_display = (
                                f"{stn} ({dur}m)" if dur > 0 else stn
                            )
                            day_key = next(
                                (
                                    full
                                    for full, _ in days_order
                                    if full in raw_day
                                ),
                                raw_day,
                            )
                            if day_key not in day_stations_map:
                                day_stations_map[day_key] = []
                            day_stations_map[day_key].append(stn_display)

                        days_grid_html = ""
                        for full_day, short_day in days_order:
                            stations_list = day_stations_map.get(full_day, [])

                            if stations_list:
                                stations_html = "".join(
                                    [
                                        f'<div style="background:#FFFFFF; border:1px solid #E2E8F0; border-left:3px solid #FF8200; border-radius:4px; padding:4px 8px; margin-top:4px; font-weight:700; color:#0F172A; font-size:0.78rem; text-align:center;">{stn}</div>'
                                        for stn in stations_list
                                    ]
                                )
                                card_style = "background:#FFFFFF; border:1px solid #CBD5E1; border-radius:8px; padding:10px; flex:1; min-width:0;"
                                header_color = "#FF8200"
                            else:
                                stations_html = '<div style="color:#94A3B8; font-size:0.75rem; text-align:center; margin-top:8px; font-style:italic;">—</div>'
                                card_style = "background:#F8FAFC; border:1px solid #E2E8F0; border-radius:8px; padding:10px; flex:1; min-width:0;"
                                header_color = "#64748B"

                            days_grid_html += (
                                f'<div style="{card_style}">'
                                f'<div style="font-weight:700; color:{header_color}; font-size:0.8rem; text-align:center; border-bottom:1px solid #E2E8F0; padding-bottom:4px; text-transform:uppercase;">{short_day}</div>'
                                f"{stations_html}"
                                "</div>"
                            )

                        card_html = (
                            '<div style="background:#FFFFFF; border:1px solid #E2E8F0; border-radius:10px; padding:16px; margin-bottom:16px; box-shadow:0 1px 3px rgba(0,0,0,0.02);">'
                            f'<div style="font-weight:800; color:#0F172A; font-size:1rem; margin-bottom:12px;">{ath_name}</div>'
                            f'<div style="display:flex; gap:10px; width:100%;">{days_grid_html}</div>'
                            "</div>"
                        )
                        st.markdown(card_html, unsafe_allow_html=True)
            else:
                st.info(
                    f"No recovery data recorded for the week of {summary_week_str}."
                )
  # ==========================================
    # MAIN TAB: TRACKING
    # ==========================================
    if main_tab == "Tracking":
        today = pd.Timestamp.now().date()
        current_monday = today - pd.Timedelta(days=today.weekday())

        season_mondays_raw = (
            get_season_mondays(vol_data)
            if "vol_data" in locals() and vol_data is not None
            else []
        )

        season_mondays = sorted(
            list(set(season_mondays_raw + [current_monday])),
            reverse=True,
        )

        track_tab_live, track_tab_summary = st.tabs(
            ["Practice Live Tracker", "Weekly & Daily Summary"]
        )

        with track_tab_live:
            st.markdown(
                '<div class="vball-section-title">In-Practice Performance Stat Tracker</div>',
                unsafe_allow_html=True,
            )

            col_tr1, col_tr2 = st.columns(2)
            with col_tr1:
                selected_track_monday = st.selectbox(
                    f"Select Week Starting ({season_label}):",
                    options=season_mondays,
                    index=0,
                    format_func=lambda d: (
                        f"{d.strftime('%Y-%m-%d')} (Current Week)"
                        if d == current_monday
                        else d.strftime("%Y-%m-%d (Monday)")
                    ),
                    key=f"track_week_picker_{season_key}",
                )
                track_week_str = selected_track_monday.strftime("%Y-%m-%d")

            week_start_dt = pd.to_datetime(selected_track_monday)
            week_end_dt = week_start_dt + pd.Timedelta(days=6)

            season_dates_in_week = []
            if (
                "vol_data" in locals()
                and vol_data is not None
                and not vol_data.empty
                and "Date" in vol_data.columns
                and "Date_Str" in vol_data.columns
            ):
                season_dates_in_week = (
                    vol_data[
                        (vol_data["Date"] >= week_start_dt)
                        & (vol_data["Date"] <= week_end_dt)
                    ]["Date_Str"]
                    .dropna()
                    .unique()
                    .tolist()
                )

            full_week_dates = [
                (
                    pd.to_datetime(selected_track_monday) + pd.Timedelta(days=i)
                ).strftime("%Y-%m-%d")
                for i in range(7)
            ]

            track_days_options = sorted(
                list(set(season_dates_in_week + full_week_dates))
            )
            today_str = today.strftime("%Y-%m-%d")
            default_day_idx = (
                track_days_options.index(today_str)
                if today_str in track_days_options
                else 0
            )

            with col_tr2:
                selected_track_day = st.selectbox(
                    "Select Practice Date:",
                    track_days_options,
                    index=default_day_idx,
                    format_func=lambda d: pd.to_datetime(d).strftime(
                        "%Y-%m-%d (%A)"
                    ),
                    key=f"track_day_picker_{season_key}",
                )

            session_date_val = selected_track_day.split(" ")[0]
            st.markdown("<br>", unsafe_allow_html=True)

            def modify_counter(p_name, metric, delta, wk_s, date_s):
                # Safe conversion of delta to integer
                try:
                    delta_int = int(delta)
                except (TypeError, ValueError):
                    delta_int = 0

                wk_clean = format_date_clean(wk_s)
                dt_clean = format_date_clean(date_s)
                key = f"{wk_clean}|{dt_clean}|{p_name}|{metric}"

                if "tracking_data" not in st.session_state:
                    st.session_state.tracking_data = {}

                raw_curr = st.session_state.tracking_data.get(key, 0)
                try:
                    curr = int(raw_curr)
                except (TypeError, ValueError):
                    curr = 0

                new_val = max(0, curr + delta_int)
                st.session_state.tracking_data[key] = new_val

                macro_url = (
                    st.secrets.get("MACRO_URL")
                    or st.secrets.get("Live Track")
                    or st.secrets.get("sheets", {}).get("live_track_url")
                )

                if macro_url:
                    payload = {
                        "tracking_logs": [{
                            "Week_Starting": wk_clean,
                            "Date": dt_clean,
                            "Athlete": str(p_name).strip(),
                            "Metric": str(metric).strip(),
                            "Count": new_val,
                            "Timestamp": get_eastern_time_str(),
                        }]
                    }
                    try:
                        requests.post(
                            macro_url,
                            data=json.dumps(payload),
                            headers={"Content-Type": "text/plain;charset=utf-8"},
                            allow_redirects=True,
                            timeout=4,
                        )
                    except Exception as ex:
                        print(f"Tracking auto-sync POST failed: {ex}")

            metrics = [
                "Turnovers",
                "Not Crashing",
                "No Box Outs",
                "Not Calling Back",
                "Fouls",
            ]

            for i in range(0, len(roster_players), 2):
                grid_cols = st.columns(2)
                for j in range(2):
                    if i + j < len(roster_players):
                        player = roster_players[i + j]
                        p_row = (
                            roster_raw[roster_raw["Name"] == player]
                            if not roster_raw.empty
                            else pd.DataFrame()
                        )
                        p_pos = (
                            p_row["Position"].values[0]
                            if not p_row.empty and "Position" in p_row.columns
                            else "Athlete"
                        )
                        p_img = (
                            p_row["Picture"].values[0]
                            if not p_row.empty and "Picture" in p_row.columns
                            else "https://via.placeholder.com/70"
                        )

                        with grid_cols[j]:
                            st.markdown(
                                f"""
                                <div class="rec-grid-card" style="padding-bottom: 4px;">
                                    <div style="display: flex; align-items: center; gap: 15px; margin-bottom: 8px;">
                                        <img src="{p_img}" class="athlete-avatar" style="width: 50px; height: 50px; border-radius: 50%;">
                                        <div>
                                            <h4 style="margin: 0; color: #0F172A; font-weight: 700;">{player}</h4>
                                            <span style="color: #64748B; font-size: 0.85rem;">{p_pos}</span>
                                        </div>
                                    </div>
                                </div>
                                """,
                                unsafe_allow_html=True,
                            )

                            for metric_name in metrics:
                                wk_clean_val = format_date_clean(track_week_str)
                                dt_clean_val = format_date_clean(session_date_val)
                                key = f"{wk_clean_val}|{dt_clean_val}|{player}|{metric_name}"
                                val = st.session_state.tracking_data.get(key, 0)

                                c_lbl, c_dec, c_val, c_inc = st.columns([3, 1, 1.2, 1])

                                with c_lbl:
                                    st.markdown(
                                        f'<div style="font-weight: 600; font-size: 0.85rem; color: #334155; padding-top: 6px;">{metric_name}</div>',
                                        unsafe_allow_html=True,
                                    )

                                with c_dec:
                                    st.button(
                                        "-",
                                        key=f"dec_{season_key}_{player}_{metric_name}_{session_date_val}",
                                        on_click=modify_counter,
                                        args=(
                                            player,
                                            metric_name,
                                            -1,
                                            track_week_str,
                                            session_date_val,
                                        ),
                                        use_container_width=True,
                                    )

                                with c_val:
                                    bg_cnt = "#FF8200" if val > 0 else "#F1F5F9"
                                    txt_cnt = "#FFFFFF" if val > 0 else "#64748B"
                                    st.markdown(
                                        f"""
                                        <div style="text-align: center; font-size: 0.95rem; font-weight: 800; 
                                                    background-color: {bg_cnt}; color: {txt_cnt}; 
                                                    padding: 4px 0; border-radius: 6px; margin-top: 2px;">
                                            {val}
                                        </div>
                                        """,
                                        unsafe_allow_html=True,
                                    )

                                with c_inc:
                                    st.button(
                                        "+",
                                        key=f"inc_{season_key}_{player}_{metric_name}_{session_date_val}",
                                        on_click=modify_counter,
                                        args=(
                                            player,
                                            metric_name,
                                            1,
                                            track_week_str,
                                            session_date_val,
                                        ),
                                        use_container_width=True,
                                    )

                            st.markdown(
                                "<hr style='margin: 14px 0; border-color: #E2E8F0;'>",
                                unsafe_allow_html=True,
                            )

        with track_tab_summary:
            st.markdown(
                '<div class="vball-section-title">Tracking Summary Dashboard</div>',
                unsafe_allow_html=True,
            )

            t_rows = []
            for k, v in st.session_state.tracking_data.items():
                parts = k.split("|")
                if len(parts) == 4 and v > 0:
                    t_rows.append({
                        "Week_Starting": parts[0].strip(),
                        "Date": parts[1].strip(),
                        "Athlete": parts[2].strip(),
                        "Metric": parts[3].strip(),
                        "Count": v,
                    })

            track_df = (
                pd.DataFrame(t_rows)
                if t_rows
                else pd.DataFrame(
                    columns=["Week_Starting", "Date", "Athlete", "Metric", "Count"]
                )
            )

            if not track_df.empty:
                filtered_wk_df = track_df[
                    track_df["Week_Starting"] == track_week_str
                ]

                total_tracking = (
                    int(filtered_wk_df["Count"].sum())
                    if not filtered_wk_df.empty
                    else 0
                )
                active_athletes = (
                    filtered_wk_df["Athlete"].nunique()
                    if not filtered_wk_df.empty
                    else 0
                )
                metric_counts = (
                    filtered_wk_df.groupby("Metric")["Count"]
                    .sum()
                    .sort_values(ascending=False)
                    if not filtered_wk_df.empty
                    else pd.Series(dtype=int)
                )
                top_metric = (
                    metric_counts.index[0] if not metric_counts.empty else "N/A"
                )

                kpi_html = (
                    '<div style="display:grid; grid-template-columns:repeat(3,1fr); gap:16px; margin-bottom:24px;">'
                    '<div style="background:#FFFFFF; border:1px solid #E2E8F0; border-left:5px solid #FF8200; border-radius:10px; padding:16px; text-align:center; box-shadow:0 2px 4px rgba(0,0,0,0.02);">'
                    '<div style="font-size:0.75rem; font-weight:700; color:#64748B; text-transform:uppercase; letter-spacing:0.5px;">Total Tracking Events</div>'
                    f'<div style="font-size:1.8rem; font-weight:800; color:#0F172A; margin-top:4px;">{total_tracking}</div>'
                    "</div>"
                    '<div style="background:#FFFFFF; border:1px solid #E2E8F0; border-left:5px solid #38BDF8; border-radius:10px; padding:16px; text-align:center; box-shadow:0 2px 4px rgba(0,0,0,0.02);">'
                    '<div style="font-size:0.75rem; font-weight:700; color:#64748B; text-transform:uppercase; letter-spacing:0.5px;">Active Athletes Logged</div>'
                    f'<div style="font-size:1.8rem; font-weight:800; color:#0F172A; margin-top:4px;">{active_athletes}</div>'
                    "</div>"
                    '<div style="background:#FFFFFF; border:1px solid #E2E8F0; border-left:5px solid #58595B; border-radius:10px; padding:16px; text-align:center; box-shadow:0 2px 4px rgba(0,0,0,0.02);">'
                    '<div style="font-size:0.75rem; font-weight:700; color:#64748B; text-transform:uppercase; letter-spacing:0.5px;">Most Recorded Action</div>'
                    f'<div style="font-size:1.8rem; font-weight:800; color:#0F172A; margin-top:4px;">{top_metric}</div>'
                    "</div>"
                    "</div>"
                )

                st.markdown(kpi_html, unsafe_allow_html=True)

                st.markdown(
                    f"<h4 style='color:#0F172A; font-size:1.05rem; font-weight:700; margin-bottom:12px;'>Daily Tracking Breakdown ({session_date_val})</h4>",
                    unsafe_allow_html=True,
                )

                daily_df = filtered_wk_df[
                    filtered_wk_df["Date"] == session_date_val
                ]

                if not daily_df.empty:
                    pivot_daily = daily_df.pivot_table(
                        index="Athlete",
                        columns="Metric",
                        values="Count",
                        aggfunc="sum",
                        fill_value=0,
                    ).reset_index()

                    daily_config = {
                        col: st.column_config.Column(alignment="center")
                        for col in pivot_daily.columns
                    }

                    st.dataframe(
                        pivot_daily,
                        column_config=daily_config,
                        use_container_width=True,
                        hide_index=True,
                    )
                else:
                    st.info(f"No stats recorded for {session_date_val}.")

                st.divider()

                st.markdown(
                    "<h4 style='color:#0F172A; font-size:1.05rem; font-weight:700; margin-bottom:12px;'>Weekly Athlete Tracking Timeline</h4>",
                    unsafe_allow_html=True,
                )

                if "Athlete" in filtered_wk_df.columns and not filtered_wk_df.empty:
                    ath_grouped = filtered_wk_df.groupby("Athlete")
                    days_order = [
                        ("Monday", "Mon"),
                        ("Tuesday", "Tue"),
                        ("Wednesday", "Wed"),
                        ("Thursday", "Thu"),
                        ("Friday", "Fri"),
                        ("Saturday", "Sat"),
                        ("Sunday", "Sun"),
                    ]

                    for ath_name, group in ath_grouped:
                        day_metrics_map = {}
                        for _, row in group.iterrows():
                            raw_date = str(row.get("Date", ""))
                            metric = str(row.get("Metric", ""))
                            count = int(row.get("Count", 0))

                            try:
                                parsed_date = pd.to_datetime(raw_date)
                                day_name = parsed_date.day_name()
                            except Exception:
                                day_name = next(
                                    (
                                        full
                                        for full, _ in days_order
                                        if full.lower() in raw_date.lower()
                                    ),
                                    raw_date,
                                )

                            if day_name not in day_metrics_map:
                                day_metrics_map[day_name] = []

                            day_metrics_map[day_name].append((metric, count))

                        days_grid_html = ""
                        for full_day, short_day in days_order:
                            metrics_list = day_metrics_map.get(full_day, [])

                            if metrics_list:
                                metrics_html = ""
                                for metric, count in metrics_list:
                                    metrics_html += f'<div style="background:#FFFFFF; border:1px solid #E2E8F0; border-left:3px solid #FF8200; border-radius:4px; padding:4px 8px; margin-top:4px; font-weight:700; color:#0F172A; font-size:0.78rem; text-align:center;">{metric}: {count}</div>'
                                card_style = "background:#FFFFFF; border:1px solid #CBD5E1; border-radius:8px; padding:10px; flex:1; min-width:0;"
                                header_color = "#FF8200"
                            else:
                                metrics_html = '<div style="color:#94A3B8; font-size:0.75rem; text-align:center; margin-top:8px; font-style:italic;">—</div>'
                                card_style = "background:#F8FAFC; border:1px solid #E2E8F0; border-radius:8px; padding:10px; flex:1; min-width:0;"
                                header_color = "#64748B"

                            days_grid_html += (
                                f'<div style="{card_style}">'
                                f'<div style="font-weight:700; color:{header_color}; font-size:0.8rem; text-align:center; border-bottom:1px solid #E2E8F0; padding-bottom:4px; text-transform:uppercase;">{short_day}</div>'
                                f"{metrics_html}"
                                "</div>"
                            )

                        card_html = (
                            '<div style="background:#FFFFFF; border:1px solid #E2E8F0; border-radius:10px; padding:16px; margin-bottom:16px; box-shadow:0 1px 3px rgba(0,0,0,0.02);">'
                            f'<div style="font-weight:800; color:#0F172A; font-size:1rem; margin-bottom:12px;">{ath_name}</div>'
                            f'<div style="display:flex; gap:10px; width:100%;">{days_grid_html}</div>'
                            "</div>"
                        )
                        st.markdown(card_html, unsafe_allow_html=True)
                else:
                    st.info("No athlete tracking data available for this week.")
            else:
                st.info(
                    f"No tracking data recorded for the week of {track_week_str}."
                )
# -----------------------------------------------------------------------------
# 8. COMBINED SEASONS DASHBOARD RENDER ENGINE
# -----------------------------------------------------------------------------
def render_combined_seasons_content():
    st.markdown(
        "<div style='font-weight:700; color:#64748B; margin-bottom:12px; font-size:0.9rem;'>"
        "CURRENT ACTIVE SEASON: <span style='color:#FF8200;'>COMBINED SEASONS (SUMMER / PRE-SEASON / IN-SEASON)</span></div>",
        unsafe_allow_html=True,
    )

    if vol_raw.empty or int_raw.empty:
        st.info("No practice session data available to calculate practice scores.")
        return

    # Check for multi-session support column
    if "Session_Label" not in vol_raw.columns:
        vol_raw["Session_Label"] = "Practice"

    in_season_cutoff = pd.to_datetime("2026-09-21")
    season_col = next((c for c in vol_raw.columns if c.lower() in ["season", "phase"]), None)
    opp_col = next((c for c in vol_raw.columns if any(k in c.lower() for k in ["opponent", "conf", "game_type", "sec"])), None)

    sec_teams = [
        "sec", "alabama", "arkansas", "auburn", "florida", "georgia",
        "kentucky", "lsu", "mississippi", "ole miss", "mississippi st", 
        "missouri", "mizzou", "south carolina", "texas a&m", "a&m", 
        "vanderbilt", "vandy", "texas", "oklahoma"
    ]

    marker_color_map = {
        "SEC Game": "#000000",
        "Non-Conference Game": "#94A3B8",
        "Practice": "#FF8200",
        "Conditioning": "#38BDF8",
        "Skill": "#8B5CF6",
        "Shoot Around": "#10B981",  
        "Scrimmage": "#E11D48",
        "Open Gym": "#FBBF24",    
    }

    # Reusable helper to compute timeline dataframe (for either Team Avg or a Single Athlete)
    def build_timeline_df(view_mode, target_player=None):
        daily_scores = []
        v_subset = vol_raw[vol_raw["Player"] == target_player].copy() if target_player else vol_raw.copy()

        if v_subset.empty:
            return pd.DataFrame()

        if view_mode == "Show Individual Sessions":
            sessions_df = (
                v_subset[["Date", "Date_Str", "Session_Label", "Player"]]
                .dropna(subset=["Date", "Date_Str", "Session_Label"])
                .drop_duplicates()
            )

            for (d_str, dt, s_label), group in sessions_df.groupby(["Date_Str", "Date", "Session_Label"]):
                players = [target_player] if target_player else group["Player"].unique()
                day_vol_scores, day_int_scores, day_combined_scores = [], [], []

                for p in players:
                    _, _, vol_sc, int_sc, comb_sc, *_ = compute_practice_tables(
                        p, d_str, vol_raw, int_raw, session_select=s_label
                    )
                    if vol_sc == 0 and int_sc == 0 and comb_sc == 0:
                        continue
                    day_vol_scores.append(vol_sc)
                    day_int_scores.append(int_sc)
                    day_combined_scores.append(comb_sc)

                if day_combined_scores:
                    avg_vol = round(float(np.mean(day_vol_scores)), 1)
                    avg_int = round(float(np.mean(day_int_scores)), 1)
                    avg_comb = round(float(np.mean(day_combined_scores)), 1)

                    if dt >= in_season_cutoff:
                        phase = "In-Season"
                    else:
                        phase = "Summer"
                        if season_col and season_col in vol_raw.columns:
                            phase_vals = vol_raw[vol_raw["Date_Str"] == d_str][season_col].dropna().values
                            if len(phase_vals) > 0:
                                raw_p = str(phase_vals[0]).lower().replace("-", "").replace(" ", "").replace("_", "")
                                if "in" in raw_p:
                                    phase = "In-Season"
                                elif "pre" in raw_p:
                                    phase = "Pre-Season"

                    sess_type = s_label
                    day_records = vol_raw[(vol_raw["Date_Str"] == d_str) & (vol_raw["Session_Label"] == s_label)]
                    combined_context = (s_label + " " + " ".join(day_records[opp_col].dropna().astype(str).tolist())).lower() if opp_col and opp_col in day_records.columns else s_label.lower()

                    if "game" in combined_context or "match" in combined_context:
                        sess_type = "SEC Game" if any(k in combined_context for k in sec_teams) else "Non-Conference Game"
                    elif "scrimmage" in combined_context:
                        sess_type = "Scrimmage"
                        
                    daily_scores.append({
                        "Date": dt,
                        "Date_Str": format_date_clean(d_str),
                        "Phase": phase,
                        "Type": sess_type,
                        "Session": s_label,
                        "Volume Score": avg_vol,
                        "Intensity Score": avg_int,
                        "Combined Score": avg_comb,
                    })
        else:
            combined_dates_df = (
                v_subset[["Date", "Date_Str", "Player"]]
                .dropna(subset=["Date", "Date_Str"])
                .drop_duplicates()
            )

            for (d_str, dt), group in combined_dates_df.groupby(["Date_Str", "Date"]):
                players = [target_player] if target_player else group["Player"].unique()
                day_vol_scores, day_int_scores, day_combined_scores = [], [], []

                for p in players:
                    _, _, vol_sc, int_sc, comb_sc, *_ = compute_practice_tables(
                        p, d_str, vol_raw, int_raw, session_select="Combined"
                    )
                    if vol_sc == 0 and int_sc == 0 and comb_sc == 0:
                        continue
                    day_vol_scores.append(vol_sc)
                    day_int_scores.append(int_sc)
                    day_combined_scores.append(comb_sc)

                if day_combined_scores:
                    avg_vol = round(float(np.mean(day_vol_scores)), 1)
                    avg_int = round(float(np.mean(day_int_scores)), 1)
                    avg_comb = round(float(np.mean(day_combined_scores)), 1)

                    if dt >= in_season_cutoff:
                        phase = "In-Season"
                    else:
                        phase = "Summer"
                        if season_col and season_col in vol_raw.columns:
                            phase_vals = vol_raw[vol_raw["Date_Str"] == d_str][season_col].dropna().values
                            if len(phase_vals) > 0:
                                raw_p = str(phase_vals[0]).lower().replace("-", "").replace(" ", "").replace("_", "")
                                if "in" in raw_p:
                                    phase = "In-Season"
                                elif "pre" in raw_p:
                                    phase = "Pre-Season"

                    day_records = v_subset[v_subset["Date_Str"] == d_str]
                    type_col_check = "Base_Type" if "Base_Type" in day_records.columns else "Session_Label"
                    all_s_types = [str(x).strip() for x in day_records[type_col_check].dropna().unique() if str(x).strip() != ""]
                    s_types_lower = [s.lower() for s in all_s_types]

                    if any("scrimmage" in s for s in s_types_lower):
                        sess_type = "Scrimmage"
                    elif "skill" in s_types_lower and "practice" in s_types_lower:
                        sess_type = "Skill + Practice"
                    elif len(all_s_types) > 1:
                        sess_type = " + ".join(dict.fromkeys(all_s_types))
                    elif len(all_s_types) == 1:
                        sess_type = all_s_types[0]
                    else:
                        sess_type = "Skill + Practice"

                    daily_scores.append({
                        "Date": dt,
                        "Date_Str": format_date_clean(d_str),
                        "Phase": phase,
                        "Type": sess_type,
                        "Session": sess_type,
                        "Volume Score": avg_vol,
                        "Intensity Score": avg_int,
                        "Combined Score": avg_comb,
                    })

        if not daily_scores:
            return pd.DataFrame()
        return pd.DataFrame(daily_scores).sort_values("Date")

    # Reusable helper to render the 3 color-coded charts and expandable HTML table
    def render_timeline_and_table(df_timeline, chart_prefix, chart_key_suffix):
        if df_timeline.empty:
            st.info("No combined practice or game data points calculated.")
            return

        def create_custom_timeline_chart(metric_col, title_label, show_text=True):
            fig = go.Figure()

            fig.add_trace(
                go.Scatter(
                    x=df_timeline["Date"],
                    y=df_timeline[metric_col],
                    mode="lines",
                    line=dict(color="#94A3B8", width=2),
                    showlegend=False,
                    hoverinfo="skip",
                )
            )

            for type_name in df_timeline["Type"].unique():
                t_group = df_timeline[df_timeline["Type"] == type_name]
                
                if "scrimmage" in str(type_name).lower():
                    pt_color = "#E11D48"
                else:
                    pt_color = marker_color_map.get(type_name, "#FF8200")
                    
                border_color = "#FFFFFF" if type_name == "SEC Game" else "#0F172A"

                scatter_kwargs = dict(
                    x=t_group["Date"],
                    y=t_group[metric_col],
                    name=f"{type_name}",
                    mode="markers+text" if show_text else "markers",
                    marker=dict(
                        size=13 if "Game" in type_name else 11,
                        color=pt_color,
                        line=dict(width=1.5, color=border_color),
                    ),
                    customdata=t_group[["Phase", "Type", "Session"]],
                    hovertemplate="<b>Date:</b> %{x|%b %d, %Y}<br><b>Session:</b> %{customdata[2]}<br><b>Phase:</b> %{customdata[0]}<br><b>Score:</b> %{y:.1f}<extra></extra>",
                )

                if show_text:
                    scatter_kwargs["text"] = t_group[metric_col]
                    scatter_kwargs["textposition"] = "top center"
                    scatter_kwargs["textfont"] = dict(
                        size=10,
                        color="#0F172A",
                        family="Arial Black, sans-serif",
                    )

                fig.add_trace(go.Scatter(**scatter_kwargs))

            fig.update_layout(
                height=390,
                margin=dict(l=40, r=40, t=75, b=40),
                plot_bgcolor="rgba(0,0,0,0)",
                paper_bgcolor="rgba(0,0,0,0)",
                title=dict(
                    text=title_label,
                    font=dict(size=14, color="#0F172A"),
                    x=0.01,
                    y=0.98,
                    xanchor="left",
                    yanchor="top",
                ),
                legend=dict(
                    orientation="h",
                    yanchor="bottom",
                    y=1.04,
                    xanchor="right",
                    x=0.99,
                    font=dict(size=11, color="#0F172A"),
                ),
                xaxis=dict(
                    title=None,
                    type="date",
                    tickformat="%b %d\n%Y",
                    showgrid=False,
                    showline=True,
                    linewidth=1.5,
                    linecolor="#0F172A",
                    tickfont=dict(color="#64748B", size=11),
                ),
                yaxis=dict(
                    title="Score",
                    showgrid=True,
                    gridcolor="#F1F5F9",
                    showline=True,
                    linewidth=1.5,
                    linecolor="#0F172A",
                    tickfont=dict(color="#64748B", size=11),
                    range=[0, 115],
                ),
            )
            return fig

        # 1. Main Combined Score Graph
        fig_combined = create_custom_timeline_chart(
            "Combined Score",
            f"{chart_prefix} Combined Score across Sessions",
            show_text=True,
        )
        st.plotly_chart(fig_combined, use_container_width=True, key=f"comb_chart_combined_{chart_key_suffix}")

        st.markdown("<br>", unsafe_allow_html=True)

        # 2. Volume & Intensity Graphs
        col_v_g, col_i_g = st.columns(2)
        with col_v_g:
            fig_vol = create_custom_timeline_chart(
                "Volume Score",
                f"{chart_prefix} Volume Score Breakdown",
                show_text=False,
            )
            st.plotly_chart(fig_vol, use_container_width=True, key=f"comb_chart_vol_{chart_key_suffix}")

        with col_i_g:
            fig_int = create_custom_timeline_chart(
                "Intensity Score",
                f"{chart_prefix} Intensity Score Breakdown",
                show_text=False,
            )
            st.plotly_chart(fig_int, use_container_width=True, key=f"comb_chart_int_{chart_key_suffix}")

        # 3. Color-Coded Data Table
        with st.expander("View Daily Session & Score Breakdown Table", expanded=False):
            score_labels = (
                ("Volume Avg", "Intensity Avg", "Combined Avg")
                if chart_prefix == "Team Average"
                else ("Volume Score", "Intensity Score", "Combined Score")
            )
            display_tbl = df_timeline[[
                "Date_Str",
                "Phase",
                "Session",
                "Volume Score",
                "Intensity Score",
                "Combined Score",
            ]].rename(
                columns={
                    "Date_Str": "Date",
                    "Phase": "Phase",
                    "Session": "Session / Type",
                    "Volume Score": score_labels[0],
                    "Intensity Score": score_labels[1],
                    "Combined Score": score_labels[2],
                }
            )

            html = '<table class="vball-table"><thead><tr>'
            for col in display_tbl.columns:
                html += f"<th>{col}</th>"
            html += "</tr></thead><tbody>"

            for idx, row in display_tbl.iterrows():
                html += "<tr>"
                event_type = df_timeline.loc[idx, "Type"]

                for col in display_tbl.columns:
                    val = row[col]
                    if col in score_labels:
                        bg_c, fg_c = get_vball_color(val)
                        html += (
                            f'<td><span class="grade-badge" '
                            f'style="background-color:{bg_c}; color:{fg_c}; font-weight:800; padding:2px 10px; border-radius:6px;">'
                            f"{val:.1f}</span></td>"
                        )
                    elif col == "Session / Type":
                        if "scrimmage" in str(event_type).lower():
                            badge_color = "#E11D48"
                        else:
                            badge_color = marker_color_map.get(event_type, "#FF8200")

                        txt_color = "#FFFFFF" if event_type == "SEC Game" else ("#0F172A" if event_type == "Non-Conference Game" else "#FFFFFF")
                        html += f'<td><span style="background-color:{badge_color}; color:{txt_color}; font-weight:700; padding:2px 8px; border-radius:4px; font-size:0.75rem;">{val}</span></td>'
                    else:
                        html += f"<td>{val}</td>"
                html += "</tr>"
            html += "</tbody></table>"

            st.markdown(html, unsafe_allow_html=True)

    # -------------------------------------------------------------------------
    # SUB-TABS: TEAM OVERVIEW vs. INDIVIDUAL PROFILE vs. WEEKLY ROSTER CARDS
    # -------------------------------------------------------------------------
    comb_tab_team, comb_tab_ind, comb_tab_cards = st.tabs([
        "Team Overview",
        "Individual Profile",
        "Weekly Roster Cards",
    ])

    roster_players_comb = (
        roster_raw["Name"].tolist()
        if not roster_raw.empty and "Name" in roster_raw.columns
        else sorted(vol_raw["Player"].dropna().unique().tolist())
    )

    # TAB A: TEAM OVERVIEW
    with comb_tab_team:
        st.markdown(
            '<div class="vball-section-title">Team Daily Practice & Game Trends (Summer vs. Pre-Season vs. In-Season)</div>',
            unsafe_allow_html=True,
        )

        c_toggle_team, _ = st.columns([2.5, 2.5])
        with c_toggle_team:
            team_view_mode = st.radio(
                "Multi-Session Display Mode:",
                options=["Show Individual Sessions", "Show Combined Daily Total"],
                horizontal=True,
                key="combined_seasons_view_mode_team",
            )

        df_team_timeline = build_timeline_df(team_view_mode, target_player=None)
        render_timeline_and_table(df_team_timeline, chart_prefix="Team Average", chart_key_suffix="team")

    # TAB B: INDIVIDUAL PROFILE
    with comb_tab_ind:
        st.markdown(
            '<div class="vball-section-title">Individual Athlete Daily Practice & Game Trends (Summer vs. Pre-Season vs. In-Season)</div>',
            unsafe_allow_html=True,
        )

        c_ind_sel, c_toggle_ind = st.columns([2, 2.5])
        with c_ind_sel:
            sel_comb_player = st.selectbox(
                "Select Athlete:",
                options=roster_players_comb,
                key="combined_seasons_ind_player_select",
            )
        with c_toggle_ind:
            ind_view_mode = st.radio(
                "Multi-Session Display Mode:",
                options=["Show Individual Sessions", "Show Combined Daily Total"],
                horizontal=True,
                key="combined_seasons_view_mode_ind",
            )

        p_row = (
            roster_raw[roster_raw["Name"] == sel_comb_player]
            if not roster_raw.empty and "Name" in roster_raw.columns
            else pd.DataFrame()
        )
        p_pos = p_row["Position"].values[0] if not p_row.empty and "Position" in p_row.columns else "Guard / Forward | #00"
        p_img = p_row["Picture"].values[0] if not p_row.empty and "Picture" in p_row.columns else "https://via.placeholder.com/80"

        st.markdown(
            f"""
            <div class="athlete-card">
                <img src="{p_img}" class="athlete-avatar">
                <div class="athlete-info">
                    <h2 style="margin:0; font-size:1.4rem; font-weight:700; color:#0F172A;">{sel_comb_player}</h2>
                    <p style="margin:2px 0 0 0; color:#64748B; font-size:0.88rem;">{p_pos}</p>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        df_ind_timeline = build_timeline_df(ind_view_mode, target_player=sel_comb_player)
        render_timeline_and_table(
            df_ind_timeline,
            chart_prefix=f"{sel_comb_player}",
            chart_key_suffix=f"ind_{sel_comb_player.replace(' ', '_')}",
        )

    # TAB C: WEEKLY ROSTER CARDS (SIDE-BY-SIDE TABLES PER ATHLETE)
    with comb_tab_cards:
        st.markdown(
            '<div class="vball-section-title">Weekly Roster Score Cards (All Athletes)</div>',
            unsafe_allow_html=True,
        )

        all_comb_mondays = get_season_mondays(vol_raw)
        c_wk_sel, c_card_mode = st.columns([1.8, 2.5])

        with c_wk_sel:
            sel_cards_monday = st.selectbox(
                "Select Week Starting (Monday):",
                options=all_comb_mondays,
                index=0,
                format_func=lambda d: f"Week of {d.strftime('%Y-%m-%d')} ({d.strftime('%b %d')})",
                key="combined_seasons_cards_week_select",
            )
        with c_card_mode:
            cards_view_mode = st.radio(
                "Multi-Session Display Mode:",
                options=["Show Individual Sessions", "Show Combined Daily Total"],
                horizontal=True,
                key="combined_seasons_view_mode_cards",
            )

        wk_start = pd.to_datetime(sel_cards_monday)
        wk_end = wk_start + pd.Timedelta(days=6)

        st.markdown("<br>", unsafe_allow_html=True)

        # Render 2 athlete cards per row
        for i in range(0, len(roster_players_comb), 2):
            card_cols = st.columns(2)
            for j in range(2):
                if i + j >= len(roster_players_comb):
                    continue

                player_name = roster_players_comb[i + j]
                with card_cols[j]:
                    p_row = (
                        roster_raw[roster_raw["Name"] == player_name]
                        if not roster_raw.empty and "Name" in roster_raw.columns
                        else pd.DataFrame()
                    )
                    p_pos = p_row["Position"].values[0] if not p_row.empty and "Position" in p_row.columns else "Athlete"
                    p_img = p_row["Picture"].values[0] if not p_row.empty and "Picture" in p_row.columns else "https://via.placeholder.com/60"

                    df_p_all = build_timeline_df(cards_view_mode, target_player=player_name)
                    if not df_p_all.empty:
                        df_p_wk = df_p_all[
                            (df_p_all["Date"] >= wk_start) & (df_p_all["Date"] <= wk_end)
                        ].copy()
                    else:
                        df_p_wk = pd.DataFrame()

                    if not df_p_wk.empty:
                        wk_avg_comb = round(float(df_p_wk["Combined Score"].mean()), 1)
                        avg_bg, avg_fg = get_vball_color(wk_avg_comb)
                        avg_badge_html = (
                            f'<div style="text-align:right;">'
                            f'<div style="font-size:0.65rem; font-weight:700; color:#64748B; text-transform:uppercase;">Wk Combined Avg</div>'
                            f'<span style="background-color:{avg_bg}; color:{avg_fg}; font-weight:800; padding:3px 10px; border-radius:6px; font-size:0.95rem; display:inline-block; margin-top:2px;">{wk_avg_comb:.1f}</span>'
                            f'</div>'
                        )

                        rows_html = ""
                        for _, r in df_p_wk.iterrows():
                            day_lbl = pd.to_datetime(r["Date"]).strftime("%a %m/%d")
                            ev_type = r["Type"]
                            sess_lbl = r["Session"]

                            if "scrimmage" in str(ev_type).lower():
                                badge_color = "#E11D48"
                            else:
                                badge_color = marker_color_map.get(ev_type, "#FF8200")
                            txt_color = "#FFFFFF" if ev_type == "SEC Game" else ("#0F172A" if ev_type == "Non-Conference Game" else "#FFFFFF")

                            v_bg, v_fg = get_vball_color(r["Volume Score"])
                            i_bg, i_fg = get_vball_color(r["Intensity Score"])
                            c_bg, c_fg = get_vball_color(r["Combined Score"])

                            rows_html += (
                                f"<tr>"
                                f"<td style='font-weight:600; white-space:nowrap;'>{day_lbl}</td>"
                                f"<td><span style='background-color:{badge_color}; color:{txt_color}; font-weight:700; padding:2px 7px; border-radius:4px; font-size:0.72rem;'>{sess_lbl}</span></td>"
                                f"<td><span class='grade-badge' style='background-color:{v_bg}; color:{v_fg}; padding:2px 7px; font-size:0.78rem;'>{r['Volume Score']:.1f}</span></td>"
                                f"<td><span class='grade-badge' style='background-color:{i_bg}; color:{i_fg}; padding:2px 7px; font-size:0.78rem;'>{r['Intensity Score']:.1f}</span></td>"
                                f"<td><span class='grade-badge' style='background-color:{c_bg}; color:{c_fg}; padding:2px 7px; font-size:0.78rem;'>{r['Combined Score']:.1f}</span></td>"
                                f"</tr>"
                            )

                        body_html = (
                            f'<table class="vball-table" style="margin-bottom:0; font-size:0.8rem;">'
                            f'<thead><tr>'
                            f'<th>Date</th>'
                            f'<th>Session</th>'
                            f'<th>Vol</th>'
                            f'<th>Int</th>'
                            f'<th>Comb</th>'
                            f'</tr></thead>'
                            f'<tbody>{rows_html}</tbody></table>'
                        )
                    else:
                        avg_badge_html = ""
                        body_html = "<p style='color:#94A3B8; font-style:italic; font-size:0.85rem; margin:8px 0 0 0;'>No sessions logged for this week.</p>"

                    card_html = (
                        f'<div style="background:#FFFFFF; border:1px solid #CBD5E1; border-radius:12px; padding:14px 16px; margin-bottom:16px; box-shadow:0 2px 6px rgba(0,0,0,0.03);">'
                        f'<div style="display:flex; align-items:center; justify-content:space-between; border-bottom:1px solid #E2E8F0; padding-bottom:10px; margin-bottom:10px;">'
                        f'<div style="display:flex; align-items:center; gap:12px;">'
                        f'<img src="{p_img}" style="width:46px; height:46px; border-radius:50%; border:2.5px solid #FF8200; object-fit:cover; background:#F1F5F9;">'
                        f'<div>'
                        f'<div style="font-weight:800; font-size:1.05rem; color:#0F172A; line-height:1.2;">{player_name}</div>'
                        f'<div style="color:#64748B; font-size:0.78rem;">{p_pos}</div>'
                        f'</div>'
                        f'</div>'
                        f'{avg_badge_html}'
                        f'</div>'
                        f'{body_html}'
                        f'</div>'
                    )
                    st.markdown(card_html, unsafe_allow_html=True)
                    
# -----------------------------------------------------------------------------
# 9. TEAM WELLNESS ENGINE
# -----------------------------------------------------------------------------
def get_readiness_color(pct_score):
    if pct_score is None or pd.isna(pct_score):
        return "#64748B"  # Slate gray (no data)
    if pct_score >= 90:
        return "#15803D"  # Dark Green (90-100%)
    elif pct_score >= 80:
        return "#22C55E"  # Light Green (80-89%)
    elif pct_score >= 70:
        return "#CA8A04"  # Yellow / Gold (70-79%) - readable on white
    elif pct_score >= 60:
        return "#EA580C"  # Orange (60-69%)
    elif pct_score >= 50:
        return "#EF4444"  # Light Red (50-59%)
    else:
        return "#991B1B"  # Dark Red (<50%)


# --- EXACT COLUMN MAPPINGS FOR WELLNESS ---
readiness_metrics_ref = [
    {"label": "mRSI", "col": "RSI [m/s]", "invert": False},
    {"label": "ECC RFD", "col": "Eccentric Braking RFD [N/s]", "invert": False},
    {"label": "Force @ 0 Velo", "col": "Force at Zero Velocity [N]", "invert": False},
    {"label": "TTO", "col": "Time to Takeoff [ms]", "invert": True},  # Lower is better
    {"label": "P2P1", "col": "P2 Concentric Impulse:P1 Concentric Impulse", "invert": True}, # Lower is better
]

def compute_excel_readiness_score(curr_row, prev_row):
    sub_scores = []
    for rm in readiness_metrics_ref:
        c_name = rm["col"]
        if c_name in curr_row and c_name in prev_row:
            try:
                t_val = abs(float(pd.to_numeric(curr_row.get(c_name, 0.0), errors="coerce")))
                s_val = abs(float(pd.to_numeric(prev_row.get(c_name, 0.0), errors="coerce")))
                if s_val > 0 and t_val > 0:
                    pct_diff = ((t_val - s_val) / s_val) * 100.0
                    score = (100.0 - pct_diff) if rm["invert"] else (100.0 + pct_diff)
                    score = max(0.0, min(100.0, score))
                    sub_scores.append(score)
            except Exception:
                continue
    if sub_scores:
        return sum(sub_scores) / len(sub_scores)
    return 100.0

def render_team_wellness_content():
    st.markdown(
        "<div style='font-weight:700; color:#64748B; margin-bottom:12px; font-size:0.9rem;'>"
        "VIEW: <span style='color:#FF8200;'>TEAM READINESS & WELLNESS OVERVIEW</span></div>",
        unsafe_allow_html=True,
    )

    st.markdown(
        '<div class="vball-section-title">Team Wellness & CMJ Readiness Dashboard</div>',
        unsafe_allow_html=True,
    )

    if cmj_raw.empty or "Name" not in cmj_raw.columns:
        st.info("No Countermovement Jump (CMJ) testing dataset available for wellness calculation.")
        return

    cmj_df = cmj_raw.copy()
    if "Date" in cmj_df.columns:
        cmj_df["Test Date"] = pd.to_datetime(cmj_df["Date"], errors="coerce")
    elif "Test Date" in cmj_df.columns:
        cmj_df["Test Date"] = pd.to_datetime(cmj_df["Test Date"], errors="coerce")

    wellness_tab_overview, wellness_tab_trends = st.tabs(
        ["Readiness Overview", "CMJ Metric Trends"]
    )

    # -------------------------------------------------------------------------
    # SUBTAB 1: EXISTING READINESS OVERVIEW
    # -------------------------------------------------------------------------
    with wellness_tab_overview:
        team_cmj_dates = (
            cmj_df["Test Date"]
            .dropna()
            .drop_duplicates()
            .sort_values(ascending=False)
            .dt.strftime("%Y-%m-%d")
            .tolist()
        )

        if not team_cmj_dates:
            st.info("No valid CMJ testing dates found.")
        else:
            c_sum_d1, c_sum_d2 = st.columns([1.5, 2])
            with c_sum_d1:
                sel_team_cmj_date = st.selectbox(
                    "Evaluation Test Date:",
                    team_cmj_dates,
                    index=0,
                    format_func=format_date_clean,
                    key="team_wellness_eval_date",
                )
            with c_sum_d2:
                available_positions = (
                    sorted([p for p in roster_raw["Position"].dropna().unique() if p != "N/A"])
                    if not roster_raw.empty and "Position" in roster_raw.columns
                    else []
                )
                team_pos_f = st.selectbox(
                    "Filter by Position:",
                    ["All Positions"] + available_positions,
                    key="team_wellness_pos_filter",
                )

            team_cmj_rows = []

            for ath_name in sorted(cmj_df["Name"].dropna().unique()):
                ath_sub_cmj = cmj_df[cmj_df["Name"] == ath_name].sort_values("Test Date")
                if ath_sub_cmj.empty:
                    continue

                meta_row = (
                    roster_raw[roster_raw["Name"] == ath_name]
                    if not roster_raw.empty
                    else pd.DataFrame()
                )
                pos_str = meta_row["Position"].iloc[0] if not meta_row.empty and "Position" in meta_row else "Athlete"
                photo_url = (
                    meta_row["Picture"].iloc[0]
                    if not meta_row.empty and "Picture" in meta_row and pd.notna(meta_row["Picture"].iloc[0])
                    else "https://via.placeholder.com/60"
                )

                if team_pos_f != "All Positions" and pos_str != team_pos_f:
                    continue

                ath_date_match = ath_sub_cmj[
                    ath_sub_cmj["Test Date"].dt.strftime("%Y-%m-%d") == sel_team_cmj_date
                ]
                if ath_date_match.empty:
                    continue

                target_row = ath_date_match.iloc[-1]

                # 1. Determine the athlete's active season for the selected test date
                season_col = next(
                    (c for c in ath_sub_cmj.columns if c.lower() in ["season", "phase"]),
                    None,
                )
                in_season_start = pd.to_datetime("2026-09-21")

                if season_col and pd.notna(target_row.get(season_col)):
                    target_season = (
                        str(target_row[season_col])
                        .lower()
                        .replace("-", "")
                        .replace(" ", "")
                        .replace("_", "")
                    )
                    season_series = (
                        ath_sub_cmj[season_col]
                        .astype(str)
                        .str.lower()
                        .str.replace("-", "")
                        .str.replace(" ", "")
                        .str.replace("_", "")
                    )
                    ath_season_cmj = ath_sub_cmj[season_series == target_season]
                elif target_row["Test Date"] >= in_season_start:
                    ath_season_cmj = ath_sub_cmj[ath_sub_cmj["Test Date"] >= in_season_start]
                else:
                    ath_season_cmj = ath_sub_cmj

                if ath_season_cmj.empty:
                    ath_season_cmj = ath_sub_cmj

                # 2. Build season-best reference dictionary (per metric)
                season_best_ref = {}
                for rm in readiness_metrics_ref:
                    c_name = rm["col"]
                    if c_name in ath_season_cmj.columns:
                        vals = (
                            pd.to_numeric(ath_season_cmj[c_name], errors="coerce")
                            .abs()
                            .dropna()
                        )
                        vals = vals[vals > 0]
                        if not vals.empty:
                            season_best_ref[c_name] = vals.min() if rm["invert"] else vals.max()

                # 3. Calculate Overall Readiness % against Season Best
                readiness_pct = int(
                    round(compute_excel_readiness_score(target_row, season_best_ref))
                )
                z_color = get_readiness_color(readiness_pct)

                # 4. Calculate individual metric percentages against Season Best
                indiv_scores = {}
                for rm in readiness_metrics_ref:
                    c_name = rm["col"]
                    lbl = rm["label"]
                    if c_name in target_row and c_name in season_best_ref:
                        try:
                            t_val = abs(
                                float(pd.to_numeric(target_row.get(c_name, 0.0), errors="coerce"))
                            )
                            s_val = float(season_best_ref[c_name])
                            if s_val > 0 and t_val > 0:
                                pct_diff = ((t_val - s_val) / s_val) * 100.0
                                score = (100.0 - pct_diff) if rm["invert"] else (100.0 + pct_diff)
                                indiv_scores[lbl] = max(0.0, min(100.0, score))
                            else:
                                indiv_scores[lbl] = None
                        except Exception:
                            indiv_scores[lbl] = None
                    else:
                        indiv_scores[lbl] = None

                def format_pct(val):
                    return f"{int(round(val))}%" if val is not None else "-"

                def get_pct_color(val):
                    if r_val >= 90:
                        status_text, badge_bg, badge_fg = "Optimal Readiness", "#DCFCE7", "#15803D"
                    elif r_val >= 80:
                        status_text, badge_bg, badge_fg = "Good Readiness", "#ECFCCB", "#16A34A"
                    elif r_val >= 70:
                        status_text, badge_bg, badge_fg = "Moderate Fatigue", "#FEF9C3", "#A16207"
                    elif r_val >= 60:
                        status_text, badge_bg, badge_fg = "Elevated Fatigue", "#FFEDD5", "#C2410C"
                    elif r_val >= 50:
                        status_text, badge_bg, badge_fg = "High Fatigue", "#FEE2E2", "#DC2626"
                    else:
                        status_text, badge_bg, badge_fg = "Severe Fatigue", "#FCA5A5", "#7F1D1D"

                team_cmj_rows.append(
                    {
                        "Athlete": ath_name,
                        "PhotoURL": photo_url,
                        "Position": pos_str,
                        "Readiness %": readiness_pct,
                        "Status_Color": z_color,
                        "mRSI": format_pct(indiv_scores.get("mRSI")),
                        "mRSI_c": get_pct_color(indiv_scores.get("mRSI")),
                        "ECC_RFD": format_pct(indiv_scores.get("ECC RFD")),
                        "ECC_RFD_c": get_pct_color(indiv_scores.get("ECC RFD")),
                        "F0V": format_pct(indiv_scores.get("Force @ 0 Velo")),
                        "F0V_c": get_pct_color(indiv_scores.get("Force @ 0 Velo")),
                        "TTO": format_pct(indiv_scores.get("TTO")),
                        "TTO_c": get_pct_color(indiv_scores.get("TTO")),
                        "P2P1": format_pct(indiv_scores.get("P2P1")),
                        "P2P1_c": get_pct_color(indiv_scores.get("P2P1")),
                    }
                )

            if team_cmj_rows:
                cmj_team_df = pd.DataFrame(team_cmj_rows).sort_values("Readiness %", ascending=False)
                avg_team_readiness = cmj_team_df["Readiness %"].mean()
                peak_count = sum(1 for r in team_cmj_rows if r["Readiness %"] >= 90)
                fatigue_count = sum(1 for r in team_cmj_rows if r["Readiness %"] < 80)

                kpi_html = textwrap.dedent(f"""
                <div style="display: grid; grid-template-columns: repeat(4, 1fr); gap: 14px; margin-top: 10px; margin-bottom: 20px;">
                    <div style="background: #FFFFFF; border: 1px solid #E2E8F0; border-left: 5px solid #FF8200; border-radius: 10px; padding: 14px; text-align: center; box-shadow: 0 1px 3px rgba(0,0,0,0.02);">
                        <div style="font-size: 0.72rem; font-weight: 700; color: #64748B; text-transform: uppercase;">Athletes Evaluated</div>
                        <div style="font-size: 1.8rem; font-weight: 800; color: #0F172A; margin-top: 4px;">{len(team_cmj_rows)}</div>
                        <div style="font-size: 0.68rem; color: #94A3B8;">Tested on {format_date_clean(sel_team_cmj_date)}</div>
                    </div>
                    <div style="background: #FFFFFF; border: 1px solid #E2E8F0; border-left: 5px solid #38BDF8; border-radius: 10px; padding: 14px; text-align: center; box-shadow: 0 1px 3px rgba(0,0,0,0.02);">
                        <div style="font-size: 0.72rem; font-weight: 700; color: #64748B; text-transform: uppercase;">Team Mean Wellness</div>
                        <div style="font-size: 1.8rem; font-weight: 800; color: {get_readiness_color(avg_team_readiness)}; margin-top: 4px;">{avg_team_readiness:.1f}%</div>
                        <div style="font-size: 0.68rem; color: #94A3B8;">Average Readiness</div>
                    </div>
                    <div style="background: #FFFFFF; border: 1px solid #E2E8F0; border-left: 5px solid #22C55E; border-radius: 10px; padding: 14px; text-align: center; box-shadow: 0 1px 3px rgba(0,0,0,0.02);">
                        <div style="font-size: 0.72rem; font-weight: 700; color: #64748B; text-transform: uppercase;">Optimal (≥90%)</div>
                        <div style="font-size: 1.8rem; font-weight: 800; color: #15803D; margin-top: 4px;">{peak_count}</div>
                        <div style="font-size: 0.68rem; color: #94A3B8;">Peak Neuromuscular Output</div>
                    </div>
                    <div style="background: #FFFFFF; border: 1px solid #E2E8F0; border-left: 5px solid #EF4444; border-radius: 10px; padding: 14px; text-align: center; box-shadow: 0 1px 3px rgba(0,0,0,0.02);">
                        <div style="font-size: 0.72rem; font-weight: 700; color: #64748B; text-transform: uppercase;">Fatigued (&lt;80%)</div>
                        <div style="font-size: 1.8rem; font-weight: 800; color: #B91C1C; margin-top: 4px;">{fatigue_count}</div>
                        <div style="font-size: 0.68rem; color: #94A3B8;">Requires Recovery Attention</div>
                    </div>
                </div>
                """)
                st.markdown(kpi_html, unsafe_allow_html=True)

                complete_table_html = """<table class="vball-table" style="width:100%; border:1px solid #E2E8F0; background:white; margin-top:10px; text-align:center; font-size:12px;">
                <thead>
                    <tr style="background:#FF8200; color:white;">
                        <th style="width:50px; padding:8px;">Photo</th>
                        <th style="text-align:left !important; padding-left:15px;">Name</th>
                        <th>Position</th>
                        <th style="background:#82C6E2; color:#0F172A;">Wellness Score</th>
                        <th>Readiness Status</th>
                        <th>mRSI</th>
                        <th>Ecc Braking RFD</th>
                        <th>Force @ 0 Velo</th>
                        <th>TTO</th>
                        <th>P2:P1 Ratio</th>
                    </tr>
                </thead><tbody>"""

                for _, row in cmj_team_df.iterrows():
                    r_val = row["Readiness %"]
                    status_text = (
                        "Optimal Readiness" if r_val >= 90 else ("Moderate Fatigue" if r_val >= 80 else "High Fatigue Risk")
                    )
                    badge_bg = (
                        "#DCFCE7" if r_val >= 90 else ("#FEF3C7" if r_val >= 80 else "#FEE2E2")
                    )
                    badge_fg = (
                        "#15803D" if r_val >= 90 else ("#B45309" if r_val >= 80 else "#B91C1C")
                    )

                    complete_table_html += f"""<tr style="border-bottom: 1px solid #E2E8F0;">
                        <td style="padding:6px;"><img src="{row['PhotoURL']}" style="width:38px; height:38px; border-radius:50%; object-fit:cover; border:2px solid #FF8200;"></td>
                        <td style="text-align:left !important; font-weight:800; padding-left:15px; font-size:13px;">{row['Athlete']}</td>
                        <td style="font-weight:600; color:#64748B;">{row['Position']}</td>
                        <td style="font-weight:900; font-size:15px; color:{row['Status_Color']}; background:#F8FAFC;">{r_val}%</td>
                        <td><span style="background-color:{badge_bg}; color:{badge_fg}; padding:4px 10px; border-radius:12px; font-weight:700; font-size:0.75rem; white-space:nowrap;">{status_text}</span></td>
                        <td style="font-weight:800; color:{row['mRSI_c']};">{row['mRSI']}</td>
                        <td style="font-weight:800; color:{row['ECC_RFD_c']};">{row['ECC_RFD']}</td>
                        <td style="font-weight:800; color:{row['F0V_c']};">{row['F0V']}</td>
                        <td style="font-weight:800; color:{row['TTO_c']};">{row['TTO']}</td>
                        <td style="font-weight:800; color:{row['P2P1_c']};">{row['P2P1']}</td>
                    </tr>"""

                complete_table_html += "</tbody></table>"
                st.markdown(complete_table_html, unsafe_allow_html=True)
            else:
                st.info(f"No Countermovement Jump testing records logged on {format_date_clean(sel_team_cmj_date)}.")

    # -------------------------------------------------------------------------
    # SUBTAB 2: WELLNESS CMJ METRIC TRENDS (ALL ATHLETES AT ONCE)
    # -------------------------------------------------------------------------
    with wellness_tab_trends:
        st.markdown(
            '<div style="font-weight:700; color:#0F172A; font-size:1rem; margin-bottom:8px;">'
            'Team Wellness Metric Trends (All Athletes)</div>',
            unsafe_allow_html=True,
        )

        # Restrict selectable metrics strictly to readiness_metrics_ref
        wellness_metric_map = {rm["label"]: rm["col"] for rm in readiness_metrics_ref}
        wellness_metric_options = list(wellness_metric_map.keys())
        wellness_colors = {
            "mRSI": "#FF8200",
            "ECC RFD": "#38BDF8",
            "Force @ 0 Velo": "#22C55E",
            "TTO": "#8B5CF6",
            "P2P1": "#E11D48",
        }

        c_t1, c_t2, c_t3 = st.columns([2.2, 1.4, 1.4])
        with c_t1:
            sel_trend_metrics = st.multiselect(
                "Select Wellness Metrics to Display:",
                options=wellness_metric_options,
                default=["mRSI", "ECC RFD"],
                key="wellness_trend_metrics_sel",
            )
        with c_t2:
            display_mode = st.radio(
                "Y-Axis Mode:",
                options=["Raw Values", "% of Best"],
                horizontal=True,
                key="wellness_trend_scale_mode",
            )
        with c_t3:
            available_positions_t = (
                sorted([p for p in roster_raw["Position"].dropna().unique() if p != "N/A"])
                if not roster_raw.empty and "Position" in roster_raw.columns
                else []
            )
            trend_pos_filter = st.selectbox(
                "Filter by Position:",
                ["All Positions"] + available_positions_t,
                key="wellness_trend_pos_filter",
            )

        if not sel_trend_metrics:
            st.info("Select at least one wellness metric above to display the graphs.")
        else:
            ath_options = sorted(cmj_df["Name"].dropna().unique().tolist())

            # Apply optional position filter
            filtered_athletes = []
            for ath_name in ath_options:
                meta_row = (
                    roster_raw[roster_raw["Name"] == ath_name]
                    if not roster_raw.empty and "Name" in roster_raw.columns
                    else pd.DataFrame()
                )
                pos_str = (
                    meta_row["Position"].iloc[0]
                    if not meta_row.empty and "Position" in meta_row.columns
                    else "Athlete"
                )
                if trend_pos_filter != "All Positions" and pos_str != trend_pos_filter:
                    continue
                photo_url = (
                    meta_row["Picture"].iloc[0]
                    if not meta_row.empty
                    and "Picture" in meta_row.columns
                    and pd.notna(meta_row["Picture"].iloc[0])
                    else "https://via.placeholder.com/50"
                )
                filtered_athletes.append((ath_name, pos_str, photo_url))

            if not filtered_athletes:
                st.info("No athletes match the selected position filter.")
            else:
                use_secondary_y = display_mode == "Raw Values" and len(sel_trend_metrics) == 2

                # Render 2 athlete graphs per row
                for i in range(0, len(filtered_athletes), 2):
                    grid_cols = st.columns(2)
                    for j in range(2):
                        if i + j >= len(filtered_athletes):
                            continue

                        ath_name, pos_str, photo_url = filtered_athletes[i + j]
                        p_trend = (
                            cmj_df[cmj_df["Name"] == ath_name]
                            .sort_values("Test Date")
                            .copy()
                        )

                        with grid_cols[j]:
                            st.markdown(
                                f"""
                                <div style="display:flex; align-items:center; gap:10px; background:#FFFFFF; border:1px solid #CBD5E1; border-bottom:none; border-radius:10px 10px 0 0; padding:10px 14px; margin-top:8px;">
                                    <img src="{photo_url}" style="width:40px; height:40px; border-radius:50%; object-fit:cover; border:2px solid #FF8200;">
                                    <div>
                                        <div style="font-weight:800; font-size:0.98rem; color:#0F172A; line-height:1.15;">{ath_name}</div>
                                        <div style="font-size:0.75rem; color:#64748B;">{pos_str}</div>
                                    </div>
                                </div>
                                """,
                                unsafe_allow_html=True,
                            )

                            fig_w_trend = (
                                make_subplots(specs=[[{"secondary_y": True}]])
                                if use_secondary_y
                                else go.Figure()
                            )

                            has_trace = False
                            for idx, m_label in enumerate(sel_trend_metrics):
                                col_name = wellness_metric_map[m_label]
                                if col_name not in p_trend.columns:
                                    continue

                                series_clean = pd.to_numeric(
                                    p_trend[col_name]
                                    .astype(str)
                                    .str.replace(r"[^0-9.]", "", regex=True),
                                    errors="coerce",
                                )

                                if display_mode == "% of Best":
                                    is_invert = next(
                                        (
                                            rm["invert"]
                                            for rm in readiness_metrics_ref
                                            if rm["label"] == m_label
                                        ),
                                        False,
                                    )
                                    valid_pos = series_clean[series_clean > 0].dropna()
                                    if valid_pos.empty:
                                        continue
                                    best_val = (
                                        valid_pos.min() if is_invert else valid_pos.max()
                                    )
                                    pct_diff = ((series_clean - best_val) / best_val) * 100.0
                                    y_vals = (
                                        (100.0 - pct_diff)
                                        if is_invert
                                        else (100.0 + pct_diff)
                                    )
                                    y_vals = y_vals.clip(lower=0.0, upper=100.0)
                                    hover_fmt = f"<b>{m_label}</b><br>% of Best: %{{y:.1f}}%<extra></extra>"
                                else:
                                    if series_clean.dropna().empty:
                                        continue
                                    y_vals = series_clean
                                    hover_fmt = (
                                        f"<b>{m_label}</b><br>Value: %{{y:.2f}}<extra></extra>"
                                    )

                                trace = go.Scatter(
                                    x=p_trend["Test Date"],
                                    y=y_vals,
                                    name=m_label,
                                    mode="lines+markers",
                                    connectgaps=True,
                                    line=dict(
                                        color=wellness_colors.get(m_label, "#0F172A"),
                                        width=2.5,
                                        dash="dot" if (use_secondary_y and idx == 1) else "solid",
                                    ),
                                    marker=dict(
                                        size=6,
                                        color=wellness_colors.get(m_label, "#0F172A"),
                                    ),
                                    hovertemplate=hover_fmt,
                                )

                                if use_secondary_y:
                                    fig_w_trend.add_trace(trace, secondary_y=(idx == 1))
                                else:
                                    fig_w_trend.add_trace(trace)
                                has_trace = True

                            if not has_trace:
                                st.info("No data for the selected metrics.")
                                continue

                            fig_w_trend.update_layout(
                                height=290,
                                margin=dict(l=35, r=35, t=42, b=30),
                                plot_bgcolor="#FFFFFF",
                                paper_bgcolor="#FFFFFF",
                                legend=dict(
                                    orientation="h",
                                    yanchor="bottom",
                                    y=1.02,
                                    xanchor="left",
                                    x=0,
                                    font=dict(size=10, color="#0F172A"),
                                ),
                                xaxis=dict(
                                    title=None,
                                    type="date",
                                    tickformat="%b %d",
                                    showgrid=False,
                                    showline=True,
                                    linewidth=1.2,
                                    linecolor="#CBD5E1",
                                    tickfont=dict(color="#64748B", size=10),
                                ),
                            )

                            if use_secondary_y:
                                fig_w_trend.update_yaxes(
                                    title_text=sel_trend_metrics[0],
                                    title_font=dict(size=10),
                                    secondary_y=False,
                                    showgrid=True,
                                    gridcolor="#F1F5F9",
                                    showline=True,
                                    linewidth=1.2,
                                    linecolor="#CBD5E1",
                                    tickfont=dict(size=10),
                                )
                                fig_w_trend.update_yaxes(
                                    title_text=sel_trend_metrics[1],
                                    title_font=dict(size=10),
                                    secondary_y=True,
                                    showgrid=False,
                                    showline=True,
                                    linewidth=1.2,
                                    linecolor="#CBD5E1",
                                    tickfont=dict(size=10),
                                )
                            else:
                                fig_w_trend.update_yaxes(
                                    title_text=(
                                        "% of Best"
                                        if display_mode == "% of Best"
                                        else "Value"
                                    ),
                                    title_font=dict(size=10),
                                    showgrid=True,
                                    gridcolor="#F1F5F9",
                                    showline=True,
                                    linewidth=1.2,
                                    linecolor="#CBD5E1",
                                    tickfont=dict(size=10),
                                )

                            st.plotly_chart(
                                fig_w_trend,
                                use_container_width=True,
                                key=f"wellness_trend_chart_{ath_name.replace(' ', '_')}_{i}_{j}",
                            )
        
# -----------------------------------------------------------------------------        
# CUMULATIVE LOAD ENGINE (SIDEBAR VIEW)
# -----------------------------------------------------------------------------
def render_cumulative_content(season_label="In-Season", season_key="cumul"):
    #st.markdown(
        #f"<div style='font-weight:700; color:#64748B; margin-bottom:12px; font-size:0.9rem;'>"
        #f"CURRENT ACTIVE SEASON: <span style='color:#FF8200;'>{season_label.upper()}</span></div>",
        #unsafe_allow_html=True,
    #)

    st.markdown(
        '<div class="vball-section-title">Weekly Cumulative Load Overview</div>',
        unsafe_allow_html=True,
    )

    if vol_raw.empty or int_raw.empty:
        st.info("Session data not available to calculate weekly cumulative metrics.")
        return

    # 1. Filter dataset by active season
    vol_season = filter_by_season(vol_raw, season_label).copy()
    int_season = filter_by_season(int_raw, season_label).copy()

    if vol_season.empty:
        st.info(f"No volume records found for {season_label}.")
        return

    # Clean column names (strip accidental spaces)
    vol_season.columns = [str(c).strip() for c in vol_season.columns]
    int_season.columns = [str(c).strip() for c in int_season.columns]

    # Resolve date columns
    if "Date" not in vol_season.columns:
        date_col = next((c for c in vol_season.columns if "date" in c.lower()), None)
        if date_col:
            vol_season["Date"] = pd.to_datetime(vol_season[date_col], errors="coerce")
    else:
        vol_season["Date"] = pd.to_datetime(vol_season["Date"], errors="coerce")

    if "Date" not in int_season.columns:
        date_col_int = next((c for c in int_season.columns if "date" in c.lower()), None)
        if date_col_int:
            int_season["Date"] = pd.to_datetime(int_season[date_col_int], errors="coerce")
    else:
        int_season["Date"] = pd.to_datetime(int_season["Date"], errors="coerce")

    vol_season = vol_season.dropna(subset=["Date"]).copy()
    int_season = int_season.dropna(subset=["Date"]).copy()

    if vol_season.empty:
        st.info(f"No dated records found in {season_label}.")
        return

    # Ensure standardized Monday date
    vol_season["Week_Starting"] = (vol_season["Date"] - pd.to_timedelta(vol_season["Date"].dt.weekday, unit="D")).dt.date
    int_season["Week_Starting"] = (int_season["Date"] - pd.to_timedelta(int_season["Date"].dt.weekday, unit="D")).dt.date

    available_mondays = sorted(vol_season["Week_Starting"].unique(), reverse=True)
    today = get_eastern_now().date()
    cur_monday = today - datetime.timedelta(days=today.weekday())

    # Fallback to current week if none detected
    if not available_mondays:
        available_mondays = [cur_monday]

    c_week_picker, _ = st.columns([1.5, 2.5])
    with c_week_picker:
        sel_week_mon = st.selectbox(
            f"Select Week Starting (Monday):",
            options=available_mondays,
            index=0,
            format_func=lambda d: f"{d.strftime('%Y-%m-%d')} (Current Week)" if d == cur_monday else d.strftime("%Y-%m-%d (Monday)"),
            key=f"cumul_wk_mon_picker_{season_key}",
        )

    # Filter to selected week
    v_wk = vol_season[vol_season["Week_Starting"] == sel_week_mon].copy()
    i_wk = int_season[int_season["Week_Starting"] == sel_week_mon].copy()

    if v_wk.empty:
        st.info(f"No volume records found for the week starting {sel_week_mon}.")
        return

    # Metric configs
    vol_metrics = [
        "Distance (mi)",
        "Accels",
        "Decels",
        "FCTs",
        "Physio Load",
        "Mechanical Load",
        "Jump Load (J)",
    ]
    int_metrics = [
        "Physio Intensity",
        "High Acceleration",
        "High Speed Distance (mi)",
        "Speed (max.) (mph)",
        "Sprints",
        "Exertions",
        "High Metabolic Power Distance (m)",
    ]

    metric_formats = {
        "Distance (mi)": ("Total Distance", "mi", "{:.1f}"),
        "High Speed Distance (mi)": ("High Speed Dist", "mi", "{:.2f}"),
        "Speed (max.) (mph)": ("Max Speed", "mph", "{:.1f}"),
        "Physio Intensity": ("Physio Intensity", "", "{:.1f}"),
        "High Acceleration": ("High Accels", "", "{:,.0f}"),
        "Accels": ("Accels", "", "{:,.0f}"),
        "Decels": ("Decels", "", "{:,.0f}"),
        "Jump Load (J)": ("Jump Load", "J", "{:,.0f}"),
        "Physio Load": ("Physio Load", "", "{:,.0f}"),
        "Mechanical Load": ("Mechanical Load", "", "{:,.0f}"),
        "FCTs": ("FCTs", "", "{:,.0f}"),
        "Sprints": ("Sprints", "", "{:,.0f}"),
        "Exertions": ("Exertions", "", "{:,.0f}"),
        "High Metabolic Power Distance (m)": (
            "High Met Power Dist",
            "m",
            "{:,.2f}",
        ),
    }

    # Ensure numeric columns
    for col in vol_metrics:
        if col in v_wk.columns:
            v_wk[col] = pd.to_numeric(v_wk[col].astype(str).str.replace(r"[^0-9.]", "", regex=True), errors="coerce").fillna(0.0)
    for col in int_metrics:
        if col in i_wk.columns:
            i_wk[col] = pd.to_numeric(i_wk[col].astype(str).str.replace(r"[^0-9.]", "", regex=True), errors="coerce").fillna(0.0)

    active_vol_cols = [c for c in vol_metrics if c in v_wk.columns]
    active_int_cols = [c for c in int_metrics if c in i_wk.columns]

    # Group volume by athlete
    v_agg_dict = {col: "sum" for col in active_vol_cols}
    v_agg_dict["Date"] = "count"
    player_vol_totals = v_wk.groupby("Player").agg(v_agg_dict).rename(columns={"Date": "Sessions"}).reset_index()

    # Group intensity by athlete
    if not i_wk.empty and active_int_cols:
        i_agg_dict = {}
        for col in active_int_cols:
            i_agg_dict[col] = "max" if "speed (max" in col.lower() else "sum"
        i_agg_dict["Date"] = "count"
        player_int_totals = i_wk.groupby("Player").agg(i_agg_dict).rename(columns={"Date": "Sessions"}).reset_index()
    else:
        player_int_totals = pd.DataFrame()

    # 1. TOP TEAM AVERAGES KPI CARDS
    ath_count = player_vol_totals["Player"].nunique() if not player_vol_totals.empty else 0

    # Distance (mi) from Volume
    avg_dist = (
        player_vol_totals["Distance (mi)"].mean()
        if not player_vol_totals.empty and "Distance (mi)" in player_vol_totals.columns
        else 0.0
    )

    # High Speed Distance (mi) from Intensity
    avg_hsd = (
        player_int_totals["High Speed Distance (mi)"].mean()
        if not player_int_totals.empty and "High Speed Distance (mi)" in player_int_totals.columns
        else 0.0
    )

    # Accels from Volume
    avg_accels = (
        player_vol_totals["Accels"].mean()
        if not player_vol_totals.empty and "Accels" in player_vol_totals.columns
        else 0.0
    )

    # Decels from Volume
    avg_decels = (
        player_vol_totals["Decels"].mean()
        if not player_vol_totals.empty and "Decels" in player_vol_totals.columns
        else 0.0
    )

    st.markdown(
        f"""
        <div style="display: grid; grid-template-columns: repeat(4, 1fr); gap: 14px; margin-top: 10px; margin-bottom: 20px;">
            <div style="background: #FFFFFF; border: 1px solid #E2E8F0; border-left: 5px solid #38BDF8; border-radius: 10px; padding: 14px; text-align: center; box-shadow: 0 1px 3px rgba(0,0,0,0.02);">
                <div style="font-size: 0.72rem; font-weight: 700; color: #64748B; text-transform: uppercase;">Team Avg Distance</div>
                <div style="font-size: 1.8rem; font-weight: 800; color: #0F172A; margin-top: 4px;">{avg_dist:.1f} mi</div>
            </div>
            <div style="background: #FFFFFF; border: 1px solid #E2E8F0; border-left: 5px solid #FF8200; border-radius: 10px; padding: 14px; text-align: center; box-shadow: 0 1px 3px rgba(0,0,0,0.02);">
                <div style="font-size: 0.72rem; font-weight: 700; color: #64748B; text-transform: uppercase;">Team Avg High Speed Dist</div>
                <div style="font-size: 1.8rem; font-weight: 800; color: #0F172A; margin-top: 4px;">{avg_hsd:.2f} mi</div>
            </div>
            <div style="background: #FFFFFF; border: 1px solid #E2E8F0; border-left: 5px solid #22C55E; border-radius: 10px; padding: 14px; text-align: center; box-shadow: 0 1px 3px rgba(0,0,0,0.02);">
                <div style="font-size: 0.72rem; font-weight: 700; color: #64748B; text-transform: uppercase;">Team Avg Accels</div>
                <div style="font-size: 1.8rem; font-weight: 800; color: #0F172A; margin-top: 4px;">{avg_accels:,.0f}</div>
            </div>
            <div style="background: #FFFFFF; border: 1px solid #E2E8F0; border-left: 5px solid #6366F1; border-radius: 10px; padding: 14px; text-align: center; box-shadow: 0 1px 3px rgba(0,0,0,0.02);">
                <div style="font-size: 0.72rem; font-weight: 700; color: #64748B; text-transform: uppercase;">Team Avg Decels</div>
                <div style="font-size: 1.8rem; font-weight: 800; color: #0F172A; margin-top: 4px;">{avg_decels:,.0f}</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # 2. SUB-TABS: VOLUME vs INTENSITY
    sub_tab_vol, sub_tab_int = st.tabs(["Volume Metrics", "Intensity Metrics"])

    def build_matrix_table(df_player_totals, metric_cols):
        html_rows = []
        for _, row in df_player_totals.iterrows():
            p_name = row["Player"]
            p_row = roster_raw[roster_raw["Name"] == p_name] if not roster_raw.empty else pd.DataFrame()
            p_pos = p_row["Position"].iloc[0] if not p_row.empty and "Position" in p_row else "Athlete"
            p_img = (
                p_row["Picture"].iloc[0]
                if not p_row.empty and "Picture" in p_row and pd.notna(p_row["Picture"].iloc[0])
                else "https://via.placeholder.com/40"
            )

            td_cells = "".join([
                f"<td style='font-weight:600;'>{metric_formats.get(c, (c, '', '{:.1f}'))[2].format(row[c])}</td>"
                for c in metric_cols
            ])

            html_rows.append(
                f"<tr>"
                f"<td style='padding:6px;'><img src='{p_img}' style='width:36px; height:36px; border-radius:50%; object-fit:cover; border:2px solid #FF8200;'></td>"
                f"<td style='text-align:left !important; font-weight:800; padding-left:14px;'>{p_name}</td>"
                f"<td style='color:#64748B;'>{p_pos}</td>"
                f"<td style='font-weight:700;'><span style='background:#F1F5F9; padding:2px 8px; border-radius:4px;'>{row['Sessions']}</span></td>"
                f"{td_cells}"
                f"</tr>"
            )

        headers_html = "".join([f"<th>{metric_formats.get(c, (c, '', ''))[0]}</th>" for c in metric_cols])

        return (
            f'<table class="vball-table" style="width:100%; border:1px solid #E2E8F0; background:#FFFFFF; margin-top:10px;">'
            f'<thead><tr>'
            f'<th style="width:50px;">Photo</th>'
            f'<th style="text-align:left !important; padding-left:14px;">Athlete</th>'
            f'<th>Position</th>'
            f'<th>Sessions</th>'
            f'{headers_html}'
            f'</tr></thead>'
            f'<tbody>{"".join(html_rows)}</tbody></table>'
        )

    with sub_tab_vol:
        if not player_vol_totals.empty:
            vol_sort_col = "Distance (mi)" if "Distance (mi)" in active_vol_cols else active_vol_cols[0]
            sorted_vol_df = player_vol_totals.sort_values(by=vol_sort_col, ascending=False)
            st.markdown(build_matrix_table(sorted_vol_df, active_vol_cols), unsafe_allow_html=True)
        else:
            st.info("No volume records available for this week.")

    with sub_tab_int:
        if not player_int_totals.empty:
            int_sort_col = "High Speed Distance (mi)" if "High Speed Distance (mi)" in active_int_cols else active_int_cols[0]
            sorted_int_df = player_int_totals.sort_values(by=int_sort_col, ascending=False)
            st.markdown(build_matrix_table(sorted_int_df, active_int_cols), unsafe_allow_html=True)
        else:
            st.info("No intensity records available for this week.")
# -----------------------------------------------------------------------------
# 10. TAB ROUTING
# -----------------------------------------------------------------------------
if season_tab_summer:
    render_dashboard_content("Summer", "summer")

elif season_tab_preseason:
    render_dashboard_content("Pre-Season", "pre_season")

elif season_tab_inseason:
    render_dashboard_content("In-Season", "in_season")

elif season_tab_combined:
    render_combined_seasons_content()

elif season_tab_wellness:
    render_team_wellness_content()

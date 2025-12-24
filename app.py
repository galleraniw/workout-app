
import streamlit as st
import pandas as pd
MOBILE_CSS = """
<style>
.block-container { padding-top: 1.5rem; padding-bottom: 2rem; }

.stButton>button {
  width: 100%;
  padding: 0.9rem 1rem;
  font-size: 1.05rem;
  border-radius: 12px;
}

.stNumberInput input, .stTextInput input {
  padding: 0.6rem !important;
  font-size: 1.05rem !important;
}

.card {
  border: 1px solid rgba(255,255,255,0.12);
  border-radius: 16px;
  padding: 14px 14px 10px 14px;
  margin-bottom: 12px;
  background: rgba(255,255,255,0.03);
}

.card h4 { margin: 0 0 8px 0; }
.muted { opacity: 0.75; font-size: 0.95rem; }
</style>
"""
st.markdown(MOBILE_CSS, unsafe_allow_html=True)

import sqlite3
from datetime import date, datetime

st.set_page_config(page_title="Bill's Workout App", page_icon="💪", layout="wide")

DATA_PATH = "data_plan.csv"
DB_PATH = "workout_logs.db"

@st.cache_data
def load_plan():
    df = pd.read_csv(DATA_PATH)
    # Clean columns
    for col in ["Sets","Reps/Time","Load","RIR","Notes","Exercise","day_title"]:
        if col in df.columns:
            df[col] = df[col].astype(str).replace("nan","").replace("NaN","")
    df["week"] = df["week"].astype(int)
    df["day"] = df["day"].astype(int)
    return df

def get_conn():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            log_date TEXT,
            timestamp TEXT,
            week INTEGER,
            day INTEGER,
            day_title TEXT,
            exercise TEXT,
            set_num INTEGER,
            reps TEXT,
            weight REAL,
            rpe REAL,
            pain INTEGER,
            notes TEXT
        )
    """)
    return conn

def parse_sets(val: str) -> int:
    val = (val or "").strip()
    # common dashes used in the sheet
    if val in {"—","-","–",""}:
        return 1
    try:
        return max(1, int(float(val)))
    except Exception:
        return 1

plan = load_plan()
conn = get_conn()

st.title("💪 Bill's Workout App (V1)")
st.caption("Built from your 4-week plan. Log workouts, track history, and keep it shoulder-smart.")

tab_today, tab_log, tab_history, tab_stats = st.tabs(["Today", "Log", "History", "Stats"])

# ---------------- Today ----------------
with tab_today:
    col1, col2, col3 = st.columns([1,1,2])
    with col1:
        week = st.selectbox("Week", sorted(plan["week"].unique()), index=0, key="today_week")
    with col2:
        day = st.selectbox("Day", sorted(plan.loc[plan["week"]==week, "day"].unique()), index=0, key="today_day")
    workout = plan[(plan["week"]==week) & (plan["day"]==day)].copy()
    if workout.empty:
        st.warning("No workout found for that selection.")
    else:
        st.subheader(workout["day_title"].iloc[0])
        st.caption("Gym Mode: log sets fast right here. Big buttons. Minimal typing.")

    # Default pain slider for today (keeps Today self-contained)
    today_pain = st.slider("Any shoulder pain today? (0–10)", 0, 10, 0, key="today_pain")
    today_notes = st.text_input("Session notes (optional)", "", key="today_notes")

    # Render each exercise as a card + quick log
    for i, row in workout.reset_index(drop=True).iterrows():
        ex = row["Exercise"]
        ex_sets = parse_sets(row.get("Sets", ""))
        ex_target = str(row.get("Reps/Time", ""))
        ex_note = str(row.get("Notes", ""))

        st.markdown(
            f"""
            <div class="card">
              <h4>{ex}</h4>
              <div class="muted">Target: <b>{ex_sets}</b> sets • <b>{ex_target}</b> reps/time</div>
              <div class="muted">{ex_note if ex_note and ex_note != 'nan' else ''}</div>
            </div>
            """,
            unsafe_allow_html=True
        )

        # Determine next set number for TODAY (using today's date)
        cur = conn.cursor()
        cur.execute(
            """SELECT COALESCE(MAX(set_num), 0)
               FROM logs
               WHERE log_date = ? AND week = ? AND day = ? AND exercise = ?""",
            (str(date.today()), int(week), int(day), ex)
        )
        next_set = int(cur.fetchone()[0]) + 1

        # Pull last logged values for convenience (any date)
        cur.execute(
            """SELECT reps, weight, rpe, pain
               FROM logs
               WHERE exercise = ?
               ORDER BY timestamp DESC
               LIMIT 1""",
            (ex,)
        )
        last = cur.fetchone()
        last_reps = last[0] if last else ""
        last_wt = float(last[1]) if last else 0.0
        last_rpe = float(last[2]) if last else 0.0
        last_p = int(last[3]) if last else int(today_pain)

        st.write(f"Next set to log: **{next_set}**")

        c1, c2, c3, c4 = st.columns([1, 1, 1, 1])
        with c1:
            reps_in = st.text_input("Reps/time", value=str(last_reps), key=f"t_reps_{week}_{day}_{i}")
        with c2:
            wt_in = st.number_input("Weight", value=float(last_wt), step=5.0, key=f"t_wt_{week}_{day}_{i}")
        with c3:
            rpe_in = st.number_input("RPE", min_value=0.0, max_value=10.0, value=float(last_rpe), step=0.5, key=f"t_rpe_{week}_{day}_{i}")
        with c4:
            pain_in = st.number_input("Pain", min_value=0, max_value=10, value=int(last_p), step=1, key=f"t_pain_{week}_{day}_{i}")

        note_in = st.text_input("Notes (optional)", value="", key=f"t_note_{week}_{day}_{i}")

        if st.button("✅ Add Set", key=f"t_add_{week}_{day}_{i}"):
            ts = datetime.now().isoformat(timespec="seconds")
            day_title = workout["day_title"].iloc[0]

            if (reps_in.strip() == "" and float(wt_in) == 0.0 and float(rpe_in) == 0.0 and note_in.strip() == ""):
                st.warning("Nothing entered yet — add reps/weight/RPE/notes, then tap Add Set.")
            else:
                cur.execute(
                    """INSERT INTO logs
                       (log_date, timestamp, week, day, day_title, exercise, set_num, reps, weight, rpe, pain, notes)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (str(date.today()), ts, int(week), int(day), day_title, ex, int(next_set),
                     reps_in, float(wt_in), float(rpe_in), int(pain_in),
                     (today_notes + " | " + note_in).strip(" |"))
                )
                conn.commit()
                st.success(f"Logged {ex} — Set {next_set} ✅")
                st.rerun()

        st.divider()

        st.info("Tip: If you 'Install' this to your home screen, it will feel like a real app.")

# ---------------- Log ----------------
with tab_log:
    c1, c2, c3 = st.columns([1,1,2])
    with c1:
        log_week = st.selectbox("Week", sorted(plan["week"].unique()), index=0, key="log_week")
    with c2:
        log_day = st.selectbox("Day", sorted(plan.loc[plan["week"]==log_week, "day"].unique()), index=0, key="log_day")
    with c3:
        log_date = st.date_input("Date", value=date.today(), key="log_date")

    workout = plan[(plan["week"]==log_week) & (plan["day"]==log_day)].copy()
    if workout.empty:
        st.warning("No workout found for that selection.")
    else:
        st.subheader(f"Log: {workout['day_title'].iloc[0]}")
        st.write("Fill out what you did. You can be as detailed as you want—V1 is designed for speed.")
        st.divider()

        default_pain = 0
        pain_scale = st.slider("Any shoulder pain today? (0–10)", 0, 10, default_pain, help="If this creeps up, we’ll add smart substitutions in V2.")
        session_notes = st.text_input("Session notes (optional)", "")
        # ---------- Fast Log (Gym Mode) ----------
        st.subheader("Gym Log (Fast)")
        st.caption("Tap-friendly logging: enter one set, hit Add Set. Great for phone use.")
        st.divider()

        # Pick exercise quickly
        ex_list = workout["Exercise"].tolist()
        fast_ex = st.selectbox("Exercise", ex_list, key="fast_ex")

        # Show the target for that exercise (sets/reps)
        target_row = workout[workout["Exercise"] == fast_ex].iloc[0]
        fast_target = str(target_row.get("Reps/Time", ""))
        fast_sets = parse_sets(target_row.get("Sets", ""))
        st.write(f"Target: **{fast_sets}** sets • **{fast_target}** reps/time")

        # Find next set number based on what's already logged today for that exercise
        cur = conn.cursor()
        cur.execute(
            """SELECT COALESCE(MAX(set_num), 0)
               FROM logs
               WHERE log_date = ? AND week = ? AND day = ? AND exercise = ?""",
            (str(log_date), int(log_week), int(log_day), fast_ex)
        )
        next_set = int(cur.fetchone()[0]) + 1
        st.write(f"Next set to log: **{next_set}**")

        # Load last logged values for convenience (any date)
        cur.execute(
            """SELECT reps, weight, rpe, pain
               FROM logs
               WHERE exercise = ?
               ORDER BY timestamp DESC
               LIMIT 1""",
            (fast_ex,)
        )
        last = cur.fetchone()
        last_reps = last[0] if last else ""
        last_wt = float(last[1]) if last else 0.0
        last_rpe = float(last[2]) if last else 0.0
        last_pain = int(last[3]) if last else int(pain_scale)

        c1, c2, c3, c4 = st.columns([1, 1, 1, 1])
        with c1:
            fast_reps = st.text_input("Reps/time", value=str(last_reps), key="fast_reps")
        with c2:
            fast_wt = st.number_input("Weight", value=float(last_wt), step=5.0, key="fast_wt")
        with c3:
            fast_rpe = st.number_input("RPE", min_value=0.0, max_value=10.0, value=float(last_rpe), step=0.5, key="fast_rpe")
        with c4:
            fast_pain = st.number_input("Pain", min_value=0, max_value=10, value=int(last_pain), step=1, key="fast_pain")

        fast_note = st.text_input("Notes (optional)", value="", key="fast_note")

        if st.button("✅ Add Set (Fast)", key="fast_add_set"):
            ts = datetime.now().isoformat(timespec="seconds")
            day_title = workout["day_title"].iloc[0]

            # Skip blank entry
            if (fast_reps.strip() == "" and float(fast_wt) == 0.0 and float(fast_rpe) == 0.0 and fast_note.strip() == ""):
                st.warning("Nothing entered yet — add reps/weight/RPE/notes, then tap Add Set.")
            else:
                cur.execute(
                    """INSERT INTO logs
                       (log_date, timestamp, week, day, day_title, exercise, set_num, reps, weight, rpe, pain, notes)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (str(log_date), ts, int(log_week), int(log_day), day_title, fast_ex, int(next_set),
                     fast_reps, float(fast_wt), float(fast_rpe), int(fast_pain),
                     (session_notes + " | " + fast_note).strip(" |"))
                )
                conn.commit()
                st.success(f"Logged {fast_ex} — Set {next_set} ✅")
                st.rerun()


        st.write("---")
        st.caption("Detailed log is still below if you want to enter every set for every exercise in one shot.")
        # ---------- End Fast Log ----------

        with st.form("log_form", clear_on_submit=False):
            entries = []
            for idx, row in workout.iterrows():
                exercise = row["Exercise"]
                sets = parse_sets(row.get("Sets",""))
                reps_target = row.get("Reps/Time","")
                with st.expander(f"{exercise}  —  target: {reps_target}", expanded=False):
                    cols = st.columns([1,1,1,1,2])
                    with cols[0]:
                        st.write(f"Sets: **{sets}**")
                    with cols[1]:
                        rpe = st.number_input("RPE (optional)", min_value=0.0, max_value=10.0, value=0.0, step=0.5, key=f"rpe_{idx}")
                    with cols[2]:
                        st.write(" ")
                    with cols[3]:
                        st.write(" ")
                    with cols[4]:
                        ex_note = st.text_input("Notes (optional)", "", key=f"note_{idx}")

                    for s in range(1, sets+1):
                        c = st.columns([1,1,1,3])
                        reps = c[0].text_input(f"Set {s} reps/time", "", key=f"reps_{idx}_{s}")
                        weight = c[1].number_input(f"Set {s} weight", value=0.0, step=5.0, key=f"wt_{idx}_{s}")
                        _ = c[2].write("")
                        _ = c[3].write("")
                        entries.append((exercise, s, reps, float(weight), float(rpe), int(pain_scale), ex_note))

            submitted = st.form_submit_button("✅ Save workout log")

        if submitted:
            ts = datetime.now().isoformat(timespec="seconds")
            day_title = workout["day_title"].iloc[0]
            cur = conn.cursor()
            for (exercise, set_num, reps, weight, rpe, pain, ex_note) in entries:
                # Skip blank sets (keeps conditioning from flooding if you don't enter anything)
                if (reps.strip()=="" and weight==0.0 and rpe==0.0 and ex_note.strip()==""):
                    continue
                cur.execute(
                    """INSERT INTO logs
                       (log_date, timestamp, week, day, day_title, exercise, set_num, reps, weight, rpe, pain, notes)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (str(log_date), ts, int(log_week), int(log_day), day_title, exercise, int(set_num), reps, float(weight), float(rpe), int(pain), (session_notes + " | " + ex_note).strip(" |"))
                )
            conn.commit()
            st.success("Saved! Go lift like you mean it.")

# ---------------- History ----------------
with tab_history:
    st.subheader("History")
    st.caption("Your saved logs (stored in a small SQLite database).")
    q = """
        SELECT log_date, timestamp, week, day, day_title, exercise, set_num, reps, weight, rpe, pain, notes
        FROM logs
        ORDER BY log_date DESC, timestamp DESC, exercise ASC, set_num ASC
        LIMIT 500
    """
    hist = pd.read_sql_query(q, conn)
    if hist.empty:
        st.info("No logs yet. Hit the Log tab after your next session.")
    else:
        st.dataframe(hist, use_container_width=True, hide_index=True)
        csv = hist.to_csv(index=False).encode("utf-8")
        st.download_button("⬇️ Download logs as CSV", data=csv, file_name="workout_logs.csv", mime="text/csv")

# ---------------- Stats ----------------
with tab_stats:
    st.subheader("Stats (V1)")
    st.caption("Simple rollups now; we’ll add muscle groups, PRs, and adherence streaks in V2.")
    hist = pd.read_sql_query("SELECT * FROM logs", conn)
    if hist.empty:
        st.info("No logs yet.")
    else:
        # sessions completed by day
        sessions = (hist.groupby(["log_date","week","day","day_title"])["timestamp"]
                    .min().reset_index().sort_values("log_date", ascending=False))
        st.metric("Sessions logged", len(sessions))
        # volume (only where reps looks numeric-ish)
        h2 = hist.copy()
        h2["reps_num"] = pd.to_numeric(h2["reps"].str.extract(r"(\d+\.?\d*)")[0], errors="coerce")
        h2["volume"] = h2["reps_num"] * h2["weight"]
        vol = h2.groupby("log_date")["volume"].sum().reset_index().sort_values("log_date", ascending=False)
        st.write("Daily training volume (approx):")
        st.dataframe(vol, use_container_width=True, hide_index=True)

st.sidebar.header("How to install on your phone")
st.sidebar.write("**iPhone:** open the deployed URL in Safari → Share → **Add to Home Screen**.")
st.sidebar.write("**Android:** open URL in Chrome → menu → **Install app** / **Add to Home screen**.")
st.sidebar.write("---")
st.sidebar.write("Next upgrades: offline mode, substitutions, timers, and a weekly dashboard you can show leadership (because why not).")
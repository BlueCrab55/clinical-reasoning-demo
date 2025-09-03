
import json
import io
import pandas as pd
import numpy as np
import streamlit as st

st.set_page_config(page_title="Clinical Reasoning Demo", page_icon="🧠", layout="wide")

# ------------------ Helpers ------------------
def load_library(uploaded_file):
    if uploaded_file is not None:
        if uploaded_file.name.endswith(".xlsx"):
            df = pd.read_excel(uploaded_file)
            return df
        elif uploaded_file.name.endswith(".csv"):
            df = pd.read_csv(uploaded_file)
            return df
        elif uploaded_file.name.endswith(".json"):
            data = json.load(uploaded_file)
            return pd.DataFrame(data)
    # fallback to bundled sample
    with open("sample_data/exercise_sample.json", "r") as f:
        data = json.load(f)
    return pd.DataFrame(data)

def readiness_score(sleep, stress, energy, soreness):
    # Normalize each to 0..25; stress/soreness are reversed
    score = 25*(sleep/5.0) + 25*((6-stress)/5.0) + 25*(energy/5.0) + 25*((6-soreness)/5.0)
    return round(score, 1)

def classify_readiness(score):
    if score >= 85:
        return "Green", "Proceed as planned."
    elif score >= 60:
        return "Yellow", "Reduce volume by ~15–20%, keep intensity."
    else:
        return "Red", "Replace with recovery-focused mobility + light cardio."

BASELINE_RATES = {
    # Units per month (approx, demo heuristics)
    "Strength (% of 1RM)": 2.5,      # novice baseline rate
    "Endurance (5k time % faster)": 3.0,
    "Flexibility (degrees)": 10.0,
    "Generic (units)": 1.0
}

ADAPT_COEFF = {"Novice": 1.0, "Intermediate": 0.5, "Advanced": 0.2}

def goal_realism(magnitude, timeline_months, training_status, domain):
    if timeline_months <= 0:
        return None
    rri = magnitude / timeline_months  # required rate per month
    novice_base = BASELINE_RATES.get(domain, BASELINE_RATES["Generic (units)"])
    eri = ADAPT_COEFF.get(training_status, 0.5) * novice_base  # expected rate per month
    # Classify
    if rri <= eri:
        label = "Green (Realistic)"
    elif rri <= 1.5 * eri:
        label = "Yellow (Ambitious)"
    else:
        label = "Red (Unrealistic)"
    return {
        "RRI_per_month": round(rri, 3),
        "ERI_per_month": round(eri, 3),
        "Classification": label
    }

def filter_exercises(df, query):
    mask = pd.Series([True]*len(df))
    for key, val in query.items():
        if val is None or val == "":
            continue
        col = key
        if col not in df.columns:
            continue
        mask = mask & df[col].astype(str).str.contains(str(val), case=False, na=False)
    return df[mask]

def pick_by_specific_application(df, assess_tag):
    if "SpecificApplication" not in df.columns:
        return df.iloc[0:0]
    m = df["SpecificApplication"].astype(str).str.contains(assess_tag, case=False, na=False)
    return df[m]

def contraction_fallback(requested, options_csv):
    opts = [o.strip().lower() for o in str(options_csv).split(",") if o]
    r = (requested or "").strip().lower()
    if r in opts:
        return requested, None
    # fallback map
    fallback_map = {
        "isometric": ["isotonic"],
        "isotonic": ["isometric"],
        "eccentric": ["isotonic","isometric"],
        "ballistic": ["isotonic","isometric"]
    }
    for fb in fallback_map.get(r, []):
        if fb in opts:
            return fb.capitalize(), f"Requested '{requested}' not available. Using '{fb.capitalize()}' as nearest safe alternative."
    # else return first option
    if opts:
        return opts[0].capitalize(), f"Requested '{requested}' not available. Using default option '{opts[0].capitalize()}'."
    return None, "No allowable contraction types defined."

def program_blocks_for_condition(condition, pain_score):
    # Simple, criteria-based demo plan per Master Protocols
    blocks = []
    if condition == "Tendinopathy":
        if pain_score >= 6:
            blocks.append(("Phase 1: Pain Modulation & Isometrics", 
                           "Isometric holds 30–45s ×3–5, pain ≤5/10; mid-range; re-check at 24h."))
        elif pain_score >= 3:
            blocks.append(("Phase 2: HSR & Foundational Strength", 
                           "Slow tempo (e.g., 3130), RPE 7–8; pain <5/10; ROM: pain-free full range."))
        else:
            blocks.append(("Phase 3: Energy Storage/Release", 
                           "Introduce plyometrics; quality landings; progress return-to-impact ladder."))
    elif condition == "Muscle Strain":
        if pain_score >= 4:
            blocks.append(("Phase 1: Activation & Mobility", 
                           "Gentle isometrics + pain-free ROM; include lengthened-state isometrics."))
        elif pain_score >= 2:
            blocks.append(("Phase 2: Foundational Strength", 
                           "Light isotonic through full range; slow controlled movements."))
        else:
            blocks.append(("Phase 3: Eccentric & Heavy Loading", 
                           "Eccentric emphasis 3–5s lowering; progress when pain ≤4 and form OK."))
    elif condition == "Joint Sprain/Instability":
        if pain_score >= 4:
            blocks.append(("Phase 1: Mobility & Activation", 
                           "Restore ROM; activate muscles resisting injury mech."))
        elif pain_score >= 2:
            blocks.append(("Phase 2: Proprioception & Strength", 
                           "Unilateral balance; closed-chain basics; beginner level."))
        else:
            blocks.append(("Phase 3: Dynamic & Reactive Stability", 
                           "Plyo progressions + perturbation/reactive drills."))
    elif condition == "Flexibility/Mobility":
        if pain_score >= 3:
            blocks.append(("Phase 1: Positional Awareness & Unloaded Isometrics", 
                           "RPS ~7; 10–20s holds x2–3; end-range tolerance."))
        elif pain_score == 2:
            blocks.append(("Phase 2: Controlled Eccentrics", 
                           "Tempo 4210; 6–8 reps; end-range; RPS 8."))
        else:
            blocks.append(("Phase 3: Loaded End-Range Strength", 
                           "5–10 reps ×3–5 sets; hold last rep 10–30s; RPS 8–9 briefly."))
    else:  # Pain & Sensitivity
        blocks.append(("Phase 1: Calm, Educate, Retrain", 
                       "Pain science module, laterality tasks, gentle mobility + breathing."))
    return blocks

def download_json_button(obj, filename="plan.json", label="Download Plan JSON"):
    data = json.dumps(obj, indent=2).encode("utf-8")
    st.download_button(label, data=data, file_name=filename, mime="application/json")

# ------------------ Sidebar ------------------
st.sidebar.title("🧠 Demo Navigation")
page = st.sidebar.radio("Go to", [
    "Intro",
    "Intake & Safety",
    "Goal Realism",
    "Daily Readiness",
    "Program Builder",
    "Gateway Tests",
    "Export"
])

st.sidebar.markdown("---")
uploaded_lib = st.sidebar.file_uploader("Upload Exercise Library (xlsx/csv/json)", type=["xlsx","csv","json"])
df_lib = load_library(uploaded_lib)

st.sidebar.success(f"Exercise entries loaded: {len(df_lib)}")

# ------------------ Pages ------------------
if page == "Intro":
    st.title("AI Clinical Reasoning — Demo App")
    st.write('This demo showcases the core protocols of your Clinical Reasoning Engine:\n'
             '- Intake & Safety Screen\n'
             '- Goal Realism Check\n'
             '- Daily Readiness -> Action\n'
             '- Program Builder (criteria-based phases)\n'
             '- Gateway Tests via "Assess-" tags\n'
             '- Export of the proposed plan')
    st.info("Upload your Excel library in the sidebar to use your own exercises. Otherwise a bundled sample library is used.")

elif page == "Intake & Safety":
    st.header("Enhanced Safety Screen")
    in_pain = st.radio("Are you currently experiencing pain or discomfort?", ["No","Yes"])
    if in_pain == "Yes":
        loc = st.selectbox("Primary location", ["Neck","Head","Upper Back","Low Back","Shoulder","Elbow","Wrist/Hand","Hip","Knee","Ankle","Foot"])
        red_flag = False
        if loc in ["Neck","Head","Upper Back","Low Back"]:
            st.subheader("Spinal & Neurological Safety Screen")
            q1 = st.checkbox("Major trauma (significant fall/accident)?")
            q2 = st.checkbox("Unexplained weight loss, fever, or chills?")
            q3 = st.checkbox("Recent changes in bowel/bladder or saddle numbness?")
            q4 = False
            if loc in ["Neck","Head"]:
                q4 = st.checkbox("New dizziness, double vision, swallowing/speech difficulty, or fainting?")
            red_flag = any([q1,q2,q3,q4])
        else:
            st.subheader("Peripheral Joint Safety Screen")
            q1 = st.checkbox("Significant swelling/visible deformity/unable to bear weight?")
            q2 = st.checkbox("Area hot/red with fever?")
            red_flag = any([q1,q2])

        if red_flag:
            st.error("Based on your answers, the safest next step is to consult a medical professional in person. The app will pause programming here.")
        else:
            st.success("Safety screen passed. Continue to triage and planning.")

elif page == "Goal Realism":
    st.header("Goal Realism Check")
    domain = st.selectbox("Domain", list(BASELINE_RATES.keys()))
    training_status = st.selectbox("Training Status", ["Novice","Intermediate","Advanced"])
    magnitude = st.number_input("Magnitude of change (units depend on domain; e.g., %1RM, % faster time, degrees)", min_value=0.0, value=10.0, step=0.5)
    timeline = st.number_input("Timeline (months)", min_value=0.1, value=3.0, step=0.1)

    if st.button("Compute Realism"):
        res = goal_realism(magnitude, timeline, training_status, domain)
        if res:
            st.metric("Required Rate (per month)", res["RRI_per_month"])
            st.metric("Expected Rate (per month)", res["ERI_per_month"])
            st.subheader(res["Classification"])
            if "Generic" in domain:
                st.caption("Tip: Choose a specific domain for more meaningful units.")
            st.info("You can adjust the baseline rates in app code (BASELINE_RATES). This is for demo and can be tuned to your heuristics.")

elif page == "Daily Readiness":
    st.header("Daily Readiness Check-in")
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        sleep = st.slider("Sleep Quality (1-5)", 1, 5, 4)
    with c2:
        stress = st.slider("Life Stress (1-5)\n(1=high stress, 5=low)", 1, 5, 3)
    with c3:
        energy = st.slider("Energy Level (1-5)", 1, 5, 4)
    with c4:
        soreness = st.slider("Muscle Soreness (1-5)\n(1=very sore, 5=not sore)", 1, 5, 4)
    score = readiness_score(sleep, stress, energy, soreness)
    label, action = classify_readiness(score)
    st.metric("Readiness Score", score)
    st.subheader(label)
    st.write(action)

elif page == "Program Builder":
    st.header("Program Builder — Criteria-Based")
    condition = st.selectbox("Primary Condition/Path", ["Tendinopathy","Muscle Strain","Joint Sprain/Instability","Flexibility/Mobility","Pain & Sensitivity"])
    pain_score = st.slider("Current Pain (0–10)", 0, 10, 3)
    blocks = program_blocks_for_condition(condition, pain_score)
    st.subheader("Proposed Blocks")
    for (title, desc) in blocks:
        st.markdown(f"**{title}** — {desc}")

    st.markdown("---")
    st.subheader("Suggested Exercises (from Library)")
    # Build a simple query based on condition
    if condition == "Tendinopathy":
        query = {"Application": "Pain Modulation" if pain_score>=6 else ("Strength" if pain_score>=3 else "Power")}
        results = filter_exercises(df_lib, query)
    elif condition == "Muscle Strain":
        query = {"Application": "Pain Modulation" if pain_score>=4 else ("Strength")}
        results = filter_exercises(df_lib, query)
    elif condition == "Joint Sprain/Instability":
        query = {"PrimaryGoal": "Balance" if pain_score<4 else "Activation"}
        results = filter_exercises(df_lib, query)
    elif condition == "Flexibility/Mobility":
        query = {"Application": "Mobility"}
        results = filter_exercises(df_lib, query)
    else:
        query = {"Application": "Mobility"}
        results = filter_exercises(df_lib, query)

    if results.empty:
        st.warning("No matches in the uploaded library. Showing a few from the bundled sample.")
        results = df_lib.sample(min(3, len(df_lib))) if len(df_lib)>0 else df_lib

    display_cols = [c for c in ["ExerciseID","Name","PrimaryGoal","Application","MovementPattern","BodyPartsTargetedPrimary","Default_ContractionType","ContractionType_Options","SpecificApplication"] if c in results.columns]
    st.dataframe(results[display_cols].head(10))

    # Contraction type request + fallback demo
    st.subheader("Contraction Type Request")
    requested = st.selectbox("Requested Contraction Type", ["Isometric","Isotonic","Eccentric","Ballistic"])
    if not results.empty:
        options_csv = results.iloc[0].get("ContractionType_Options","")
        chosen, note = contraction_fallback(requested, options_csv)
        st.write(f"Assigned: **{chosen}**")
        if note:
            st.info(note + " The OS will explain this substitution to the user.")

    # Assemble a simple plan JSON
    plan = {
        "condition": condition,
        "pain": pain_score,
        "blocks": [{"title": t, "description": d} for (t,d) in blocks],
        "suggested_exercises": results.head(5).to_dict(orient="records")
    }
    st.session_state["plan"] = plan

elif page == "Gateway Tests":
    st.header("Gateway Tests — Match by SpecificApplication")
    assess_tag = st.text_input("Assess Tag (e.g., Assess-Unilateral-Power)", "Assess-")
    matches = pick_by_specific_application(df_lib, assess_tag)
    if matches.empty:
        st.warning("No assessment-tagged items found. Try a broader tag or ensure your library has `Assess-` tags in SpecificApplication.")
    else:
        st.success(f"Found {len(matches)} items with '{assess_tag}'")
        display_cols = [c for c in ["ExerciseID","Name","SpecificApplication","PrimaryGoal","MovementPattern","BodyPartsTargetedPrimary"] if c in matches.columns]
        st.dataframe(matches[display_cols].head(15))

elif page == "Export":
    st.header("Export Current Plan")
    plan = st.session_state.get("plan")
    if not plan:
        st.warning("Build a plan first in the Program Builder.")
    else:
        st.json(plan)
        download_json_button(plan, filename="demo_plan.json", label="Download Demo Plan JSON")

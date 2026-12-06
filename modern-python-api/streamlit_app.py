"""Streamlit frontend for the QuickLoan Express FastAPI service.

Run:  streamlit run streamlit_app.py
Requires the API running (default http://localhost:8001 — change in sidebar).
"""

import streamlit as st
import pandas as pd
import requests

st.set_page_config(page_title="QuickLoan Express", page_icon="🏦", layout="wide")

API = st.sidebar.text_input("API base URL", "http://localhost:8001").rstrip("/")


def api_get(path):
    r = requests.get(f"{API}{path}", timeout=10)
    r.raise_for_status()
    return r.json()


def api_post(path, payload):
    r = requests.post(f"{API}{path}", json=payload, timeout=10)
    return r


def load_loans():
    try:
        return api_get("/loans")
    except requests.RequestException as e:
        st.error(f"Cannot reach API at {API}: {e}")
        st.stop()


st.title("QuickLoan Express")
st.caption("Modern FastAPI + SQLite port — Streamlit demo UI")

# ---------------------------------------------------------------- dashboard
tab_dash, tab_apply, tab_lookup, tab_pay = st.tabs(
    ["Dashboard", "Apply for loan", "Loan status", "Record payment"]
)

with tab_dash:
    loans = load_loans()
    df = pd.DataFrame(loans)

    active = df[df["status"] == "active"] if not df.empty else pd.DataFrame()
    c1, c2, c3 = st.columns(3)
    c1.metric("Total loans", len(df))
    c2.metric("Active loans", len(active))
    c3.metric("Outstanding (₹)", f"{active['outstanding'].sum():,.0f}" if not active.empty else 0)

    if not df.empty:
        show = df[[
            "id", "name", "phone", "principal", "rate", "tenure_months",
            "emi", "outstanding", "status", "due_date", "days_late", "late_fee",
        ]].rename(columns={
            "id": "Loan ID", "name": "Customer", "phone": "Phone",
            "principal": "Principal", "rate": "Rate %", "tenure_months": "Months",
            "emi": "EMI", "outstanding": "Outstanding", "status": "Status",
            "due_date": "Due date", "days_late": "Days late", "late_fee": "Late fee",
        })
        st.dataframe(show, use_container_width=True, hide_index=True)
    else:
        st.info("No loans yet — apply for one in the next tab.")

# ------------------------------------------------------------------- apply
with tab_apply:
    st.subheader("New loan application")
    with st.form("apply_form"):
        name = st.text_input("Full name")
        phone = st.text_input("Phone", placeholder="10+ digits")
        pan = st.text_input("PAN", placeholder="10 characters", max_chars=10)
        col_a, col_b = st.columns(2)
        amount = col_a.number_input("Amount (₹)", min_value=5000, max_value=500000,
                                     value=25000, step=1000)
        months = col_b.slider("Tenure (months)", min_value=3, max_value=60, value=12)
        submitted = st.form_submit_button("Apply")

    if submitted:
        payload = {"name": name, "phone": phone, "pan": pan,
                   "amount": amount, "months": months}
        r = api_post("/loans", payload)
        if r.status_code == 201:
            j = r.json()
            st.success(
                f"Loan **#{j['loan_id']}** created — EMI ₹{j['emi']:,.2f}/mo "
                f"@ {j['rate']}%, total ₹{j['total']:,.2f}, due {j['due_date']}"
            )
            st.rerun()
        else:
            st.error(f"{r.status_code}: {r.json().get('detail', r.text)}")

# ------------------------------------------------------------------ lookup
with tab_lookup:
    st.subheader("Loan status lookup")
    loan_id = st.number_input("Loan ID", min_value=1, value=1, step=1)
    if st.button("Fetch"):
        try:
            j = api_get(f"/loans/{int(loan_id)}")
        except requests.HTTPError as e:
            st.error(str(e))
        else:
            c1, c2, c3, c4 = st.columns(4)
            c1.metric("EMI", f"₹{j['emi']:,.2f}")
            c2.metric("Outstanding", f"₹{j['outstanding']:,.2f}")
            c3.metric("Days late", j["days_late"])
            c4.metric("Late fee", f"₹{j['late_fee']:,.2f}")
            st.json({k: v for k, v in j.items() if k != "customer"} | {"customer": j["customer"]})

# -------------------------------------------------------------------- pay
with tab_pay:
    st.subheader("Record a payment")
    with st.form("pay_form"):
        p_loan = st.number_input("Loan ID", min_value=1, value=1, step=1, key="pay_loan")
        p_amt = st.number_input("Amount (₹)", min_value=0.01, value=1000.0, step=100.0)
        if st.form_submit_button("Pay"):
            r = api_post(f"/loans/{int(p_loan)}/payments", {"amount": p_amt})
            if r.status_code == 200:
                j = r.json()
                st.success(f"Payment recorded — outstanding ₹{j['outstanding']:,.2f}, status: {j['status']}")
                st.rerun()
            else:
                st.error(f"{r.status_code}: {r.json().get('detail', r.text)}")

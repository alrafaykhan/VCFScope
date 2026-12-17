"""Interactive sample review and encrypted case library."""
from __future__ import annotations

import getpass
import json
import os
from datetime import datetime, timezone

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from . import analysis, cases, report


def authenticate():
    if "VCFSCOPE_ROLES" not in os.environ:
        if st.get_option("server.address") not in ("localhost", "127.0.0.1", "::1"):
            st.error("Use vcfscope app for a local session or configure shared access. See REVIEW.md.")
            st.stop()
        return cases.User(getpass.getuser(), "admin")
    if not getattr(st.user, "is_logged_in", False):
        st.info("Sign in with your laboratory account to use VCFScope.")
        if st.button("Sign in"):
            st.login()
        st.stop()
    if st.button("Sign out"):
        st.session_state.clear()
        st.logout()
        st.stop()
    try:
        user = cases.identity(st.user.get("sub", ""), os.environ["VCFSCOPE_ROLES"])
    except (ValueError, PermissionError):
        st.error("Your identity has no configured role. Contact your laboratory administrator.")
        st.stop()
    st.caption(f"Shared workspace · {user.role}")
    return user


def dashboard(rows):
    if not rows:
        return
    with st.expander("Quality overview by chromosome", icon=":material/bar_chart:"):
        counts = {}
        levels = ("Good", "Check", "Poor")
        for r in rows:
            counts.setdefault(r.variant.chrom, dict.fromkeys(levels, 0))[r.rating.level] += 1
        ordered = sorted(counts, key=lambda c: (0, int(c)) if c.isdigit() else (1, c))
        fig = go.Figure()
        for level, colour in zip(levels, ("#0d9488", "#e7a330", "#dc5266")):
            fig.add_bar(x=["chr" + c for c in ordered], y=[counts[c][level] for c in ordered], name=level,
                        marker_color=colour, hovertemplate="%{x} · %{y:,}<extra>%{fullData.name}</extra>")
        fig.update_layout(barmode="stack", height=300, margin=dict(t=10, l=5, r=5, b=10),
                          legend=dict(orientation="h"), yaxis_title="Variants", hovermode="x unified")
        st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})
        st.caption("All variants in scope. Select a legend item to hide or restore a quality level.")


def compare(v, rows, sample):
    if len(v.samples) < 2:
        return
    with st.expander("Compare samples side by side", icon=":material/compare_arrows:"):
        choices = [s for i, s in enumerate(v.samples) if i != sample]
        other = st.selectbox("Compare with", choices)
        index = v.samples.index(other)
        different = st.checkbox("Only different genotypes", value=True)
        comparison = []
        for r in rows:
            b = r.variant.calls[index]
            if different and r.call.called and b.called and sorted(r.call.alleles) == sorted(b.alleles):
                continue
            comparison.append({"Variant": r.genomic, "Gene": r.gene,
                               "Selected · " + v.samples[sample]: f"{r.call.zygosity} ({r.call.gt_text})",
                               "Compared · " + other: f"{b.zygosity} ({b.gt_text})",
                               "Selected depth": r.call.dp, "Compared depth": b.dp})
            if len(comparison) == 5000:
                break
        st.caption("First 5,000 matching variants carried by the selected sample. Missing genotypes stay visible. "
                   "Comparison ignores phase and does not change reports.")
        if comparison:
            st.dataframe(pd.DataFrame(comparison), hide_index=True, width="stretch")
        else:
            st.info("No matches in this selection.")


def editor(row, user, namespace, save):
    previous = row.review
    if user.role == "viewer":
        if previous:
            st.json(previous)
        return
    choices = ["Unclassified", *analysis.ACMG_CLASSES]
    with st.expander("Bookmark and review", icon=":material/bookmark:"):
        with st.form(f"review_{namespace}_{row.variant.key}"):
            bookmark = st.checkbox("Bookmark variant", previous.get("bookmarked", False))
            choice = st.selectbox("Manual classification", choices,
                                  index=choices.index(previous.get("classification", choices[0])))
            evidence = st.text_area("Evidence and references", previous.get("evidence", ""), max_chars=4000)
            notes = st.text_area("Reviewer notes", previous.get("notes", ""), max_chars=4000)
            st.caption("Manual review is recorded separately from automated results. Enter evidence for a classification.")
            if st.form_submit_button("Save review"):
                if choice != choices[0] and not evidence.strip():
                    st.error("Add supporting evidence before saving this classification.")
                    return
                save(dict(bookmarked=bookmark, classification=choice, notes=notes.strip(), evidence=evidence.strip(),
                          author=user.name, time=datetime.now(timezone.utc).isoformat(timespec="seconds")))
                st.rerun()


def save_case(info, result, shown):
    user = st.session_state["account"]
    if user.role == "viewer":
        return
    with st.expander("Save a case for later review", icon=":material/folder:"):
        label = st.text_input("Case reference", max_chars=100)
        patient = st.text_input("Patient reference (optional)", max_chars=100)
        st.caption("Saves an encrypted snapshot of the filtered rows, report fields, QC and known-variant results "
                   "on this host. No raw VCF is stored. Open Cases to continue reviewing.")
        if st.button("Save case", disabled=not label.strip() or not shown):
            cases.save(user, label, patient, info, shown, result["qc"], result["known"])
            st.success("Case saved. Open Cases to review it.")


def library():
    user = st.session_state["account"]
    st.subheader("Cases")
    records = cases.listing(user)
    if cases.UNREADABLE:
        st.warning(f"{len(cases.UNREADABLE)} saved case(s) cannot be decrypted and are not shown. Check that the "
                   "key matches the one used when they were saved (see REVIEW.md).")
    if not records:
        st.info("Save a case from Report and downloads after an analysis.")
        return
    query = st.text_input("Search cases by patient, sample or case reference").casefold().strip()
    matches = [key for key, item in records.items() if query in " ".join(
        [item["case"], item["patient"], item["sample"]]).casefold()]
    if not matches:
        st.info("No matching cases.")
        return

    def label(key):
        rec = records[key]
        return f"{rec['case']} · {rec['sample']} · {rec['saved']} · {key[:6]}"

    uid = st.selectbox("Open case", matches, format_func=label, key="opened_case")
    data, events = cases.open_case(user, uid)
    info, rows, qc, known = cases.restore(data)
    status = "Open"
    changes = {}
    for event in events:
        if "status" in event:
            status = event["status"]
        else:
            changes[event["variant"]] = event["review"]
    for row in rows:
        row.review = changes.get(row.variant.key, row.review)
    rev = events[-1]["revision"]
    rec = records[uid]
    st.text(f"Patient reference: {rec['patient'] or '—'}  ·  {info.build}  ·  {len(rows):,} variants  ·  "
            f"Revision {rev}  ·  {status}")
    st.caption(f"Snapshot from {rec['saved']} · source {rec['source']}. Original filters and QC are preserved.")
    if user.role != "viewer":
        col, action = st.columns([3, 1], vertical_alignment="bottom")
        new = col.selectbox("Case status", cases.STATES, index=cases.STATES.index(status), key=f"status_{uid}_{rev}")
        if action.button("Update status", disabled=new == status):
            cases.update(user, uid, rev, status=new)
            st.rerun()
    review_tab, log, output = st.tabs(["Review", "Revision history", "Export case"])
    with review_tab:
        only = st.checkbox("Show bookmarks only", key=f"marks_{uid}")
        search = st.text_input("Find a saved variant", key=f"find_{uid}")
        subset = analysis.apply(rows, analysis.Filters(pass_only=False, search=search.strip(), bookmarked=only))
        if subset:
            selected = st.selectbox("Variant", range(len(subset)), format_func=lambda i: (
                f"{subset[i].gene} {subset[i].genomic} · {subset[i].call.zygosity}"))
            row = subset[selected]
            st.text(f"{row.name} · {row.rating.level} · {row.a.source or 'Unannotated'}")
            st.caption("Automated ACMG: " + (row.a.acmg_label or "Unavailable"))
            editor(row, user, f"{uid}_{rev}", lambda entry: cases.update(
                user, uid, rev, variant=row.variant.key, review=entry))
            with st.expander("Saved variant fields"):
                st.json(row.to_dict())
        else:
            st.info("No variants match these filters.")
    with log:
        st.caption("Revision 1 captures the saved snapshot. Each subsequent edit adds a revision.")
        initial = [{"variant": row["variant"]["line"], **row["review"]} for row in data["rows"] if row["review"]]
        if initial:
            st.json({"Original reviews by VCF line": initial}, expanded=False)
        for event in reversed(events):
            st.json(event, expanded=False)
    with output:
        st.caption("Exports include the entire saved selection with current reviews, regardless of search.")
        if st.button("Prepare case exports"):
            info.annotation_note += f" Snapshot {uid[:6]}, original source {rec['source']}, revision {rev} ({status})."
            info.generated_at = datetime.now().astimezone().isoformat(timespec="seconds")
            st.download_button("Reviewed PDF", report.pdf_report(rows, info, qc, known), "reviewed.pdf", "application/pdf")
            document = json.loads(report.to_json(rows, info, qc, known))
            document.update(case=rec, revisions=events)
            st.download_button("JSON with revisions", json.dumps(document, indent=2), "reviewed.json", "application/json")
    if user.role == "admin":
        with st.expander("Delete case"):
            confirmed = st.checkbox("Permanently delete this case and all revisions", key=f"confirm_{uid}")
            if st.button("Delete case", disabled=not confirmed):
                cases.remove(user, uid)
                st.rerun()

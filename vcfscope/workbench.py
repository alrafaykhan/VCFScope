"""Session-only review tools for the variant tables."""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
from hashlib import sha256

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from . import variant_table


def recent(filters, prefix):
    state = st.session_state
    key = prefix + "recent_filters"
    preset = state[prefix + "preset"]
    names = [prefix + "variant_search", prefix + "preset"]
    if not prefix:
        names.append("f_bookmarks")
    names.extend(k for k in state if k.startswith(prefix + "f_") and k.endswith("_" + str(preset)))
    snapshot = deepcopy({name: state[name] for name in names})
    previous = [(desc, data) for desc, data in state.get(key, []) if data != snapshot][:9]
    state[key] = [(str(preset or "All variants") + " · " + " · ".join(filters.describe()), snapshot), *previous]
    with st.expander("Recent searches and filters", icon=":material/history:"):
        st.caption("Analysis filters for this session only. Column filters are separate.")
        choices = {f"{i}. {desc}": data for i, (desc, data) in enumerate(previous, 1)}
        pick = st.selectbox("Earlier filter sets", list(choices), key=prefix + "recent_pick",
                            disabled=not choices)
        a, b, c, d = st.columns(4)
        a.button("Restore filters", key=prefix + "recent_restore", disabled=not choices,
                 on_click=state.update, args=(choices.get(pick, {}),))
        b.button("Previous filters", key=prefix + "recent_previous", disabled=not choices,
                 on_click=state.update, args=(previous[0][1] if previous else {},), shortcut="Alt+P")
        c.button("Clear search", key=prefix + "clear_search", on_click=state.update,
                 args=({prefix + "variant_search": ""},), shortcut="Alt+K")
        d.button("Clear history", key=prefix + "recent_clear", on_click=state.pop, args=(key, None))


def excel_columns(rows, prefix=""):
    if not rows:
        return None
    with st.expander("Customize Excel", icon=":material/table_view:"):
        st.caption("Choose columns for the Variants sheet. All analysis rows and supporting sheets are retained.")
        if not st.checkbox("Choose Excel fields", key=prefix + "excel_custom"):
            return None
        fixed = (["sample", "file"] if prefix else []) + ["chrom", "pos", "ref", "alt"]
        options = list(dict.fromkeys(k for r in rows for k in r.to_dict() if k not in fixed))
        st.caption("Always included · " + ", ".join(fixed))
        defaults = ["gene", "hgvs_c", "hgvs_p", "zygosity", "depth", "call_quality", "clinvar", "acmg"]
        chosen = st.multiselect("Additional Excel fields", options, default=defaults, key=prefix + "excel_fields")
        return fixed + chosen


def apply_bulk(rows, user, action, note=""):
    user.require("reviewer")
    note = note.strip()
    if action not in ("Bookmark", "Remove bookmark", "Append note"):
        raise ValueError("Unknown review action.")
    if action == "Append note" and not note:
        raise ValueError("Enter a note before applying it.")
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    updates = []
    for row in rows:
        entry = dict(row.review) if row.review else dict(bookmarked=False, classification="Unclassified",
                                                        notes="", evidence="", author=user.name, time=stamp)
        if action == "Append note":
            line = f"[{stamp} · {user.name}] {note}"
            entry["notes"] = "\n".join(filter(None, (entry.get("notes"), line)))
            if len(entry["notes"]) > 4000:
                raise ValueError("A combined note exceeds 4,000 characters. No variants changed.")
        else:
            if entry["bookmarked"] == (action == "Bookmark"):
                continue
            entry["bookmarked"] = action == "Bookmark"
        updates.append((row, entry))
    for row, entry in updates:
        row.review = entry
    return len(updates)


def compare(items, prefix):
    batch = bool(prefix)
    rows = [item[1] for item in items] if batch else items
    labels = [f"{i + 1}. " + (f"{items[i][0].label} · {items[i][0].file} · " if batch else "")
              + f"{r.gene} {r.genomic}" for i, r in enumerate(rows)]
    with st.expander("Compare variants" if batch else "Compare variants and bulk review",
                     icon=":material/compare_arrows:"):
        st.caption("Choose variants from this page. Changing pages or the result order clears the selection.")
        identity = sha256(repr([(id(r), label) for r, label in zip(rows, labels)]).encode()).hexdigest()
        if st.session_state.get(prefix + "compare_page") != identity:
            st.session_state[prefix + "compare_page"] = identity
            st.session_state.pop(prefix + "compare_rows", None)
        picked = st.multiselect("Variants to compare or review" if not batch else "Variants to compare",
                                labels, key=prefix + "compare_rows", max_selections=4 if batch else 100)
        if not picked:
            return
        indices = [labels.index(label) for label in picked]
        if len(indices) >= 2:
            fields = (["Sample", "File", "Build"] if batch else []) + [
                "Gene", "Variant", "Position", "GT", "Depth", "Alt reads", "Allele fraction", "GQ",
                "Call quality", "Quality notes", "Effect", "gnomAD AF", "ClinVar", "ACMG (automated)"]
            if not batch:
                fields.extend(["Fits", "Manual classification", "Reviewer notes"])
            if len(indices) > 4:
                st.caption("Comparison shows the first four. Bulk actions apply to the entire selection.")
            table = {"Field": fields}
            for i in indices[:4]:
                data = variant_table.record(items[i], batch)
                table[f"Row {i + 1}"] = [str(data[f]) if data[f] not in (None, "") else "—" for f in fields]
            st.dataframe(pd.DataFrame(table), hide_index=True, width="stretch",
                         column_config={"Field": st.column_config.TextColumn(pinned=True)})
        user = st.session_state["account"]
        if batch or user.role == "viewer":
            return
        with st.form("bulk_review_" + identity, clear_on_submit=True):
            action = st.radio("Bulk action", ["Bookmark", "Remove bookmark", "Append note"], horizontal=True)
            note = st.text_area("Note for Append note", max_chars=4000)
            if st.form_submit_button(f"Apply to {len(indices)} selected"):
                try:
                    changed = apply_bulk([rows[i] for i in indices], user, action, note)
                except ValueError as exc:
                    st.error(str(exc))
                else:
                    st.session_state["bulk_notice"] = f"Updated {changed} of {len(indices)} selected variants."
                    st.rerun()


def charts(items, prefix):
    if not items:
        return
    key = prefix + "show_charts"
    if st.button("Hide charts" if st.session_state.get(key) else "Explore charts",
                 key=prefix + "toggle_charts", shortcut="Alt+G", icon=":material/monitoring:"):
        st.session_state[key] = not st.session_state.get(key, False)
        st.rerun()
    if not st.session_state.get(key):
        return
    rows = [item[1] for item in items] if prefix else items
    with st.container(border=True):
        a, b = st.columns(2)
        mode = b.radio("Chart", ["Distribution", "Against depth"], horizontal=True, key=prefix + "chart")
        metrics = ["Allele fraction", "GQ", "QUAL"]
        if mode == "Distribution":
            metrics.append("Depth")
        metric = a.selectbox("Measure", metrics, key=prefix + "metric_" + mode)
        fig = go.Figure()
        count = 0
        for level, color in (("Good", "#0d9488"), ("Check", "#e7a330"), ("Poor", "#dc5266")):
            group = []
            for row in rows:
                if row.rating.level != level:
                    continue
                value = {"Allele fraction": row.call.allele_fraction, "Depth": row.call.dp,
                         "GQ": row.call.gq, "QUAL": row.variant.qual}[metric]
                if value is not None and (mode == "Distribution" or row.call.dp is not None):
                    group.append((value, row))
            if not group:
                continue
            count += len(group)
            if mode == "Distribution":
                fig.add_histogram(x=[v for v, _ in group], marker_color=color, name=level, nbinsx=40)
            else:
                fig.add_scattergl(x=[r.call.dp for _, r in group], y=[v for v, _ in group],
                                  text=[r.genomic for _, r in group], mode="markers", name=level,
                                  marker=dict(color=color, opacity=0.7, size=7))
        st.caption(f"{count:,} of {len(rows):,} matching table rows with measurements across all pages. "
                   "Use the legend to isolate quality groups. Zoom or hover for detail.")
        if count:
            fig.update_layout(barmode="stack", height=340, margin=dict(t=10, b=20),
                              xaxis_title=metric if mode == "Distribution" else "Depth",
                              yaxis_title="Variants" if mode == "Distribution" else metric)
            st.plotly_chart(fig, width="stretch", key=prefix + "explore_chart")

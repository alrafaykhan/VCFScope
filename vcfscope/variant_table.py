"""Column choices affect the on-screen table only. Full exports use the analysis filters."""
from __future__ import annotations

import hashlib
import json
import os
from operator import is_
from uuid import uuid4

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from .analysis import Row, sort_key
from .labsettings import home_dir
from .links import links

PAGE_ROWS = 250_000   # an exome on one page; only a larger table is divided into pages

LINKS = {"ClinVar search": "ClinVar", "gnomAD link": "gnomAD", "PubMed": "PubMed"}
NUMERIC = {"Depth", "Ref reads", "Alt reads", "Allele fraction", "GQ", "QUAL", "gnomAD AF",
           "gnomAD homozygotes", "Highest AF", "REVEL", "SpliceAI", "BayesDel", "PhyloP", "Mother depth", "Father depth", "Mother GQ", "Father GQ"}
FLAGS = {"Good": "🟢", "Check": "🟠", "Poor": "🔴"}



def layouts(relatives, batch=False):
    views = {
        "Overview": ["Zygosity", "Call quality", "Effect", "gnomAD AF", "ClinVar", "ACMG (automated)",
                     "REVEL", "SpliceAI", "AlphaMissense", "Reads (alt/total)", "Quality notes", "Position"],
        "Read quality": ["Position", "GT", "Zygosity", "Call quality", "Depth", "Ref reads", "Alt reads",
                         "Allele fraction", "GQ", "QUAL", "FILTER", "Quality notes"],
        "Annotation": ["Position", "Variant ID", "dbSNP", "Transcript", "Exon", "Effect", "Impact",
                       "gnomAD AF", "Highest AF", "Highest AF in", "gnomAD homozygotes", "ClinVar", "ClinVar review", "Condition",
                       "ACMG (automated)", "ACMG criteria", "REVEL", "SpliceAI", "AlphaMissense", "BayesDel", "PhyloP", "Source", *LINKS],
    }
    if relatives:
        views["Overview"].append("Fits")
        views["Family"] = ["Fits", "Zygosity", "GT", "Depth", "GQ"]
        for relative in relatives:
            views["Family"].extend(f"{relative.title()} {field}" for field in ("call", "depth", "GQ"))
    if not batch:
        views["Review"] = ["Bookmark", "Manual classification", "ACMG (automated)", "ClinVar", "Call quality",
                           "Evidence", "Reviewer notes", "Reviewer", "Reviewed at"]
    else:
        for columns in views.values():
            columns.extend(["Build", "File"])
    return views


def values(row: Row):
    v, c, a, review = row.variant, row.call, row.a, row.review
    item = {
        "Gene": row.gene, "Variant": f"{a.hgvs_c} {a.hgvs_p}".strip() if a.hgvs_c else row.genomic,
        "Position": f"chr{v.chrom}:{v.pos}", "Variant ID": v.id if v.id != "." else "",
        "GT": c.gt_text, "Zygosity": c.zygosity, "Call quality": row.rating.level,
        "Reads (alt/total)": f"{c.alt_reads if c.alt_reads is not None else '–'}/{c.dp if c.dp is not None else '–'}",
        "Depth": c.dp, "Ref reads": c.ref_reads, "Alt reads": c.alt_reads, "Allele fraction": c.allele_fraction,
        "GQ": c.gq, "QUAL": v.qual, "FILTER": ";".join(v.filters) or ".",
        "Quality notes": "; ".join(row.rating.notes), "Fits": ", ".join(row.inheritance),
        "Effect": a.effect, "Impact": a.impact, "dbSNP": a.dbsnp, "Transcript": a.transcript, "Exon": a.exon,
        "gnomAD AF": a.gnomad_af, "gnomAD homozygotes": a.gnomad_hom, "ClinVar": a.clinvar,
        "ClinVar review": a.clinvar_review, "Condition": a.clinvar_disease, "ACMG (automated)": a.acmg_label,
        "ACMG criteria": a.acmg_criteria, "REVEL": a.revel, "SpliceAI": a.spliceai,
        "AlphaMissense": a.alphamissense, "BayesDel": a.bayesdel, "PhyloP": a.phylop,
        "Highest AF": a.gnomad_max_af, "Highest AF in": a.gnomad_max_pop, "Source": a.source,
        "Bookmark": "★" if review.get("bookmarked") else "", "Manual classification": review.get("classification"),
        "Evidence": review.get("evidence"), "Reviewer notes": review.get("notes"),
        "Reviewer": review.get("author"), "Reviewed at": review.get("time"),
    }
    for name, call in row.family.items():
        item[f"{name.title()} call"] = f"{call.zygosity} ({call.gt_text})"
        item[f"{name.title()} depth"] = call.dp
        item[f"{name.title()} GQ"] = call.gq
    return item


def flag(value):
    """Preserve the source label and avoid treating mixed assertions as pathogenic."""
    if not value:
        return value
    label = value.lower().replace("_", " ").split(" (")[0]
    terms = {part.strip() for part in label.split("/")}
    if terms <= {"pathogenic", "likely pathogenic"}:
        dot = "🔴"
    elif terms <= {"benign", "likely benign"}:
        dot = "🟢"
    elif "uncertain" in label or "conflict" in label or label == "vus":
        dot = "🟠"
    else:
        return value
    return f"{dot} {value}"


def layout_path(user, prefix, view, slot):
    identity = ("shared" if "VCFSCOPE_ROLES" in os.environ else "local", user, prefix, view, slot)
    return home_dir() / "layouts" / (hashlib.sha256(json.dumps(identity).encode()).hexdigest() + ".json")


def save_layout(path, columns):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix("." + uuid4().hex)
    try:
        tmp.write_text(json.dumps(columns), encoding="utf-8")
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def layout_controls(prefix, view, key, chosen, options):
    slot, save, load, remove = st.columns(4, vertical_alignment="bottom")
    number = slot.selectbox("Saved layout", [1, 2, 3], key=prefix + "layout_slot")
    path = layout_path(st.session_state["account"].name, prefix, view, number)
    try:
        if save.button("Save layout", key=prefix + "layout_save"):
            save_layout(path, chosen)
            st.success(f"Saved {view} layout {number}.")
        exists = path.is_file()
        if exists:
            saved = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(saved, list) or not all(isinstance(c, str) for c in saved):
                raise ValueError
            available = list(dict.fromkeys(c for c in saved if c in options))
            if available != saved:
                st.caption("Unavailable columns will be skipped.")
        else:
            available = []
        load.button("Load layout", disabled=not exists, key=prefix + "layout_load",
                    on_click=st.session_state.update, args=({key: available},))
        if remove.button("Delete layout", disabled=not exists, key=prefix + "layout_delete"):
            path.unlink(missing_ok=True)
            st.rerun()
    except (OSError, ValueError):
        st.warning("Cannot read or write this layout. Check storage permissions or save it again.")


def record(item, batch):
    if not batch:
        return values(item)
    sample, row = item
    return dict(values(row), Sample=sample.label, Build=sample.vcf.build, File=sample.file)


def matches(value, rule):
    operation, target = rule
    missing = value is None or value == ""
    if operation == "Missing":
        return missing
    if missing:
        return False
    if operation == "Range":
        low, high = target
        return (low is None or value >= low) and (high is None or value <= high)
    text = str(value).casefold()
    return text == target.casefold() if operation == "Equals" else target.casefold() in text


def narrow(items, batch, rules, order, descending):
    if not rules and not order:
        return items
    found, missing = [], []
    for item in items:
        data = record(item, batch)
        if not all(matches(data.get(name), rule) for name, rule in rules.items()):
            continue
        value = data.get(order)
        if value is None or value == "":
            missing.append(item)
            continue
        if order == "Position":
            value = sort_key(item[1] if batch else item)[-2:]
        elif isinstance(value, str):
            value = value.casefold()
        found.append((value, item))
    found.sort(key=lambda pair: pair[0], reverse=descending)
    return [item for _, item in found] + missing


def refine(items, prefix=""):
    # Streamlit drops widget state when a zero-match search hides the table.
    for name in list(st.session_state):
        if name in (prefix + "column_view", prefix + "layout_slot") or name.startswith(prefix + "columns_"):
            st.session_state[name] = st.session_state[name]
    if not items:
        return items, None
    batch = bool(prefix)
    views = layouts((items[0][1] if batch else items[0]).family, batch)
    options = (["Sample"] if batch else []) + ["Gene", "Variant"]
    options.extend(dict.fromkeys(c for group in views.values() for c in group if c not in LINKS))
    key = prefix + "grid_"
    rules = {}
    with st.expander("Filter and sort columns"):
        st.caption("Applies across all pages of this table only. Reports, downloads and case selection use the analysis filters.")
        left, mid, right = st.columns([2, 1, 1], vertical_alignment="bottom")
        fields = left.multiselect("Filter columns", options, key=key + "fields")
        order = mid.selectbox("Sort by", options, index=None, placeholder="Analysis order", key=key + "order")
        descending = right.checkbox("Descending", key=key + "desc")
        for field in fields:
            numeric = field in NUMERIC
            a, b, c = st.columns(3)
            choices = ["Range", "Missing"] if numeric else ["Contains", "Equals", "Missing"]
            op = a.selectbox(field, choices, key=key + field)
            if op == "Missing":
                rules[field] = (op, None)
            elif numeric:
                low = b.number_input(field + " minimum", value=None, format="%g", key=key + field + "_min")
                high = c.number_input(field + " maximum", value=None, format="%g", key=key + field + "_max")
                if field in ("Allele fraction", "gnomAD AF"):
                    st.caption("Enter fractions from 0 to 1. For 50% enter 0.5.")
                if low is not None or high is not None:
                    rules[field] = (op, (low, high))
            else:
                text = b.text_input(field + " value", key=key + field + "_text").strip()
                if text:
                    rules[field] = (op, text)
        st.button("Clear column filters and sort", key=key + "clear", on_click=st.session_state.update,
                  args=({key + "fields": [], key + "order": None, key + "desc": False},))
    result = narrow(items, batch, rules, order, descending)
    if rules or order:
        st.caption(f"Table only · {len(result):,} of {len(items):,} rows · downloads unchanged")
    return result, (rules, order, descending)


def _frame(rows, columns, chosen, build, samples):
    batch = samples is not None
    data = []
    for i, row in enumerate(rows):
        item = record((samples[i], row) if batch else row, batch)
        item["Call quality"] = FLAGS[row.rating.level] + " " + row.rating.level
        item["ClinVar"], item["ACMG (automated)"] = row.a.clinvar_text, row.a.acmg_text   # never an empty cell
        for name in ("ClinVar", "ACMG (automated)", "Manual classification"):
            item[name] = flag(item[name])
        if any(name in chosen for name in LINKS):
            urls = links(row.variant, item.get("Build", build), row.gene, row.a.hgvs_c, row.a.transcript)
            item.update({name: urls[label] for name, label in LINKS.items()})
        data.append([item.get(name) for name in columns])
    return pd.DataFrame(data, columns=columns)


def display(rows, page, build=None, samples=None):
    batch = samples is not None
    prefix = "batch_" if batch else ""
    views = layouts(rows[0].family, batch)
    options = list(dict.fromkeys(column for columns in views.values() for column in columns))
    left, right = st.columns([1, 2], vertical_alignment="bottom")
    view_key = prefix + "column_view"
    if view_key in st.session_state and st.session_state[view_key] not in views:
        st.session_state[view_key] = "Overview"
    view = left.selectbox("Table view", list(views), key=view_key)
    key = prefix + "columns_" + view
    with right.expander("Choose columns"):
        st.button("Restore defaults", key=prefix + "restore_columns",
                  on_click=st.session_state.update, args=({key: views[view]},))
        if key in st.session_state and not set(st.session_state[key]).issubset(options):
            st.session_state.pop(key)
        if key not in st.session_state:
            st.session_state[key] = views[view]
        chosen = st.multiselect("Visible columns", options, key=key)
        layout_controls(prefix, view, key, chosen, options)
        st.caption("Gene and variant stay visible. Column choices do not change filters or report contents.")
    columns = (["Sample"] if batch else []) + ["Gene", "Variant"] + chosen
    # Every click reruns the page: a table of an exome is built once and kept until its rows or columns change.
    state = (columns, build, [(i, repr(row.review)) for i, row in enumerate(rows) if row.review])
    kept = st.session_state.get(prefix + "table_kept")
    rows = list(rows)
    if kept and kept[0] == state and len(kept[1]) == len(rows) and all(map(is_, kept[1], rows)):
        frame = kept[2]
    else:
        frame = _frame(rows, columns, chosen, build, samples)
        st.session_state[prefix + "table_kept"] = (state, rows, frame)
    if any(name in chosen for name in LINKS):
        st.caption("Opening an external link shares the query with the selected site.")
    config = {
        **{name: st.column_config.LinkColumn(display_text=label) for name, label in LINKS.items()},
        "Sample": st.column_config.TextColumn(pinned=True),
        "Gene": st.column_config.TextColumn(pinned=True, width="small"),
        "Variant": st.column_config.TextColumn(width="medium"),
        "gnomAD AF": st.column_config.NumberColumn(format="%.4g", help="Population frequency as a fraction from 0 to 1."),
        "Highest AF": st.column_config.NumberColumn(format="%.4g", help="Highest frequency in any one gnomAD population."),
        "REVEL": st.column_config.NumberColumn(format="%.2f", help="Missense only, 0 to 1. Higher is more likely "
                                               "damaging: ClinGen uses 0.644 and above for PP3, 0.290 and below for BP4."),
        "SpliceAI": st.column_config.NumberColumn(format="%.2f", help="Effect on splicing, 0 to 1. ClinGen uses 0.2 "
                                                  "and above for PP3, 0.1 and below for BP4."),
        "AlphaMissense": st.column_config.TextColumn(help="Prediction for missense variants only."),
        "BayesDel": st.column_config.NumberColumn(format="%.2f", help="Without allele frequency. Higher is more likely damaging."),
        "PhyloP": st.column_config.NumberColumn(format="%.2f", help="Conservation in 100 vertebrates. Higher is more conserved."),
        "Allele fraction": st.column_config.NumberColumn(format="percent", help="Share of reads carrying this ALT."),
        "GT": st.column_config.TextColumn(help="Split genotype. 1 is this ALT, 2 another ALT and . an unknown allele."),
    }
    event = st.dataframe(frame, hide_index=True, width="stretch", height=min(560, 38 + 35 * len(frame)),
                         placeholder="–", on_select="rerun", selection_mode="single-row", key=f"{prefix}variant_table_{page}",
                         column_config={k: v for k, v in config.items() if k in columns})
    rows_now = list(event.selection.rows)
    memory = f"{prefix}variant_table_last"
    if rows_now and rows_now != st.session_state.get(memory):
        st.session_state[f"{prefix}jump_to_details"] = True
    st.session_state[memory] = rows_now
    return rows_now[0] if rows_now else 0


def details_anchor(prefix: str = "") -> None:
    """Mark where the variant details start; after a new row is ticked, scroll the page there."""
    target = f"{prefix}vs-variant-details"
    st.html(f'<div id="{target}" style="scroll-margin-top:4rem"></div>')
    if st.session_state.pop(f"{prefix}jump_to_details", False):
        count = st.session_state[f"{prefix}jump_count"] = st.session_state.get(f"{prefix}jump_count", 0) + 1
        # A hidden frame on the same page; the count makes Streamlit run it again on every new tick.
        components.html(
            "<script>/* %d */(function(){let n=0;const go=()=>{const el=window.parent.document.getElementById('%s');"
            "if(el){el.scrollIntoView({behavior:'smooth',block:'start'});}else if(n++<20){setTimeout(go,100);}};"
            "setTimeout(go,200);})();</script>" % (count, target), height=0)

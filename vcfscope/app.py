"""Browser interface (Streamlit). Start with:  vcfscope app"""

from __future__ import annotations

import time
import os
import sys
import uuid
import sqlite3
from copy import copy
from html import escape
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    __package__ = "vcfscope"

from vcfscope import CONTACT, COPYRIGHT, SOURCE_ID, __version__  # noqa: E402
from vcfscope import analysis, annotate, desktop, family, history, known, labsettings, quality, regions, report  # noqa: E402
from vcfscope import vcf as vcfmod  # noqa: E402
from vcfscope import cases, extras, offline, review, variant_table, workbench  # noqa: E402
from vcfscope.links import links  # noqa: E402

st.set_page_config(page_title="VCFScope", page_icon="🧬", layout="wide")
ICON_PATH = Path(__file__).resolve().parent / "assets" / "icon.svg"

CSS = """
<style>
[data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"], [data-testid="collapsedControl"] {display: none;}
.block-container {padding-top: 1.6rem; max-width: 1320px;}
.ss-hero {display: flex; align-items: center; gap: 18px; padding: 20px 26px; border-radius: 18px;
  background: linear-gradient(120deg, #142a45 0%, #1f3f66 45%, #2f5d8a 100%); color: #ffffff; margin-bottom: 14px;}
.ss-hero img {width: 62px; height: 62px; border-radius: 14px; box-shadow: 0 2px 10px rgba(0,0,0,.25); background: #fff;}
.ss-hero h1 {font-size: 30px; line-height: 1.1; margin: 0; padding: 0; color: #ffffff; letter-spacing: .2px;}
.ss-hero .ss-by {font-size: 13px; font-weight: 400; color: #dce7f2; letter-spacing: 0; margin-left: 6px;}
.ss-hero p {margin: 4px 0 0; font-size: 15px; color: #dce7f2;}
.ss-steps {display: flex; gap: 10px; margin: 0 0 14px; flex-wrap: wrap;}
.ss-step {flex: 1 1 200px; display: flex; align-items: center; gap: 10px; padding: 10px 14px; border-radius: 12px;
  background: #ffffff; border: 1px solid #e2e8f0; color: #64748b; font-size: 14px;}
.ss-step b {display: inline-flex; align-items: center; justify-content: center; width: 26px; height: 26px;
  border-radius: 50%; background: #edf2f8; color: #64748b; font-size: 13px; flex: none;}
.ss-step.done {border-color: #c3d5e8; color: #142a45;}
.ss-step.done b {background: #2f5d8a; color: #ffffff;}
.ss-step.now {border-color: #2f5d8a; box-shadow: 0 0 0 2px rgba(47,93,138,.15); color: #142a45; font-weight: 600;}
.ss-step.now b {background: #ffffff; color: #2f5d8a; border: 2px solid #2f5d8a;}
.ss-card-title {display: flex; align-items: center; gap: 10px; font-size: 18px; font-weight: 650; color: #1e293b; margin: 0 0 2px;}
.ss-card-title b {display: inline-flex; align-items: center; justify-content: center; width: 28px; height: 28px;
  border-radius: 50%; background: #2f5d8a; color: #ffffff; font-size: 14px;}
.ss-hint {color: #64748b; font-size: 14px; margin: 0 0 8px;}
.ss-tiles {display: flex; gap: 12px; flex-wrap: wrap; margin: 4px 0 14px;}
.ss-tile {flex: 1 1 140px; background: #ffffff; border: 1px solid #e2e8f0; border-radius: 14px; padding: 12px 16px;}
.ss-tile .n {font-size: 28px; font-weight: 700; color: #142a45; line-height: 1.1;}
.ss-tile .l {font-size: 13px; color: #64748b;}
.ss-tile.red .n {color: #dc2626;} .ss-tile.amber .n {color: #b45309;}
.ss-variant {background: #ffffff; border: 1px solid #e2e8f0; border-left: 6px solid #2f5d8a; border-radius: 12px;
  padding: 12px 16px; margin: 6px 0 8px;}
.ss-variant.p {border-left-color: #dc2626;} .ss-variant.vus {border-left-color: #d97706;}
.ss-variant .name {font-size: 19px; font-weight: 700; color: #1e293b; font-family: ui-monospace, Menlo, Consolas, monospace;}
.ss-variant .sub {color: #475569; font-size: 14px; margin-top: 2px;}
.ss-chip {display: inline-block; padding: 2px 10px; border-radius: 999px; font-size: 12px; font-weight: 600;
  background: #edf2f8; color: #24496f; margin: 2px 6px 2px 0;}
.ss-chip.het {background: #fef3c7; color: #92400e;} .ss-chip.red {background: #fee2e2; color: #991b1b;}
.ss-chip.grey {background: #f1f5f9; color: #334155;}
.ss-foot {color: #94a3b8; font-size: 12px; margin-top: 26px; text-align: center;}
@media(max-width: 680px) {
  .ss-hero {padding:14px;gap:10px;} .ss-hero h1 {font-size:24px;}
  .ss-hero img {width:46px;height:46px;} .ss-hero .ss-by {display:block;margin:4px 0;}
  .ss-step {flex-basis:135px;padding:7px;font-size:12px;}
  .ss-tile {flex-basis:120px;} .ss-tile .n {font-size:22px;}
}
.ss-variant {overflow-wrap:anywhere;}
/* Selecting a table row reruns the page, which grows for a moment while it is redrawn. With the browser's scroll
   anchoring that pushed the page to its end; keep the scroll position where the user left it. */
[data-testid="stMain"], [data-testid="stMain"] * {overflow-anchor: none !important;}
</style>
"""


def hero() -> None:
    import base64

    st.markdown(CSS, unsafe_allow_html=True)
    if st.context.theme.type == "dark":
        st.markdown("""<style>
        .ss-step,.ss-tile,.ss-variant {background:#1c253a;color:#dbeafe;border-color:#394563}
        .ss-card-title,.ss-tile .n,.ss-variant .name,.ss-step.now {color:#f1f5f9}
        .ss-variant .sub,.ss-hint,.ss-tile .l {color:#b9c9e3}
        .ss-step.now {border-color:#a3c0de}
        .ss-step b,.ss-step.now b,.ss-chip {background:#2b3d55;color:#dce7f2}
        .ss-step.done b {background:#2a527c;color:#fff}
        .ss-chip.red {background:#641e36;color:#fecdd3}
        .ss-chip.het {background:#593612;color:#fde68a}
        .ss-chip.grey {background:#35435d;color:#e2e8f0}
        .ss-variant.p {border-left-color:#fb7185}
        .ss-variant.vus {border-left-color:#fbbf24}
        .ss-foot {color:#b9c9e3}
        .ss-tile.amber .n {color:#fbbf24} .ss-tile.red .n {color:#fb7185}
        </style>""", unsafe_allow_html=True)
    uri = "data:image/svg+xml;base64," + base64.b64encode(ICON_PATH.read_bytes()).decode() if ICON_PATH.is_file() else ""
    image = f'<img src="{uri}" alt="">' if uri else ""
    st.markdown(
        f'<div class="ss-hero">{image}<div><h1>VCFScope <span class="ss-by">by Rafay Khan</span></h1>'
        "<p>Review <b>human</b> variant call files (GRCh37 / GRCh38): quality, annotation, ACMG classification, "
        "family analysis and reports</p>"
        "</div></div>", unsafe_allow_html=True)


def stepper(current: int) -> None:
    labels = ["Add the VCF file", "Choose sample and regions", "Review the variants", "Report"]
    parts = []
    for i, label in enumerate(labels, 1):
        cls = "done" if i < current else ("now" if i == current else "")
        parts.append(f'<div class="ss-step {cls}"><b>{"✓" if i < current else i}</b>{label}</div>')
    st.markdown('<div class="ss-steps">' + "".join(parts) + "</div>", unsafe_allow_html=True)


def card_title(number: int, title: str, hint: str = "") -> None:
    st.markdown(f'<div class="ss-card-title"><b>{number}</b>{title}</div>', unsafe_allow_html=True)
    if hint:
        st.markdown(f'<p class="ss-hint">{hint}</p>', unsafe_allow_html=True)


def tiles(items: list[tuple]) -> None:
    html = "".join(f'<div class="ss-tile {cls}"><div class="n">{n}</div><div class="l">{label}</div></div>'
                   for n, label, cls in items)
    st.markdown(f'<div class="ss-tiles">{html}</div>', unsafe_allow_html=True)


def footer() -> None:
    with st.expander("Terms of use"):
        candidates = [Path.cwd() / "Terms_of_use.txt", Path(__file__).resolve().parent.parent / "Terms_of_use.txt"]
        terms = next((p for p in candidates if p.is_file()), None)
        st.text(terms.read_text(errors="replace") if terms else "Results require interpretation by an expert.")
    st.markdown(
        f'<div class="ss-foot">VCFScope {__version__} · {SOURCE_ID} · Files are processed on the machine running VCFScope. '
        "External links share the selected query with the destination. Results need interpretation "
        f"by a qualified expert<br>Problem or suggestion? Email "
        f'<a href="mailto:{CONTACT}?subject=VCFScope%20{__version__}">{CONTACT}</a> (please do not send patient data)'
        f"<br>{COPYRIGHT}</div>", unsafe_allow_html=True)


# ----------------------------------------------------------------------------- loading


KEEP_ALL_LIMIT = 600_000  # above this many variants (a genome), only the regions chosen are kept in memory
KEEP_BLOCKS = 600_000     # reference blocks of a gVCF kept; with more, they are read again for the known variants
COHORT = 20               # a file with more people than this is read only for the people chosen
MAX_DOWNLOAD_ROWS = 5000   # above this, downloads are prepared only when asked for


def reading_bar(bar, source, text: str):
    """A progress callback for the reader: how much of the file has been read (a genome gVCF has 100 million records)."""
    size = getattr(source, "size", 0)
    last = [0.0]

    def show(records: int) -> None:
        if time.monotonic() - last[0] < 0.5:
            return
        last[0] = time.monotonic()
        done = source.tell() / size if size else records / 5e6
        bar.progress(min(done, 0.99), text=f"{text} {records:,} records")
    return show


def choose_people(source, name: str, key: tuple) -> list | None | bool:
    """For a file with many people, such as a cohort: who to read. None means everyone, False means not chosen yet.
    Reading the genotypes of thousands of people would take hours."""
    if st.session_state.get("people_key") != key:
        try:
            st.session_state["people"] = vcfmod.read_header(source, name).samples
        except vcfmod.VcfError:
            st.session_state["people"] = []     # load_vcf reads the file next and shows the error
        st.session_state["people_key"] = key
        st.session_state.pop("people_chosen", None)
    people = st.session_state["people"]
    if len(people) <= COHORT:
        return None
    with st.form("people_form"):
        st.markdown(f"**This file holds {len(people):,} people.** Choose the person to analyse, and the parents for a "
                    "family analysis. Only the people chosen are read.")
        chosen = st.multiselect("People to read", range(len(people)), format_func=lambda i: people[i],
                                max_selections=COHORT, key="people_picker", placeholder="Type a sample name")
        if st.form_submit_button("Read these people", type="primary") and chosen:
            st.session_state["people_chosen"] = list(chosen)
    return st.session_state.get("people_chosen") or False


def load_vcf(source, name: str, key: tuple) -> vcfmod.VcfFile | None:
    """Read the file once: everything is kept for a panel or an exome; for a genome only the header, the counts
    and the sample QC, and the regions chosen in step 2 are read when "Analyse" is pressed."""
    people = choose_people(source, name, key)
    if people is False:
        return None
    key = (*key, quality.lab_thresholds(), tuple(people or ()))
    if st.session_state.get("cancelled_read") == key:
        if not st.button("Resume reading"):
            st.info("Reading cancelled. Select another file or resume.")
            return None
        st.session_state.pop("cancelled_read")
    if st.session_state.get("vcf_key") != key:
        cancel = st.empty()
        cancel.button("Cancel reading", on_click=st.session_state.update, args=({"cancelled_read": key},))
        bar = st.progress(0.0, text="Reading the VCF…")
        try:
            v = quality.load(source, name, samples=people, max_kept=KEEP_ALL_LIMIT, max_blocks=KEEP_BLOCKS,
                             progress=reading_bar(bar, source, "Reading the VCF…"))
        except vcfmod.VcfError as ex:
            bar.empty()
            st.error(f"This file cannot be read: {ex}")
            return None
        bar.empty()
        cancel.empty()
        if not v.partial:
            annotate.from_file(v)
        reset_filters()
        for k in ("result", "selected", "result_key", "r_sample_id", "r_patient", "r_indication",
                  "single_annotate", "single_ncbi", "single_known", "genome_build"):
            st.session_state.pop(k, None)
        st.session_state["vcf"], st.session_state["vcf_key"], st.session_state["vcf_source"] = v, key, source
        st.session_state["vcf_people"] = people
    return st.session_state["vcf"]


def remove_file() -> None:
    """Forget the file, its results and the choices made for it, so that another one can be added."""
    reset_filters()
    st.session_state["upload_round"] = st.session_state.get("upload_round", 0) + 1  # a new, empty uploader
    for key in ("vcf", "vcf_key", "vcf_source", "result", "result_key", "selected", "example",
                "r_sample_id", "r_patient", "r_indication", "single_known", "single_ncbi", "single_annotate", "table_kept", "people", "people_key",
                "people_chosen", "people_picker", "vcf_people"):
        st.session_state.pop(key, None)


def regions_of(v: vcfmod.VcfFile, panel, known_text: str) -> vcfmod.VcfFile:
    """For a genome: read the file again, keeping only the panel and the known variants."""
    spots, ids = known.targets(known_text.splitlines(), v.build)
    bar = st.progress(0.0, text="Reading the chosen regions…")
    loaded = vcfmod.read(st.session_state["vcf_source"], v.name,
                         keep=lambda c, a, b: panel.contains(c, a, b) or spots.contains(c, a, b), keep_ids=ids,
                         keep_blocks=spots.contains,
                         samples=st.session_state.get("vcf_people"),
                         progress=reading_bar(bar, st.session_state["vcf_source"], "Reading the chosen regions…"))
    bar.empty()
    loaded.qc, loaded.build, loaded.build_reason, loaded.partial = v.qc, v.build, v.build_reason, True
    annotate.from_file(loaded)
    return loaded


def blocks_for_known(v: vcfmod.VcfFile, known_text: str) -> vcfmod.VcfFile:
    """For a large exome gVCF: read the reference blocks at the known variants, which were too many to keep."""
    spots, _ = known.targets(known_text.splitlines(), v.build)
    bar = st.progress(0.0, text="Reading the known positions…")
    source = st.session_state["vcf_source"]
    blocks = vcfmod.read(source, v.name, keep=spots.contains, samples=st.session_state.get("vcf_people"),
                         progress=reading_bar(bar, source, "Reading the known positions…"))
    bar.empty()
    v = copy(v)
    v.ref_blocks = blocks.ref_blocks
    return v


def file_summary(v: vcfmod.VcfFile) -> None:
    n_annot = sum(1 for x in v.variants if x.annotation is not None)
    bits = [f"**{v.records:,}** records", f"**{len(v.samples)}** sample(s)"]
    if v.is_gvcf:
        bits.append("gVCF (reference blocks present)")
    if v.source:
        bits.append(f"caller: {v.source[:40]}")
    if n_annot:
        bits.append(f"{n_annot:,} annotated in the file (VEP/snpEff)")
    st.success(" · ".join(bits))
    if getattr(v, "partial", False):
        st.info("A large file (a genome): the quality figures cover the whole file, and the variants of the gene "
                "panel or BED regions you choose in step 2 are read when you press “Analyse”. This keeps the memory "
                "needed small.", icon=":material/memory:")
    if v.skipped_symbolic:
        st.caption(f"{v.skipped_symbolic:,} structural or symbolic alleles (<DEL>, <DUP>, *) are not analysed.")
    for w in v.warnings[:3]:
        st.caption(w)


# ----------------------------------------------------------------------------- analysis


def cancel_run(key):
    # Streamlit interrupts the script on a widget event at its next progress/UI checkpoint.
    st.session_state.pop(key, None)
    st.session_state["cancel_notice"] = True


def permission_controls(prefix: str, scope: str, known_text: str) -> tuple[bool, bool]:
    """GeneBe annotation is always on; returns (True, whether the NCBI lookups needed are approved)."""
    genebe = True
    needs_ncbi = scope == "Gene panel" or known.needs_ncbi(known_text.splitlines())
    approved = not needs_ncbi or st.checkbox(
        "Allow NCBI to receive gene symbols and transcript HGVS queries for lookup", key=f"{prefix}_ncbi")
    if offline.indexes():
        st.caption("Local annotation index installed. Exact build and allele matches fill unannotated variants.")
    st.caption("Variants are annotated with GeneBe (genes, HGVS, gnomAD, ClinVar, automated ACMG; research use only). "
               "GeneBe receives chromosome, position, REF and ALT of each variant.")
    if not approved:
        st.info("For local analysis use a BED file or the whole file, with coordinates or rs IDs.")
    return genebe, approved


def run_analysis(v, sample, panel, trio, do_annotate, known_text, limit) -> dict:
    # GeneBe mutates variants. Keep the loaded file pristine across builds, samples and offline reruns.
    rows = analysis.build_rows(v, sample, panel=panel)
    if panel is not None:
        rows = [r for r in rows if r.panel_genes]
    note = ""
    if any(r.variant.annotation is not None for r in rows):
        note = "VEP/snpEff annotations loaded from the file."
    if do_annotate or offline.indexes():
        v = copy(v)
        replacements = {}
        for row in rows:
            original = row.variant
            row.variant = copy(original)
            replacements[id(original)] = row.variant
        v.variants = [replacements.get(id(variant), variant) for variant in v.variants]
        hits = offline.apply(replacements.values(), v.build)
        if hits:
            note += f" Local index matched {hits:,} variants."
    if do_annotate:
        candidates = [r.variant for r in rows]
        bar = st.progress(0.0, text="Annotating with GeneBe…")
        try:
            msg = annotate.genebe(candidates, v.build, limit=limit,
                                  progress=lambda d, n: bar.progress(d / max(n, 1), text=f"Annotating {d:,}/{n:,}…"))
            note = "Annotation and automated ACMG classification by GeneBe (genebe.net). " + msg + (" " + note if note else "")
        except annotate.AnnotationError as ex:
            note = f"GeneBe stopped ({ex}). The most important variants were sent first; "\
                   "those left are marked \"Not checked\"."
            st.warning(note)
        bar.empty()
    if not do_annotate:
        note = "GeneBe off. " + (note.strip() or "No annotations for these variants.")
    family_text = ""
    if trio is not None:
        family.annotate(rows, v, trio)
        family_text = ", ".join(f"{k}: {v.samples[i]}" for k, i in trio.relatives(v).items())
    qc = quality.sample_qc(v, sample)
    known_calls = known.genotype(v, sample, known_text.splitlines()) if known_text.strip() else []
    return {"session": uuid.uuid4().hex, "rows": rows, "qc": qc, "note": note, "family": family_text, "known": known_calls, "sample": sample,
            "panel": panel, "trio": trio, "vcf": v, "genebe": do_annotate}


# ----------------------------------------------------------------------------- results


def reset_filters(prefix: str = "") -> None:
    groups = ("f_", "grid_", "recent_", "compare_", "excel_", "variant_table_", "review_page")
    scoped = tuple(prefix + group for group in groups)
    for key in list(st.session_state):
        if key.startswith(scoped) or key in (
                f"{prefix}preset", f"{prefix}variant_search", f"{prefix}large_downloads"):
            st.session_state.pop(key, None)


def filter_controls(has_family: bool, annotated: bool, prefix: str = "") -> analysis.Filters:
    search = st.text_input("Search variants", key=f"{prefix}variant_search",
                           placeholder="Gene, rs ID, chr17:7674220, transcript or HGVS",
                           help="Matches across the full result set. Search also filters reports and downloads.")
    bookmarked = not prefix and st.checkbox("Bookmarked only", key="f_bookmarks")
    options = list(analysis.PRESETS) if annotated else ["All variants", "Needs review"]
    preset = st.segmented_control("Show", options, default="All variants", key=f"{prefix}preset")
    base = analysis.PRESETS.get(preset or "All variants")
    with st.expander("Filters", icon=":material/filter_alt:", expanded=False):
        c1, c2, c3 = st.columns(3)
        pass_only = c1.toggle("Passed the caller's filters only", base.pass_only, key=f"{prefix}f_pass_{preset}")
        levels = c1.multiselect("Call quality", [quality.GOOD, quality.CHECK, quality.POOR],
                                default=base.quality, key=f"{prefix}f_quality_{preset}",
                                help="Good: report as it is. Check: look at the reads first. Poor: confirm (for "
                                     "example by Sanger sequencing) before reporting. The rules are in the lab settings.")
        af_options = {"Any": None, "≤ 5%": 0.05, "≤ 1%": 0.01, "≤ 0.1%": 0.001, "≤ 0.01%": 0.0001}
        default_af = next((k for k, x in af_options.items() if x == base.max_af), "Any")
        af = c2.selectbox("gnomAD allele frequency", list(af_options), index=list(af_options).index(default_af),
                          key=f"{prefix}f_af_{preset}", disabled=not annotated)
        effects = c2.selectbox("Effect", list(analysis.EFFECT_GROUPS), key=f"{prefix}f_eff_{preset}",
                               index=list(analysis.EFFECT_GROUPS).index(base.effects), disabled=not annotated)
        acmg = c3.multiselect("Automated ACMG class", analysis.ACMG_CLASSES, base.acmg, key=f"{prefix}f_acmg_{preset}",
                              disabled=not annotated)
        clin = c3.toggle("Pathogenic/likely pathogenic in ClinVar only", base.clinvar_plp, key=f"{prefix}f_cv_{preset}",
                         disabled=not annotated)
        zyg = c1.multiselect("Zygosity", ["Heterozygous", "Homozygous", "Hemizygous", "Partial call", "No call"],
                             key=f"{prefix}f_zyg_{preset}")
        genes = c2.text_input("Genes (comma-separated)", key=f"{prefix}f_genes_{preset}")
        inh = c3.multiselect("Inheritance (family)", family.PATTERNS + [family.COMPOUND_HET + " (possible)"],
                             key=f"{prefix}f_inh_{preset}", disabled=not has_family)
        keep_plp = st.checkbox("Always keep variants pathogenic/likely pathogenic in ClinVar", base.keep_clinvar_plp,
                               key=f"{prefix}f_keep_{preset}")
        if not annotated:
            st.caption("Frequency, effect and classification filters need annotation (GeneBe or VEP/snpEff).")
    filters = analysis.Filters(bookmarked=bookmarked, search=search.strip(), pass_only=pass_only, quality=levels, hide_poor=base.hide_poor,
                            max_af=af_options[af] if annotated else None, effects=effects if annotated else "All",
                            acmg=acmg if annotated else [], clinvar_plp=annotated and clin, keep_clinvar_plp=keep_plp,
                            genes=regions.parse_gene_list(genes), zygosity=zyg, inheritance=inh if has_family else [])
    workbench.recent(filters, prefix)
    return filters


def _af_text(x):
    return report._af(x)


def review_page(items: list, filters: analysis.Filters, prefix: str = "") -> tuple[list, int]:
    """Keep selection indices local to a page and export the full filtered result."""
    items, grid = variant_table.refine(items, prefix)
    workbench.charts(items, prefix)
    key = f"{prefix}review_page"
    state = (filters, grid)
    if st.session_state.get(key + "_filters") != state:
        st.session_state[key + "_filters"] = state
        st.session_state.pop(key, None)
        for widget in list(st.session_state):
            if widget.startswith(prefix + "variant_table_"):
                st.session_state.pop(widget)
    if len(items) <= variant_table.PAGE_ROWS:
        return items, 1
    pages = (len(items) + variant_table.PAGE_ROWS - 1) // variant_table.PAGE_ROWS
    page = st.number_input(f"Page (1–{pages:,})", 1, pages, key=key)
    start = (page - 1) * variant_table.PAGE_ROWS
    part = items[start:start + variant_table.PAGE_ROWS]
    st.caption(f"Rows {start + 1:,}–{start + len(part):,} of {len(items):,}. Downloads include all pages.")
    return part, page


def chips(r) -> str:
    a, c = r.a, r.call
    out = [f'<span class="ss-chip {"het" if c.zygosity == "Heterozygous" else ""}">{c.zygosity}</span>']
    if a.effect:
        out.append(f'<span class="ss-chip grey">{escape(a.effect)}</span>')
    if a.acmg_class:
        cls = "red" if "pathogenic" in a.acmg_class.lower() and "likely benign" not in a.acmg_class.lower() else "grey"
        out.append(f'<span class="ss-chip {cls}">ACMG: {escape(a.acmg_label)}</span>')
    elif a.not_checked:
        out.append(f'<span class="ss-chip grey">ACMG: {escape(a.not_checked)}</span>')
    if a.clinvar:
        out.append(f'<span class="ss-chip {"red" if analysis.clinvar_plp(a) else "grey"}">ClinVar: {escape(a.clinvar)}</span>')
    level = r.rating.level
    out.append(f'<span class="ss-chip {"red" if level == "Poor" else ("het" if level == "Check" else "")}">'
               f'Call quality: {level}</span>')
    for p in r.inheritance:
        out.append(f'<span class="ss-chip">{p}</span>')
    return "".join(out)


def variant_card(r, v: vcfmod.VcfFile, sample_label: str = "", relatives: list | None = None) -> None:
    """The variant in detail; `relatives` are (label, sample index) of family members shown beside it."""
    a, var, c = r.a, r.variant, r.call
    cls = "p" if a.acmg_class.lower() in ("pathogenic", "likely pathogenic") or analysis.clinvar_plp(a) else (
        "vus" if a.acmg_class.lower().startswith("uncertain") else "")
    st.markdown(f'<div class="ss-variant {cls}"><div class="name">{escape((r.gene + " " + r.name).strip())}</div>'
                f'<div class="sub">{v.build} chr{escape(var.chrom)}:{var.pos} {var.ref}&gt;{var.alt}'
                f'{" · " + escape(var.id) if var.id not in (".", "") else ""}</div><div>{chips(r)}</div></div>',
                unsafe_allow_html=True)
    left, right = st.columns([3, 2])
    with left:
        facts = {
            "Genotype": f"{c.gt_text}" + (f", GQ {c.gq}" + (" (from PL)" if c.gq_from_pl else "") if c.gq is not None else ""),
            "Reads": (f"Depth {c.dp if c.dp is not None else 'unknown'}"
                      + (f", {c.alt_reads} alternate" if c.alt_reads is not None else "")
                      + (f" ({c.allele_fraction:.1%})" if c.allele_fraction is not None else ""))
                     + (f"; variant reads {c.strands[2]} forward, {c.strands[3]} reverse" if c.strands else ""),
            "Filter / QUAL": f"{';'.join(var.filters) or '.'} / {var.qual if var.qual is not None else '.'}",
            "Exon / intron": a.exon, "Transcript": a.transcript + (" (MANE Select)" if a.mane else ""),
            "gnomAD": (_af_text(a.gnomad_af) + (f", {a.gnomad_hom} homozygotes" if a.gnomad_hom else "")
                       + (f"; highest {_af_text(a.gnomad_max_af)} in {a.gnomad_max_pop}" if a.gnomad_max_af else ""))
            if a.source else "",
            "ClinVar": f"{a.clinvar} ({a.clinvar_review})" if a.clinvar_review else a.clinvar,
            "Condition (ClinVar)": a.clinvar_disease[:400],
            "ACMG criteria": a.acmg_criteria,
            "Inheritance of the gene": a.inheritance,
            "REVEL / SpliceAI / AlphaMissense": " / ".join([
                f"{a.revel:.2f}" if a.revel is not None else "-", f"{a.spliceai:.2f}" if a.spliceai is not None else "-",
                a.alphamissense or "-"]) if a.source == "GeneBe" else "",
            "BayesDel / PhyloP": " / ".join(f"{x:.2f}" if x is not None else "-" for x in (a.bayesdel, a.phylop))
            if a.bayesdel is not None or a.phylop is not None else "",
            "Annotation": a.source,
            "Call quality notes": "; ".join(r.rating.notes),
        }
        st.markdown("\n".join(f"- **{k}:** {val}" for k, val in facts.items() if val))
        if a.acmg_class:
            st.caption("The automated ACMG classification (GeneBe) is a starting point for a qualified reviewer, "
                       "not a final classification: segregation, de novo status, phenotype and laboratory evidence "
                       "must be added.")
        st.markdown(" · ".join(f"[{k}]({u})" for k, u in links(var, v.build, r.gene, a.hgvs_c, a.transcript).items()))
    with right:
        people = [(sample_label or "sample", c)] + [(label, var.calls[i]) for label, i in (relatives or [])]
        measured = [(name, cl) for name, cl in people if cl.ref_reads is not None and cl.alt_reads is not None]
        if len(measured) < len(people):
            st.caption("The read chart omits samples with missing allele counts.")
        names = [name for name, _ in measured]
        ref_reads = [cl.ref_reads for _, cl in measured]
        alt_reads = [cl.alt_reads for _, cl in measured]
        if any(ref_reads) or any(alt_reads):
            fig = go.Figure()
            fig.add_bar(y=names, x=ref_reads, name=f"Reference ({var.ref[:8]})", orientation="h", marker_color="#94a3b8")
            fig.add_bar(y=names, x=alt_reads, name=f"Variant ({var.alt[:8]})", orientation="h", marker_color="#7fa6cf" if st.context.theme.type == "dark" else "#2f5d8a")
            fig.update_layout(barmode="stack", height=90 + 45 * len(people), margin=dict(l=10, r=10, t=30, b=10),
                              title=dict(text="Reads", font=dict(size=14)), legend=dict(orientation="h", y=-0.3),
                              plot_bgcolor="rgba(0,0,0,0)", yaxis=dict(autorange="reversed"))
            st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})
        if len(people) > 1:
            st.dataframe(pd.DataFrame([{"Person": n, "Genotype": f"{cl.zygosity} ({cl.gt_text})", "Reads": cl.dp,
                                        "Variant reads": cl.alt_reads, "GQ": cl.gq} for n, cl in people]),
                         hide_index=True, width="stretch")


def qc_tab(result: dict, v) -> None:
    qc = result["qc"]
    for w in qc.warnings:
        st.warning(w)
    st.dataframe(pd.DataFrame(qc.rows(), columns=["Measure", "Value", "Usual range"]), hide_index=True,
                 width="stretch")
    ab = qc.ab_histogram or []
    depths = qc.depth_counts or {}
    chroms = qc.per_chromosome or {}
    c1, c2 = st.columns(2)
    if sum(ab):
        width = 1 / len(ab)
        fig = go.Figure(go.Bar(x=[(i + 0.5) * width for i in range(len(ab))], y=ab, width=width,
                               marker_color="#7fa6cf" if st.context.theme.type == "dark" else "#2f5d8a"))
        fig.update_layout(title="Share of variant reads, heterozygous calls", height=280, margin=dict(l=10, r=10, t=40, b=10),
                          xaxis_title="variant reads / all reads", xaxis_range=[0, 1], plot_bgcolor="rgba(0,0,0,0)")
        c1.plotly_chart(fig, width="stretch", config={"displayModeBar": False})
        c1.caption("A single peak around 0.5 is expected. Extra peaks near 0.1-0.3 suggest contamination with "
                   "another person's DNA or mosaicism.")
    if depths:
        top = sorted(depths)[int(len(depths) * 0.99)] if len(depths) > 1 else max(depths)
        size = max(1, top // 40)
        bins = {}
        for d, n in depths.items():
            b = min(d, top) // size * size
            bins[b] = bins.get(b, 0) + n
        fig = go.Figure(go.Bar(x=list(bins), y=list(bins.values()), width=size, marker_color="#4a7aa8"))
        fig.update_layout(title="Read depth at variants", height=280, margin=dict(l=10, r=10, t=40, b=10),
                          xaxis_title="reads", plot_bgcolor="rgba(0,0,0,0)")
        c2.plotly_chart(fig, width="stretch", config={"displayModeBar": False})
    if chroms:
        order = sorted(chroms, key=lambda c: int(c) if c.isdigit() else {"X": 23, "Y": 24, "MT": 25}.get(c, 26))
        fig = go.Figure(go.Bar(x=[f"chr{c}" for c in order], y=[chroms[c] for c in order], marker_color="#a3c0de" if st.context.theme.type == "dark" else "#1f3f66"))
        fig.update_layout(title="Variants per chromosome", height=260, margin=dict(l=10, r=10, t=40, b=10),
                          plot_bgcolor="rgba(0,0,0,0)")
        st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})


def retention_notice() -> None:
    if history.enabled():
        st.warning("History is on. Downloading PDF, ZIP or Excel saves a copy on the VCFScope host. "
                   "Other users of this installation may see it. Change this in Lab settings.")
    else:
        st.caption("History is off. VCFScope will not save copies of these downloads.")


def download_tab(result: dict, shown: list, filters: analysis.Filters, v) -> None:
    st.markdown(f"**{len(shown):,} of {len(result['rows']):,} variants in this report**")
    st.caption(" · ".join(filters.describe()))
    retention_notice()
    c1, c2, c3 = st.columns(3)
    sample_id = c1.text_input("Sample ID", key="r_sample_id")
    patient = c2.text_input("Name", key="r_patient")
    analyst = c3.text_input("Analyst", key="r_analyst")
    indication = st.text_input("Indication / clinical question", key="r_indication")
    panel = result["panel"]
    info = report.info_from(
        v, result["sample"], sample_id=sample_id, patient=patient, analyst=analyst, indication=indication,
        panel=panel.label if panel else "", panel_genes=sorted({r.name for r in panel.regions}) if panel else [],
        panel_missing=panel.missing if panel else [], filters=filters, family=result["family"],
        annotation_note=result["note"])
    review.save_case(info, result, shown)
    extras.handoff(info, shown, result["session"])
    base = (sample_id or info.sample or "sample").replace(" ", "_")
    if len(shown) > MAX_DOWNLOAD_ROWS and not st.checkbox("Prepare large downloads", key="large_downloads"):
        st.info("Preparing all four formats may take a while. Narrow the filters or select the box above.")
        return
    pdf = report.pdf_report(shown, info, result["qc"], result["known"])
    tsv = report.to_delimited(shown)
    xlsx = report.to_excel(shown, result["qc"], result["known"], info, columns=workbench.excel_columns(shown))
    summary = (f"{len(shown)} variant(s) reported; " + ", ".join(
        f"{n} {c}" for c, n in ((c, sum(r.a.acmg_class.lower() == c.lower() for r in shown))
                                for c in ("Pathogenic", "Likely pathogenic")) if n))

    def keep_history(name, data):
        history.add("family" if result["trio"] else "sample", [sample_id or info.sample], info.panel or v.name,
                    summary, {name: data}, analyst)

    d1, d2, d3, d4 = st.columns(4)
    d1.download_button("PDF report", pdf, f"{base}_report.pdf", "application/pdf", type="primary", width="stretch",
                       on_click=keep_history, args=(f"{base}_report.pdf", pdf), icon=":material/picture_as_pdf:")
    d2.download_button("Excel", xlsx, f"{base}_variants.xlsx", width="stretch",
                       on_click=keep_history, args=(f"{base}_variants.xlsx", xlsx), icon=":material/table:")
    d3.download_button("Table (TSV)", tsv, f"{base}_variants.tsv", "text/tab-separated-values", width="stretch")
    d4.download_button("JSON", report.to_json(shown, info, result["qc"], result["known"]), f"{base}_variants.json",
                       "application/json", width="stretch")
    st.caption("The report lists the variants shown with the filters above; the filters are printed on it. "
               "Lab name, logo and sign-off lines come from “Lab settings”.")


def annotate_rest(result: dict, v: vcfmod.VcfFile) -> None:
    """Offer the variants GeneBe was not asked about: the non-coding ones of an exome, or those after a stop."""
    if not result.get("genebe") or not v.build:
        return
    rest = annotate.unchecked([r.variant for r in result["rows"]])
    if not rest:
        return
    minutes = max(1, round(len(rest) * 3.5 / 60_000))
    left, right = st.columns([1, 2], vertical_alignment="center")
    right.caption(f"Optional: {len(rest):,} variants are not checked yet, about {minutes} minute(s). They are mostly "
                  "non-coding and rarely matter. What is done is kept if GeneBe's daily limit stops it.")
    if not left.button("Annotate the rest too", width="stretch", key="annotate_rest", icon=":material/playlist_add_check:"):
        return
    bar = st.progress(0.0, text="Annotating the rest with GeneBe…")
    stopped = ""
    try:
        annotate.genebe(rest, v.build, everything=True,
                        progress=lambda d, n: bar.progress(d / max(n, 1), text=f"Annotating {d:,}/{n:,}…"))
    except annotate.AnnotationError as ex:
        stopped = f" GeneBe stopped ({ex})."
    if result["trio"] is not None:
        family.annotate(result["rows"], v, result["trio"])
    left_over = len(annotate.unchecked([r.variant for r in result["rows"]]))
    result["note"] = ("Annotation and automated ACMG classification by GeneBe (genebe.net)." + stopped
                      + (f" {left_over:,} variants are not checked." if left_over else " Every variant was checked."))
    st.session_state.pop("table_kept", None)
    st.rerun()


def show_results(v: vcfmod.VcfFile) -> None:
    result = st.session_state["result"]
    v = result.get("vcf", v)  # for a genome: the regions read for this analysis
    rows = result["rows"]
    annotated = any(r.a.source for r in rows)
    has_family = result["trio"] is not None
    counts = analysis.summary_counts(rows)
    sources = report.source_counts(rows)
    n = len(rows)
    review_count = n - counts["good"]
    st.caption(f"{result['qc'].sample} · {v.build} · {result['panel'].label if result['panel'] else 'Whole file'}")
    tiles([
        (f"{n:,}", "variants in scope", ""),
        (f"{review_count:,}", "need review (Check or Poor)", "amber" if review_count else ""),
        (f"{n - sources.get('Unannotated', 0):,} / {n:,}", "annotated", ""),
        (counts["acmg_Pathogenic"] + counts["acmg_Likely pathogenic"] if counts["classified"] else "—",
         "automated ACMG P/LP", "red" if counts["classified"] else ""),
        (counts["clinvar_plp"] if counts["clinvar_records"] else "—", "ClinVar P/LP",
         "red" if counts["clinvar_records"] else ""),
    ])
    st.caption(result["note"])
    annotate_rest(result, v)
    if n:
        st.caption(f"ACMG classifications available for {counts['classified']:,} of {n:,} variants · "
                   f"ClinVar results for {counts['clinvar_records']:,} of {n:,} · P/LP means pathogenic or likely "
                   "pathogenic. A dash means no data.")
    for w in result["qc"].warnings:
        st.warning(w, icon=":material/warning:")
    if result["panel"] is not None and result["panel"].missing:
        st.warning("Not found at NCBI, so not analysed: " + ", ".join(result["panel"].missing))

    review.dashboard(rows)
    tab_v, tab_q, tab_k, tab_d = st.tabs(["Variants", "Sample quality", "Known variants", "Report and downloads"])
    with tab_v:
        if notice := st.session_state.pop("bulk_notice", None):
            st.success(notice)
        f = filter_controls(has_family, annotated)
        shown = sorted(analysis.apply(rows, f), key=analysis.sort_key)
        st.caption(f"{len(shown):,} of {len(rows):,} variants shown · " + "; ".join(f.describe()))
        quality_rules()
        visible, page = review_page(shown, f)
        if not visible:
            st.info("No variant passes these filters.")
        else:
            selected = variant_table.display(visible, page, build=v.build)
            workbench.compare(visible, "")
            st.caption("Select a row to see the variant in detail.")
            variant_table.details_anchor()
            trio = result["trio"]
            active = visible[min(selected, len(visible) - 1)]
            variant_card(active, v,
                         v.samples[result["sample"]] if v.samples else "sample",
                         [(f"{k} ({v.samples[i]})", i) for k, i in trio.relatives(v).items()] if trio else [])
            review.editor(active, st.session_state["account"], result["session"],
                          lambda entry: setattr(active, "review", entry))
            if any(r.review for r in rows):
                st.caption("Reviews are held in this session. Save a case before rerunning the analysis or closing.")
            extras.locus(active, shown, result["qc"].sample, result["session"])
        extras.phenotypes(shown, result["session"])
        review.compare(v, shown, result["sample"])
    with tab_q:
        qc_tab(result, v)
    with tab_k:
        if not result["known"]:
            st.info("No known variants were entered (step 2).")
        else:
            st.dataframe(pd.DataFrame([{"Variant": k.query, "Position": k.position, "Name in file": k.gene_name,
                                        "Result": k.result, "Detail": k.detail} for k in result["known"]]),
                         hide_index=True, width="stretch")
            if not v.is_gvcf:
                st.caption("This is a plain VCF: a variant that is not called is not proven absent. "
                           "A gVCF states which positions were read with the reference base only.")
    with tab_d:
        download_tab(result, shown, f, v)


# ----------------------------------------------------------------------------- pages


def analyse_page() -> None:
    steps = st.empty()
    left, right = st.columns([2, 3], gap="medium")
    with left, st.container(border=True):
        card_title(1, "VCF file", "A VCF or gVCF from any caller (GATK, DeepVariant, DRAGEN, FreeBayes…), "
                                  "plain or compressed (.vcf.gz).")
        upload = st.file_uploader("VCF file", type=["vcf", "gz", "gvcf", "bgz"], label_visibility="collapsed",
                                  key=f"vcf_upload_{st.session_state.get('upload_round', 0)}")
        have_file = upload is not None or st.session_state.get("example")
        b1, b2 = st.columns(2)
        if b1.button("Try the example", disabled=bool(have_file), width="stretch"):
            st.session_state["example"] = True
            st.rerun()
        b2.button("Remove the file", on_click=remove_file, disabled=not have_file, width="stretch",
                  icon=":material/delete:", help="Clear this file and its results, to add another one")
        v = None
        if upload is not None:
            v = load_vcf(upload, upload.name, ("upload", upload.name, upload.size, getattr(upload, "file_id", "")))
        elif st.session_state.get("example"):
            example = Path(__file__).resolve().parent / "examples" / "trio_GRCh38.vcf"
            if example.is_file():
                v = load_vcf(example, example.name, ("example", str(example)))
        if v is not None:
            file_summary(v)
            builds = ["GRCh38", "GRCh37"]
            index = builds.index(v.build) if v.build in builds else 0
            chosen = st.radio("Human genome build", builds, key="genome_build", index=index, horizontal=True, format_func=lambda b: f"Human {b}",
                              help=f"Read from the file: {v.build_reason}" if v.build else "Not stated in the file: choose it.")
            if not v.build:
                st.warning("The genome build is not stated in the file header. Check that the choice is right.")
            elif chosen != v.build:
                st.warning(f"The header indicates {v.build}. Confirm that you intended to use {chosen}.")
            v = copy(v)
            v.build = chosen

    if v is None:
        with steps:
            stepper(1)
        st.info("Add a VCF file on the left, or try the example.")
        return

    with right, st.container(border=True):
        card_title(2, "Sample, regions and options")
        sample = 0
        trio = None
        if len(v.samples) > 1:
            guess = family.guess_trio(v)
            sample = st.selectbox("Sample (proband)", range(len(v.samples)), index=guess.proband if guess else 0,
                                  format_func=lambda i: v.samples[i])
            if st.toggle("Family analysis (trio)", value=bool(guess and (guess.mother is not None or guess.father is not None))):
                options = [None] + [i for i in range(len(v.samples)) if i != sample]
                fmt = lambda i: "—" if i is None else v.samples[i]
                c1, c2 = st.columns(2)
                mother = c1.selectbox("Mother", options, format_func=fmt,
                                      index=options.index(guess.mother) if guess and guess.mother in options else 0)
                father = c2.selectbox("Father", options, format_func=fmt,
                                      index=options.index(guess.father) if guess and guess.father in options else 0)
                if mother is not None or father is not None:
                    trio = family.Trio(sample, mother, father)
        elif v.samples:
            st.markdown(f"Sample: **{v.samples[0]}**")
        partial = getattr(v, "partial", False)
        scope = st.radio("Regions", ["Gene panel", "BED file"] if partial else ["Whole file", "Gene panel", "BED file"],
                         horizontal=True,
                         help="For a genome, choose a gene panel or BED regions: only those are read into memory."
                         if partial else None)
        panel_spec = None
        if scope == "Gene panel":
            genes = extras.panel_picker("single")
            margin = st.number_input("Bases added on each side of a gene", 0, 5000, regions.DEFAULT_MARGIN, step=10)
            if genes:
                panel_spec = ("genes", tuple(genes), int(margin))
                st.caption(f"{len(genes)} gene(s). Gene positions are read once from NCBI Gene (only the symbols are "
                           "sent) and kept on this computer.")
        elif scope == "BED file":
            bed = st.file_uploader("BED file", type=["bed", "txt"])
            if bed is not None:
                panel_spec = ("bed", bed.getvalue().decode(errors="replace"), bed.name)
        known_text = st.text_area("Known variants to check (optional, one per line)", height=70, key="single_known",
                                  placeholder="17-7674220-C-T\nNM_000546.6:c.743G>A\nrs113993960")
        do_annotate, approved = permission_controls("single", scope, known_text)
        limit = annotate.DEFAULT_LIMIT
        carried = quality.sample_qc(v, sample).variants     # not the sites where the caller found the reference
        if do_annotate and scope == "Whole file" and carried > annotate.WHOLE_FILE:
            st.caption(f"This sample has {carried:,} variants. All coding, splice-region and ClinVar pathogenic "
                       "variants are annotated automatically, the rare ones first. An exome takes one to three minutes.")
        missing_panel = scope != "Whole file" and panel_spec is None
        duplicate_parent = trio is not None and trio.mother is not None and trio.mother == trio.father
        if duplicate_parent:
            st.error("Choose different samples for the two parents.")
        if missing_panel:
            st.caption("Enter gene symbols or upload the selected BED file to continue.")
        run = st.button("Analyse", type="primary", width="stretch",
                        disabled=missing_panel or not approved or duplicate_parent)

    key = (st.session_state["vcf_key"], offline.version(), v.build, sample, scope, panel_spec, trio, do_annotate, approved, known_text)
    if run and approved and not missing_panel and not duplicate_parent:
        st.session_state.pop("result", None)
        cancel = st.empty()
        cancel.button("Cancel analysis", key="cancel_analysis", on_click=cancel_run, args=("result",))
        panel = None
        try:
            if panel_spec and panel_spec[0] == "genes":
                with st.spinner("Reading gene positions from NCBI…"):
                    panel = regions.gene_panel(list(panel_spec[1]), v.build, panel_spec[2],
                                               label=f"Gene panel ({len(panel_spec[1])} genes)")
            elif panel_spec and panel_spec[0] == "bed":
                panel = regions.parse_bed(panel_spec[1], panel_spec[2])
        except regions.RegionError as ex:
            st.error(str(ex))
            return
        target = v
        if partial:
            target = regions_of(v, panel, known_text)
        elif v.blocks_dropped and known_text.strip():
            target = blocks_for_known(v, known_text)
        with st.spinner("Analysing…"):
            st.session_state["result"] = run_analysis(target, sample, panel, trio, do_annotate, known_text, limit)
        reset_filters()
        st.session_state["result_key"] = key
        cancel.empty()

    result = st.session_state.get("result")
    current = result is not None and st.session_state.get("result_key") == key
    with steps:
        stepper(3 if current else 2)
    if result is not None and not current:
        st.warning("Analysis settings changed. Results and downloads are hidden. Press “Analyse” to update.")
    elif current:
        with st.container(border=True):
            card_title(3, "Results")
            show_results(v)


def quality_rules() -> None:
    with st.expander("How call quality is rated", icon=":material/verified:"):
        t = quality.lab_thresholds()
        for line in t.describe():
            st.markdown("- " + line)
        st.caption(("These are the laboratory's own rules. " if not t.is_default() else "These are the default "
                    "rules; ") + "change them in Lab settings. The rating is a guide: it never removes a variant.")


# ----------------------------------------------------------------------------- batch


def reset_batch_permissions() -> None:
    reset_filters("batch_")
    for key in ("batch_annotate", "batch_ncbi", "batch_result", "batch_key", "batch_zip"):
        st.session_state.pop(key, None)


def remove_batch_files() -> None:
    reset_batch_permissions()
    st.session_state["batch_round"] = st.session_state.get("batch_round", 0) + 1
    st.session_state.pop("batch_known", None)


def batch_page() -> None:
    from . import batch

    steps = st.empty()
    left, right = st.columns([2, 3], gap="medium")
    with left, st.container(border=True):
        card_title(1, "VCF files", "Several VCF files, or one VCF with many samples. Every sample is analysed "
                                   "with the same regions, filters and known variants.")
        uploads = st.file_uploader("VCF files", type=["vcf", "gz", "gvcf", "bgz"], accept_multiple_files=True,
                                   label_visibility="collapsed", key=f"batch_upload_{st.session_state.get('batch_round', 0)}",
                                   on_change=reset_batch_permissions)
        st.button("Remove all files", on_click=remove_batch_files, disabled=not uploads, width="stretch",
                  icon=":material/delete:")
        default_build = st.radio("Human genome build for files that do not state it", ["GRCh38", "GRCh37"],
                                 horizontal=True, format_func=lambda b: f"Human {b}")
        if uploads:
            st.caption(f"{len(uploads)} file(s), {sum(u.size for u in uploads) / 2**20:,.1f} MB. Files that state "
                       "their genome build in the header use it.")
    with right, st.container(border=True):
        card_title(2, "Regions and options")
        scope = st.radio("Regions", ["Whole file", "Gene panel", "BED file"], horizontal=True, key="batch_scope",
                         help="Genome-sized files are included only with a gene panel or BED regions.")
        panel_spec = None
        if scope == "Gene panel":
            genes = extras.panel_picker("batch")
            margin = st.number_input("Bases added on each side of a gene", 0, 5000, regions.DEFAULT_MARGIN, step=10,
                                     key="batch_margin")
            if genes:
                panel_spec = ("genes", tuple(genes), int(margin))
        elif scope == "BED file":
            bed = st.file_uploader("BED file", type=["bed", "txt"], key="batch_bed")
            if bed is not None:
                panel_spec = ("bed", bed.getvalue().decode(errors="replace"), bed.name)
        known_text = st.text_area("Known variants to check in every sample (optional, one per line)", height=70,
                                  placeholder="17-7674220-C-T\nNM_000546.6:c.743G>A", key="batch_known")
        do_annotate, approved = permission_controls("batch", scope, known_text)
        if scope != "Whole file":
            st.caption(f"Regions use {default_build}. Files with a different build will be skipped.")
        run = st.button("Analyse all samples", type="primary", width="stretch",
                        disabled=not uploads or not approved or (scope != "Whole file" and panel_spec is None))

    if not uploads:
        with steps:
            stepper(1)
        st.info("Add the VCF files on the left: several single-sample files, a multi-sample VCF, or both.")
        return
    key = (tuple((u.name, u.size, getattr(u, "file_id", "")) for u in uploads), panel_spec, do_annotate,
           known_text, default_build, scope, approved, offline.version(), quality.lab_thresholds())
    if run and approved and (scope == "Whole file" or panel_spec is not None):
        st.session_state.pop("batch_result", None)
        cancel = st.empty()
        cancel.button("Cancel batch", key="cancel_batch", on_click=cancel_run, args=("batch_result",))
        panel = None
        try:
            if panel_spec and panel_spec[0] == "genes":
                with st.spinner("Reading gene positions from NCBI…"):
                    panel = regions.gene_panel(list(panel_spec[1]), default_build, panel_spec[2],
                                               label=f"Gene panel ({len(panel_spec[1])} genes)")
            elif panel_spec and panel_spec[0] == "bed":
                panel = regions.parse_bed(panel_spec[1], panel_spec[2])
        except regions.RegionError as ex:
            st.error(str(ex))
            return
        bar = st.progress(0.0, text="Starting…")
        st.session_state["batch_result"] = batch.run(
            [(u.name, u) for u in uploads], panel=panel, build=default_build, do_annotate=do_annotate,
            known_queries=known_text.splitlines(), progress=lambda x, text: bar.progress(x, text=text))
        bar.empty()
        st.session_state["batch_key"] = key
        cancel.empty()
        st.session_state.pop("batch_zip", None)
        reset_filters("batch_")
    result = st.session_state.get("batch_result")
    current = result is not None and st.session_state.get("batch_key") == key
    with steps:
        stepper(3 if current else 2)
    if result is not None and not current:
        st.warning("You changed the files or options since the last analysis. Press “Analyse all samples” to update.")
        return
    if result is None:
        return
    with st.container(border=True):
        card_title(3, "Results")
        show_batch(result)


def show_batch(result) -> None:
    from . import batch

    for name, reason in result.skipped:
        st.warning(f"{name}: {reason}.")
    for note in result.notes:
        st.caption(note)
    if not result.samples:
        st.info("No sample could be analysed.")
        return
    if result.panel is not None and getattr(result.panel, "missing", None):
        st.warning("Not found at NCBI, so not analysed: " + ", ".join(result.panel.missing))
    rows_all = [r for s in result.samples for r in s.rows]
    annotated = any(r.a.source for r in rows_all)
    has_acmg = any(r.a.acmg_class for r in rows_all)
    has_classification = has_acmg or any(r.a.clinvar for r in rows_all)
    plp = sum(1 for r in rows_all if r.a.acmg_class.lower() in ("pathogenic", "likely pathogenic"))
    tiles([
        (len(result.samples), "samples", ""),
        (f"{len(rows_all):,}", "variants in all samples", ""),
        (sum(1 for s in result.samples if any(r.a.acmg_class.lower() in ("pathogenic", "likely pathogenic")
                                              or analysis.clinvar_plp(r.a) for r in s.rows)) if has_classification else "—",
         "samples with a P/LP variant", "red"),
        (plp if has_acmg else "—", "P/LP calls (automated)", "red"),
        (sum(1 for s in result.samples if s.qc.warnings), "samples to check (QC)", "amber"),
        (sum(1 for r in rows_all if r.rating.level == quality.POOR), "Poor call quality", "amber"),
    ])
    f = filter_controls(False, annotated, prefix="batch_")
    quality_rules()
    tab_s, tab_v, tab_q, tab_k = st.tabs(["Samples", "All variants", "Sample quality", "Known variants"])
    summary = pd.DataFrame(batch.summary_rows(result, f))
    with tab_s:
        st.caption("Blank classification counts mean no data. “Sample QC: Check” means a quality figure is "
                   "outside the usual range (see Sample quality).")
        st.dataframe(summary.drop(columns=["QC notes", "Ti/Tv", "Het/hom", "Median depth"]), hide_index=True,
                     width="stretch", column_config={"Sample QC": st.column_config.TextColumn(width="small")})
    with tab_v:
        pairs = batch.all_variants(result, f)
        st.caption(f"{len(pairs):,} variants shown · " + "; ".join(f.describe()))
        visible, page = review_page(pairs, f, "batch_")
        if not visible:
            st.info("No variant passes these filters.")
        else:
            samples, rows = zip(*visible)
            chosen = variant_table.display(rows, page, samples=samples)
            workbench.compare(visible, "batch_")
            s, r = visible[min(chosen, len(visible) - 1)]
            st.caption("Select a row to see the variant in detail.")
            variant_table.details_anchor("batch_")
            others = [o for o in result.samples if o.vcf is s.vcf and o.index != s.index]
            variant_card(r, s.vcf, s.label, [(o.label, o.index) for o in others][:5])
    with tab_q:
        st.dataframe(summary[["Sample", "Variants", "Ti/Tv", "Het/hom", "Median depth", "Sex", "Sample QC",
                              "QC notes"]], hide_index=True, width="stretch")
        st.caption("Usual ranges: Ti/Tv about 2.0-2.1 for a genome, 2.8-3.3 for exome coding regions; "
                   "heterozygous/homozygous about 1.3-2.0. A sample far from the others suggests contamination, "
                   "a swap or a failed run.")
    with tab_k:
        matrix = batch.known_matrix(result)
        if not any(len(m) > 1 for m in matrix):
            st.info("No known variants were entered (step 2).")
        else:
            st.dataframe(pd.DataFrame(matrix), hide_index=True, width="stretch")
            st.caption("“Not called” in a plain VCF does not prove absence; a gVCF can show “Not present”.")
    st.markdown("#### Reports and downloads")
    with st.container(border=True):
        retention_notice()
        analyst = st.text_input("Analyst (printed on the reports)", key="batch_analyst")
        names = [s.label for s in result.samples]
        summary_text = f"{len(names)} samples, {int(summary['Shown'].sum()):,} variants after filtering"
        if len(pairs) > MAX_DOWNLOAD_ROWS and not st.checkbox("Prepare large downloads", key="batch_large_downloads"):
            st.info("Narrow the filters or select the box above to prepare the batch downloads.")
            return
        table_tsv = batch.variants_table(result, f)
        xlsx = batch.excel(result, f, columns=workbench.excel_columns([r for _, r in pairs], "batch_"))

        def keep(name, data):
            history.add("batch", names, result.panel.label if result.panel else "whole files", summary_text,
                        {name: data}, analyst)

        d1, d2, d3 = st.columns(3)
        d1.download_button("Excel (samples, variants, known)", xlsx, "batch_variants.xlsx", width="stretch",
                           on_click=keep, args=("batch_variants.xlsx", xlsx), icon=":material/table:")
        d2.download_button("All variants (TSV)", table_tsv, "batch_variants.tsv", "text/tab-separated-values",
                           width="stretch")
        made_for = (f, analyst)
        if d3.button("Make one PDF report per sample", width="stretch", icon=":material/picture_as_pdf:"):
            bar = st.progress(0.0, text="Writing the reports…")
            st.session_state["batch_zip"] = (made_for, batch.reports_zip(
                result, f, analyst, progress=lambda x, t: bar.progress(x, text=t)))
            bar.empty()
        made = st.session_state.get("batch_zip")
        if made and made[0] == made_for:
            st.download_button(f"Download the {len(names)} PDF reports (zip)", made[1], "batch_reports.zip",
                               "application/zip", type="primary", width="stretch", on_click=keep,
                               args=("batch_reports.zip", made[1]))
        elif made:
            st.caption("The filters or the analyst changed: make the reports again.")
        st.caption("The tables and reports contain the variants shown with the filters above.")


def history_page() -> None:
    st.subheader("History")
    if not history.enabled():
        st.info("The history is switched off in the lab settings.")
    c1, c2 = st.columns([3, 1])
    text = c1.text_input("Search (sample, region, analyst, result, date)")
    kinds = {"": "All"} | history.KINDS
    kind = c2.selectbox("Kind", list(kinds), format_func=lambda k: kinds[k])
    found = history.search(text, kind)
    if history.UNREADABLE:
        st.warning(f"{len(history.UNREADABLE)} saved record(s) cannot be decrypted and are not shown. Check that "
                   "the key matches the one used when they were saved (see REVIEW.md), or delete their folders: "
                   + ", ".join(history.UNREADABLE[:5]) + ("…" if len(history.UNREADABLE) > 5 else ""))
    if not found:
        st.info("No matching saved reports.")
        return
    for rec in found[:200]:
        with st.expander(f"{rec.time.replace('T', ' ')} · {', '.join(rec.samples)} · {rec.summary}"):
            st.markdown(f"**Kind:** {history.KINDS.get(rec.kind, rec.kind)} · **Regions/file:** {rec.reference} · "
                        f"**Analyst:** {rec.analyst or '-'} · **Account:** {rec.user} · {rec.software}")
            for name in rec.files:
                try:
                    st.download_button(name, history.read_file(rec, name), name, key=f"h_{rec.id}_{name}")
                except OSError:
                    st.caption(f"{name} (missing)")
            if st.button("Delete this entry", key=f"del_{rec.id}"):
                history.delete(rec)
                st.rerun()


def settings_page() -> None:
    st.subheader("Lab settings")
    extras.manage_panels()
    s = labsettings.load()
    with st.form("settings"):
        s["lab_name"] = st.text_input("Laboratory name", s["lab_name"])
        s["address"] = st.text_area("Address", s["address"], height=70)
        s["report_title"] = st.text_input("Report title", s["report_title"], placeholder="Variant report (VCF)")
        s["header_note"] = st.text_input("Note under the title (e.g. accreditation number)", s["header_note"])
        s["footer_note"] = st.text_area("Note at the end of the report", s["footer_note"], height=70)
        s["show_signatures"] = st.checkbox("Print sign-off lines", s["show_signatures"])
        s["signatures"] = st.text_area("Sign-off lines (one per line)", s["signatures"], height=70)
        s["paper"] = st.selectbox("Page size", ["A4", "Letter"], index=int(s["paper"] == "Letter"))
        s["accent"] = st.color_picker("Section colour", s["accent"])
        s["show_details"] = st.checkbox("Include detailed automated findings", s["show_details"])
        s["retention_days"] = st.number_input("Expire saved cases and history after inactive days (0 keeps indefinitely)",
                                               0, 36500, int(s["retention_days"]))
        st.caption("A positive retention period permanently removes expired records on the next admin visit.")
        s["keep_history"] = st.checkbox("Keep a history of downloaded reports on this computer", s["keep_history"])
        logo = st.file_uploader("Logo (PNG or JPEG)", type=["png", "jpg", "jpeg"])
        if st.form_submit_button("Save", type="primary"):
            labsettings.save(s)
            if logo is not None:
                labsettings.save_logo(logo.getvalue(), logo.name)
            st.success("Saved.")
    if labsettings.logo_path() and st.button("Remove the logo"):
        labsettings.save_logo(None)
        st.rerun()

    with st.expander("Preview saved PDF design"):
        if st.button("Generate sample PDF"):
            sample = report.ReportInfo(sample="Simulated sample", build="GRCh38")
            st.download_button("Download design preview", report.pdf_report([], sample),
                               "design-preview.pdf", "application/pdf")
    st.subheader("Call quality rules")
    st.markdown("Every variant is rated **Good** (report as it is), **Check** (look at the reads first) or **Poor** "
                "(confirm, for example by Sanger sequencing, before reporting). Set the limits your laboratory has "
                "validated; they are used everywhere in VCFScope and printed on every report.")
    current = quality.lab_thresholds()
    defaults = quality.Thresholds()
    with st.form("quality_rules"):
        values = {}
        groups = [("Read depth and genotype quality", ["min_dp_poor", "min_dp_check", "min_gq_poor", "min_gq_check"]),
                  ("Share of variant reads", ["het_ab_low_poor", "het_ab_low", "het_ab_high", "hom_ab_low"]),
                  ("Variant quality and strand bias", ["min_qual_check", "strand_bias", "min_strand_reads"])]
        cols = st.columns(3)
        for col, (title, names) in zip(cols, groups):
            col.markdown(f"**{title}**")
            for name in names:
                label, kind = quality.FIELDS[name]
                default = getattr(defaults, name)
                if kind is int:
                    values[name] = col.number_input(label, 0, 10000, int(getattr(current, name)), step=1,
                                                    help=f"Default {default}")
                else:
                    values[name] = col.number_input(label, 0.0, 10000.0, float(getattr(current, name)),
                                                    step=0.01 if default < 1 else 1.0, help=f"Default {default:g}")
        c1, c2 = st.columns(2)
        save = c1.form_submit_button("Save the rules", type="primary", width="stretch")
        reset = c2.form_submit_button("Back to the defaults", width="stretch")
    if save or reset:
        stored = labsettings.load()
        stored["quality"] = {} if reset else {k: x for k, x in values.items() if x != getattr(defaults, k)}
        labsettings.save(stored)
        quality.reset_lab_thresholds()
        for key in ("result", "result_key", "batch_result"):  # ratings are made again with the new rules
            st.session_state.pop(key, None)
        st.success("Saved. Analyse again to rate the variants with these rules.")
    with st.expander("The rules in words"):
        for line in quality.lab_thresholds().describe():
            st.markdown("- " + line)


def close_button() -> None:
    """Desktop mode: stop VCFScope from the page (closing the tab does the same after a few seconds)."""
    if not desktop.enabled():
        return
    if st.session_state.get("closing"):
        st.success("VCFScope has stopped. You can close this tab.", icon=":material/power_settings_new:")
        st.stop()
    _, right = st.columns([5, 1])
    if right.button("Close VCFScope", icon=":material/power_settings_new:", width="stretch",
                    help="Stops VCFScope. Closing the browser tab also stops it, after a few seconds."):
        st.session_state["closing"] = True
        desktop.stop(delay=1.0)
        st.rerun()


def main() -> None:
    desktop.start_watchdog()
    account = review.authenticate()
    st.session_state["account"] = account
    if account.role == "admin":
        close_button()
    hero()
    if st.session_state.pop("cancel_notice", False):
        st.info("Analysis cancelled. No partial result was kept.")
    days = labsettings.load()["retention_days"]
    pages = {}
    if account.role != "viewer":
        pages.update({"Analyse a VCF": analyse_page, "Many samples (batch)": batch_page})
    pages["Cases"] = review.library
    if account.role == "admin":
        pages.update({"History": history_page, "Lab settings": settings_page})
    mode = st.radio("Mode", list(pages), horizontal=True, label_visibility="collapsed", key="mode")
    if days and account.role == "admin":
        # expiry must never block the page itself (for example the Lab settings where it is switched off)
        try:
            cases.expire(days)
            history.expire(days)
        except (OSError, sqlite3.Error, ValueError) as error:
            st.warning(f"Expired records could not be removed: {error}")
    try:
        pages[mode]()
    except (cases.InvalidToken, OSError, sqlite3.Error, ValueError) as error:
        if isinstance(error, cases.InvalidToken):
            st.error("Cannot decrypt a saved record. Check the key and backup.")
        else:
            st.error(str(error))
    footer()


main()

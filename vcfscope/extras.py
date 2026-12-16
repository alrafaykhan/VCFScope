"""Optional local tools for the Streamlit interface."""
import io

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from . import exchange, labsettings, regions


def panel_picker(prefix):
    panels = labsettings.load()["panels"]
    choice = st.selectbox("Panel library", ["Custom", *sorted(panels)], key=prefix + "_library")
    text = st.text_area("Gene symbols", value=", ".join(panels.get(choice, [])), height=80,
                        placeholder="BRCA1, BRCA2, PALB2, TP53 …", key=f"{prefix}_symbols_{choice}")
    return regions.parse_gene_list(text)


def manage_panels():
    with st.expander("Gene panel library"):
        st.caption("Shared gene lists only. Never put a patient identifier in a panel name.")
        settings = labsettings.load()
        panels = settings["panels"] = dict(settings["panels"])
        choice = st.selectbox("Edit panel", ["New panel", *sorted(panels)])
        name = st.text_input("Panel name", "" if choice == "New panel" else choice, max_chars=80).strip()
        symbols = st.text_area("Panel genes", ", ".join(panels.get(choice, [])))
        if st.button("Save panel"):
            genes = regions.parse_gene_list(symbols)
            if not name or not genes or name in ("New panel", "Custom") or (name != choice and name in panels):
                st.error("Enter a unique panel name and at least one gene.")
            else:
                if choice != "New panel":
                    panels.pop(choice)
                panels[name] = genes
                labsettings.save(settings)
                st.success(f"Saved {len(genes)} genes.")
        if choice in panels and st.checkbox("Confirm panel removal") and st.button("Remove panel"):
            panels.pop(choice)
            labsettings.save(settings)
            st.rerun()


def locus(active, rows, sample, session):
    with st.expander("Genome browser · variants and reads"):
        v = active.variant
        st.caption(f"Selected sample {sample}. Neighbouring variants come from the filtered table.")
        radius = st.select_slider("Variant window on each side (bp)", [100, 1000, 10000, 100000, 1000000], value=10000)
        local = [r for r in rows if r.variant.chrom == v.chrom and abs(r.variant.pos - v.pos) <= radius]
        fig = go.Figure()
        for level, color in (("Good", "#0d9488"), ("Check", "#e7a330"), ("Poor", "#dc5266")):
            group = [r for r in local if r.rating.level == level]
            if group:
                fig.add_scatter(x=[r.variant.pos for r in group], y=[r.call.dp for r in group],
                                text=[r.genomic for r in group], mode="markers", name=level,
                                marker=dict(size=10, color=color), hovertemplate="%{text}<br>Depth %{y}<extra></extra>")
        fig.add_vline(x=v.pos, line_dash="dot")
        fig.update_layout(height=290, margin=dict(t=10, b=10), yaxis_title="Read depth",
                          xaxis=dict(title=f"chr{v.chrom} · position", tickformat=",d",
                                     range=[max(1, v.pos-radius), v.pos+radius]))
        st.plotly_chart(fig, width="stretch")
        st.caption("Sites without depth are omitted from the plot. Use a SAM excerpt for this sample and build. "
                   "The alignment is supplied separately and is not saved with the case.")
        sam = st.file_uploader("Aligned reads (SAM)", type=["sam"], key="reads_" + session)
        if sam is None:
            return
        if sam.size > 25 * 1024 * 1024:
            st.warning("Use a SAM excerpt no larger than 25 MiB.")
            return
        centre = st.number_input("Read window centre", min_value=1, value=v.pos, step=1)
        width = st.slider("Bases on each side", 5, 100, 15)
        mapq = st.slider("Minimum mapping quality", 0, 60, 0)
        left, right = max(1, centre-width), centre+width
        try:
            reads = exchange.pileup(io.StringIO(sam.getvalue().decode()), v.chrom, left, right, mapq)
        except ValueError as exc:
            st.error(str(exc))
            return
        if not reads:
            st.info("No primary reads overlap this window at the chosen mapping quality.")
            return
        bases = [row for _, _, row in reads]
        palette = ["#dbe3ee", "#0f9f77", "#437de7", "#e4ab26", "#df5861", "#8b78c0", "#667085"]
        codes = {"": 0, "A": 1, "C": 2, "G": 3, "T": 4, "-": 5}
        chart = go.Figure(go.Heatmap(x=list(range(left, right+1)), y=[
            f"{n+1} ({strand}) Q{q}" for n, (strand, q, _) in enumerate(reads)],
            z=[[codes.get(b, 6) for b in row] for row in bases], text=bases, texttemplate="%{text}" if width <= 20 else "",
            colorscale=palette, zmin=0, zmax=6, showscale=False, hovertemplate="%{x} · %{text}<extra>%{y}</extra>"))
        chart.update_layout(height=min(1500, 150+24*len(reads)), xaxis_tickformat=",d", yaxis_autorange="reversed")
        st.plotly_chart(chart, width="stretch")
        st.caption("Up to 100 primary alignments. Q is mapping quality (255 means unknown). "
                   "A dash marks a deletion, + marks an insertion and … marks a skipped region.")


def phenotypes(rows, session):
    with st.expander("Phenotype matching · HPO"):
        st.caption("Exact HPO term overlap for genes in the filtered rows. No diagnostic score or ancestry inference.")
        text = st.text_input("HPO IDs", placeholder="HP:0001250, HP:0001249", key="terms_" + session)
        mapping = st.file_uploader("HPO genes_to_phenotype.txt", type=["tsv", "txt"], key="hpo_" + session)
        if mapping and text.strip() and st.button("Match terms"):
            try:
                matches = exchange.phenotype_matches(io.StringIO(mapping.getvalue().decode("utf-8-sig")), text,
                                                     {r.gene for r in rows})
                if matches:
                    st.dataframe(pd.DataFrame(matches), hide_index=True, width="stretch")
                else:
                    st.info("No direct matches. Check that variants have gene annotations.")
            except ValueError as exc:
                st.error(str(exc))


def handoff(info, rows, session):
    with st.expander("SangerScope and LIMS exchange"):
        groups = exchange.sanger_queries(rows)
        if groups:
            tx = st.selectbox("Confirmation transcript", sorted(groups))
            st.caption("Confirm the transcript in SangerScope, then paste these lines into Known variants. "
                       "Only coding HGVS entries with a transcript are included.")
            st.code("\n".join(groups[tx]), language=None)
            st.code("--known " + ",".join(groups[tx]), language=None)
        else:
            st.caption("SangerScope handoff requires a transcript and coding HGVS annotation.")
        upload = st.file_uploader("LIMS accession CSV (sample,accession)", type=["csv"], key="lims_" + session)
        if upload:
            try:
                identifier = exchange.accession(io.StringIO(upload.getvalue().decode("utf-8-sig")), info.sample)
                st.text(f"{info.sample} → {identifier}")
                st.download_button("Export LIMS JSON", exchange.lims_payload(info, rows, identifier),
                                   "vcfscope-lims.json", "application/json")
            except ValueError as exc:
                st.error(str(exc))

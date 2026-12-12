<img src="vcfscope/assets/icon.svg" width="96" align="right">

VCFScope Ver 1.0.0
==================
**Review variant call files (VCF): quality, annotation, ACMG classification, family analysis and reports.**<br>
VCFScope is the companion of [SangerScope](https://github.com/alrafaykhan/SangerScope): SangerScope analyses Sanger
traces, VCFScope reviews the variants of a gene panel, exome or genome from the VCF of any variant caller
(GATK, DeepVariant, DRAGEN, FreeBayes, …). Variants found by NGS can then be confirmed by Sanger sequencing
in SangerScope.

It runs in the browser and from the command line. The VCF stays on your computer.

<img src="fig/fig_variants.png">

# 1. How to Run
You need [Python](https://www.python.org) 3.11 or higher.

```bash
git clone https://github.com/alrafaykhan/VCFScope.git
cd VCFScope
pip install -e .
vcfscope app
```

`vcfscope app` starts the browser interface on your own computer (http://localhost:8502). Press
"Try the example" to see a simulated trio.

**On a laboratory server (Docker):**

```bash
docker build -t vcfscope .
docker run -d -p 8502:8502 -v vcfscope-data:/data --name vcfscope vcfscope
```

VCFScope has no user accounts: put the server behind your institution's login.

# 2. How to Use
1. **Add the VCF**: VCF or gVCF, plain or compressed (`.vcf.gz`), from any caller. Multi-allelic records are
   split and every variant is trimmed to its minimal form. The genome build (GRCh37 or GRCh38) is read from
   the header (contig lengths or the reference name); when the header does not say, choose it.
2. **Choose the sample and regions**:<br>
&nbsp;&nbsp;- **Sample**: for a multi-sample VCF, the proband.<br>
&nbsp;&nbsp;- **Family analysis (trio)**: mother and father, guessed from the sample names. Each variant is marked
   with the patterns it fits: **de novo** (both parents reference with enough reads), **de novo (possible)**
   (a parent without a genotype or with few reads), **homozygous recessive**, **compound heterozygous** (two
   candidate variants of one gene, one from each parent; candidates are rare, not benign and protein-altering
   or splice, and pathogenic variants such as CFTR p.Phe508del are always paired), **X-linked**, and
   **inherited from mother / father**. The VCF must come from joint calling, so that the parents' reference
   genotypes (0/0) are written.<br>
&nbsp;&nbsp;- **Regions**: the whole file, a **gene panel** (gene symbols; positions of the whole genes, with a
   margin, read once from NCBI Gene and kept on your computer; only the symbols are sent), or a **BED** file.<br>
&nbsp;&nbsp;- **Annotation with GeneBe**: gene, MANE Select transcript, HGVS c. and p. names, effect, exon,
   gnomAD v4 frequency and homozygotes, ClinVar (classification, review status, condition), REVEL, SpliceAI,
   AlphaMissense, the inheritance of the gene, and an **automated ACMG/AMP classification** with its criteria
   and points, from [GeneBe](https://genebe.net). Only the positions of the variants (chromosome, position,
   ref, alt) are sent. GeneBe states that it is intended only for research purposes, and limits how many
   variants an anonymous user can send per day: for a large file use a gene panel, or a free GeneBe account
   (`GENEBE_USER` and `GENEBE_API_KEY` environment variables). Annotations already in the file from
   Ensembl VEP (CSQ) or snpEff (ANN) are read and used where GeneBe has none; with annotation switched off
   nothing leaves your computer.<br>
&nbsp;&nbsp;- **Known variants**: a familial variant or a variant to confirm, as `17-7674220-C-T`,
   `NM_000546.6:c.743G>A` (placed on the genome by NCBI Variation Services) or an rs number.
3. **Review the variants**. The presets ("Reportable candidates": PASS, gnomAD ≤ 1%, protein-altering or
   splice; "Pathogenic / likely pathogenic"; "Rare") and the filters (caller filter, call quality, gnomAD
   frequency, effect, ACMG class, ClinVar, zygosity, genes, inheritance) choose what is shown; variants
   pathogenic or likely pathogenic in ClinVar are kept by default whatever the frequency or effect filters say.
   Click a row to see the variant: genotype and reads of each family member, annotation, ACMG criteria, and
   links to gnomAD, GeneBe, Franklin, VarSome, UCSC, ClinVar, dbSNP and OMIM.
4. **Call quality**. Every variant is rated **Good**, **Check** (look at the reads before reporting) or
   **Poor** (confirm, for example by Sanger sequencing, before reporting), from the caller's FILTER, read depth,
   genotype quality, QUAL and the share of reads carrying the variant (about 50% expected for a heterozygote,
   nearly 100% for a homozygote; below 15% suggests an artefact or mosaicism). The rating is a guide, not a
   validated cut-off, and it does not remove any variant.
5. **Sample quality**: number of variants, SNVs and indels, share passing the filters, **Ti/Tv**,
   **heterozygous/homozygous ratio**, median depth and genotype quality, a **sex check** from chromosome X
   (outside the pseudo-autosomal regions), and histograms of the allele balance and depth. Values outside the
   usual ranges are flagged: they point to contamination, a sample swap, consanguinity or a technical problem.
6. **Known variants**: each is reported as **heterozygous**, **homozygous**, **hemizygous**, **not present**
   (a gVCF reference block, or an explicit reference genotype, covers it with enough reads), **not called**, or
   **check**. A plain VCF lists only variants, so "not called" does **not** prove absence: the position may not
   have been read. Use a gVCF to be able to say "not present".
7. **Report and downloads**: a printable **PDF report** (sample ID and name, indication, genome build, the
   regions and genes analysed, the filters applied, sample quality, known variants, the variant table and a
   detailed section for every pathogenic, likely pathogenic and uncertain variant), and the table as **Excel**,
   **TSV** and **JSON**.

<img src="fig/fig_quality.png">

**History** and **Lab settings** work as in SangerScope: every report downloaded is kept with the date, the
computer account and the analyst (`.vcfscope/history` in your user folder), and the laboratory name, address,
logo, report title, notes and sign-off lines are printed on every PDF (`.vcfscope/lab_settings.json`).

**What a VCF cannot show.** Regions with low or no coverage, copy-number changes, large deletions and
duplications, repeat expansions and structural variants are not assessed (symbolic alleles such as `<DEL>` are
counted and skipped). Indels are not left-aligned (this needs the reference genome); GATK, DeepVariant and
DRAGEN already write them left-aligned.

# 3. Command Line

```bash
vcfscope run family.vcf.gz --mother MOTHER --father FATHER --genes "CFTR,BRCA1,BRCA2" \
    --max-af 0.01 --effects "Protein-altering and splice" --known "NM_000546.6:c.743G>A" \
    --out variants.xlsx --report report.pdf
```

The variant table goes to standard output (`--format tsv|csv|json`) or to `--out` (`.tsv`, `.csv`, `.json`,
`.xlsx`). Other options: `--sample`, `--build`, `--bed`, `--gene-file`, `--margin`, `--acmg "pathogenic,likely
pathogenic"`, `--clinvar-plp`, `--zygosity`, `--inheritance "de novo"`, `--hide-poor`, `--all-filters`, `--ped`,
`--no-annotate` (nothing leaves your computer), `--analyst`.

```bash
vcfscope qc *.vcf.gz                                   # quality figures of every sample
vcfscope batch *.vcf.gz --genes BRCA1,BRCA2 --out all.tsv --report-dir reports
```

# 4. Tests

```bash
pip install -e ".[test]"
pytest -q
```

The tests run offline on `examples/trio_GRCh38.vcf`, a simulated trio on real GRCh38 reference bases with a de
novo TP53 variant, compound heterozygous CFTR variants, an inherited BRCA2 frameshift and some low-quality calls
(`tools/make_example.py` builds it).

# 5. Terms of use
See [Terms_of_use.txt](Terms_of_use.txt). Results require interpretation by a qualified expert; the automated
ACMG classification is a starting point, not a final classification.

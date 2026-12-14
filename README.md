<img src="vcfscope/assets/icon.png" width="96" align="right">

VCFScope Ver 1.0.0
==================
**Review human variant call files (VCF): quality, annotation, ACMG classification, family analysis and reports.**<br>

> **For human samples only** (genome builds GRCh37/hg19 and GRCh38/hg38). The annotation, ACMG classification,
> ClinVar, gnomAD, gene panels and the sex check are for human DNA. Do not use VCFScope for the VCF of another
> organism: its variants would be given meaningless human gene names and classifications.

VCFScope is the companion of [SangerScope](https://github.com/alrafaykhan/SangerScope): SangerScope analyses Sanger
traces, VCFScope reviews the variants of a gene panel, exome or genome from the VCF of any variant caller
(GATK, DeepVariant, DRAGEN, bcftools, FreeBayes, …). Variants found by NGS can then be confirmed by Sanger sequencing
in SangerScope.

It runs in the browser and from the command line. The VCF stays on your computer.

**⬇ Download for Windows:** [VCFScope-1.0.0-Setup.exe](https://github.com/alrafaykhan/VCFScope/releases/latest)
(then see [How to Run](#1-how-to-run) for the four steps, with pictures).

<img src="fig/fig_variants.png">

# 1. How to Run
## Windows: the setup program (recommended)
Nothing else needs to be installed: the setup program brings its own copy of Python. It installs VCFScope for
your own user account; no administrator rights are needed. Follow the four steps below.

**Step 1.** Open the [latest release](https://github.com/alrafaykhan/VCFScope/releases/latest) and click
`VCFScope-1.0.0-Setup.exe` under "Assets" to download it.

<img src="fig/install/install-1-download.png" width="760">

**Step 2.** Double-click the downloaded file. The setup program is not code-signed yet, so Windows shows a blue
**"Windows protected your PC"** window, once. This is expected: click **More info**, check that the app is
`VCFScope-1.0.0-Setup.exe`, then click **Run anyway**.

<img src="fig/install/install-2-windows-protected.png" width="860">

**Step 3.** The setup opens: accept the license, keep "Create a desktop shortcut" ticked, click **Install**, then
**Finish**. VCFScope starts.

<img src="fig/install/install-3-setup.png" width="860">

**Step 4.** From now on, start VCFScope from the **VCFScope icon on the desktop** (or the Start menu). It opens
straight in your browser, with no other window. In the program folder or a portable copy, the file to double-click
is **VCFScope.exe**, the one with the VCFScope icon. **To stop VCFScope, close its browser tab** (it stops a few
seconds later, so that reloading the page does not stop it) or click **Close VCFScope** at the top of the page.

<img src="fig/install/install-4-start-and-stop.png" width="860">

Good to know:
- **Starting it twice** opens the running copy instead of a second one.
- **If no browser opens the page** within five minutes, VCFScope stops by itself rather than keep running unseen.
- **If it does not start**, use "VCFScope (troubleshooting)" in the Start menu (or
  `troubleshooting\Start VCFScope with messages.bat` in the program folder): it shows VCFScope's messages in a
  window. The messages are also kept in `.vcfscope\vcfscope.log` in your user folder.
- **To update**, run the setup program of the new version; your settings and history are kept.

## Windows: without the blue warning
Open Windows PowerShell, paste this line and press Enter:

```
irm https://raw.githubusercontent.com/alrafaykhan/VCFScope/main/packaging/windows/install.ps1 | iex
```

It downloads the portable package of the latest release, installs it for your user account in
`%LOCALAPPDATA%\Programs\VCFScope` and creates the same shortcuts. No administrator rights are needed. If you
already downloaded `VCFScope-1.0.0-portable.zip`, run `install.ps1 -ZipPath <path to the zip>` instead. To remove
it, delete that folder and the shortcuts. (Both downloads need the repository to be public, or a signed-in
GitHub account with access to it.)

## Any system: from the source code
You need [Python](https://www.python.org) 3.11 or higher.

```bash
git clone https://github.com/alrafaykhan/VCFScope.git
cd VCFScope
pip install -e .
vcfscope app
```

`vcfscope app` starts the browser interface on your own computer (http://localhost:8502) and stops a few
seconds after its browser tab is closed (`--keep-running` keeps it running; it always keeps running with
`--address 0.0.0.0` for a laboratory server). Press "Try the example" to see a simulated trio.

## On a laboratory server (Docker)

```bash
docker build -t vcfscope .
docker run -d -p 8502:8502 -v vcfscope-data:/data --name vcfscope vcfscope
```

VCFScope has no user accounts: put the server behind your institution's login.

# 2. How to Use
1. **Add the VCF**: VCF or gVCF, plain or compressed (`.vcf.gz`), from any caller. "Remove the file" clears it
   and its results, so that another file can be added without reloading the page. Multi-allelic records are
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
3. **Review the variants**. The table opens on "All variants". The presets ("Reportable candidates": PASS, gnomAD ≤ 1%, protein-altering or
   splice; "Pathogenic / likely pathogenic"; "Rare") and the filters (caller filter, call quality, gnomAD
   frequency, effect, ACMG class, ClinVar, zygosity, genes, inheritance) choose what is shown; variants
   pathogenic or likely pathogenic in ClinVar are kept by default whatever the frequency or effect filters say.
   Click a row to see the variant: genotype and reads of each family member, annotation, ACMG criteria, and
   links to gnomAD, GeneBe, Franklin, VarSome, UCSC, ClinVar, dbSNP and OMIM.
4. **Call quality**. Every variant is rated **Good**, **Check** (look at the reads before reporting) or
   **Poor** (confirm, for example by Sanger sequencing, before reporting), from the caller's FILTER, read depth,
   genotype quality, QUAL, the share of reads carrying the variant (about 50% expected for a heterozygote,
   nearly 100% for a homozygote; below 15% suggests an artefact or mosaicism) and **strand bias** (fewer than
   10% of the variant reads on one strand while the reference reads come from both, a typical artefact; read
   from `DP4`, `ADF`/`ADR` or `SB`). For **bcftools** files, which write the read depth and the reads per strand
   in INFO (`DP`, `DP4`) and no genotype quality, these are read from INFO and the genotype quality is worked out
   from the genotype likelihoods (`PL`). **The limits are the laboratory's own**: set them in Lab settings
   ("Call quality rules", for example a higher minimum depth that your laboratory has validated); they are used by
   the browser interface and the command line, shown under "How call quality is rated" on the results, and printed
   on every PDF report. The variant tables have a "Call quality" column and filter, and give the reasons in
   "Quality notes". The rating is a guide, not a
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

**Genomes and other large files.** The file is read line by line, never decompressed in one piece, and only
what is needed is kept in memory. A panel or an exome is kept whole. For a genome (a compressed file larger than
40 MB, or more than 600,000 variants), the first reading counts the sample quality figures over the whole file and
keeps no variant; step 2 then asks for a gene panel or BED regions, and "Analyse" reads only those regions (and
the known variants to check, wherever they are). Measured on the GIAB HG002 genome (4.1 million variants,
156 MB compressed): the command line needs 24 MB for `vcfscope qc` and 159 MB for `vcfscope run --genes …`
with 10 genes (about 1 minute each); the browser interface peaks at about 750 MB, most of it the uploaded file
itself. On the command line, a genome without `--genes` or `--bed` is kept whole (about 2 GB).

**Many samples (batch):** choose "Many samples (batch)" at the top and add several VCF files at once (or one
VCF with many samples; every sample becomes its own row). One gene panel or BED file, one set of filters and the
same known variants are used for all; genome-sized files are included only with a gene panel or BED regions.
A variant found in several samples is sent to GeneBe only once. The results show:
&nbsp;&nbsp;- **Samples**: one row per sample with its variants, P/LP and VUS counts, call quality (Good/Check/Poor),
   sex and a **sample QC** status ("Check" when Ti/Tv, the het/hom ratio, depth or the share of Poor calls is outside
   the usual range).<br>
&nbsp;&nbsp;- **All variants**: the variants of every sample in one table, most relevant first; click a row to see the
   variant (with the other samples of the same file beside it).<br>
&nbsp;&nbsp;- **Sample quality** side by side, so that a contaminated, swapped or failed sample stands out.<br>
&nbsp;&nbsp;- **Known variants**: a grid of every known variant in every sample.<br>
&nbsp;&nbsp;- **Downloads**: one Excel file (samples, variants, known variants, filters), all variants as TSV, and a zip
   with one PDF report per sample. "Remove all files" clears the batch.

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

# 4. Building the Windows installer
The "Windows installer" workflow (`.github/workflows/windows-installer.yml`) builds the installer on a Windows
machine at GitHub whenever the program changes on `main` (or a `v*` tag is pushed): `packaging/windows/build.ps1`
puts an embeddable Python 3.12 with VCFScope and its dependencies together and packs it with Inno Setup. The
workflow then installs it silently, analyses the example trio with the installed copy (PDF and Excel included),
starts the browser interface, tests the PowerShell installation, and publishes `VCFScope-<version>-Setup.exe` and
`VCFScope-<version>-portable.zip` as the release `v1.0.0`. **The version stays 1.0.0**: every build replaces the
files of that one release (and points its tag at the code it was built from), and puts back its text from
`packaging/windows/RELEASE_NOTES.md`, which explains the blue "Windows protected your PC" window with a picture. The
installation pictures of this README (`fig/install/`) are drawn by
`node tools/make_install_images.js [screenshot of the start page]` (needs Playwright). To build it yourself on Windows, install
[Inno Setup 6](https://jrsoftware.org/isinfo.php) and run `powershell -File packaging\windows\build.ps1`.

# 5. Tests

```bash
pip install -e ".[test]"
pytest -q
```

The tests run offline on `vcfscope/examples/trio_GRCh38.vcf`, a simulated trio on real GRCh38 reference bases with a de
novo TP53 variant, compound heterozygous CFTR variants, an inherited BRCA2 frameshift and some low-quality calls
(`tools/make_example.py` builds it).

# 6. Terms of use
See [Terms_of_use.txt](Terms_of_use.txt). Results require interpretation by a qualified expert; the automated
ACMG classification is a starting point, not a final classification.

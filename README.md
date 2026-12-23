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

VCFScope runs in the browser and from the command line. The machine running VCFScope processes the file.
When you use a remote installation, the browser sends the file to that server.

[Review guide](REVIEW.md) · Saved cases, bookmarks, evidence, offline annotations, encryption and shared access

Try the simulated trio with **Try the example → Analyse → Needs review**. In the browser interface every analysis
is annotated with **GeneBe** (genes, HGVS names, gnomAD, ClinVar, automated ACMG): GeneBe receives the chromosome,
position, REF and ALT of each variant, nothing else. NCBI lookups (gene panels, transcript HGVS names) need a
separate tick. Opening an external database link shares its query with that site. Only use external services when
permitted for your data; for fully local analysis, use the command line with `--no-annotate`.

**⬇ Download for Windows:** [VCFScope-1.0.0-Setup.exe](https://github.com/alrafaykhan/VCFScope/releases/latest)
(then see [How to Run](#1-how-to-run) for the four steps, with pictures).

<img src="fig/fig_variants.png">

# 1. How to Run
## Windows: the setup program (recommended)
Nothing else needs to be installed: VCFScope brings its own copy of Python. It installs for your own user
account; no administrator rights are needed. The setup program itself is small (about 2 MB), so Windows checks it
in seconds; it then downloads VCFScope (about 150 MB) with a progress bar, so it needs an internet connection.
**On a computer without internet**, use the portable zip instead (see
[Windows: without the blue warning](#windows-without-the-blue-warning)). Follow the four steps below.

**Step 1.** Open the [latest release](https://github.com/alrafaykhan/VCFScope/releases/latest) and click
`VCFScope-1.0.0-Setup.exe` under "Assets" to download it.

<img src="fig/install/install-1-download.png" width="760">

**Step 2.** To check the download, get `SHA256SUMS` from the [packages page](https://github.com/alrafaykhan/VCFScope/releases/tag/packages). In PowerShell, run
`Get-FileHash .\VCFScope-1.0.0-Setup.exe -Algorithm SHA256` and compare the result with the setup entry.
Stop if they differ. Double-click the setup program. If Windows displays **"Windows protected your PC"**,
use **More info** to check the file name. Continue only if you trust the source.

<img src="fig/install/install-2-windows-protected.png" width="860">

**Step 3.** The setup opens: accept the license, keep "Create a desktop shortcut" ticked and click **Install**.
The setup downloads VCFScope with a progress bar, checks it against `SHA256SUMS` and unpacks it;
then click **Finish**. VCFScope starts. If the download fails, the setup says so and changes nothing; run it
again, or use the portable zip.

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

It downloads the portable package from the [packages page](https://github.com/alrafaykhan/VCFScope/releases/tag/packages), installs it for your user account in
`%LOCALAPPDATA%\Programs\VCFScope` and creates the same shortcuts. No administrator rights are needed. If you
already downloaded `VCFScope-1.0.0-portable.zip`, run `install.ps1 -ZipPath <path to the zip>` instead. To remove
it, delete that folder and the shortcuts. (Both downloads need the repository to be public, or a signed-in
GitHub account with access to it.)

**On a computer without internet:** download `VCFScope-1.0.0-portable.zip` from the [packages page](https://github.com/alrafaykhan/VCFScope/releases/tag/packages) on
another computer, copy it over (for
example on a USB stick), unzip it into a folder of your choice and double-click **VCFScope.exe**. Nothing needs to
be installed; to add the Start menu and desktop shortcuts, run `install.ps1 -ZipPath <path to the zip>`.

## Install on Ubuntu
You need Ubuntu 24.04 or newer (Ubuntu 22.04 comes with Python 3.10; VCFScope needs 3.11 or higher). Open the
Terminal (Ctrl + Alt + T) and run these commands one at a time.

**Step 1.** Install the basic tools (it asks for your password):

```bash
sudo apt update && sudo apt install -y git python3-venv
```

**Step 2.** Download VCFScope:

```bash
git clone https://github.com/alrafaykhan/VCFScope.git ~/VCFScope
```

**Step 3.** Install it:

```bash
cd ~/VCFScope && python3 -m venv .venv && .venv/bin/python -m pip install -c constraints.txt -e .
```

**Step 4.** Start it:

```bash
~/VCFScope/.venv/bin/vcfscope app
```

VCFScope opens in your browser; if it does not, go to http://localhost:8502. Closing the browser tab stops it.

**Optional: an icon in the applications menu**, to start VCFScope without the Terminal:

```bash
mkdir -p ~/.local/share/applications && cat > ~/.local/share/applications/vcfscope.desktop <<EOF
[Desktop Entry]
Type=Application
Name=VCFScope
Comment=Review human VCF files
Exec=$HOME/VCFScope/.venv/bin/vcfscope app
Icon=$HOME/VCFScope/vcfscope/assets/icon.svg
Terminal=false
Categories=Science;
EOF
```

Then press the Super (Windows) key, type "VCFScope" and click the icon.

**To update** to the newest files:

```bash
cd ~/VCFScope && git pull && .venv/bin/python -m pip install -c constraints.txt -e .
```

## Any system: from the source code
You need [Python](https://www.python.org) 3.11 or higher.

```bash
git clone https://github.com/alrafaykhan/VCFScope.git
cd VCFScope
python -m pip install -c constraints.txt -e .
vcfscope app
```

`vcfscope app` starts the browser interface on your own computer (http://localhost:8502) and stops a few
seconds after its browser tab is closed (`--keep-running` keeps it running; it always keeps running with
`--address 0.0.0.0` for a laboratory server). Press "Try the example" to see a simulated trio.

For development, install with `python -m pip install -c constraints.txt -e ".[test]"` and run `python -m pytest -q`.
CI, Docker and Windows builds use the same dependency constraints. To refresh them, run the command in
the header of `constraints.txt` and test the supported Python versions.

## On a laboratory server (Docker)

```bash
docker build -t vcfscope .
docker run -d -p 127.0.0.1:8502:8502 -v vcfscope-data:/data --name vcfscope \
  -e VCFSCOPE_ROLES -e VCFSCOPE_CASE_KEY_FILE=/run/secrets/review.key \
  --mount type=bind,src=/etc/vcfscope/review.key,dst=/run/secrets/review.key,readonly \
  --mount type=bind,src=/etc/vcfscope/secrets.toml,dst=/app/.streamlit/secrets.toml,readonly \
  vcfscope
```

Before running the container, export `VCFSCOPE_ROLES` and provision the two files described in [shared deployment](REVIEW.md#shared-deployment). The container runs as UID 1000 and needs read access. Keep secrets outside the build context. The example publishes only to host loopback. Use a TLS reverse proxy for remote access. Network launches require the role map and key file. All users of one instance
share lab settings and any saved report history. Use separate instances and data directories if users need
separate access to these records.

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
   AlphaMissense, BayesDel, PhyloP, the highest gnomAD frequency in any population, the inheritance of the gene, and an **automated ACMG/AMP classification** with its criteria
   and points, from [GeneBe](https://genebe.net). Only the positions of the variants (chromosome, position,
   ref, alt) are sent. GeneBe states that it is intended only for research purposes, and limits how many
   variants can be sent per day. Up to 10,000 variants, all are annotated. For a larger file, such as an exome, VCFScope
   sends the variants that matter by itself, in order of importance: those pathogenic in ClinVar, then coding and
   splice-region variants (within 20 bases), rare ones before common ones. This takes one to three minutes. The map
   used for the choice is part of the program, so nothing has to be set up. The other variants (intronic, UTR,
   intergenic) are marked "Not checked (non-coding)", which does not mean benign. "Normal base in GRCh38" marks
   places where the older GRCh37 reference was corrected later. **Annotate the rest too** sends
   them as well. Annotations already in the file from
   Ensembl VEP (CSQ) or snpEff (ANN) are read too. In the browser interface GeneBe annotation is always on; on the
   command line it is switched on with `--annotate`.<br>
&nbsp;&nbsp;- **Known variants**: a familial variant or a variant to confirm, as `17-7674220-C-T`,
   `NM_000546.6:c.743G>A` (placed on the genome by NCBI Variation Services) or an rs number.
&nbsp;&nbsp;- **Files with many people** (more than 20, such as a cohort): choose the person, and the parents, to
   read; the others are skipped.
3. **Review the variants**. The table opens on "All variants". **Needs review** selects Check and Poor calls.
   Search by gene, rs ID, position, transcript or HGVS. The search covers all pages and filters the downloads.
   The whole exome is on one page (tables above 250,000 rows are divided). Select **Prepare large downloads** for larger result sets.
   A dash for a classification count indicates missing data. Check the coverage counts before interpreting a zero. The presets ("Reportable candidates": PASS, gnomAD ≤ 1%, protein-altering or
   splice; "Pathogenic / likely pathogenic"; "Rare") and the filters (caller filter, call quality, gnomAD
   frequency, effect, ACMG class, ClinVar, zygosity, genes, inheritance) choose what is shown; variants
   pathogenic or likely pathogenic in ClinVar are kept by default whatever the frequency or effect filters say.
   Click a row to see the variant: genotype and reads of each family member, annotation, ACMG criteria, and
   links to gnomAD, GeneBe, Franklin, VarSome, UCSC, ClinVar, dbSNP and OMIM.
4. **Call quality**. A genotype with an unknown allele such as `1/.` is a **Partial call**.
   VCFScope retains observed alternate alleles for review and excludes partial proband calls from inheritance
   assignments. Missing allele depths do not count as zero. If available, a valid FORMAT/AF can supply the fraction. Every variant is rated **Good**, **Check** (look at the reads before reporting) or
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
   **TSV** and **JSON**. PDF, Excel and JSON include a timestamp, the genome build, filters, quality rules,
   annotation source counts for the reported variants and a short identifier derived from the Python sources.
   Compare that identifier with `vcfscope --version` to distinguish builds of the rolling release. In Excel,
   see the **Analysis** sheet. The variant filters do not change whole-sample QC or known-variant checks.

<img src="fig/fig_quality.png">

**Genomes and other large files.** The file is read line by line, never decompressed in one piece, and only
what is needed is kept in memory. A panel or an exome is kept whole, a large exome gVCF too: its
reference blocks are read again only where a known variant is checked. For a genome (more than
600,000 variants), the first reading counts the sample quality figures over the whole file and
keeps no variant; step 2 then asks for a gene panel or BED regions, and "Analyse" reads only those regions (and
the known variants to check, wherever they are). Measured on the GIAB HG002 genome (4.1 million variants,
156 MB compressed): the command line needs 24 MB for `vcfscope qc` and 159 MB for `vcfscope run --allow-ncbi --genes …`
with 10 genes (about 1 minute each); the browser interface peaks at about 750 MB, most of it the uploaded file
itself. On the command line, a genome without `--genes` or `--bed` is kept whole (about 2 GB).
A whole-genome gVCF also works, but is slower: a 1 GB DeepVariant gVCF (92 million lines) took about 4 minutes to read
and 4 more to analyse in the browser, with about 3.3 GB of memory. The browser accepts files up to 2 GB. For a larger
one, such as a 4 GB DRAGEN gVCF, use the `.hard-filtered.vcf.gz` file DRAGEN writes beside it, or the command line.

**Many samples (batch):** choose "Many samples (batch)" at the top and add several VCF files at once (or one
VCF with many samples; every sample becomes its own row). One gene panel or BED file, one set of filters and the
same known variants are used for all; genome-sized files are included only with a gene panel or BED regions.
For restricted regions the chosen build applies to the panel or BED file. VCFScope skips files whose
header specifies a different build and lists them with the reason. GeneBe lookups, when enabled, reuse annotations
for shared variants on the same build. The results show:
&nbsp;&nbsp;- **Samples**: one row per sample with its variants, P/LP and VUS counts, call quality (Good/Check/Poor),
   sex and a **sample QC** status ("Check" when Ti/Tv, the het/hom ratio, depth or the share of Poor calls is outside
   the usual range).<br>
&nbsp;&nbsp;- **All variants**: the variants of every sample in one table, most relevant first; click a row to see the
   variant (with the other samples of the same file beside it).<br>
&nbsp;&nbsp;- **Sample quality** side by side, so that a contaminated, swapped or failed sample stands out.<br>
&nbsp;&nbsp;- **Known variants**: a grid of every known variant in every sample.<br>
&nbsp;&nbsp;- **Downloads**: one Excel file (samples, variants, known variants, filters), all variants as TSV, and a zip
   with one PDF report per sample. "Remove all files" clears the batch.

**History is off by default.** New history files are encrypted. [Back up the key](REVIEW.md#storage-and-retention). Explicitly saved preferences still apply. In **Lab settings** you can enable
saving downloaded PDF, Excel and batch ZIP files with the date, computer account and analyst. Reports may
contain personal data. Turning history off leaves previous records on disk. Use the History page to delete
unwanted records. The default location is `~/.vcfscope/history` on the host. Set `VCFSCOPE_HOME` to change
the directory containing history and lab settings.

**What a VCF cannot show.** Regions with low or no coverage, copy-number changes, large deletions and
duplications, repeat expansions and structural variants are not assessed (symbolic alleles such as `<DEL>` are
counted and skipped). Indels are not left-aligned (this needs the reference genome); GATK, DeepVariant and
DRAGEN already write them left-aligned.

# 3. Command Line

**Migration for existing scripts**
Use `--annotate` to send chromosome, position, REF and ALT to GeneBe. Use `--allow-ncbi` for gene panels
and transcript HGVS lookups. These flags are independent. `--no-annotate` remains accepted.
For an offline search of the simulated trio, run

```bash
vcfscope run vcfscope/examples/trio_GRCh38.vcf --search chr17:7674220 --format json --out example.json
```

The following example enables both services.

```bash
vcfscope run family.vcf.gz --annotate --allow-ncbi --mother MOTHER --father FATHER --genes "CFTR,BRCA1,BRCA2" \
    --max-af 0.01 --effects "Protein-altering and splice" --known "NM_000546.6:c.743G>A" \
    --out variants.xlsx --report report.pdf
```

The variant table goes to standard output (`--format tsv|csv|json`) or to `--out` (`.tsv`, `.csv`, `.json`,
`.xlsx`). Other options: `--sample`, `--build`, `--bed`, `--gene-file`, `--margin`, `--acmg "pathogenic,likely
pathogenic"`, `--clinvar-plp`, `--zygosity`, `--inheritance "de novo"`, `--hide-poor`, `--all-filters`, `--ped`,
`--search`, `--no-annotate`, `--analyst`.

```bash
vcfscope qc *.vcf.gz                                   # quality figures of every sample
vcfscope batch *.vcf.gz --allow-ncbi --genes BRCA1,BRCA2 --out all.tsv --report-dir reports
```

# 4. Building the Windows installer
The "Windows installer" workflow (`.github/workflows/windows-installer.yml`) builds the installer on a Windows
machine at GitHub whenever the program changes on `main` (or a `v*` tag is pushed): `packaging/windows/build.ps1`
puts an embeddable Python 3.12 with VCFScope and its dependencies together and packs it with Inno Setup. The
workflow then installs it silently, analyses the example trio with the installed copy (PDF and Excel included),
starts the browser interface, tests the PowerShell installation, and publishes `VCFScope-<version>-Setup.exe` as the
release `v1.0.0`; `VCFScope-<version>-portable.zip` and `SHA256SUMS`, which the setup downloads, go to the separate
pre-release `packages` (text from `packaging/windows/PACKAGES_NOTES.md`), so the main release shows only the setup. **The version stays 1.0.0**: every build replaces the
files of that one release (and points its tag at the code it was built from), and puts back its text from
`packaging/windows/RELEASE_NOTES.md`, which includes the installation instructions and changes in this build. The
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

# 7. Contact
VCFScope is developed by **Rafay Khan**. To report a bug, suggest an improvement or ask a question:

- Email: [alrafaykhan@gmail.com](mailto:alrafaykhan@gmail.com)
- Or open an issue: [github.com/alrafaykhan/VCFScope/issues](https://github.com/alrafaykhan/VCFScope/issues)

Please say what you did, what happened and which system you use (Windows, Ubuntu…); a screenshot helps. **Do not send
patient data**: remove names and identifiers from files and screenshots first.

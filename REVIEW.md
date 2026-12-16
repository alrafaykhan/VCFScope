# Reviewing samples with VCFScope

Start with the bundled simulated trio. Choose **Try the example**, then **Analyse**. Expand **Quality overview by chromosome** and click the legend to isolate a call quality level. Under **Variants**, select a row to see read counts and compare it with another sample in the same file. Comparison follows the current filters and starts from the selected sample's alternate calls. It ignores phase. A missing call does not establish absence.

For a dark launch, use `vcfscope app --theme dark`. Stop any running desktop instance first.

## Customize the variant table

Use **Table view** to switch between **Overview**, **Read quality** and **Annotation**. With family analysis enabled, **Family** shows the available parents’ genotypes, depth and genotype quality alongside the proband. **Review** shows evidence, notes and reviewer details for single-sample analyses. Batch tables include the sample, build and source file.

Expand **Choose columns** to mix fields from different views. For example, add **ClinVar** to **Read quality** to check a call alongside its annotation. **Restore defaults** resets the current view. Gene and variant always appear, as does the sample in batch mode. Column choices only affect the table. Analysis filters determine the rows included in downloads. Allele fraction displays as a percentage, while gnomAD AF is a fraction from 0 to 1. Missing annotation values do not imply a negative finding.

### Column filters, layouts and links

- **Filter and sort columns** combines column conditions across all pages. Choose a numeric range, a case-insensitive text match, or missing values. Both ends of a range are inclusive. Sort in either direction with missing values last. **Clear column filters and sort** returns to the analysis order. These controls only change the table. For a narrower report or case, use the analysis filters or variant search and check the report count.
- Under **Choose columns**, pick a slot and select **Save layout**. Saving replaces that slot. Choose **Load layout** to reuse it or **Delete layout** to remove it. Each account has three slots per view in each mode. Only column names and order are stored in the layouts directory under VCFSCOPE_HOME. Local sessions under the same operating system account share slots.
- Quality labels use green for Good, orange for Check and red for Poor. Clinical labels use red for pathogenic or likely pathogenic, orange for uncertain or conflicting assertions and green for benign or likely benign. Read the original label and supporting evidence. Color does not establish a diagnosis.
- **Annotation** includes ClinVar search, gnomAD and PubMed links. Opening a link sends its query to the destination. Literature results may cover a gene or position. Confirm the allele and genome build before using a result.

### Review several variants

Under the table, open **Compare variants and bulk review**. Search the current page by gene or position and choose two to four variants to see them side by side. Batch comparison includes sample, file and build. Row numbers refer to the server page order. Use **Filter and sort columns** to reorder the selection list. Changing the page or result order clears the selection.

Single-sample reviewers and administrators can select up to 100 rows to bookmark, remove bookmarks or append a dated note. Check the selected count before applying an action. Only the first four appear in the comparison. Notes include the acting account. Existing evidence and classification remain intact. If a combined note exceeds 4,000 characters the entire edit is cancelled. Save a case before leaving to retain edits.

### Explore results

Use **Explore charts** to plot a distribution or compare a measure against depth. These charts use all pages after table filters. Missing measurements are excluded and the chart reports the included count. Select quality groups in the legend, zoom into a region or hover for details.

**Recent searches and filters** remembers the current analysis filters and up to nine previous combinations in the session. Choose a previous set and restore it, or clear history. A new analysis resets this list. Column filters are separate. Keyboard shortcuts use **Alt+G** for charts, **Alt+K** to clear search and **Alt+P** to return to the previous filter set. Some systems reserve these keys. The buttons provide the same actions.

### Customize Excel

In the downloads area, open **Customize Excel** and enable **Choose Excel fields**. Select additional fields in the desired order. Coordinates and alleles stay in the workbook, along with sample and file in batch mode. The supporting sheets remain available. The default workbook includes all fields. Excel downloads use the analysis filters, independent of the on-screen column filters. Customizing Excel leaves PDF, JSON and TSV outputs unchanged.

## Save and resume a case

1. Expand **Bookmark and review** on a variant. Add notes or bookmark it. A manual classification requires evidence. It never changes the automatic classification or the inheritance calculation.
2. **Save review** updates the current session. Search and **Bookmarked only** also apply to reports and snapshots. A fresh analysis clears session reviews. Save a case first.
3. In **Report and downloads**, check the row count. Open **Save a case for later review**, enter a case reference and optionally a patient reference, then select **Save case**. Use coded references when possible.
4. In **Cases**, search by case, patient or sample. Reopen a snapshot to review saved variants, update status, add evidence and inspect revision history. Changes append revisions. Concurrent edits require a refresh. Opening a case does not repeat external requests.
5. **Export case** prepares a PDF and JSON with current decisions for the entire saved selection. The JSON includes revision events. The PDF uses the current lab layout and the snapshot's original quality thresholds. To change the original sample, regions or variant selection, analyse the source file again.

A snapshot contains the selected rows, relevant family calls, original filters, report fields, known-variant results and sample QC. It does not store the raw upload. Saving is independent of report history. The first revision captures the review state at save time. Subsequent status and variant edits are logged with actor and UTC time. This is an application revision history, not an immutable regulatory audit log.

## Storage and retention

The data directory is `VCFSCOPE_HOME`, defaulting to `~/.vcfscope`. Cases are stored in `cases.sqlite`. New saved report history files and case contents use authenticated Fernet encryption. Random IDs, timestamps and sizes remain visible. Existing plaintext history is left unchanged. Exports, input files, lab settings, annotation data and the gene cache are outside this encryption boundary.

- For a local installation, the first save generates `review.key` in the data directory. Restrict access to the directory. Anyone with both the files and the key can read them. Keep a separate secure backup of the key. Losing it makes the records unreadable.
- To separate key storage, set `VCFSCOPE_CASE_KEY_FILE` to a protected file containing a Fernet key before the first save. For an existing installation, provision the **same** key. Never commit it. For a new shared installation, an administrator can generate a fresh file outside the repository with the following Python code.

```python
import os
from cryptography.fernet import Fernet

with os.fdopen(os.open("review.key", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as file:
    file.write(Fernet.generate_key())
```

- **Lab settings** controls retention. Zero keeps records indefinitely. A positive value expires cases since their last edit and history since creation. Expiry runs on admin visits. Deletions include revisions and apply to legacy history too. They do not affect external backups or previously downloaded files.
- **Lab settings** also controls paper size, section colour, detailed findings, logo, title, notes and signatures. Save and generate a sample PDF to check the design.

## Shared deployment

**The default desktop mode trusts the local user as administrator.** Keep it private. Do not expose an unauthenticated server to untrusted users. Configure TLS and one trusted [Streamlit OIDC provider](https://docs.streamlit.io/develop/concepts/connections/authentication) with the correct redirect URI, cookie secret and client credentials in the server's secret store. In the process environment, set both `VCFSCOPE_CASE_KEY_FILE` and `VCFSCOPE_ROLES`. The latter is a JSON mapping from that provider's stable subject IDs (`sub`) to roles, for example

```json
{"example-user-a":"viewer","example-user-b":"reviewer","example-user-c":"admin"}
```

The CLI checks the role map and Fernet key before starting a network listener. A local launch with roles configured performs the same checks. The server health endpoint checks availability only. Test login and access separately. For the Docker example, place the key in `/etc/vcfscope/review.key` and the Streamlit authentication configuration in `/etc/vcfscope/secrets.toml`. The latter needs an `[auth]` section containing `redirect_uri`, `cookie_secret`, `client_id`, `client_secret` and `server_metadata_url`. Register the HTTPS callback at `/oauth2callback` with your provider. Preserve the original key when upgrading an existing library.

When the roles variable is present, unauthenticated users must log in. Malformed role maps and unlisted subjects are denied. Restart the service after any change. Confirm the role boundary with test accounts before use. Role controls cover the browser app. Restrict shell, CLI, data directory and server access separately.

| Role | Browser access |
|---|---|
| viewer | Read and export all saved cases |
| reviewer | Viewer rights plus analysis, case creation, classification and status changes |
| admin | Reviewer rights plus deletion, report history and lab settings |

All roles share one case library. Deploy separate instances, directories and keys for groups requiring separate access. The revision history in desktop mode records the operating system account. Shared mode records the provider subject.

## Local annotation index

Prepare a UTF-8 tab-separated file of licensed human annotations. Each row needs `build`, `chrom`, `pos`, `ref`, `alt` and at least one annotation field. Supported annotations are `gene`, `transcript`, `hgvs_c`, `hgvs_p`, `consequence`, `clinvar`, `clinvar_review`, `gnomad_af`, `dbsnp` and `exon`. Positions are one-based. Matching flanking bases are trimmed on import. Rebuild older TSV indexes if they contained padded alleles. Duplicate normalized keys are rejected. Use GRCh37 or GRCh38, one ALT per row and a frequency between 0 and 1. A dot denotes an empty annotation. Use a versioned source name.

```bash
vcfscope index annotations.tsv --source "Lab panel 2026-01"
```

The index is built locally in SQLite. Add `--replace` to replace an existing index after successful validation. Embedded VEP/snpEff annotations take precedence over local matches. GeneBe can supplement or replace annotations only when enabled. The index does not provide gene-region lookups or transcript mapping. Use BED regions and genomic coordinates for offline work.

## Checks before deployment

- Run `python tools/benchmark_indexes.py` to create two temporary indexes of one million synthetic alleles each, verify SQLite integrity and check 100,000 random lookups. The tool checks mismatched builds and alleles and removes its scratch files. Use `--records` and `--queries` to adjust the workload. Repeat with appropriately licensed databases on the target hardware before release. Synthetic performance does not establish clinical accuracy.

- Run `python -m pytest -q` using the constrained test install. For an independent parsing check, install optional `pysam` and run `python tools/check_reference.py /path/to/NA12878_chr21.vcf.gz`. The public file used here is [Illumina hap.py's NA12878 chromosome 21 example](https://github.com/Illumina/hap.py/blob/master/example/happy/NA12878_chr21.vcf.gz), Git blob `52c4e077271b71125e31895deac7e9e905d5a6ca`. It contains 102,254 carried sequence alleles after splitting. This check compares positions, alleles, alternate copy counts and QC totals with HTSlib. It cannot validate clinical interpretations.
- To check live lookups using only the simulated trio, run the following command in an environment allowed to reach `api.genebe.net`, `eutils.ncbi.nlm.nih.gov` and `api.ncbi.nlm.nih.gov`. Inspect the JSON annotation sources, gene and known-variant status. The CLI may complete with warnings when a service is unavailable.

```bash
vcfscope run vcfscope/examples/trio_GRCh38.vcf --genes TP53 --allow-ncbi --annotate --known "NM_000546.6:c.743G>A" --format json --out smoke.json
```

- On Windows with Inno Setup and the Windows SDK, use `./packaging/windows/build.ps1 -SigningThumbprint <certificate-thumbprint>` to sign and verify the launcher and installer with a code-signing certificate in the current user's certificate store. The private key stays in the store. Without this argument the build stays unsigned. Test the installed and portable copies on Windows before distribution.

## Read alignments and phenotype overlap

After selecting a variant, expand **Genome browser**. The plot shows neighbouring calls and depth. A VCF does not contain individual alignments. Upload a SAM excerpt for the same sample and assembly, up to 25 MiB. The read view shows up to 100 overlapping primary alignments and a selectable mapping-quality threshold. It does not verify sample identity, infer support counts or directly read BAM/CRAM. Use a trusted local tool to extract the appropriate SAM region first.

**Phenotype matching** accepts HPO IDs and a local tab-delimited HPO gene mapping with columns named `gene_symbol` and `hpo_id`. It counts distinct exact terms per annotated gene among filtered rows. Terms are not expanded through the ontology. A missing match does not rule out disease.

## Panels and database management

Use **Lab settings → Gene panel library** to save, modify and remove named lists. Select a saved panel in single or batch analysis. Only gene symbols are stored. NCBI permission is still required for coordinate lookup. For offline region selection use a BED file.

Use local, appropriately licensed files for database imports. For example, replace the paths and release labels below with the ones for your deployment.

```bash
vcfscope import-vcf clinvar clinvar.vcf.gz --build GRCh38 --source "ClinVar release date"
vcfscope import-vcf gnomad gnomad.vcf.bgz --build GRCh38 --source "gnomAD release and population"
```

Each command creates a separate local SQLite index. One active index per database is supported. Use a combined file for multiple chromosomes. Allow space for both the existing and staged index during replacement. Use `--replace` to replace the entire selected index. Matching uses the assembly and exact trimmed alleles. Check the build independently where headers omit it. The importer skips filtered and symbolic alleles, ambiguous multiallelic ClinVar records and entries without the required CLNSIG or AF. Duplicates stop the import. Existing nonempty annotation fields are preserved. Complete production database releases were not tested here.

## File exchange

In **Report and downloads → SangerScope and LIMS exchange**, choose a transcript and copy the coding HGVS entries to SangerScope's Known variants field. Confirm that both tools use the same reference transcript. Rows without a coding HGVS value and transcript are excluded.

For a LIMS handoff, upload a CSV containing the headers `sample,accession` and exactly one matching accession for the selected sample. Verify the displayed mapping before downloading. The versioned JSON includes the filtered observations, sample, accession, settings and annotation sources. Treat it as sensitive. Verify the receiving system's field mapping before import. There is no direct network transfer.

## Operator checks

- Run `python tools/check_services.py` to check GeneBe, NCBI Gene and NCBI Variation with fixed public examples. All three must match for exit code zero.
- A managed Docker network can pass a trusted PEM CA bundle with `docker build --secret id=pip_ca,src="$SSL_CERT_FILE" -t vcfscope .`. The certificate bundle is mounted for dependency installation only.
- The optional Windows helper `packaging/windows/update.ps1 -PublisherThumbprint <trusted-thumbprint>` checks the latest GitHub installer asset. An administrator may schedule it with `-Apply` on a signed deployment after testing on Windows. It checks the SHA-256 digest, Authenticode signature and pinned publisher before launch. The first run has no previous digest, so independently confirm the intended release. Unsigned releases cannot be applied by this helper. No schedule is installed automatically.

**VCFScope: clinical review of human variant call files (VCF).** For human samples only (GRCh37/hg19 and
GRCh38/hg38).

## Windows: download `VCFScope-1.0.0-Setup.exe` below (under "Assets") and run it

Nothing else needs to be installed: the setup program brings its own copy of Python. It installs VCFScope for your
own user account; no administrator rights are needed.

### Installing VCFScope

1. Download the setup program and `SHA256SUMS` from the same release. In PowerShell run
   `Get-FileHash .\VCFScope-1.0.0-Setup.exe -Algorithm SHA256` and compare the result with the setup entry.
   Stop if the checksums differ.
2. Open the setup program. Windows may show **Windows protected your PC** for an unsigned or unfamiliar
   download. Check the source and file name before continuing.

3. In the setup, accept the license, keep "Create a desktop shortcut" ticked, click **Install**, then **Finish**.
4. Start VCFScope from the **VCFScope icon on the desktop** (in a portable copy: **VCFScope.exe**). It opens in your
   browser. **To stop it, close its browser tab**, or click **Close VCFScope** at the top of the page.

Installation pictures are in the [README](https://github.com/alrafaykhan/VCFScope#1-how-to-run).

### Changes in this build

- Compare up to four variants side by side, choose the columns to show and save layouts for later use.
- Filter and sort the table across pages. Use the analysis filters to choose which variants go into reports.
- Explore depth and allele fraction in interactive charts. Choose which fields to include in Excel.
- Bookmark several variants or add a note to them together. Save a case to resume review later.
- Import local ClinVar and gnomAD files for offline review. Rebuild older TSV indexes if they contain padded alleles.
- A shared server now requires a role map and a separate encryption key. See the
  [review guide](https://github.com/alrafaykhan/VCFScope/blob/main/REVIEW.md) before updating a server.
  A local desktop installation needs no account setup.

- Use **Needs review** for Check and Poor calls. Search the full result set and download all matching pages.
- GeneBe and NCBI lookups require separate permission. CLI users can supply `--annotate` and `--allow-ncbi`.
- Report history defaults to off. Existing saved preferences still apply.
- Reports identify the Python sources and show annotation coverage. Partial genotypes and missing read counts
  are handled explicitly.

### Other files

- `VCFScope-1.0.0-portable.zip`: the same program without the setup, used by the one-line PowerShell installation
  described in the README.
- macOS and Linux: see the README.

This release is updated with every new build of VCFScope; its version stays 1.0.0. Run the setup program again to
update; your settings and history are kept.

**VCFScope: clinical review of human variant call files (VCF).** For human samples only (GRCh37/hg19 and
GRCh38/hg38).

## Windows: download `VCFScope-1.0.0-Setup.exe` below (under "Assets") and run it

Nothing else needs to be installed: VCFScope brings its own copy of Python. It installs for your own user account;
no administrator rights are needed. The setup program is small (about 2 MB). After you start it, it downloads
VCFScope (about 150 MB) with a progress bar and checks it against `SHA256SUMS`, so it needs an internet
connection. **On a computer without internet**, use `VCFScope-1.0.0-portable.zip` from the
[packages page](https://github.com/alrafaykhan/VCFScope/releases/tag/packages) instead.

### The blue "Windows protected your PC" window

The setup program is not code-signed yet, so when you open it, Windows shows a blue window,
**"Windows protected your PC"**. This is expected, and it is shown once:

1. Click **More info** (the small link under the text; do not press "Don't run").
2. Check that the app is **VCFScope-1.0.0-Setup.exe**, then click **Run anyway**.

![The "Windows protected your PC" window: click "More info", then "Run anyway"](https://github.com/alrafaykhan/VCFScope/raw/main/fig/install/install-2-windows-protected.png)

You can also check the download first: in PowerShell run `Get-FileHash .\VCFScope-1.0.0-Setup.exe -Algorithm SHA256`
and compare the result with the setup's line in `SHA256SUMS` on the [packages page](https://github.com/alrafaykhan/VCFScope/releases/tag/packages). Stop if they differ.

### Then

3. In the setup, accept the license, keep "Create a desktop shortcut" ticked and click **Install**. The setup
   downloads VCFScope with a progress bar and unpacks it; then click **Finish**.
4. Start VCFScope from the **VCFScope icon on the desktop** (in a portable copy: **VCFScope.exe**). It opens in your
   browser. **To stop it, close its browser tab**, or click **Close VCFScope** at the top of the page.

All four steps, with pictures, are in the [README](https://github.com/alrafaykhan/VCFScope#1-how-to-run).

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

- The portable zip (for computers without internet) and `SHA256SUMS` are on the [packages page](https://github.com/alrafaykhan/VCFScope/releases/tag/packages).
- macOS and Linux: see the README.

This release is updated with every new build of VCFScope; its version stays 1.0.0. Run the setup program again to
update; your settings and history are kept.

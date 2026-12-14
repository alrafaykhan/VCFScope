**VCFScope: clinical review of human variant call files (VCF).** For human samples only (GRCh37/hg19 and
GRCh38/hg38).

## Windows: download `VCFScope-1.0.0-Setup.exe` below (under "Assets") and run it

Nothing else needs to be installed: the setup program brings its own copy of Python. It installs VCFScope for your
own user account; no administrator rights are needed.

### The blue "Windows protected your PC" window

The setup program is not code-signed yet, so when you open it, Windows shows a blue window,
**"Windows protected your PC"**. This is expected, and it is shown once:

1. Click **More info** (the small link under the text; do not press "Don't run").
2. Check that the app is **VCFScope-1.0.0-Setup.exe**, then click **Run anyway**.

![The "Windows protected your PC" window: click "More info", then "Run anyway"](https://github.com/alrafaykhan/VCFScope/raw/main/fig/install/install-2-windows-protected.png)

### Then

3. In the setup, accept the license, keep "Create a desktop shortcut" ticked, click **Install**, then **Finish**.
4. Start VCFScope from the **VCFScope icon on the desktop** (in a portable copy: **VCFScope.exe**). It opens in your
   browser. **To stop it, close its browser tab**, or click **Close VCFScope** at the top of the page.

All four steps, with pictures, are in the [README](https://github.com/alrafaykhan/VCFScope#1-how-to-run).

### Other files

- `VCFScope-1.0.0-portable.zip`: the same program without the setup, used by the one-line PowerShell installation
  described in the README.
- macOS and Linux: see the README.

This release is updated with every new build of VCFScope; its version stays 1.0.0. Run the setup program again to
update; your settings and history are kept.

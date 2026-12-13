# Moving the courses to a new iic-osic-tools image

Every UofT ASIC course runs in the IIC-OSIC-TOOLS image, `hpretl/iic-osic-tools`, or in its Dev
Containers variant, `hpretl/iic-osic-tools-devcontainer`. The workspace pins a tag of it, and
each course pins the same tag, or the image's digest, in its Makefiles, its checkers (the
scripts that grade a lab), its CI workflows and the pages of its site. The pages also quote
outputs that came from that image. IIC-JKU publishes a new tag
every few months. This page is the procedure for moving every repository to a new tag, and for
checking that each course still works and still says what its tools print.

Students clone the `workspace` repository, so this page lives in the hub repository,
`uoftasic/edu`, where students don't see it. Nothing under `maintainers/` is published to edu.uoftasic.com.

On this page, `OLD` and `NEW` stand for the two tags, such as `2026.08` and `2026.11`.

## The repositories

The commands on this page assume a parent folder, `~/uoftasic-edu`, with a checkout of each
repository in the folder named in the second column.

| Repository | Local folder | What pins the image |
|---|---|---|
| `uoftasic/klayout-magic-pcells` | `klayout-magic-pcells` | the digest, in `scripts/in_image.sh`, `tools/screenshots/` and the parity workflow |
| `uoftasic/workspace` | `workspace` | the tag, in the Dev Container, the start scripts, `pdk/volare.lock` and the README; it also vendors a copy of klayout-magic-pcells, which students get with `git pull` |
| `uoftasic/asic-workspace` (the VS Code extension) | `vscode-workspace` | the default tag, used when a folder has no `pdk/volare.lock` |
| `uoftasic/course-template` | `course-template` | DD105-A's digest and image size, quoted in `REFERENCE-SOLUTION-CI.md` |
| the courses, all under `uoftasic/`: `ad101`, `ad102`, `ad103`, `ad104-m`, `ad104-k`, `ic101`, `ic102-a`, `ic102-d`, `pcb101`, `dd101` to `dd104`, `dd105-a`, `dd105-b` | the course id | the tag or the digest, and every quoted tool version and output |
| `uoftasic/edu` (this hub) | `edu` | nothing at present; the catalog names tools, not versions |

## Order of work

1. Read the new image: its digests, its tool and package versions, its environment, its bundled
   helpers and KLayout packages, and its PDK files. Everything after this step uses what you find.
2. Release klayout-magic-pcells pinned to the new digest.
3. Move the workspace: the Dev Container, the start scripts, `.designinit`, `pdk/volare.lock`, and
   the vendored copy of the plugin. Then run its smoke test, `scripts/smoke_test.sh`.
4. Move the VS Code extension's default tag.
5. Update `course-template`.
6. Move each course, and check it on both images.
7. Check the hub, and run `maintainers/check_image_pins.py` from this repository over every
   repository.

Do the work on a branch named `image-NEW` in each repository. A worktree per repository keeps the
old checkout next to the new one for the comparisons in step 6:

```bash
cd ~/uoftasic-edu
git -C ad104-k fetch origin
git -C ad104-k worktree add ../ad104-k-NEW -b image-NEW origin/main
```

Edit in the worktrees, but don't mount one in a container where git runs: a worktree's `.git` is
a file that points to a path on the host, and git fails inside the container. For those runs,
clone the branch into a scratch folder, for example
`git clone -b image-NEW ad104-k /tmp/ad104-k-NEW`, and mount the clone.

## 1. Read the new image

Pull the OLD and NEW tags of both variants, and record the digests:

```bash
for t in OLD NEW; do
  docker pull hpretl/iic-osic-tools:$t
  docker pull hpretl/iic-osic-tools-devcontainer:$t
done
docker image ls --digests | grep iic-osic-tools
```

The two variants have different digests. Courses that pin a digest pin the
`hpretl/iic-osic-tools` one. For the download size that the workspace README and IC101 quote, add up
the layer sizes that `docker manifest inspect -v hpretl/iic-osic-tools-devcontainer:NEW` lists
under the amd64 entry, and again under the arm64 entry. `docker image ls` gives the unpacked size.

Run each of the following in both images and diff the two outputs. Save every output: the commit
messages in later steps quote them. The image's entrypoint starts the desktop unless it is given
`--skip`. Put a block of commands in a script, mount its folder, and run it with a login shell:

```bash
docker run --rm -v "$PWD:/w" hpretl/iic-osic-tools:NEW --skip bash -l /w/versions.sh > versions-NEW.txt
```

**Tool versions.** This script, `versions.sh`, prints the version of each tool the courses use:

```bash
for t in klayout magic netgen ngspice xschem yosys openroad iverilog verilator sby librelane \
         cocotb-config kicad-cli python3; do
  command -v $t >/dev/null || { echo "$t: -"; continue; }
  case $t in
    klayout)   v=$(klayout -v 2>&1) ;;
    magic)     v=$(magic --version 2>&1) ;;
    netgen)    v=$(echo quit | netgen -batch 2>&1 | grep -m1 -i "netgen.*[0-9]") ;;
    ngspice)   v=$(ngspice -v 2>&1 | grep -m1 -i "ngspice-") ;;
    xschem)    v=$(xschem -v 2>&1 | grep -m1 -i xschem) ;;
    openroad)  v=$(openroad -version 2>&1 | tail -1) ;;
    iverilog)  v=$(iverilog -V 2>&1 | head -1) ;;
    *)         v=$($t --version 2>&1 | head -1) ;;
  esac
  echo "$t: $v"
done
for p in sky130A gf180mcuD ihp-sg13g2; do echo "$p: $(tr '\n' ' ' < $PDK_ROOT/$p/SOURCES)"; done
```

Courses also quote tools this loop doesn't cover, such as nextpnr, Surfer, OpenSTA and
GTKWave. Before you change a course, look at which versions its pages name, and check those too.

**Environment.** Diff the login environment, `env | sort` under `bash -lc`, and the scripts that
set it, `cat /etc/profile.d/*`. A variable that the new image sets or changes can break a course
whose tool versions all look harmless: in 2026.11, `UVM_HOME` pointed at a UVM without
`uvm_pkg.sv`, and every DD105-A build failed.

**Python packages.** Diff `python3 -m pip list --format=freeze`. Read the release notes of every
package whose major or minor version changed and that a course imports: cocotb, pyuvm,
ipykernel, numpy, matplotlib, klayout, gdstk.

**Bundled helpers.** Diff the versions of `uv`, `ciel`, `gdstk` and `git`, and the Python versions
that `uv python list` offers. IC102-A and IC102-D install a pinned Python with uv, and the pin
depends on what the image's uv can fetch.

**KLayout packages.** List the Salt packages the image installs in both images, for example with
`find / -name grain.xml -path '*salt*' 2>/dev/null`. A new package can add menus, toolbars and
docked panels. Some courses have screenshot rigs, scripts that drive a tool's GUI in a container
and save the screenshots their pages show; a rig that clicks at fixed positions then needs new
positions.

**PDKs.** List `$PDK_ROOT` (new PDKs appear there), each PDK's `libs.ref` folder, and every file
under the course PDKs, then diff the lists:

```bash
for t in OLD NEW; do
  docker run --rm hpretl/iic-osic-tools:$t --skip bash -lc 'cd $PDK_ROOT && ls &&
    for p in sky130A gf180mcuD ihp-sg13g2 ihp-sg13cmos5l; do echo "== $p"; ls $p/libs.ref; done &&
    find sky130A gf180mcuD ihp-sg13g2 ihp-sg13cmos5l -type f | sort' > pdk-files-$t.txt
done
diff pdk-files-OLD.txt pdk-files-NEW.txt
```

A file that is only gzipped in the new image, or that moved, breaks every checker that opens it
by name. Use `cmp` or `zcmp` on the files that the courses read, such as the Liberty files, the
ngspice models and the Magic tech files, to learn whether any number can change.

**Users and permissions.** Check what the `designer` user of the Dev Containers variant can do,
such as whether `sudo -n true` succeeds. The workspace's `scripts/configure_vnc_desktop.sh` runs
some steps only with sudo, and PCB101's getting-started page says what the user can install.

## 2. Release klayout-magic-pcells

The plugin pins the image by digest, so it has to be released before the workspace can vendor
it. Work on its `image-NEW` branch. `scripts/in_image.sh` reads `KMP_IMAGE`, so you can run the
plugin's checks in the new image before you change any pin:

```bash
export KMP_IMAGE=hpretl/iic-osic-tools@sha256:<NEW digest>
scripts/test.sh
scripts/manifest.sh --check
scripts/gaps.sh --check
scripts/parity.sh --pdk sky130A --quick
scripts/parity.sh                     # every PDK, full sweep
```

Then change the digest in `scripts/in_image.sh`, `tools/screenshots/cli.sh`,
`tools/screenshots/take.sh` and `.github/workflows/parity.yml`, and `NOTICE`'s list of the
image's commits. Rebuild the manifests and the PDK data with `scripts/manifest.sh`, and the gap
tables with `scripts/gaps.sh`. Each of these files records the image and tool versions it came
from, so expect those lines to change. Read every other change, and find the cause of each one
before you accept it.

The parity run compares the DRC results of each generator's default device with a committed
baseline. When a baseline changes, find out whether Magic or the PDK's rule deck caused it, for example
by running the new Magic with the old tech file. Rewrite a baseline (`--update-baseline`) only
for a change that comes from the tools, and record anything that belongs upstream in
`docs/upstream-issues.md`. Update the tested versions in the README, `guide.md` and the design
notes, and run again every command whose output those documents quote. Release with the
repository's release procedure, which squashes the work into one `Version X.Y.Z` commit and tags
it.

## 3. Move the workspace

**Tags.** Change the tag in `.devcontainer/devcontainer.json`, in `DOCKER_TAG` in
`scripts/start_vnc.sh`, `scripts/start_vnc.bat`, `scripts/start_vnc_apple.sh` and
`scripts/start_x.sh`, and in the README, with the download size from step 1.

**`pdk/volare.lock`.** Run the two commands that the file names, in the new image:

```bash
ciel output --pdk-family sky130
cat /foss/pdks/sky130A/SOURCES
```

Set `VOLARE_BUILD` to the open_pdks commit they print, and `IMAGE_TAG` to `NEW`. Update the
comment that says which image and ciel version `VOLARE_BUILD` was read from.

**`common/.designinit`.** Its comments describe how the image behaves, and each was measured
in a particular image. Check every one in the new image. These commands check the ones about
the PDK switcher, the environment and the standard cell libraries:

```bash
echo "PDK=$PDK PDKPATH=$PDKPATH STD=$STD_CELL_LIBRARY"
echo "KLAYOUT_PATH=$KLAYOUT_PATH SPICE_USERINIT_DIR=$SPICE_USERINIT_DIR"
command -v sak-pdk sak-pdk-script.sh
grep -n "KLAYOUT_PYTHONPATH\|GF_PDK_OPTION" "$(command -v sak-pdk-script.sh)" | tail -4
(export PDK=sky130A; echo "PDKPATH after exporting PDK alone: $PDKPATH")
bash -c 'set -euo pipefail; . sak-pdk-script.sh sky130A >/dev/null 2>&1; echo survived'; echo "rc=$?"
for p in $(ls $PDK_ROOT); do echo "$p: $(ls $PDK_ROOT/$p/libs.ref 2>/dev/null | tr '\n' ' ')"; done
python3 -c "import ipykernel; print(ipykernel.__version__)"
```

When a comment still holds, add `NEW` to the images it names. When it no longer holds, change
the code that depends on it, and rewrite the comment to say what each image does. When the image
adds a PDK, add its row to the `STD_CELL_LIBRARY` table, with the library that `sak-pdk-script.sh` picks, and
check under `set -euo pipefail` that sourcing `.designinit` with `ASIC_EDU_PDK` (the variable
that selects a PDK in the workspace) set to it gives a library whose folder exists in
`libs.ref`.

**Work-arounds.** `scripts/devcontainer/on_create.sh`, `scripts/configure_vnc_desktop.sh` and the
other Dev Container scripts work around problems in particular images. Each explains its
work-around in a comment. If the new image fixes the problem, take the work-around out in its own
commit.

**The plugin.** Vendor the release from step 2:

```bash
scripts/update_klayout_plugin.sh vX.Y.Z
```

The script stages the new copy and `klayout/PLUGIN_VERSION`. Change the plugin version in the
README too.

**Checks.** Run the smoke test in the new image, from a clone of the workspace's `image-NEW`
branch:

```bash
docker run --rm -v "$PWD:/foss/designs" hpretl/iic-osic-tools:NEW --skip \
  bash -lc 'bash /foss/designs/scripts/smoke_test.sh'
```

It should end with `=== All checks passed ===` and name the plugin version you vendored. Run it
in the old image as well and diff the two outputs. Then open the folder in VS Code with **Dev
Containers: Rebuild Container** and check that `scripts/devcontainer/on_create.sh` and
`scripts/devcontainer/post_start.sh` succeed and that the desktop opens.

Make one commit for each part: the image move, each work-around removed, the new PDK rows, and
the plugin.

## 4. Move the VS Code extension

In `vscode-workspace`, change `DEFAULT_IMAGE_TAG` in `src/config.ts` and the default named in
the `uoftasic.imageTag` description in `package.json`. If the image adds PDKs, add them to
`KNOWN_PDKS` and `DEFAULT_IMAGE_PDKS` in `src/pdk.ts` and to the values `uoftasic.defaultPdk`
accepts. The tests model a particular image (its PDK folders, its tag and its KLayout
technology names), so update them to the new one. Run the unit, integration and e2e tests against
the workspace's `image-NEW` branch, with `UOFTASIC_WORKSPACE_PATH` set to a checkout of it. Add the change
to the `Unreleased` section of `CHANGELOG.md`, and release the extension once the workspace has
merged.

## 5. Update course-template

`REFERENCE-SOLUTION-CI.md` uses DD105-A as its example. Change the digest it quotes, the image's
download and unpacked sizes, and say which image any times in its tables were measured on.

## 6. Move each course

### Find what names the old image

Run `check_image_pins.py` (see [below](#checking-pins-with-check_image_pinspy)) over the course, and
search for the rest by hand:

```bash
git grep -n 'OLD'                                     # the tag, in any context
git grep -n '<first 8 hex digits of the OLD digest>'  # shortened digests
git grep -nE 'Magic 8\.3\.|KLayout 0\.30\.|[Nn]etgen 1\.5\.|Yosys 0\.|Verilator 5\.|cocotb 2\.|pyuvm|ngspice-'   # edit for OLD's versions
git grep -nE 'libs\.(ref|tech)/[^ ]*\.(lib|spice|tech|lyp|gds)\b'   # PDK paths a checker opens
git grep -nE 'failed pin matching|Netlists do not match|Circuits match|match uniquely'
```

The last search finds checkers, and the hints they print for students, that are keyed to a
tool's exact verdict line. Check each one against what the new version prints.

### Check the course on both images

A course moves when everything it tells a student is still true in the new image. Check that
on both images, so that every difference you find comes from the image and not from your setup.

- **Mount it the way students have it.** Mount a clone of the workspace at `/foss/designs` and
  the course at `/foss/designs/modules/<course>`, or run the course's own `docker run` line from
  its README. Mount clones, not worktrees, as [Order of work](#order-of-work) explains.
- **Starters fail, solutions pass.** Every lab's starter has to fail where the page says it fails,
  with the message the page shows. Its solution or reference has to pass. Run both, in both
  images.
- **Run every quoted command and diff the outputs.** For each command that a page or README
  prints with its output, run it in both images, save both outputs, and diff them. Don't compare
  by reading. Where the outputs differ, paste the new output into the page. Where they are the
  same, the page needs no change. Read the output of every checker that passes too: in 2026.11,
  DD104's Lab 01 checker still passed, but it reported 256 of the 512 vectors where the right
  count was 262, because cocotb 2.1 moved a field it read from `results.xml`.
- **Run guide examples in throwaway copies.** Copy the course to a scratch folder before running
  examples that write files, so that nothing generated ends up in the commit.
- **Rerun the screenshot rigs and diff the pixels.** Rebuild the course's rig image, such as
  `asic-edu/gui-rig:NEW`, from the new tag as the rig's README describes, run every step file
  (the script of GUI actions for each lab), and compare each shot with the
  committed one, for example with ImageMagick's `compare -metric AE`. Scrollbars, text cursors and
  temporary file names differ from run to run. Any other change shows that something in the tool
  behaves differently, and the text next to that shot may need to change too.
- **Measure times serially on an idle machine.** Run labs one at a time, with the course's CPU
  and memory limits (DD105-A uses `--cpus 2 --memory 3g`). Don't quote a time measured while other
  containers were running.
- **Render the site.** Run `quarto render docs`, the PDF build that the course README gives, and
  `scripts/check_site.py`.

### Commit

Make one commit, `Image: move the labs to iic-osic-tools NEW`, with a separate commit before it
for any fix to a problem that was already there in the old image. The message says:

- which pins and quoted versions changed;
- what the new image broke and how the course works around it;
- each number that changed, as old and new values, and the command and image that produced the
  new value;
- how the course was checked on both images: which targets, starters and solutions, and which
  workspace commit and plugin version were mounted;
- what was not done, such as screenshots not retaken or figures not rerun.

## Changes that break courses

Each example comes from the 2026.11 move.

| What changed in the image | What it broke |
|---|---|
| An environment variable | 2026.11 set `UVM_HOME` to Verilator's UVM, which has no `uvm_pkg.sv`; every DD105-A build failed until `uvm.mk` used the course's own UVM. |
| A Python package's major or minor version | pyuvm 5.0.0 no longer exports `access_e`, `check_t`, `path_t` and `uvm_resp_t` (DD105-B). cocotb 2.1 moved each test's simulated time from `sim_time_ns` to a `sim_time_duration` property in `results.xml` (DD104's verdict script) and loads Python only through `GPI_USERS` (DD105-B's `pyuvm.mk`). |
| A PDK file is only gzipped | The sky130 Liberty files became `.lib.gz` only. AD104-M's and AD104-K's `mktiming.py` and DD102's `make area` failed on the old path, and every Liberty path in DD103 had to change. |
| A tool's verdict wording | netgen 1.5.332 prints `Netlists do not match` where 1.5.323 printed `Top level cell failed pin matching` for some pin faults. AD104-M's and AD104-K's hints keyed on the old line, and IC102-A's pages quoted it. Key a checker on what is wrong with the netlist, not on the wording of the verdict. |
| Extraction, synthesis or placement results | Magic 8.3.706 extracts more capacitors from the AD104 inverters, so Lab 05's delays changed. nextpnr places differently, so DD102's timing figures changed. Yosys 0.71 maps latches in `dfflibmap` (DD103) and names cells and processes differently (DD102, DD103). LibreLane 3.1.0.dev6 builds larger dies (DD103). |
| Simulator behaviour | Verilator 5.054 draws constrained random values differently (DD105-A). Icarus Verilog reads undriven `logic` outputs as x instead of z and words its errors differently (DD102). |
| A tool's dialogs | Magic 8.3.706 no longer asks to save the foundry's read-only cells after DRC, so AD104-M's save steps and one screenshot changed. |
| A new KLayout Salt package | `klayout_em_export` adds an EM menu, toolbar buttons and a docked panel, which narrow the layout view; AD104-K's rig has about 70 shots with click positions that moved. |
| A bundled helper | The image's uv offers a newer CPython, so IC102-A and IC102-D could pin 3.11.18, the version on the CI runner that Tiny Tapeout's checks use. |
| New PDKs | asap7 and ics55 needed rows in `.designinit`'s `STD_CELL_LIBRARY` table and entries in the extension's PDK list. |
| The user's permissions | The Dev Containers user gained passwordless sudo, which changed what `configure_vnc_desktop.sh` does and what PCB101 says about installing KiCad. |

Some problems come from the test setup rather than from the image:

- A git worktree mounted as `/foss/designs` breaks git in the container. Mount a clone.
- `.designinit` doesn't export `KMP_PY`, which klayout-magic-pcells' `kmp` command needs, so a
  `kmp` run by hand in the container fails until you set it.
- klayout-magic-pcells names each PCell variant `__kmp_<hash>`, and the hash changes with every
  image. Don't quote it in course text.
- `grep -v '^\[INFO\]'` also drops the `[INFO]: COUNT` lines of Tiny Tapeout's precheck, which
  IC102-A runs. Filter
  log noise with a pattern that can't match a result line.

## Changes that need the course author

Changing a pin, a path or a quoted output doesn't need the author. Changes to what a lab teaches
do:

- A page that explains a tool's behaviour that changed, such as how Verilator draws constrained
  values, or how Yosys maps latches.
- A planted problem that the new image removes. In IC102-D Lab 04, the AI-written pull request's
  planted mistake named cocotb 2.0.1, the version in the 2026.08 image. 2026.11 ships cocotb
  2.1.0, the version on Tiny Tapeout's CI runner, so the planted mistake had to change.
- Screenshots whose new layout needs decisions about framing or about which panels to show.
- A course that can't move yet. Leave its pins on `OLD`, fix only what works on both images, and
  say in the course's README and commit message what has to change before it can move.
- A sentence that records where a figure was measured ("measured on `hpretl/iic-osic-tools:OLD`").
  The author decides whether to rerun the figure or to keep the record as it is.

## Merging the changes

Open one pull request per repository, from its `image-NEW` branch. Merge them in this order:

1. klayout-magic-pcells, released and tagged.
2. The workspace. Students get the new image from it, so the course pages that quote new outputs
   should merge soon after it, and not before it.
3. The VS Code extension, then its release.
4. course-template.
5. The courses. Each pull request says which workspace commit and plugin version it was checked
   with.
6. The hub, if its catalog names a tool or version that changed.

After the merges, run `check_image_pins.py` over a fresh checkout of every repository's `main`.
Only accepted references, comparisons and the courses that are staying on `OLD` should be left.

## Checking pins with check_image_pins.py

`check_image_pins.py`, in this folder, searches local checkouts for references to the image and
lists the ones that don't name the target tag or digest. It needs Python 3.8 or later and
nothing else. It finds:

- image names with a tag (`hpretl/iic-osic-tools:OLD`, the `-devcontainer` variant, and the
  courses' local `asic-edu/gui-rig` and `asic-edu/shot-rig` images);
- image names with a digest, including digests shortened to 8 or more characters;
- `DOCKER_TAG`, `IMAGE_TAG` and `DEFAULT_IMAGE_TAG` assignments;
- prose that names the image followed by a tag, such as `IIC-OSIC-TOOLS 2026.08`.

```bash
cd ~/uoftasic-edu
python3 edu/maintainers/check_image_pins.py --tag NEW \
  --digest sha256:<hpretl/iic-osic-tools digest> \
  --digest sha256:<hpretl/iic-osic-tools-devcontainer digest> \
  workspace-NEW vscode-workspace-NEW course-template-NEW ad101-NEW ...
```

Each argument is a checkout, or a folder whose subfolders are checkouts. Each reference that
doesn't match the target is listed as one of:

| Status | Meaning |
|---|---|
| `stale` | It names another tag, or a digest that matches no `--digest`. |
| `comparison` | It names another tag, but `NEW` appears on the same line or on a line next to it, as in "on 2026.08 and 2026.11 the switcher ends with". |
| `accepted` | It names another tag, but `image-pins-accept.txt` lists it. |
| `unchecked` | It is a digest, and no `--digest` was given. |

The script exits with 1 if any reference is stale and with 0 otherwise. `--stale-only` hides
the other statuses, and `--exclude GLOB` skips files.

`image-pins-accept.txt`, next to the script, lists references that a person has read and
decided to keep, such as the vendored plugin's design notes, released changelog entries, and test
fixtures. Each line holds a repository (the last part of its GitHub URL), a path glob, and
optionally the tag or digest the entry covers, separated by spaces:

```
asic-workspace   test/unit/*.test.ts   2026.08   # tag-parsing fixtures
```

Add an entry with a comment that says why it stays.

The script only finds a tag that follows an image name or a tag variable. A sentence such as
"the tag is currently `2026.11`", or a tag on the line after the image name, needs the
`git grep -n 'OLD'` search from step 6.

## 2026.11 notes

The 2026.08 to 2026.11 move, for reference in the next one.

| | 2026.08 | 2026.11 |
|---|---|---|
| `hpretl/iic-osic-tools` digest | `sha256:3c371645b19c…` | `sha256:bc8a36ad88a3…` |
| `hpretl/iic-osic-tools-devcontainer` digest | `sha256:b77dd4504a82…` | `sha256:8c8e26d83988…` |
| open_pdks (sky130A, gf180mcuD) | `026824c7` | `1689ac3f` |
| KLayout, Magic, netgen | 0.30.11, 8.3.681, 1.5.323 | 0.30.14, 8.3.706, 1.5.332 |
| Yosys, OpenROAD | 0.68, 26Q3-1621 | 0.71, 26Q4-2518 |
| Verilator, cocotb, LibreLane | 5.050, 2.0.1, 3.1.0.dev3 | 5.054, 2.1.0, 3.1.0.dev6 |
| ciel, ipykernel | 2.6.1, 7.3.0 | 3.3.0, 7.4.0 |
| New PDKs | | asap7, ics55 |
| klayout-magic-pcells | v0.6.4 | v0.6.5 |

- ngspice-47, XSchem 3.4.8RC and Python 3.12.3 are the same in both images, and the sky130A
  ngspice and XSchem files are identical, so AD102's and AD103's numbers didn't change.
- The workspace's ipykernel 7.4.0 install and AD101's `kernel_fix.py` were removed, because the
  image ships 7.4.0.
- DD105-B stays on 2026.08 until its testbenches are ported to pyuvm 5: on 2026.11, `labs/ref`,
  Labs 06 and 07 and parts of its selftest fail. Its `pyuvm.mk` already sets `GPI_USERS`, so Labs
  01 to 05 pass on 2026.11.
- Left for the course authors after the move: AD104-K's screenshots, which still come from
  2026.08; DD105-A's Lab 03 trap examples and its `make cov` and `make regress` figures, which still show
  Verilator 5.050's numbers; DD105-A's waveform screenshot rig, which still defaults to
  `asic-edu/shot-rig:2026.08`; and DD104's records of figures measured on 2026.08.
- The workspace's `scripts/desktop/make_wallpaper.sh` still names `asic-edu/shot-rig:2026.08` in
  its usage comment, and needs the new tag.

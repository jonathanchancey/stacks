import re
from pathlib import Path
from shutil import copyfile

# only the preview should use albedo's parent-mediated renderer. the rest of
# the ui needs gateway mode to connect to the local api.
mode = re.compile(r'import\{\w+ as (\w+)\}from"\./mode-[\w-]+\.js";')
output = Path("/previews")

for view in Path("/nix/store").glob("*-albedo-web-*/assets/ArtifactView-*.js"):
    shell = view.parents[1] / "artifact-frame/index.html"
    source = view.read_text()
    if not shell.is_file() or "albedo-artifact-ready" not in source:
        continue
    patched, count = mode.subn(r"const \1=true;", source)
    if count != 1:
        continue

    copyfile(shell, output / "index.html")
    assets = output / "assets"
    assets.mkdir(exist_ok=True)
    (assets / view.name).write_text(patched)
    break
else:
    print("unrecognized albedo preview bundle, keeping the upstream renderer")

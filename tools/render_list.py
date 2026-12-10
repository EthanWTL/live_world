"""Render DATA_LIST.md from a template, turning demo placeholders into links to real files.

Placeholder syntax inside the template:
    {{D:FolderName|label1|label2}}  -> [label1](demos/FolderName/<1st mp4>) · [label2](demos/FolderName/<2nd mp4>)
Files are taken from demos/FolderName/*.mp4 in sorted order. Missing labels fall back to the file stem.

Also writes notes/demo_index.md (every demo with duration / resolution / fps) and prints
folders that the template never references, so nothing found gets silently dropped.

Usage: python -I tools/render_list.py <template.md> <live_world_root>
"""
import json
import os
import re
import subprocess
import sys

FFPROBE = "/sfs/gpfs/tardis/project/sds-rise/ethan/miniforge3/envs/lyra2/bin/ffprobe"
PAT = re.compile(r"\{\{D:([^|}]+)((?:\|[^|}]*)*)\}\}")


def probe(path):
    r = subprocess.run([FFPROBE, "-v", "error", "-select_streams", "v:0", "-show_entries",
                        "format=duration,size:stream=width,height,avg_frame_rate", "-of", "json", path],
                       capture_output=True, text=True)
    j = json.loads(r.stdout or "{}")
    s = (j.get("streams") or [{}])[0]
    f = j.get("format", {})
    num, den = (s.get("avg_frame_rate") or "0/1").split("/")
    fps = float(num) / float(den) if float(den) else 0.0
    return float(f.get("duration", 0)), int(f.get("size", 0)), s.get("width"), s.get("height"), fps


def main():
    template, root = sys.argv[1], sys.argv[2]
    demos = os.path.join(root, "demos")
    text = open(template, encoding="utf-8").read()
    used, errors = set(), []

    # Probe every demo first, so the header can carry live totals ({{STATS}}).
    index = {}  # folder -> [(file, duration, size, width, height, fps), ...]
    for folder in sorted(os.listdir(demos)):
        d = os.path.join(demos, folder)
        if os.path.isdir(d):
            index[folder] = [(f, *probe(os.path.join(d, f)))
                             for f in sorted(os.listdir(d)) if f.endswith(".mp4")]

    def repl(m):
        folder = m.group(1).strip()
        labels = [x.strip() for x in m.group(2).split("|")[1:]] if m.group(2) else []
        if folder not in index:
            errors.append(f"missing folder: {folder}")
            return f"(缺 demos/{folder})"
        files = [x[0] for x in index[folder]]
        if len(labels) > len(files):
            errors.append(f"{folder}: {len(labels)} labels but {len(files)} files")
        used.add(folder)
        out = []
        for i, f in enumerate(files):
            label = labels[i] if i < len(labels) and labels[i] else os.path.splitext(f)[0]
            out.append(f"[{label}](demos/{folder}/{f})")
        return " · ".join(out)

    rendered = PAT.sub(repl, text)
    n_used = sum(len(index[f]) for f in used)
    gb_used = sum(x[2] for f in used for x in index[f]) / 1e9
    rendered = rendered.replace("{{STATS}}", f"{n_used} 个 demo，{len(used)} 个文件夹，{gb_used:.2f} GB")
    for tok in re.findall(r"\{\{[^}]*\}\}|\b[A-Z_]+_PLACEHOLDER\b", rendered):
        errors.append(f"unrendered token: {tok}")
    for folder, items in index.items():
        for x in items:
            if re.search(r"[\s()\[\]<>]", x[0]):
                errors.append(f"filename would break a markdown link: {folder}/{x[0]}")
    with open(os.path.join(root, "DATA_LIST.md"), "w", encoding="utf-8") as fo:
        fo.write(rendered)

    # Demo index with probe info.
    rows, total = [], 0
    for folder, items in index.items():
        for f, dur, size, w, h, fps in items:
            total += size
            rows.append(f"| {folder} | [{f}](../demos/{folder}/{f}) | {dur:.1f} s | {w}×{h} | {fps:.2f} | {size / 1e6:.1f} MB |")
    with open(os.path.join(root, "notes", "demo_index.md"), "w", encoding="utf-8") as fo:
        fo.write("# Demo 索引（自动生成，勿手改）\n\n")
        fo.write(f"共 {len(rows)} 个文件，{total / 1e9:.2f} GB。由 `tools/render_list.py` 生成。\n\n")
        fo.write("| 文件夹 | 文件 | 时长 | 分辨率 | fps | 大小 |\n|---|---|---|---|---|---|\n")
        fo.write("\n".join(rows) + "\n")

    all_folders = {f for f in os.listdir(demos) if os.path.isdir(os.path.join(demos, f))}
    for e in errors:
        print("ERROR", e)
    for f in sorted(all_folders - used):
        print("UNREFERENCED", f)
    print(f"rendered: {len(used)} folders referenced, {len(rows)} demo files indexed")


if __name__ == "__main__":
    main()

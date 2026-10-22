"""Replace one block of lines in a source file with the content of a snippet file.

Usage:
  python3 apply-block.py FILE SNIPPET --start-contains TEXT (--end-contains TEXT | --end-line TEXT)

The block starts at the only line of FILE that contains the start text (inclusive) and ends before
the first later line that contains the end text (--end-contains) or whose stripped content equals the
end text (--end-line). Nothing is written unless both are found; the exit code is then non-zero.
"""
import argparse
import sys
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("file", type=Path)
parser.add_argument("snippet", type=Path)
parser.add_argument("--start-contains", required=True)
end = parser.add_mutually_exclusive_group(required=True)
end.add_argument("--end-contains")
end.add_argument("--end-line")
args = parser.parse_args()

lines = args.file.read_text(encoding="utf-8").splitlines(keepends=True)
starts = [index for index, line in enumerate(lines) if args.start_contains in line]
if len(starts) != 1:
    sys.exit(f"FAILED: start text found on {len(starts)} lines (expected 1); nothing changed")
start = starts[0]
if args.end_contains is not None:
    later = [index for index in range(start + 1, len(lines)) if args.end_contains in lines[index]]
else:
    later = [index for index in range(start + 1, len(lines)) if lines[index].strip() == args.end_line.strip()]
if not later:
    sys.exit("FAILED: end text not found after the start line; nothing changed")
stop = later[0]
new = args.snippet.read_text(encoding="utf-8")
if not new.endswith("\n"):
    new += "\n"
args.file.write_text("".join(lines[:start]) + new + "".join(lines[stop:]), encoding="utf-8")
print(f"OK: replaced lines {start + 1}-{stop} of {args.file} with {args.snippet.name}")

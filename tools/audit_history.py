"""Review historical content without printing candidate secrets or executing old code."""

import json
import re
import subprocess
from collections import Counter, defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory


def git(*args: str) -> bytes:
    return subprocess.check_output(["git", *args])


def main() -> None:
    git("fsck", "--full", "--no-dangling")
    shallow = Path(git("rev-parse", "--git-path", "shallow").decode().strip())
    if shallow.exists():
        for sha in shallow.read_text().splitlines():
            if b"\nparent " in git("cat-file", "commit", sha).split(b"\n\n", 1)[0]:
                raise SystemExit("History incomplete. Fetch all ancestors first.")
    commits = git("rev-list", "--all", "--reflog").decode().splitlines()
    names: dict[str, set[str]] = defaultdict(set)
    for sha in commits:
        for item in git("ls-tree", "-rz", sha).split(b"\0"):
            if not item:
                continue
            info, raw_name = item.split(b"\t", 1)
            _, kind, raw_oid = info.split()
            if kind != b"blob":
                raise SystemExit("Review submodule history separately")
            names[raw_oid.decode()].add(raw_name.decode())
    print(len(commits), "commits,", len(names), "distinct blobs")
    with TemporaryDirectory() as temp:
        root = Path(temp)
        labels = {}
        review = set()
        for oid, paths in names.items():
            data = git("cat-file", "blob", oid)
            path = root / (oid + ".txt")
            path.write_bytes(data)
            labels[path.name] = sorted(paths)
            if (
                b"\0" in data
                or len(data) > 250000
                or b"git-lfs.github.com/spec/" in data
                or re.search(rb"(?m)^\d{4}-\d\d-\d\d,[^,\n]+,[^,\n]+,\d+", data)
                or any(
                    re.search(
                        r"(?i)(?:^|/)(?:\.env|private/|datasets?/|artifacts/)|\.(?:csv|tsv|parquet|arrow|key|pem|sqlite.*|db|zip|gz|xlsx?|jsonl?|feather|bin|txt)$",
                        n,
                    )
                    for n in paths
                )
            ):
                review.update(paths)
        metadata = root / "metadata.txt"
        metadata.write_bytes(
            git("log", "--all", "--reflog", "--format=raw", "--no-patch")
            + git("for-each-ref", "--format=%(refname) %(contents)")
            + b"\n".join(n.encode() for group in names.values() for n in group)
        )
        labels[metadata.name] = ["metadata and paths"]
        print("Data and binary review:", *sorted(review), sep="\n")
        result = json.loads(
            subprocess.check_output(
                [
                    "uvx",
                    "--from",
                    "detect-secrets==1.5.0",
                    "detect-secrets",
                    "scan",
                    "--all-files",
                    "--no-verify",
                    ".",
                ],
                cwd=root,
            )
        )
        # Classify only exact, reviewed checksum fields. Never print line content.
        checksums = 0
        for filename, items in result["results"].items():
            lines = (root / Path(filename).name).read_text(errors="replace").splitlines()
            files = labels[Path(filename).name]
            for item in items:
                value = lines[item["line_number"] - 1].strip()
                if (
                    files == ["web/package-lock.json"]
                    and re.fullmatch(r'"integrity": "sha512-[A-Za-z0-9+/]{86}==",?', value)
                ) or (
                    files == ["benchmarks/results.json"]
                    and re.fullmatch(
                        r'"(?:source|trades|transcript|input)_sha256": "[0-9a-f]{64}",?', value
                    )
                ):
                    checksums += 1
                else:
                    print("Manual review required", files, item["type"], item["line_number"])
        hits = Counter(
            (tuple(labels[Path(k).name]), item["type"])
            for k, items in result["results"].items()
            for item in items
        )
        print("Scanner candidates", sum(hits.values()))
        for (group, kind), count in hits.items():
            print(kind, count, *group)
        print("Matched checksum fields", checksums)
        if checksums != sum(hits.values()):
            raise SystemExit("Unclassified scanner findings")


if __name__ == "__main__":
    main()

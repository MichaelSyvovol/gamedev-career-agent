import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from hunter import portfolio  # noqa: E402
from hunter.datadir import resolve_data_dir  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Portfolio sync: read the owner's public GitHub repos, compare them with "
                                             "what each profile lists, and check drafted entries. Publishes nothing.")
    ap.add_argument("--data-dir", type=Path, default=None, help="data folder (default: CAREER_HUNTER_DATA)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("collect", help="read public repos into portfolio/repos.json")
    c.add_argument("--user", required=True, help="GitHub user name")
    c.add_argument("--only", default="", help="comma-separated repo names; default all public, non-fork, non-archived")
    sub.add_parser("plan", help="per repo and platform: new, stale, current or no-release")
    k = sub.add_parser("check", help="check portfolio/drafts/<repo>.json against the repo facts and platform limits")
    k.add_argument("--repo", required=True)
    r = sub.add_parser("record", help="note an entry the owner published or already has")
    r.add_argument("--platform", required=True, choices=sorted(portfolio.PLATFORMS))
    r.add_argument("--repo", required=True)
    r.add_argument("--release", default=None, help="release tag the entry describes; omit if unknown")
    r.add_argument("--url", default=None, help="public https URL of the entry, if it has one")
    sub.add_parser("limits", help="print the platform limits and where they come from")
    a = ap.parse_args(argv)
    root = a.data_dir or resolve_data_dir()
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        if a.cmd == "collect":
            only = [n.strip() for n in a.only.split(",") if n.strip()]
            data = portfolio.collect(root, a.user, only)
            for repo in data["repos"]:
                tag = (repo["release"] or {}).get("tag") or "no release"
                print(f"{repo['name']}: {tag}, {', '.join(repo['languages']) or 'no languages'}"
                      + (f", README states: {'; '.join(repo['test_claims'])}" if repo["test_claims"] else ""))
            if data["skipped"]:
                print(f"skipped (fork, archived or private): {', '.join(data['skipped'])}")
            if data["missing"]:
                print(f"not found among public repos: {', '.join(data['missing'])}", file=sys.stderr)
            print(f"saved {portfolio.folder(root) / 'repos.json'}")
        elif a.cmd == "plan":
            repos = portfolio.load_repos(root)
            if not repos:
                print("refused: no repos.json yet; run collect first", file=sys.stderr)
                return 1
            print(json.dumps(portfolio.plan(repos, portfolio.load_listed(root)), ensure_ascii=False, indent=2))
        elif a.cmd == "check":
            try:
                draft = portfolio.load_draft(root, a.repo)
            except (OSError, ValueError) as e:
                print(f"refused: cannot read the draft: {e}", file=sys.stderr)
                return 1
            problems = portfolio.check(draft, portfolio.load_repos(root))
            for p in problems:
                print(f"{p.severity}: {p.place}: {p.problem} -> {p.fix}")
            return 1 if any(p.severity == "block" for p in problems) else 0
        elif a.cmd == "record":
            row = portfolio.record(root, a.platform, a.repo, a.release, a.url)
            print(f"{a.platform}: recorded {row['repo']} at {row['release'] or 'unknown release'}")
        else:
            print(json.dumps(portfolio.PLATFORMS, ensure_ascii=False, indent=2))
    except ValueError as e:
        print(f"refused: {e}", file=sys.stderr)
        return 1
    except OSError as e:
        print(f"failed: {type(e).__name__}: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

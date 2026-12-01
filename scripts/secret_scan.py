"""Secret scan over working tree and full git log history."""

import argparse
import re
import subprocess
import sys
from pathlib import Path

PATTERNS = [
    (r"(?:AIza[0-9A-Za-z_-]{35})", "Google API Key"),
    (r"(?:sk-[a-zA-Z0-9_-]{30,})", "OpenAI / Generic Secret Key"),
    (r"(?:sk-ant-[a-zA-Z0-9_-]{20,})", "Anthropic Secret Key"),
    (r"(?:ghp_[a-zA-Z0-9]{36})", "GitHub Personal Access Token"),
    (r"(?:gho_[a-zA-Z0-9]{36})", "GitHub OAuth Access Token"),
    (r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----", "Private Key"),
    (r"(?:password|passwd|secret)\s*[:=]\s*['\"][^'\"]{8,}['\"]", "Hardcoded Secret/Password"),
]

def scan_text(text: str, source_label: str) -> list[str]:
    findings = []
    for line_num, line in enumerate(text.splitlines(), start=1):
        for pattern, label in PATTERNS:
            matches = re.finditer(pattern, line, re.IGNORECASE)
            for m in matches:
                # Ignore placeholders in documentation or comments
                val = m.group(0)
                if any(placeholder in val.lower() for placeholder in ["dummy", "fake", "example", "secret-key", "placeholder", "your_api_key"]):
                    continue
                findings.append(f"[{label}] {source_label}:{line_num} -> {val[:12]}...")
    return findings

def main():
    parser = argparse.ArgumentParser(description="Secret scan over staged/working tree and git history")
    parser.add_argument("--staged", action="store_true", help="Scan staged files (`git diff --cached`) instead of full working tree")
    args = parser.parse_args()

    print("=== TESSERA HYGIENE & SECRET SCAN ===\n")

    # 1. Check git ls-files (plus staged files)
    print("1. Checking git ls-files for forbidden tracked/staged paths...")
    res = subprocess.run(["git", "ls-files"], capture_output=True, text=True, encoding="utf-8", errors="replace", check=True)
    tracked = res.stdout.splitlines()

    forbidden_patterns = [
        r"^\.env(\.local)?$",
        r"^_standin_",
        r"^runs/",
        r"^packages/",
        r"^\.venv/",
        r"^jobs/",
        r"^temp_harbor_init/",
        r"\.pyc$",
        r"__pycache__",
    ]
    
    forbidden_found = []
    for f in tracked:
        for pat in forbidden_patterns:
            if re.search(pat, f):
                forbidden_found.append((f, pat))
    
    if forbidden_found:
        print("  [FAIL] Forbidden files tracked in git:")
        for f, pat in forbidden_found:
            print(f"    - {f} (matched {pat})")
    else:
        print("  [PASS] Clean git ls-files. Zero stand-in repos, .env, runs, or caches tracked.")
        print(f"  Total tracked/staged files: {len(tracked)}")

    # 2. Secret scan on staged files (when --staged) or tracked/working tree (skipping gitignored local .env)
    findings_section2 = []
    if args.staged:
        print("\n2. Scanning staged files (git diff --cached --name-only) for secrets...")
        st_res = subprocess.run(
            ["git", "diff", "--cached", "--name-only", "--diff-filter=ACMR"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=True,
        )
        staged_paths = [Path(p) for p in st_res.stdout.splitlines() if p.strip()]
        print(f"  Staged files scanned: {len(staged_paths)}")
        for path in staged_paths:
            if path.is_file():
                try:
                    content = path.read_text(encoding="utf-8", errors="ignore")
                    findings_section2.extend(scan_text(content, path.as_posix()))
                except Exception:
                    pass
    else:
        print("\n2. Scanning working tree files (excluding gitignored .env/.env.local) for secrets...")
        root = Path(".")
        # Skip only top-level local folders (virtualenvs, the target clone, run outputs); committed
        # evidence such as evidence/runs/ is still scanned.
        skip_top = {".git", "target_repo", "jobs", "runs", "packages", "node_modules"}
        for path in root.rglob("*"):
            top = path.parts[0] if path.parts else ""
            if top in skip_top or top.startswith(".venv") or "_standin_" in top:
                continue
            try:
                is_file = path.is_file()
            except OSError:
                continue
            if is_file:
                rel = path.as_posix()
                if rel in (".env", ".env.local"):
                    continue
                try:
                    content = path.read_text(encoding="utf-8", errors="ignore")
                    findings_section2.extend(scan_text(content, rel))
                except Exception:
                    pass

    if findings_section2:
        label = "staged files" if args.staged else "working tree"
        print(f"  [FAIL] Secrets found in {label}:")
        for f in findings_section2:
            print(f"    - {f}")
    else:
        label = "staged files" if args.staged else "working tree"
        print(f"  [PASS] Zero secrets found in {label}.")

    # 3. Secret scan on full git history
    print("\n3. Scanning full git log history (git log -p)...")
    git_log_res = subprocess.run(["git", "log", "-p"], capture_output=True, text=True, encoding="utf-8", errors="replace", check=True)
    git_findings = scan_text(git_log_res.stdout, "git-history")

    if git_findings:
        print("  [FAIL] Secrets found in git history:")
        for f in git_findings:
            print(f"    - {f}")
    else:
        print("  [PASS] Zero secrets found in entire git commit history.")

    print("\n=== SCAN COMPLETE ===")
    if forbidden_found or findings_section2 or git_findings:
        sys.exit(1)

if __name__ == "__main__":
    main()

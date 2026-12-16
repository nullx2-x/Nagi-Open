#!/usr/bin/env python3
"""Offline, fail-closed pattern scanner. Reports only file/line/category, never values.
Scans tracked files (or source tree before git init), and decoded model replies.
It is a tripwire, not a proof of anonymity or a substitute for human dataset review.
"""
import argparse, pathlib, re, subprocess, sys, unicodedata
ROOT=pathlib.Path(__file__).resolve().parent.parent
PATTERNS={
    "email":r"[\w.%+\-]+@[\w.\-]+\.[A-Za-z]{2,}",
    "absolute user path":r"(?i)(?:[A-Z]:[\\/]Users[\\/][^\\/\s]+|/(?:home|Users)/[\w.-]+|/mnt/[a-z]/Users/[\w.-]+)",
    "MAC address":r"(?i)(?<![0-9a-f])(?:[0-9a-f]{2}[:-]){5}[0-9a-f]{2}(?![0-9a-f])",
    "device-derived identifier":r"(?i)\bnagi(?:14)?-[0-9a-f]{4,12}\b",
    "private key":r"-----BEGIN (?:[A-Z0-9 ]+ )?PRIVATE KEY-----",
    "known token":r"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}|sk-(?:proj-|live-|test-)?[A-Za-z0-9_-]{20,}|AKIA[A-Z0-9]{16}|ASIA[A-Z0-9]{16}|AIza[A-Za-z0-9_-]{35}|xox[baprs]-[A-Za-z0-9-]{10,}|hf_[A-Za-z0-9]{25,})\b",
    "inline credential":r"(?i)\b(?:password|passwd|api[_-]?key|access[_-]?token|client[_-]?secret|NAGI_AP_PASS)\s*[:=]\s*[\"'][A-Za-z0-9_\-+/=]{12,}[\"']",
    "URL with credentials":r"[a-z]+://[^/\s:@]+:[^/\s@]+@[^/\s]+",
    "telephone":r"(?<![\d.])(?:0(?:70|80|90|50)-?\d{4}-?\d{4}|0\d{1,4}-\d{1,4}-\d{4}|\+81[- ]?\d{1,3}[- ]\d{2,4}[- ]\d{4})(?![\d.])",
    "specific Japanese address":r"(?:(?:北海道|東京都|大阪府|京都府|[一-龯]{2,3}県)[一-龯ぁ-んァ-ン]{1,12}(?:市|区|町|村)[一-龯ぁ-んァ-ン0-9丁目番地号\-]{1,30}(?:[0-9]丁目|[0-9]番地))"
}
PATTERNS={k:re.compile(v) for k,v in PATTERNS.items()}
FORBIDDEN_NAMES=re.compile(r"(^|/)(?:secrets|device-backups|\.env(?:\.[^/]*)?|ap_secret\.h|ap_password\.txt|wifi_profile\.xml|tls_key\.pem|tls_cert\.pem|device_test[^/]*\.json|wifi_test[^/]*\.json)(?:/|$)|\.(?:pem|key|p12|pfx|bin|elf|pcap|pcapng|pt|npz)$",re.I)
def check_text(label,s):
    issues=[]
    # NFKC makes common full-width contact patterns detectable.
    for lineno,line in enumerate(s.splitlines(),1):
        normalized=unicodedata.normalize("NFKC",line)
        for k,rx in PATTERNS.items():
            if k=="email":
                # GitHub noreply and reserved example domains are safe metadata.
                matches=[m for m in rx.finditer(normalized) if not re.search(r"@(?:users\.noreply\.github\.com|example\.(?:com|org|net))$",m.group(),re.I)]
                found=bool(matches)
            else: found=bool(rx.search(normalized))
            if found: issues.append((label,lineno,k))
    return issues
def check_history():
    issues=[]
    # Check author/committer/tagger emails without printing the email itself.
    try:
        rows=subprocess.check_output(["git","-C",str(ROOT),"log","--all","--format=%h%x09%ae%x09%ce"],stderr=subprocess.DEVNULL,text=True).splitlines()
        for row in rows:
            parts=row.split("\t")
            if len(parts)==3 and any(not e.endswith("@users.noreply.github.com") for e in parts[1:]):
                issues.append(("commit "+parts[0],0,"non-anonymous commit identity"))
        tags=subprocess.check_output(["git","-C",str(ROOT),"for-each-ref","--format=%(refname:short)%09%(taggeremail)","refs/tags"],text=True).splitlines()
        for row in tags:
            parts=row.split("\t")
            if len(parts)==2 and parts[1] and not parts[1].strip("<>").endswith("@users.noreply.github.com"):
                issues.append(("tag "+parts[0],0,"non-anonymous tag identity"))
    except subprocess.CalledProcessError:
        pass # no commit yet
    return issues
def main():
    p=argparse.ArgumentParser();p.add_argument("--replies",action="store_true",help="scan decoded model reply lines on stdin");a=p.parse_args()
    if a.replies:
        issues=check_text("decoded-model-replies",sys.stdin.read());number=1
    else:
        try:
            paths=[ROOT/x.decode() for x in subprocess.check_output(["git","-C",str(ROOT),"ls-files","-z"]).split(b"\0") if x]
            if not paths:raise ValueError("untracked")
        except (subprocess.CalledProcessError,ValueError):
            paths=[x for x in ROOT.rglob("*") if x.is_file() and not set(x.relative_to(ROOT).parts)&{".git","out","__pycache__","build"}]
        issues=[];number=0
        for f in paths:
            rel=f.relative_to(ROOT).as_posix();number+=1
            if (f.is_symlink() or FORBIDDEN_NAMES.search(rel) or
                re.search(r"(?i)(?:^|/)model[^/]*\.h$|^data/.*\.json$|^charcode/.*tables.*\.h$|\.(?:onnx|safetensors|pth)$", rel)):
                issues.append((rel,0,"forbidden path or symlink"));continue
            if rel=="tools/privacy_scan.py":continue # detector definitions, not data
            try:s=f.read_text(encoding="utf-8")
            except (UnicodeDecodeError,OSError):
                issues.append((rel,0,"non-UTF8 or unreadable"));continue
            issues.extend(check_text(rel,s))
    if not a.replies: issues.extend(check_history())
    for label,line,category in issues: print(f"{label}:{line}: {category}")
    print(f"privacy scan: {number} inputs; {len(issues)} findings")
    return bool(issues)
if __name__=="__main__":sys.exit(main())

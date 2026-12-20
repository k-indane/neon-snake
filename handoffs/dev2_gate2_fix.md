# Handoff: dev2 — Gate 2 minor fix (M1)

Status: DONE

Deliverables (fix):
- `README.md` lines 28–34 ("Run from source" → step 2, Activate it) — M1 fixed:
  the combined label `# Windows (Git Bash) / Linux / macOS:` with
  `source .venv/bin/activate   # Git Bash: ...` is replaced by three separately
  labeled lines, so the FIRST documented activation command works in Windows
  Git Bash (the user's actual shell):
  ```
  # 2. Activate it
  #    Windows (cmd/PowerShell):
  .venv\Scripts\activate
  #    Windows (Git Bash):
  source .venv/Scripts/activate
  #    Linux / macOS:
  source .venv/bin/activate
  ```
  Nothing else in README.md changed (diff: 4 insertions, 2 deletions, one hunk).
  No other README text references the activation path, so consistency needed no
  further edits. No files outside README.md + this handoff touched; exe NOT
  rebuilt, dist/ untouched (final artifact remains QA's post-rebuild build).

Verification (real commands + output):
- Repro BEFORE (git-bash, repo root): `source .venv/bin/activate` →
  `/usr/bin/bash: line 30: .venv/bin/activate: No such file or directory`,
  `REPRO_EXIT=1` — confirms M1 exactly as QA filed it.
- Verify AFTER (subshell so my own shell is not left activated; probe script in
  Hermes scratch dir): `source .venv/Scripts/activate && python --version &&
  command -v python` →
  `Python 3.14.9` / `/c/Users/custu/neon-snake/.venv/Scripts/python` /
  `INNER_EXIT=0`, `OUTER_EXIT=0` — the fixed Git Bash command activates the
  repo venv correctly.
- Linux/macOS line still documented: `grep -n -A6 "# 2. Activate it" README.md`
  shows lines 28–34 with all three labeled variants (cmd/PowerShell, Git Bash,
  Linux/macOS).
- `git diff --stat` → `README.md | 6 ++++-- (4 insertions(+), 2 deletions(-))` —
  change is scoped as intended.

Decisions:
- Kept the cmd/PowerShell line first (existing order), made Git Bash its own
  labeled code line before the Linux/macOS line — matches QA's suggested fix
  and puts a working command first for the most common user shell on this
  project.

Questions: none.

Risks / Follow-ups: none — documentation-only change; README is not bundled
into the exe, so the delivered artifact is unaffected.

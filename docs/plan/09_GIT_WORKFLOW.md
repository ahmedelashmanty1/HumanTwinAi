# 09 Git workflow (the team's decision)

## Setup (done by the team before Increment 0)
- The team creates a GitHub account/organization with the graduation-project email and a repository, e.g. `humantwin`.
  This is the **main repository**. Its `main` branch is the team's agreed version.
- Each team member has their own GitHub account and will fork the main repository when the team says so.

## Increments 0, 1 and 2: push to `main` of the main repository
- Work on short-lived feature branches locally (`inc-00/foundation`, ...), keep commits small, then merge to `main`
  and push to the main repository once the increment's acceptance criteria and tests pass.
- Commit message format: `inc-XX: <what changed>` (e.g. `inc-01: add allergy matching to KG groups`).
- Tag the end of each increment: `inc-00-done`, `inc-01-done`, `inc-02-done`.

## From Increment 3 onward: the `RAWAN` fork. Never push to `main`
1. At the start of Increment 3, **stop and ask the user** to create (or confirm) the fork:
   a fork of the main repository named **`RAWAN`** under Rawan's own GitHub account
   (GitHub creates a fork in a different account from the original, so Rawan's personal account is needed).
2. Add remotes: `upstream` = main repository, `origin` = the `RAWAN` fork. Verify with `git remote -v` and show the user.
3. Push all Increment 3+ work to the `RAWAN` fork only (feature branches, then the fork's `main`).
4. To propose changes to the team, open a **pull request** from the `RAWAN` fork to the main repository's `main`, with
   the increment's handoff report as the description. **Never merge it yourself.** The team reviews and merges after
   agreeing.
5. Before each increment: `git fetch upstream` and merge `upstream/main` into the fork so it includes the team's
   merged work. Resolve conflicts carefully and report them in the handoff.

## Always
- Never commit secrets, `.env`, photos, raw FDC downloads, or personal data. Keep `.gitignore` strict.
- Never force-push to a shared branch.
- CI must pass before any push to `main` (Increments 0–2) and before opening a pull request (3+).
- Large binary: `services/kg/humantwin.lbug` (~71 MB) is under GitHub's 100 MB limit; store it with **Git LFS**
  to keep clones fast (set up LFS in Increment 0 and tell the user).

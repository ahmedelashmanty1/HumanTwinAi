# INC-09 Deployment (last; only after the team approves a domain and a server)

**Do not start this increment until the user confirms the team has agreed on the domain, the cloud provider and the budget.**
**Git:** `RAWAN` fork only; pull request at the end.

## Tasks
1. One cloud VM (provider chosen by the team), Docker Compose production profile, Caddy reverse proxy with automatic HTTPS,
   firewall (only 80/443/SSH), non-root containers, secrets on the server only.
2. Managed or scripted encrypted PostgreSQL backups with a tested restore; object storage bucket (S3-compatible) with
   private access.
3. Environments: `staging` and `production`; database migrations on deploy; health monitoring and uptime alerts;
   error tracking without personal data.
4. Mobile builds with EAS: Android APK/AAB for testers, iOS TestFlight (needs an Apple Developer account; ask first).
5. Data-protection review: hosting location, cross-border processing for cloud models (Egypt's PDPL), retention policy.

## Acceptance criteria
- [ ] HTTPS on the team's domain; the app works on testers' phones against staging.
- [ ] Backup and restore tested; a deploy is repeatable from the README.

## Handoff
`docs/handoff/INC-09_HANDOFF.md`, update `LATEST.md`, push to `RAWAN`, open the pull request, **stop**.

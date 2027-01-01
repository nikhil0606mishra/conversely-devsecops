# Hosted CI evidence — DevSecOps assessment

**Date:** 1 January 2027. Synthetic project, public GitHub. No production systems were tested.

## Recorded runs
- [Initial CI run 53131520282](https://github.com/nikhil0606mishra/conversely-devsecops/actions/runs/53131520282): setup failed because `aquasecurity/trivy-action@0.28.0` could not be resolved. Corrected by pinning the verified release v0.36.0 commit `ed142fd0673e97e23eac54620cfb913e5ce36c25`.
- [Second CI run 53131640212](https://github.com/nikhil0606mishra/conversely-devsecops/actions/runs/53131640212): unit tests, pip-audit (no known vulnerabilities found at scan time), Gitleaks secret scan, and Docker build passed. Trivy image scan found **54 HIGH package findings, 0 CRITICAL** and the job failed as intended. The findings are scan observations, not verified exploitability or distinct-CVE counts. Most are OS/base-image components, including util-linux family, dpkg, glibc, SQLite, ncurses and systemd-related libraries. The scanner reported affected/deferred fixes with blank fixed versions on several rows.

## Release disposition
Keep the release blocked. Do not suppress severity rules or ignore findings to obtain a green badge. Maintain a remediation owner and prioritize applicable fixes: refresh the base image against current vendor security advisories, rebuild with patched packages when available, consider a smaller supported nonroot runtime image, verify application compatibility and rerun the full CI gates. Separate repeated package findings from distinct vulnerabilities, review reachability/exploitability and any required VEX with evidence, and document risk acceptance only with an accountable owner. No exception is granted in this prototype. The gate did its job. The actual Docker build passed; Docker Compose runtime integration and live browser screenshots remain unverified.

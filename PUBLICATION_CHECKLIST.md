# Public release checklist

Before making this repository public, complete the following checks:

- [ ] Revoke/rotate any SonarQube token that ever appeared in local command logs.
- [ ] Revoke/rotate any GitHub token that may have been pasted into terminals, scripts, notebooks, or Markdown files.
- [ ] Run a secret scan before the first commit.
- [ ] Keep raw SonarQube `.log` files out of the repository.
- [ ] Keep raw PR-commit identity caches out of the repository unless they have been reviewed/redacted.
- [ ] Add a root-level license if the project is meant to be reusable by others.
- [ ] Add a short citation note if this repository is submitted as thesis supplementary material.
- [ ] Check that the root `README.md` accurately matches the final thesis wording.

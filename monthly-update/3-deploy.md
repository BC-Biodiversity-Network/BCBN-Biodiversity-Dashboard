# Part 3. Deploy

This is Part 3 of the [monthly update](README.md): the monthly part of deploying, from your laptop to the website's server; everything else about deploying is in [deploy/README.md](../deploy/README.md). Previous part: [Part 2, dataset links on your laptop](2-laptop-dataset-links.md). Next part: none, this is the last; back to the [start page](README.md).

## 1. Deploy the update

The full guide is [deploy/README.md](../deploy/README.md). These are the
two commands for the monthly update, from the repository's top folder,
after [Part 2](2-laptop-dataset-links.md) ([2.7](2-laptop-dataset-links.md#27-install-the-new-files) to [2.9](2-laptop-dataset-links.md#29-commit-the-four-overview-map-files)).

### 1.1 Look at the plan (dry run)

What it does: checks this laptop, asks the website's server what is live,
and prints the plan. It changes nothing (apart from a `git fetch`).

```
cd ~/Desktop/BCBN/BCBN-Dashboard
./deploy/deploy.sh --dry-run --with-data
```

Good result: the plan lists the changed data files under
`CHANGED, WILL BE DEPLOYED (--with-data)`.

If not: the script lists every problem at once (for example a data file
missing or empty). See deploy/README.md.

TO CONFIRM: the real output of this dry run after a monthly update.

### 1.2 Deploy

What it does: the same plan, then asks you, then sends the code and the
changed data files, keeping the old ones on the server, and restarts the
website's API.

```
./deploy/deploy.sh --with-data
```

Good result: the script ends without an error, and the website shows the
new numbers (the home page and the species cards).

If not: see "How to roll back" in deploy/README.md.

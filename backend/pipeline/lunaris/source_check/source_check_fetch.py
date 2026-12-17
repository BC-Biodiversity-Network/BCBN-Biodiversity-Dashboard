"""
What it does: Asks each shown Lunaris dataset's original catalogue (its
  platform's public API), DataCite and doi.org for the metadata the
  source check compares, and caches each raw answer as one JSON file, so
  nothing is asked twice.
When to run: With a new Lunaris harvest, after L9 and before L10 (the
  source check is what L10 turns into the site's file); then
  source_check_compare.py. Last run in November 2026. A new check needs
  a new folder, so the November answers are not reused: --set
  SOURCE_CHECK_DIR=lunaris_source_check_YYYY-MM, or --cache.
Where it runs: the Mac (it sends web requests; nothing else in this
  folder does).
Input:
  - lunaris_datasets.parquet in EXPORT_DIR (lunaris_settings.py, now
    data/lunaris_export/), through source_check_common.py. Written by
    export_lunaris_datasets.py (L9).
  - The answers already in the cache, which are not asked again.
Output: --cache (default raw_cache/ in RESULTS_DIR/SOURCE_CHECK_DIR,
  lunaris_settings.py; it stops, saying how to give it, when RESULTS_DIR
  is empty): one JSON file per request, in one folder per site, plus
  _fetch_log.txt (every run) and _stopped_sites.json. Read by
  source_check_compare.py.
Rules:
  1. A request already in the cache is skipped, so a run on a full cache
     sends nothing; an answer in the cache is never replaced.
  2. One queue per site, one request at a time per site: at most 1 a
     second, Zenodo and Dryad 1 every 2 seconds (common.PACE).
  3. A 429 waits (Retry-After, or 60 seconds) and halves the speed; a
     third 429 stops the site. An error (5xx, timeout, no connection)
     waits 10 seconds and halves the speed; five in a row stop the site.
     An answer that should be JSON but is not counts as an error, and
     stops the site at once if it is one of its first 3.
  4. CanWIN and CIOOS: CKAN package_show only; an answer that is not
     normal CKAN JSON stops the site, and so do 20 "Not found" answers
     in a row from the start.
  5. Nothing is asked of Polar Data Catalogue, Abacus, cIRcle, FRDR,
     DataStream or data.cbwaterhub.ca (source_check_common.py, README.md).
  6. The User-Agent is USER_AGENT in lunaris_settings.py.
Details: below.

Fetches the API answers the source check needs (see README.md) and caches
each raw answer as one JSON file, so nothing is fetched twice. One queue
per site, one request at a time per site, at the pace in
source_check_common.PACE, with the slow-down and stop rules of the README.
Copied on 2026-12-17 from lunaris_source_check_2026-11/ in Lucia's Results
folder; only the header, the folder options and --set were changed.

Run, from backend/:
    python pipeline/lunaris/source_check/source_check_fetch.py --set RESULTS_DIR=<folder> \
        [--cache <cache folder>] [--site <host>] [--limit N]
--site and --limit are for trying one site or a few requests first.
"""

import argparse
import json
import os
import sys
import threading
import time
from datetime import datetime, timezone

import requests

import source_check_common as common
from source_check_common import settings

# The largest body kept in the cache, in characters (a Borealis dataset with
# thousands of files can be large).
MAX_BODY = 5_000_000
TIMEOUT = 30
STOP_AFTER_RATE_LIMITS = 3
STOP_AFTER_ERRORS_IN_ROW = 5
FIRST_REQUESTS = 3
# CanWIN and CIOOS stop when this many answers in a row from the start are
# all "Not found": then the API does not know our ids, and asking for the
# rest would only repeat it.
ALL_NOT_FOUND_LIMIT = 20


def expects_json(method, url):
    """Return True for the requests whose answer must be JSON (every API call but PANGAEA's XML and the HEADs)."""
    return method == "GET" and "doi.pangaea.de" not in url


def is_normal_ckan(answer):
    """Return True when an answer is a normal CKAN API answer: JSON with a "success" key, status 200 or 404."""
    body = common.as_json(answer)
    return answer.get("status") in (200, 404) and isinstance(body, dict) and "success" in body


def fetch_one(session, method, url):
    """Make one request and return the answer to cache: status, final URL, content type, Retry-After, body or error."""
    answer = {"method": method, "url": url, "fetched_at": datetime.now(timezone.utc).isoformat()}
    try:
        response = session.request(method, url, timeout=TIMEOUT, allow_redirects=True)
    except requests.RequestException as error:
        answer.update(status=None, error=f"{type(error).__name__}: {error}")
        return answer
    answer.update(status=response.status_code, final_url=response.url,
                  content_type=response.headers.get("Content-Type", ""),
                  retry_after=response.headers.get("Retry-After"),
                  rate_limit_remaining=response.headers.get("X-RateLimit-Remaining"),
                  body=None if method == "HEAD" else response.text[:MAX_BODY], error=None)
    return answer


def save(cache, answer):
    """Write one answer to the cache."""
    path = common.cache_path(cache, answer["method"], answer["url"])
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(answer, handle)


class Site:
    """One site's queue: its requests, its pace, and why it stopped (None while it runs)."""

    def __init__(self, host, requests_to_make):
        """Set up the queue of one site."""
        self.host = host
        self.requests = requests_to_make
        self.pace = common.PACE.get(host, common.DEFAULT_PACE)
        self.stopped = None
        self.done = 0

    def run(self, cache, log):
        """Make the site's requests in order, at its pace, following the slow-down and stop rules."""
        session = requests.Session()
        session.headers["User-Agent"] = common.USER_AGENT
        rate_limits = errors_in_row = not_found_from_start = 0
        careful = self.host in common.CAREFUL_SITES
        for number, (method, url) in enumerate(self.requests):
            started = time.monotonic()
            answer = fetch_one(session, method, url)
            status = answer["status"]

            if status == 429:
                rate_limits += 1
                wait = int(answer["retry_after"]) if (answer.get("retry_after") or "").isdigit() else 60
                log(f"{self.host}: 429 on {url}; waiting {wait} s, going at half speed")
                if rate_limits >= STOP_AFTER_RATE_LIMITS:
                    self.stopped = f"stopped after {rate_limits} rate-limit answers (429)"
                    return
                self.pace *= 2
                time.sleep(wait)
                continue  # not cached, so a later run asks again

            if careful and not is_normal_ckan(answer):
                save(cache, answer)
                self.stopped = (f"blocked: answer {number + 1} was not normal CKAN JSON (status {status}, "
                                f"{answer.get('content_type') or answer.get('error')})")
                log(f"{self.host}: {self.stopped}; stopping this site")
                return

            # A 404 or 410 page is a normal answer (the dataset is gone), JSON or not.
            if careful:
                not_found_from_start = not_found_from_start + 1 if status == 404 and not_found_from_start == number else 0
                if not_found_from_start >= ALL_NOT_FOUND_LIMIT:
                    save(cache, answer)
                    self.stopped = (f"stopped: the first {ALL_NOT_FOUND_LIMIT} answers were all 'Not found', so the API "
                                    f"does not seem to know our ids")
                    log(f"{self.host}: {self.stopped}")
                    return

            not_json = expects_json(method, url) and status is not None and status < 400 and common.as_json(answer) is None
            failed = status is None or status >= 500 or not_json
            if not_json:
                answer["error"] = "the answer is not JSON (a bot check or an error page?)"
            save(cache, answer)
            self.done += 1

            if failed:
                errors_in_row += 1
                if not_json and number < FIRST_REQUESTS:
                    self.stopped = f"blocked: answer {number + 1} was not JSON (status {status})"
                    log(f"{self.host}: {self.stopped}; stopping this site")
                    return
                if errors_in_row >= STOP_AFTER_ERRORS_IN_ROW:
                    self.stopped = f"stopped after {errors_in_row} errors in a row (last: {answer.get('error') or status})"
                    log(f"{self.host}: {self.stopped}")
                    return
                log(f"{self.host}: error on {url} ({answer.get('error') or status}); waiting 10 s, going at half speed")
                self.pace *= 2
                time.sleep(10)
            else:
                errors_in_row = 0

            if self.done % 100 == 0:
                log(f"{self.host}: {self.done} of {len(self.requests)} done")
            time.sleep(max(0.0, self.pace - (time.monotonic() - started)))


def main():
    """Work out every request, skip those already cached, and run one queue per site at once."""
    parser = argparse.ArgumentParser(
        description="Fetch the API answers the Lunaris source check needs and cache each one (see README.md).")
    parser.add_argument("--cache", default=settings.SOURCE_CHECK_CACHE,
                        help="the folder the raw answers are cached in (default: raw_cache/ in "
                             "RESULTS_DIR/SOURCE_CHECK_DIR, lunaris_settings.py)")
    parser.add_argument("--site", help="only this host")
    parser.add_argument("--limit", type=int, help="at most this many new requests per site")
    settings.add_set_option(parser)
    args = parser.parse_args()
    if not args.cache:
        settings.require_results(None, "The cache folder of the source check", "--cache")
    os.makedirs(args.cache, exist_ok=True)

    datasets = common.read_datasets()
    by_host = {}
    seen = set()
    for _, row in datasets.iterrows():
        for method, url in common.jobs_for(row, args.cache).values():
            if (method, url) in seen:
                continue
            seen.add((method, url))
            if common.read_cached(args.cache, method, url) is not None:
                continue
            by_host.setdefault(common.host_of(url), []).append((method, url))
    if args.site:
        by_host = {host: jobs for host, jobs in by_host.items() if host == args.site}
    if args.limit:
        by_host = {host: jobs[:args.limit] for host, jobs in by_host.items()}

    log_path = os.path.join(args.cache, "_fetch_log.txt")
    lock = threading.Lock()

    def log(message):
        """Print a line and add it to the fetch log, with the time."""
        line = f"{datetime.now().strftime('%H:%M:%S')} {message}"
        with lock:
            print(line, flush=True)
            with open(log_path, "a", encoding="utf-8") as handle:
                handle.write(line + "\n")

    log(f"new requests: {sum(len(jobs) for jobs in by_host.values())} on {len(by_host)} sites: "
        + ", ".join(f"{host} {len(jobs)}" for host, jobs in sorted(by_host.items())))
    sites = [Site(host, jobs) for host, jobs in by_host.items()]
    threads = [threading.Thread(target=site.run, args=(args.cache, log)) for site in sites]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    stopped = common.read_stopped(args.cache)
    stopped.update({site.host: site.stopped for site in sites if site.stopped})
    # A site asked again and not stopped this time loses its old stop entry
    # (the old stop stays in the fetch log).
    for site in sites:
        if not site.stopped and site.host in stopped:
            log(f"{site.host}: earlier stop entry removed ({stopped.pop(site.host)})")
    with open(os.path.join(args.cache, "_stopped_sites.json"), "w", encoding="utf-8") as handle:
        json.dump(stopped, handle, indent=1)
    for site in sites:
        log(f"{site.host}: {site.done} of {len(site.requests)} answered" + (f"; {site.stopped}" if site.stopped else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())

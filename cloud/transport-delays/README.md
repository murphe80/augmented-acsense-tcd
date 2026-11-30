# Historical transport delays

`main.py` consumes finalized GCS JSON archives, including the Python API's selections,
the Nuxt app's selections and full raw feeds. It ignores metadata and its own output.
The app reads `stats/transport-delays/summary.json` with a 60-second server cache.
Its existing storage credentials now need `storage.objects.get` as well as create.

The window is 28 Dublin calendar service dates (today and the preceding 27 days).
A run is identified by service date, trip ID, start time, stop ID and stop sequence.
The most recent upstream timestamp wins, independent of upload/event order. Repeated
uploads do not add samples. Invalid, negative, cancelled and skipped observations
have no contribution; a newer ineligible observation removes the older contribution.
Zero is included. Delay uses departure, falling back to arrival when unavailable.
Groups are exact stop ID, route ID and direction; route IDs are not silently merged
across timetable changes. This measures reported predictions, not verified arrivals.

`state.json` retains per-run observations; `summary.json` contains daily counts and
sums. Generation-match writes protect against concurrent workers. Failed events
must retry, including summary publication failures after successful state writes.
Readers expire old daily totals even if there are no new uploads. State is physically
pruned on the next event. The frontend displays a dash for an empty group.

## Backfill

With Application Default Credentials or GOOGLE_APPLICATION_CREDENTIALS configured:

```sh
python -m pip install -r cloud/transport-delays/requirements.txt
python cloud/transport-delays/main.py --bucket gtfs-realtime --dry-run
python cloud/transport-delays/main.py --bucket gtfs-realtime
```

Backfill merges with existing state and is safe to rerun. Install the event trigger
before the final catch-up backfill to avoid an upload gap.

## Deploy

Enable Cloud Functions, Cloud Run, Cloud Build, Artifact Registry, Eventarc and
Pub/Sub APIs. Use a runtime service account with bucket object read/list/create/delete
permissions, and an Eventarc trigger account with Eventarc eventReceiver and Cloud
Run invoker permissions. The GCS service agent needs Pub/Sub publisher. The Eventarc service agent
also needs bucket metadata access (storage.buckets.get). The deployer
needs permission to deploy and act as these accounts; the build account needs its
normal build/source/artifact permissions. Keep the function authenticated.

The current bucket is in the US multi-region, so use trigger location `us`:

```sh
gcloud functions deploy transport-delays \
  --gen2 --project=jentic-501316 --region=us-central1 \
  --runtime=python313 --source=cloud/transport-delays \
  --entry-point=transport_delays --memory=512Mi --timeout=120s \
  --max-instances=2 --concurrency=1 --retry \
  --set-env-vars=GCS_BUCKET=gtfs-realtime \
  --service-account="$TRANSPORT_WORKER_ACCOUNT" \
  --trigger-service-account="$TRANSPORT_TRIGGER_ACCOUNT" \
  --trigger-location=us --trigger-bucket=gtfs-realtime
```

See [Google's storage-trigger setup](https://cloud.google.com/run/docs/triggering/storage-triggers)
and [deployment flags](https://cloud.google.com/sdk/gcloud/reference/functions/deploy).
After deploying, rerun the backfill and verify that a new archive advances summary
`generatedAt`. Redeploy the Nuxt app separately to expose the new display.

This initial implementation rewrites one bounded 28-day state object per event.
Monitor worker duration and retries as traffic grows; shard state by service date
and stop or migrate run records to a transactional database if contention increases.

## Verification

```sh
python3 -m unittest discover -s tests -p test_transport_history.py
node --test tests/transport.test.mjs tests/transport_history.test.mjs
```

## Installed cloud resources

On 22 November 2026, the backfill wrote the state and summary in
`gs://gtfs-realtime/stats/transport-delays/`. The `transport-delays` function is
installed in project `jentic-501316`, region `us-central1`, with an Eventarc
finalized-object trigger in `us`. Required APIs were enabled. The Google-managed
Eventarc service agent was given bucket metadata/list access and the Storage
service agent was given project Pub/Sub Publisher access. These grants support
event delivery; the bucket and summary remain private.

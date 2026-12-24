# Immich for photos and automatic phone backup

Date: 2026-12-24 · Status: approved 2026-12-24

## Intent

Get an Apple/Google Photos-like experience at home: phones back up on their own, and old and new photos appear in one timeline. PhotoPrism has no first-party app that does this, and has not been touched since its September 2024 build.

## Goals

- iPhone and Android back up automatically over home Wi-Fi using the Immich app.
- The existing 472 GB NAS library is browsable in Immich without being moved or changed.
- Search by content and faces works across both.

## Non-goals

- Access or backup away from home. No VPN, no public route.
- Migrating PhotoPrism albums, faces or edits.
- Removing PhotoPrism. That is a separate change once Immich has proved itself.
- Importing `/volume1/Media/Unsorted`. It can be added as a second library later.

## Anti-goals (failure even if it runs)

- Any existing photo is modified or deleted.
- Phone photos exist only in one place without the owner knowing it.
- Immich upgrades or restores disturb LiteLLM, Grafana or TeslaMate.

## Approaches

| Approach | Trade-off |
|---|---|
| **Immich (picked)** | Own app with backup. Needs Postgres with VectorChord. |
| PhotoPrism + PhotoSync | Least work, but a paid third-party app and separate browsing. |
| Ente | End-to-end encrypted, but cannot simply index the existing folders. |

Database, decided by the owner: **a dedicated Postgres cluster**, not the shared `postgres17`. This isolates the VectorChord image, upgrades, permissions and restores.

## Design

Everything below is the author's call unless marked as decided by the owner.

### Application

- `kubernetes/apps/media/immich/`, on app-template 5.3.0 like the other apps.
- Immich **v4.0.1**, pinned by digest, server and machine-learning at the same version. Major updates stay manual.
- Server runs as `1024:100`, which owns the existing NAS files. Machine learning runs on CPU to start with.
- Server requests one `gpu.intel.com/i915` share for video transcoding.
- Job queue uses the existing Dragonfly, database index 0 (it runs in emulated cluster mode).

### Database

- CNPG cluster `postgres-immich` in the `database` namespace, two instances on different nodes, 20Gi each on `openebs-hostpath`, 2Gi memory limit or more.
- Image `ghcr.io/tensorchord/cloudnative-vectorchord:18.6-1.1.1`: Postgres 18, VectorChord 1.1.1. Immich accepts VectorChord `>= 0.4, < 2.0`, and plans to deprecate Postgres below 18 in v5.
- `shared_preload_libraries: ["vchord.so"]`. The `vchord` and `earthdistance` extensions are created with `CASCADE` in the `immich` database at bootstrap (`postInitApplicationSQL`), so Immich connects as a normal user, not a superuser. Extension upgrades may then need a manual `ALTER EXTENSION`.
- Daily barman backups to the existing S3 bucket under a new `serverName`, 30 days' retention.

### Storage

| Data | Mount | Location | Backed up by this design |
|---|---|---|---|
| Phone uploads, encoded video, database dumps | `/data` | NAS `/volume1/Media/Immich` | No, see Risks |
| Thumbnails | `/data/thumbs` | 100Gi `miroir-replicated`, expandable | No, can be regenerated |
| Server cache | `/cache` | Node-local | No, rebuilt |
| ML models | `/cache` | Miroir replicated volume, 10Gi | No, re-downloaded |
| Existing photos | `/mnt/photos` | NAS `/volume1/Media/Photos`, **read-only** | Unchanged |

The existing photos are an external library with a nightly scan, because file watching does not work over NFS. Exclude `**/\@eaDir/**` (Synology thumbnails).

### Access

`immich.${SECRET_DOMAIN}` on `envoy-internal` only (home Wi-Fi only: decided by the owner). PhotoPrism keeps `photos.${SECRET_DOMAIN}`. Large video uploads must not hit a gateway timeout or body limit.

### Accounts

One Immich account per person. The existing library can belong to only one user, so it goes under the owner's account and is shared with others using partner sharing.

## Owner's setup steps

1. Create `/volume1/Media/Immich` on the NAS, writable over NFS from the nodes.
2. Add the Immich database password to Doppler.
3. After deployment: create the admin account, add the external library, then install the app on each phone, choose albums and turn on backup. On iPhone, also enable Background App Refresh.

## Risks

- **Phone uploads live only on the NAS.** Once a photo is deleted from a phone, that is the only copy unless the NAS is backed up elsewhere. The database backups are on the same NAS.
- **Duplicates.** Photos on a phone that are also in the NAS library show twice, because Immich does not check uploads against external libraries.
- **Old photos are read-only.** Their dates, descriptions and files cannot be changed from Immich.
- **iOS controls background uploads.** They may wait until the app is opened.
- **v4 is new.** v4.0.0 came out on 18 December 2026 and v4.0.1 on 21 December.
- **First import is heavy.** Thumbnails, faces and search for the whole library will load the CPUs and NAS. Keep job concurrency low and watch talos03, which runs hot.

## Done when

- `task validate:all` and PR checks pass, and the Flux resources are Ready.
- A photo and a large video taken on each phone arrive over Wi-Fi with no manual upload.
- Existing photos appear, and a write to `/mnt/photos` from the pod is refused.
- A database backup completes and is restored successfully into a temporary cluster.

## Rollback

Revert the PR. Existing photos are untouched, PhotoPrism is still running, and uploads stay on the NAS. The database volumes and thumbnails are deleted with the app.

## Left to the builder

Resource requests, probes, cache sizes, exact Doppler key names, node preferences, and job concurrency.
